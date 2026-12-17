"""Folgen eines Abos schonend in die Ablage sichern (RAD-175): eines Archiv-Abos aus dem Webarchiv, eines gewöhnlichen
Abos (RAD-194, etwa das Portal freie-radios.net) von der Adresse im Feed.

Der Auftrag `archiv_folge_sichern` lädt genau eine Folge aus dem Archiv: in den Arbeitsordner als `.part`, eine
vorhandene `.part` setzt er per Range fort. Danach prüft er Größe (laut Feed und laut Archiv) und Dateikopf und legt
die Folge ab wie ein Download; passt der Dateikopf nicht, wird der Ton erst herausgeholt (`tondatei.aufbereiten`).
Scheitert das vorübergehend (Drosselung, Ausfall, Frist, Abbruch der Verbindung), kommt
die Folge später wieder dran, nach einer Wartezeit, die sich mit jedem Versuch verdoppelt; die `.part` bleibt liegen.
Liefert der Speicher eine verzeichnete Datei nicht (404), nimmt sie beim nächsten Mal eine andere Aufnahme derselben
Datei, solange es eine ungeprüfte gibt. Taugt die Datei nicht (kein Ton, falsche Größe, Quelle verweigert sie), kommt
die Folge ebenso wieder dran; erst nach `archiv_versuche_bis_verloren` Versuchen gilt sie als verloren (RAD-194).

Aufträge laufen in der App nur einer zur Zeit. Darum reiht der Taktgeber (`takt`, eine Hintergrundaufgabe des Betriebs)
immer nur eine Folge ein, wartet ihr Ende ab und macht dann seine Pause (die längere aus `archiv_pause_s` und der
eigenen Pause des Abos, `sichern_pause_s`). Scheitern mehrere Folgen hintereinander an
einer Störung des Archivs (drosselt, fällt aus, schweigt; eine einzelne fehlende Datei zählt nicht), ruht er und fragt
in wachsenden Abständen mit einer kleinen Anfrage nach, bis das Archiv wieder antwortet. So wartet ein Transkript oder eine Vertonung nie hinter tagelangem Sichern. Wer das Sichern eines Abos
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
    """Ein späterer Versuch kann gelingen. `stoerung`: das Archiv als Ganzes liefert nicht (drosselt, fällt aus, schweigt),
    nicht nur diese eine Datei."""

    def __init__(self, text: str, *, stoerung: bool = True) -> None:
        super().__init__(text)
        self.stoerung = stoerung


class _DateiFehlt(_Voruebergehend):
    """Das Verzeichnis führt die Datei, ihr Speicher liefert sie gerade nicht (404): eine andere Aufnahme versuchen."""

    def __init__(self, text: str) -> None:
        super().__init__(text, stoerung=False)


class _Dauerhaft(Exception):
    """Die Datei taugt nicht; nach genug Versuchen gilt die Folge als verloren."""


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
        #: ob die zuletzt gescheiterte Folge an einer Störung der Quelle scheiterte (gesetzt von _sichern)
        self._stoerung = False
        #: Adresse der zuletzt geladenen Datei und ob sie aus dem Webarchiv kam; danach fragt _stoerung_aussitzen
        self._quelle = ""
        self._aus_archiv = True

    def wecken(self) -> None:
        """Ein Abo hat das Sichern bekommen oder eine Folge ist wieder offen: nicht erst nach der Ruhe nachsehen."""
        self._wecker.set()

    # --- Auftrag: eine Folge sichern --------------------------------------------------------------------------------

    def art(self) -> Art:
        return Art(name=ART, titel="Folge schonend sichern", arbeit=self._sichern, eingabe=Eingabe, fortsetzbar=True,
                   nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: f"archivfolge:{e.get('folge_id')}",
                   phasen=[Phase(schluessel="laden", titel="Laden", symbol="cloud-arrow-down"),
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
        self._stoerung = False
        self._quelle, self._aus_archiv = adresse, bool(folge.get("archiv_feed"))
        ton: tondatei.Tondatei | None = None
        try:
            await k.fortschritt(None, "Verbinden", phase="laden")
            gesamt = await self._laden(k, adresse, teil, erwartet)
            await k.fortschritt(None, "Prüfen", phase="ablegen")
            if erwartet and gesamt != erwartet:
                teil.unlink(missing_ok=True)
                raise _Dauerhaft(f"Die Quelle hat {gesamt} Bytes, der Feed nennt {erwartet}")
            try:
                ton = await asyncio.to_thread(tondatei.aufbereiten, teil, endung, gesamt)
            except tondatei.Untauglich as f:
                teil.unlink(missing_ok=True)
                raise _Dauerhaft(str(f)) from f
            pfad, groesse = await podcast_service.folge_ablegen(folge, ton.datei, ton.endung)
        except AuftragAbgebrochen:
            self._spaeter(e.folge_id, "Abgebrochen")
            raise
        except _Dauerhaft as f:
            if archivfolgen.versuche(e.folge_id) + 1 >= einstellungen_stand().archiv_versuche_bis_verloren:
                archivfolgen.verloren(e.folge_id, str(f))
                raise AuftragFehler(f"{f}; die Folge gilt als verloren") from f
            termin = self._spaeter(e.folge_id, str(f))
            raise AuftragFehler(f"{f}; nächster Versuch {_uhrzeit(termin)}") from f
        except _DateiFehlt as f:
            termin = self._spaeter(e.folge_id, str(f))
            andere = await self._andere_aufnahme(folge, adresse) if self._aus_archiv else ""
            if andere:
                archivfolgen.umlenken(e.folge_id, andere)
                raise AuftragFehler(f"{f}; nächster Versuch gleich mit einer anderen Aufnahme") from f
            raise AuftragFehler(f"{f}; nächster Versuch {_uhrzeit(termin)}") from f
        except (_Voruebergehend, AblageFehler) as f:
            self._stoerung = isinstance(f, _Voruebergehend) and f.stoerung
            termin = self._spaeter(e.folge_id, str(f))
            raise AuftragFehler(f"{f}; nächster Versuch {_uhrzeit(termin)}") from f
        teil.unlink(missing_ok=True)
        if ton is not None:
            ton.datei.unlink(missing_ok=True)
        return Ergebnis(pfad=pfad, groesse=groesse)

    @staticmethod
    async def _andere_aufnahme(folge: dict, adresse: str) -> str:
        """Die nächste Aufnahme derselben Datei im Archiv, reihum nach der Zahl der Versuche; leer, wenn alle einmal dran
        waren (dann wartet die Folge wie sonst) oder der Index gerade nicht antwortet."""
        wa = archiv.webarchiv()
        try:
            aufnahmen = await wa.aufnahmen(folge.get("audio_url") or "")
        except archiv.ArchivFehler:
            return ""
        adressen = [wa.abrufadresse(a) for a in aufnahmen]
        versuche = archivfolgen.versuche(int(folge["id"]))
        if len(adressen) < 2 or versuche % len(adressen) == 0:
            return ""
        andere = adressen[versuche % len(adressen)]
        return andere if andere != adresse else ""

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
            raise _Voruebergehend("Nicht genug Platz im Arbeitsordner", stoerung=False)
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
            raise _Voruebergehend(f"Das Archiv setzt den Abruf nicht fort ({antwort.status_code})", stoerung=False)
        if antwort.status_code == 404:
            # Gesichert wird nur, was das Verzeichnis des Archivs führt. Ein 404 heißt dann: der Speicher, der die Aufnahme
            # hält, liefert gerade nicht (das Archiv liegt teils auf langsamen oder zeitweise abgeschalteten Speichern;
            # gemessen am 16.12.2026 bei Braincast 16 und 21). Darum später wieder, nie verloren.
            raise _DateiFehlt("Der Speicher des Archivs liefert die Datei gerade nicht (404), obwohl sein Verzeichnis sie führt")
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
                                                titel=f"Folge sichern: {folge.titel or folge.folge_id}")
        ende = await self._abwarten(auftraege, auftrag.id)
        e = einstellungen_stand()
        if ende is not None and ende.zustand == "fertig":
            self._fehlschlaege = 0
        elif ende is not None and ende.zustand in ("fehler", "unterbrochen") and self._stoerung:
            self._fehlschlaege += 1
        if self._fehlschlaege >= e.archiv_fehlschlaege:
            self._fehlschlaege = 0
            await melden("radio.archiv", f"{e.archiv_fehlschlaege} Folgen hintereinander an einer Störung der Quelle "
                                         "gescheitert; das Sichern wartet, bis sie wieder antwortet")
            await self._stoerung_aussitzen(melden)
        return float(max(e.archiv_pause_s, archivfolgen.pause_nach(int(auftrag.eingabe.get("folge_id") or 0))))

    async def _stoerung_aussitzen(self, melden: Melden) -> None:
        """Ruhen, bis die Quelle wieder antwortet: nachfragen nach archiv_pruefabstand_s, dann jeweils doppelt so lange,
        höchstens archiv_lange_pause_s. Eine Nachfrage ist eine einzige kleine Anfrage (beim Archiv an den Index, sonst
        das erste Byte der zuletzt gescheiterten Datei)."""
        abstand = float(einstellungen_stand().archiv_pruefabstand_s)
        while True:
            await asyncio.sleep(abstand)
            if await self._quelle_antwortet():
                await melden("radio.archiv", "Die Quelle antwortet wieder; das Sichern geht weiter")
                return
            abstand = min(abstand * 2, float(einstellungen_stand().archiv_lange_pause_s))

    async def _quelle_antwortet(self) -> bool:
        if self._aus_archiv or not self._quelle:
            return await archiv.webarchiv().erreichbar()
        try:
            async with self._client() as client:
                antwort = await client.get(self._quelle, headers={"Range": "bytes=0-0"})
        except httpx.HTTPError:
            return False
        return antwort.status_code < 500 and antwort.status_code != 429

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
