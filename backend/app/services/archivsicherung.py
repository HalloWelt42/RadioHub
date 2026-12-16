"""Folgen eines Archiv-Abos schonend in die Ablage sichern (RAD-175).

Der Auftrag `archiv_folge_sichern` lädt genau eine Folge aus dem Archiv: in den Arbeitsordner als `.part`, eine
vorhandene `.part` setzt er per Range fort. Danach prüft er Größe (laut Feed und laut Archiv) und Dateikopf und legt
die Folge ab wie ein Download. Scheitert das vorübergehend (Drosselung, Ausfall, Frist, Abbruch der Verbindung), kommt
die Folge später wieder dran, nach einer Wartezeit, die sich mit jedem Versuch verdoppelt; die `.part` bleibt liegen.
Taugt die Datei im Archiv nicht, gilt die Folge als verloren.

Aufträge laufen in der App nur einer zur Zeit. Darum reiht der Taktgeber (`takt`, eine Hintergrundaufgabe des Betriebs)
immer nur eine Folge ein, wartet ihr Ende ab und macht dann seine Pause; nach mehreren Fehlschlägen hintereinander eine
lange. So wartet ein Transkript oder eine Vertonung nie hinter tagelangem Sichern. Wer das Sichern eines Abos
einschaltet, weckt ihn (`wecken`). Alle Zeiten stehen in den Einstellungen (Gruppe Podcasts, archiv_*).
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

import httpx
from appkern.auftraege import Art, AuftragAbgebrochen, AuftragFehler, Auftraege, Kontext, NichtGefunden, Phase
from appkern.auftraege.modelle import OFFEN, Auftrag
from pydantic import BaseModel

from ..ablage import AblageFehler
from ..config import get_arbeit_dir
from ..einstellungen import stand as einstellungen_stand
from . import archiv, archivfolgen, tondatei
from .podcast import PodcastFehler, podcast_service

log = logging.getLogger("radiohub.archivsicherung")

ART = "archiv_folge_sichern"
VERBINDEN_S = 30.0
STUECK = 1 << 16
RESERVE = 100 * 1024 * 1024            # so viel bleibt im Arbeitsordner frei
BLICK_S = 5.0                          # so oft schaut der Taktgeber nach dem laufenden Auftrag
RUHE_HOECHSTENS_S = 3600.0             # ohne Anlass schaut er spätestens so oft wieder nach

Melden = Callable[[str, str], Awaitable[None]]


class Eingabe(BaseModel):
    folge_id: int


class Ergebnis(BaseModel):
    pfad: str
    groesse: int


class LaufendeFolge(BaseModel):
    folge_id: int
    titel: str
    zustand: str
    fortschritt: float | None = None
    schritt: str = ""


class _Voruebergehend(Exception):
    """Ein späterer Versuch kann gelingen."""


class _Dauerhaft(Exception):
    """Die Datei im Archiv taugt nicht."""


def _bereich(kopf: str | None) -> tuple[int | None, int | None]:
    """(Anfang, Gesamtgröße) aus Content-Range ("bytes 100-199/1000" oder "bytes */1000")."""
    treffer = re.match(r"bytes\s+(?:(\d+)-\d+|\*)/(\d+|\*)", kopf or "")
    if not treffer:
        return None, None
    anfang, gesamt = treffer.groups()
    return (int(anfang) if anfang else None), (int(gesamt) if gesamt and gesamt != "*" else None)


def _uhrzeit(termin: datetime) -> str:
    return termin.astimezone().strftime("%d.%m. %H:%M")


def _mb(n: int) -> str:
    return f"{n / 1_000_000:.1f} MB".replace(".", ",")


class Archivsicherung:
    """`transport` und `blick_s` nur für Tests."""

    def __init__(self) -> None:
        self.transport: httpx.AsyncBaseTransport | None = None
        self.blick_s = BLICK_S
        self._wecker = asyncio.Event()
        self._fehlschlaege = 0

    def wecken(self) -> None:
        """Ein Abo hat das Sichern bekommen oder eine Folge ist wieder offen: nicht erst nach der Ruhe nachsehen."""
        self._wecker.set()

    # --- Auftrag: eine Folge sichern --------------------------------------------------------------------------------

    def art(self) -> Art:
        return Art(name=ART, titel="Folge aus dem Archiv sichern", arbeit=self._sichern, eingabe=Eingabe, fortsetzbar=True,
                   nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: f"archivfolge:{e.get('folge_id')}",
                   phasen=[Phase(schluessel="laden", titel="Aus dem Archiv laden", symbol="cloud-arrow-down"),
                           Phase(schluessel="ablegen", titel="Prüfen und ablegen", symbol="cloud-arrow-up")])

    async def _sichern(self, k: Kontext) -> Ergebnis:
        e: Eingabe = k.eingabe
        folge = await podcast_service.get_episode(e.folge_id)
        if not folge:
            raise AuftragFehler("Die Folge gibt es nicht mehr")
        if folge.get("is_downloaded") and folge.get("local_path"):
            return Ergebnis(pfad=folge["local_path"], groesse=int(folge.get("file_size") or 0))
        try:
            adresse = podcast_service.tonquelle(folge)
        except PodcastFehler as f:
            raise AuftragFehler(str(f)) from f
        endung = tondatei.endung(folge.get("audio_url") or adresse)
        teil = get_arbeit_dir("archiv") / f"{e.folge_id}{endung}.part"
        erwartet = archivfolgen.erwartete_groesse(e.folge_id)
        try:
            await k.fortschritt(None, "Verbinden", phase="laden")
            gesamt = await self._laden(k, adresse, teil, erwartet)
            await k.fortschritt(None, "Prüfen", phase="ablegen")
            mangel = (f"Das Archiv hat {gesamt} Bytes, der Feed nennt {erwartet}" if erwartet and gesamt != erwartet
                      else tondatei.pruefen(teil, endung, gesamt))
            if mangel:
                teil.unlink(missing_ok=True)
                raise _Dauerhaft(mangel)
            pfad, groesse = await podcast_service.folge_ablegen(folge, teil, endung)
        except AuftragAbgebrochen:
            self._spaeter(e.folge_id, "Abgebrochen")
            raise
        except _Dauerhaft as f:
            archivfolgen.verloren(e.folge_id, str(f))
            raise AuftragFehler(f"{f}; die Folge gilt als verloren") from f
        except (_Voruebergehend, AblageFehler) as f:
            termin = self._spaeter(e.folge_id, str(f))
            raise AuftragFehler(f"{f}; nächster Versuch {_uhrzeit(termin)}") from f
        teil.unlink(missing_ok=True)
        return Ergebnis(pfad=pfad, groesse=groesse)

    @staticmethod
    def _spaeter(folge_id: int, fehler: str) -> datetime:
        e = einstellungen_stand()
        return archivfolgen.spaeter(folge_id, fehler, e.archiv_wartezeit_s, e.archiv_hoechste_wartezeit_s)

    def _client(self) -> httpx.AsyncClient:
        frist = einstellungen_stand().archiv_lesefrist_s
        return httpx.AsyncClient(transport=self.transport, follow_redirects=True, headers={"User-Agent": archiv.KENNUNG},
                                 timeout=httpx.Timeout(VERBINDEN_S, read=frist))

    async def _laden(self, k: Kontext, adresse: str, teil: Path, erwartet: int) -> int:
        """Datei nach `teil` laden, ab dem, was schon da ist; liefert die Gesamtgröße laut Archiv."""
        vorhanden = teil.stat().st_size if teil.exists() else 0
        if erwartet and vorhanden == erwartet:
            return vorhanden                                # schon ganz geladen, nur noch nicht abgelegt
        if shutil.disk_usage(teil.parent).free < max(0, erwartet - vorhanden) + RESERVE:
            raise _Voruebergehend("Nicht genug Platz im Arbeitsordner")
        try:
            async with self._client() as client:
                async with client.stream("GET", adresse, headers={"Range": f"bytes={vorhanden}-"}) as antwort:
                    return await self._schreiben(k, antwort, teil, vorhanden, erwartet)
        except httpx.TimeoutException as f:
            raise _Voruebergehend("Das Archiv schweigt länger als die Lesefrist") from f
        except httpx.TransportError as f:
            raise _Voruebergehend(f"Die Verbindung zum Archiv brach ab ({type(f).__name__})") from f

    async def _schreiben(self, k: Kontext, antwort: httpx.Response, teil: Path, vorhanden: int, erwartet: int) -> int:
        anfang, gesamt = _bereich(antwort.headers.get("content-range"))
        if antwort.status_code == 416 and gesamt is not None and gesamt == vorhanden:
            return gesamt                                   # schon ganz da
        if antwort.status_code == 416 or (antwort.status_code == 206 and anfang != vorhanden):
            teil.unlink(missing_ok=True)                    # das Archiv setzt hier nicht fort: beim nächsten Mal von vorn
            raise _Voruebergehend(f"Das Archiv setzt den Abruf nicht fort ({antwort.status_code})")
        if antwort.status_code == 404:
            # Gesichert wird nur, was das Verzeichnis des Archivs führt. Ein 404 heißt dann: der Speicher, der die Aufnahme
            # hält, liefert gerade nicht (das Archiv liegt teils auf langsamen oder zeitweise abgeschalteten Speichern;
            # gemessen am 16.12.2026 bei Braincast 16 und 21). Darum später wieder, nie verloren.
            raise _Voruebergehend("Der Speicher des Archivs liefert die Datei gerade nicht (404), obwohl sein Verzeichnis sie führt")
        if antwort.status_code >= 400:
            text = f"Das Archiv antwortet {antwort.status_code}"
            raise (_Voruebergehend if archiv.voruebergehend(antwort.status_code) else _Dauerhaft)(text)
        if antwort.status_code != 206:                       # ganze Datei von vorn
            vorhanden = 0
            laenge = antwort.headers.get("content-length")
            gesamt = int(laenge) if laenge and laenge.isdigit() else None
        if erwartet and gesamt is not None and gesamt != erwartet:
            teil.unlink(missing_ok=True)                    # gar nicht erst laden: das Archiv hat eine andere Datei
            raise _Dauerhaft(f"Das Archiv hat {gesamt} Bytes, der Feed nennt {erwartet}")
        geschrieben = vorhanden
        with teil.open("ab" if vorhanden else "wb") as datei:
            async for stueck in antwort.aiter_bytes(STUECK):
                datei.write(stueck)
                geschrieben += len(stueck)
                await k.fortschritt(geschrieben / gesamt if gesamt else None,
                                    f"{_mb(geschrieben)} von {_mb(gesamt)}" if gesamt else _mb(geschrieben))
                await k.pruefen()
        if gesamt is not None and geschrieben != gesamt:
            raise _Voruebergehend(f"Abruf vorzeitig beendet ({_mb(geschrieben)} von {_mb(gesamt)})")
        return geschrieben

    # --- Taktgeber ------------------------------------------------------------------------------------------------

    async def takt(self, auftraege: Auftraege, melden: Melden) -> None:
        """Hintergrundaufgabe des Betriebs: eine Folge nach der anderen, mit Pausen."""
        self._wecker = asyncio.Event()          # gehört zur Ereignisschleife dieses Laufs
        await auftraege.gestartet.wait()
        while True:
            try:
                pause = await self.durchgang(auftraege, melden)
            except asyncio.CancelledError:
                raise
            except Exception as f:  # noqa: BLE001 - der nächste Durchgang versucht es wieder
                log.warning("Sichern aus dem Archiv: %s", f)
                pause = float(einstellungen_stand().archiv_wartezeit_s)
            await self._ruhen(pause)

    async def durchgang(self, auftraege: Auftraege, melden: Melden) -> float | None:
        """Den offenen Auftrag abwarten oder die nächste fällige Folge einreihen und abwarten. Liefert die Pause danach;
        None: nichts zu tun (dann ruht er, bis er geweckt wird oder die nächste wartende Folge drankommt)."""
        self._wecker.clear()
        auftrag = await self._offener(auftraege)
        if auftrag is None:
            folge = archivfolgen.faellig()
            if folge is None:
                return None
            auftrag = await auftraege.einreihen(ART, Eingabe(folge_id=folge.folge_id), von="RadioHub",
                                                titel=f"Aus dem Archiv sichern: {folge.titel or folge.folge_id}")
        ende = await self._abwarten(auftraege, auftrag.id)
        e = einstellungen_stand()
        if ende is not None and ende.zustand in ("fehler", "unterbrochen"):
            self._fehlschlaege += 1
        elif ende is not None and ende.zustand == "fertig":
            self._fehlschlaege = 0
        if self._fehlschlaege >= e.archiv_fehlschlaege:
            self._fehlschlaege = 0
            await melden("radio.archiv", f"{e.archiv_fehlschlaege} Folgen hintereinander nicht aus dem Archiv gesichert, "
                                         f"lange Pause ({e.archiv_lange_pause_s // 60} Minuten)")
            return float(e.archiv_lange_pause_s)
        return float(e.archiv_pause_s)

    @staticmethod
    async def _offener(auftraege: Auftraege) -> Auftrag | None:
        """Ein offener Auftrag dieser Art (etwa nach einem Neustart fortgesetzt): erst ihn abwarten."""
        offen = (await auftraege.liste(art=ART, zustand=OFFEN, grenze=1)).eintraege
        return offen[0] if offen else None

    async def _abwarten(self, auftraege: Auftraege, auftrag_id: str) -> Auftrag | None:
        while True:
            try:
                a = await auftraege.holen(auftrag_id)
            except NichtGefunden:
                return None
            if a.zustand not in OFFEN:
                return a
            await asyncio.sleep(self.blick_s)

    async def _ruhen(self, pause: float | None) -> None:
        """Eine Pause zwischen Folgen ruht ganz (sie schont das Archiv); ohne Arbeit wacht er beim Wecken auf oder wenn
        die nächste wartende Folge drankommt."""
        if pause is not None:
            await asyncio.sleep(pause)
            return
        termin = archivfolgen.naechster_termin()
        bis = (termin - archivfolgen.jetzt()).total_seconds() if termin else RUHE_HOECHSTENS_S
        try:
            await asyncio.wait_for(self._wecker.wait(), max(1.0, min(bis, RUHE_HOECHSTENS_S)))
        except TimeoutError:
            pass

    async def laufend(self, auftraege: Auftraege, podcast_id: int) -> LaufendeFolge | None:
        """Die Folge dieses Abos, die gerade gesichert wird oder wartet; None: keine."""
        for a in (await auftraege.liste(art=ART, zustand=OFFEN, grenze=10)).eintraege:
            folge = await podcast_service.get_episode(int(a.eingabe.get("folge_id") or 0))
            if folge and folge["podcast_id"] == podcast_id:
                return LaufendeFolge(folge_id=folge["id"], titel=folge.get("title") or "", zustand=a.zustand,
                                     fortschritt=a.fortschritt, schritt=a.schritt)
        return None


archivsicherung = Archivsicherung()
