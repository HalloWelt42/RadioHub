"""Liedtext zum mitlaufenden Lesen (RAD-182, Nutzer 17.12.2026: Karaokemodus = Liedtext mitlaufend).

Woher: zuerst aus der Datei selbst (eingebetteter Text im Kopf der besten Fassung, nur die ersten Bytes werden gelesen),
sonst vom Liedtextdienst der Einstellungen (frei, ohne Schlüssel). Das Ergebnis liegt in musik_liedtext, auch eine
erfolglose Suche ("keiner"), damit nicht jeder Aufruf erneut sucht; "neu" sucht trotzdem.

Zeitmarken im LRC-Format ([mm:ss.xx] Zeile) werden zu Zeilen mit Beginn in Sekunden; Text ohne Zeitmarken hat Zeilen
ohne Beginn und läuft nicht mit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Callable, Literal, Optional, Protocol

import httpx
from pydantic import BaseModel

from ...ablage import ablage
from ...database import db_session
from .bestand import MusikFehler, fassungen

log = logging.getLogger(__name__)

#: so viel vom Dateianfang reicht für die Angaben samt eingebettetem Text
KOPF_BYTES = 1024 * 1024
_FRIST_S = 15
_ZEIT = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_KENNUNG = "RadioHub/1.0"

Herkunft = Literal["datei", "dienst", "hand", "keiner"]
#: diese Herkünfte ersetzt keine Begleitdatei mehr (die Datei selbst und die Wahl von Hand)
_FEST: set[str] = {"datei", "hand"}


class Zeile(BaseModel):
    #: Beginn in Sekunden; ohne Zeitmarken None
    ab: Optional[float] = None
    text: str


class Liedtext(BaseModel):
    herkunft: Herkunft
    #: ob die Zeilen Zeitmarken tragen und mitlaufen können
    zeitlich: bool
    zeilen: list[Zeile]


def zerlegen(text: str) -> list[Zeile]:
    """LRC oder reiner Text in Zeilen; Kopfangaben ([ar:..], [ti:..]) fallen weg, eine Zeile mit mehreren Zeitmarken
    erscheint an jeder."""
    zeilen: list[Zeile] = []
    for roh in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        marken = list(_ZEIT.finditer(roh))
        if not marken:
            if re.match(r"^\s*\[[a-z]+:.*\]\s*$", roh, re.I):
                continue
            zeilen.append(Zeile(text=roh.strip()))
            continue
        rest = _ZEIT.sub("", roh).strip()
        for m in marken:
            zeilen.append(Zeile(ab=int(m.group(1)) * 60 + float(m.group(2).replace(":", ".")), text=rest))
    if any(z.ab is not None for z in zeilen):
        zeilen = sorted((z for z in zeilen if z.ab is not None), key=lambda z: z.ab or 0)
    while zeilen and not zeilen[0].text:
        zeilen.pop(0)
    while zeilen and not zeilen[-1].text:
        zeilen.pop()
    return zeilen


def _fertig(herkunft: Herkunft, text: str) -> Liedtext:
    zeilen = zerlegen(text) if herkunft != "keiner" else []
    return Liedtext(herkunft=herkunft if zeilen or herkunft == "keiner" else "keiner",
                    zeitlich=bool(zeilen) and zeilen[0].ab is not None, zeilen=zeilen)


def aus_probe(probe: dict) -> str:
    """Eingebetteter Liedtext aus der Ausgabe von ffprobe (ID3 USLT/SYLT als lyrics..., Vorbis LYRICS/UNSYNCEDLYRICS)."""
    quellen = [probe.get("format", {}).get("tags") or {}] + [s.get("tags") or {} for s in probe.get("streams", [])]
    for tags in quellen:
        for k, v in tags.items():
            if isinstance(v, str) and v.strip() and k.lower().split("-")[0] in {"lyrics", "unsyncedlyrics", "syncedlyrics", "uslt"}:
                return v
    return ""


async def _aus_datei(pfad: str) -> str:
    kopf = await ablage().lesen_ganz(pfad, 0, KOPF_BYTES - 1)
    with tempfile.NamedTemporaryFile(suffix=Path(pfad).suffix) as tmp:
        tmp.write(kopf)
        tmp.flush()
        prozess = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", tmp.name,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            aus, _ = await asyncio.wait_for(prozess.communicate(), _FRIST_S)
        except asyncio.TimeoutError:
            prozess.kill()
            return ""
    try:
        return aus_probe(json.loads(aus or b"{}"))
    except json.JSONDecodeError:
        return ""


_WORT = re.compile(r"[^\W\d_]{3,}", re.UNICODE)


def sprachnaehe(titel: str, text: str) -> float:
    """Anteil der Titelwörter, die im Text vorkommen: der Originaltext enthält seinen Titel fast immer, eine
    Übersetzung kaum (ein deutscher Titel in einem englischen Text)."""
    woerter = {w.lower() for w in _WORT.findall(titel)}
    if not woerter:
        return 0.0
    im_text = {w.lower() for w in _WORT.findall(text)}
    return len(woerter & im_text) / len(woerter)


def rang(titel: str, text: str, dauer: Optional[float], zeitlich: bool, soll_s: float) -> tuple:
    """Kleiner ist besser: Titel im Text (Originalsprache), passende Länge, Zeitmarken, nächste Länge."""
    abstand = abs((dauer or 0) - soll_s)
    return (-round(sprachnaehe(titel, text), 1), abstand > 4, not zeitlich, abstand)


class Kandidat(BaseModel):
    """Ein Treffer des Liedtextdiensts zur Wahl von Hand."""
    kuenstler: str
    titel: str
    album: str = ""
    dauer_s: Optional[float] = None
    zeitlich: bool
    text: str


class Dienst(Protocol):
    async def suchen(self, kuenstler: str, titel: str, album: str, dauer_s: float) -> str: ...
    async def kandidaten(self, suche: str) -> list[Kandidat]: ...


class Liedtextdienst:
    """Freier Liedtextdienst (GET /api/get mit Künstler, Titel, Album, Dauer; sonst /api/search). Liefert den Text mit
    Zeitmarken, wenn es ihn gibt, sonst den reinen Text, sonst leer."""

    def __init__(self, adresse: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.adresse = adresse.rstrip("/")
        self._transport = transport

    @staticmethod
    def _text(eintrag: dict) -> str:
        return (eintrag.get("syncedLyrics") or eintrag.get("plainLyrics") or "").strip()

    async def suchen(self, kuenstler: str, titel: str, album: str, dauer_s: float) -> str:
        """Alle Treffer (der genaue und die der Suche) treten gegeneinander an; der genaue allein lieferte etwa bei
        Rammstein eine englische Übersetzung (Nutzer 18.12.2026)."""
        async with httpx.AsyncClient(transport=self._transport, timeout=_FRIST_S, headers={"User-Agent": _KENNUNG}) as c:
            genau = {"artist_name": kuenstler, "track_name": titel, "album_name": album, "duration": round(dauer_s)}
            r = await c.get(f"{self.adresse}/api/get", params={k: v for k, v in genau.items() if v})
            treffer = [r.json()] if r.status_code == 200 else []
            r = await c.get(f"{self.adresse}/api/search", params={"artist_name": kuenstler, "track_name": titel})
            if r.status_code == 200:
                treffer += r.json()
        treffer = [e for e in treffer if self._text(e)]
        treffer.sort(key=lambda e: rang(titel, self._text(e), e.get("duration"), bool(e.get("syncedLyrics")), dauer_s))
        return self._text(treffer[0]) if treffer else ""

    async def kandidaten(self, suche: str) -> list[Kandidat]:
        """Alle Treffer einer freien Suche (Künstler und Titel in einem Feld), mit Text."""
        async with httpx.AsyncClient(transport=self._transport, timeout=_FRIST_S, headers={"User-Agent": _KENNUNG}) as c:
            r = await c.get(f"{self.adresse}/api/search", params={"q": suche})
        if r.status_code != 200:
            return []
        return [Kandidat(kuenstler=e.get("artistName") or "", titel=e.get("trackName") or "", album=e.get("albumName") or "",
                         dauer_s=e.get("duration"), zeitlich=bool(e.get("syncedLyrics")), text=text)
                for e in r.json() if (text := self._text(e))]


#: von betrieb.py gesetzt: liest die Einstellung bei jedem Aufruf; None heißt nur Texte aus den Dateien
dienst_von: Callable[[], Optional[Dienst]] = lambda: None


def _gespeichert(titel_id: str) -> Optional[Liedtext]:
    with db_session() as conn:
        z = conn.execute("SELECT herkunft, text FROM musik_liedtext WHERE titel_id = ?", (titel_id,)).fetchone()
    return _fertig(z["herkunft"], z["text"]) if z else None


def _merken(titel_id: str, herkunft: Herkunft, text: str) -> None:
    with db_session() as conn:
        conn.execute("""INSERT INTO musik_liedtext (titel_id, herkunft, text) VALUES (?, ?, ?)
                        ON CONFLICT(titel_id) DO UPDATE SET herkunft = excluded.herkunft, text = excluded.text,
                        geholt_am = CURRENT_TIMESTAMP""", (titel_id, herkunft, text))


def aus_begleitdatei(titel_id: str, text: str) -> bool:
    """Liedtext aus einer Datei neben der Tondatei (.lrc oder .txt der Sammlung): gilt wie ein eingebetteter und ersetzt
    einen gemerkten vom Dienst oder ein "keiner", nie einen aus der Tondatei. True: gesetzt."""
    if not zerlegen(text):
        return False
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_titel WHERE id = ?", (titel_id,)).fetchone() is None:
            raise MusikFehler("Titel nicht gefunden", 404)
        da = conn.execute("SELECT herkunft FROM musik_liedtext WHERE titel_id = ?", (titel_id,)).fetchone()
    if da and da["herkunft"] in _FEST:
        return False
    _merken(titel_id, "datei", text.strip())
    return True


def _titel_da(titel_id: str) -> None:
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_titel WHERE id = ?", (titel_id,)).fetchone() is None:
            raise MusikFehler("Titel nicht gefunden", 404)


def von_hand(titel_id: str, text: str) -> Liedtext:
    """Ein gewählter Treffer oder ein bearbeiteter Text; gilt fest (keine Begleitdatei ersetzt ihn)."""
    _titel_da(titel_id)
    if not zerlegen(text):
        raise MusikFehler("Der Liedtext ist leer", 422)
    _merken(titel_id, "hand", text.strip())
    return _fertig("hand", text)


def verwerfen(titel_id: str) -> Liedtext:
    """Ein falscher Text verschwindet; bis zur nächsten Suche gilt der Titel als ohne Liedtext."""
    _titel_da(titel_id)
    _merken(titel_id, "keiner", "")
    return _fertig("keiner", "")


async def kandidaten(titel_id: str, suche: Optional[str] = None) -> list[Kandidat]:
    """Treffer des Liedtextdiensts zur Wahl; ohne Suche nach Künstler und Titel. Passende Länge zuerst."""
    with db_session() as conn:
        t = conn.execute("""SELECT t.titel, k.name AS kuenstler, t.dauer_s FROM musik_titel t
                            JOIN musik_kuenstler k ON k.id = t.kuenstler_id WHERE t.id = ?""", (titel_id,)).fetchone()
    if t is None:
        raise MusikFehler("Titel nicht gefunden", 404)
    dienst = dienst_von()
    if dienst is None:
        raise MusikFehler("Kein Liedtextdienst eingestellt", 409)
    try:
        liste = await dienst.kandidaten((suche or f"{t['kuenstler']} {t['titel']}").strip())
    except (httpx.HTTPError, ValueError) as f:
        raise MusikFehler("Der Liedtextdienst ist gerade nicht erreichbar", 503) from f
    dauer = t["dauer_s"] or 0
    liste.sort(key=lambda k: rang(t["titel"], k.text, k.dauer_s, k.zeitlich, dauer))
    return liste[:30]


async def liedtext(titel_id: str, neu: bool = False) -> Liedtext:
    if not neu and (da := _gespeichert(titel_id)):
        return da
    with db_session() as conn:
        t = conn.execute("""SELECT t.titel, k.name AS kuenstler, t.dauer_s,
                                   (SELECT a.titel FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id
                                     WHERE p.titel_id = t.id LIMIT 1) AS album
                            FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id WHERE t.id = ?""",
                         (titel_id,)).fetchone()
    if t is None:
        raise MusikFehler("Titel nicht gefunden", 404)
    beste = fassungen(titel_id)
    text, herkunft = "", "keiner"
    if beste:
        try:
            text = await _aus_datei(beste[0].pfad)
            herkunft = "datei" if zerlegen(text) else "keiner"
        except Exception as f:  # Ablage nicht erreichbar: der Dienst kann trotzdem helfen
            log.info("radio.musik: Liedtext aus der Datei nicht lesbar (%s)", f)
    dienst = dienst_von()
    if herkunft == "keiner" and dienst is not None:
        try:
            text = await dienst.suchen(t["kuenstler"], t["titel"], t["album"] or "", t["dauer_s"] or 0)
            herkunft = "dienst" if zerlegen(text) else "keiner"
        except (httpx.HTTPError, ValueError) as f:
            raise MusikFehler("Der Liedtextdienst ist gerade nicht erreichbar", 503) from f
    _merken(titel_id, herkunft, text if herkunft != "keiner" else "")
    return _fertig(herkunft, text)
