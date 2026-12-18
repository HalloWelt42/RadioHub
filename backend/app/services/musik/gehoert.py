"""Liedtext aus dem Gesang hören (RAD-182, Nutzer 18.12.2026): für Titel, deren Text sich nirgends findet.

Der Hördienst der Leitstelle hört die beste Fassung des Titels als ganze Datei und liefert Abschnitte mit Wortzeiten. Einen
Hinweis bekommt er nicht: mit Hinweis hört er nur dort, wo seine Spracherkennung Sprache findet, und die überhört Gesang über
Musik ganz (gemessen 18.12.2026: "!Distain - Mein Weg" mit Hinweis 0 Abschnitte, als ganze Datei 12 mit 24 Zeilen). Daraus werden Zeilen mit Zeitmarken (LRC). Das Ergebnis ist nur ein
Vorschlag: es liegt in einer eigenen Tabelle und gilt erst, wenn es im Abgleich geprüft und gespeichert ist; falsch
Verstandenes wird dort Zeile für Zeile berichtigt. Ein neues Hören ersetzt den Vorschlag des Titels.

Ein Auftrag je Titel (Fortschritt sichtbar, abbrechbar); höchstens einer zur Zeit, weil der Mac dafür rechnet.
"""

from __future__ import annotations

import asyncio
import logging
import re
import tempfile
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from appkern.auftraege import Art, AuftragFehler, Kontext, Phase
from appkern.leitstelle import GehoertesSegment, Leitstelle, LeitstellenFehler, Nachricht, hoeren
from appkern.leitstelle.text import antwortform, json_lesen
from pydantic import BaseModel, Field

from ...ablage import AblageFehler, ablage
from ...database import db_session
from ...einstellungen import stand as einstellungen_stand
from . import bestand
from .liedtext import Zeile, zerlegen

ART = "liedtext_hoeren"
logger = logging.getLogger("radiohub.musik.gehoert")
#: eine Zeile, die länger ist, wird an der größten Pause zwischen zwei Wörtern geteilt (Liedzeilen sind meist kürzer)
ZEILE_HOECHSTENS = 42
#: was Whisper in Stille und Ausklang erfindet; solche Zeilen fallen weg (der Rest wird im Abgleich geprüft)
ERFUNDEN = re.compile(r"^(vielen dank\W*|danke( schön| fürs zuschauen)?\W*|untertitel\b.*|.*\bamara\.org\b.*|copyright\b.*|"
                      r"thank you( for watching)?\W*|thanks for watching\W*)$", re.IGNORECASE)
SATZENDE = re.compile(r"[.!?…]$")
#: so lange Stille zwischen zwei Wörtern beginnt eine neue Zeile (Atempause zwischen Liedzeilen)
PAUSE_S = 0.6
#: beim Teilen zu langer Zeilen wiegt ein Komma so viel wie diese Pause
KOMMA_S = 1.0
#: Ausschnitt zum Bestimmen der Sprache: ab einem Drittel des Lieds, wo meist gesungen wird (das Intro ist oft nur Musik)
PROBE_AB, PROBE_S = 1 / 3, 30.0

leitstelle: Callable[[], Leitstelle | None] = lambda: None


class HoerenEingabe(BaseModel):
    titel_id: str = Field(min_length=1, max_length=64)


class Vorschlag(BaseModel):
    """Der gehörte Text eines Titels, noch ungeprüft."""
    text: str = Field(description="LRC mit Zeitmarken")
    zeilen: list[Zeile]
    sprache: str = ""
    modell: str = ""
    gehoert_am: str


class Hoerstand(BaseModel):
    vorschlag: Optional[Vorschlag] = None
    auftrag: Optional[str] = Field(None, description="der laufende Auftrag zum Titel, wenn es einen gibt")


# --- Zeilen aus dem Gehörten ------------------------------------------------------------------------------------------------

def _marke(s: float) -> str:
    h = max(0, round(s * 100))
    return f"[{h // 6000:02d}:{h % 6000 // 100:02d}.{h % 100:02d}]"


Wort = tuple[float, float, str]          # Beginn, Ende, Wort


def _text(woerter: list[Wort]) -> str:
    return " ".join(w for _, _, w in woerter)


def _teilen(woerter: list[Wort]) -> list[list[Wort]]:
    """Zu lange Zeilen an der größten Pause in ihrer Mitte teilen, bis jede kurz genug ist; ein Komma zählt wie eine Pause."""
    if len(_text(woerter)) <= ZEILE_HOECHSTENS or len(woerter) < 4:
        return [woerter]
    viertel = len(woerter) // 4
    stelle = max(range(viertel, len(woerter) - viertel),
                 key=lambda i: woerter[i][0] - woerter[i - 1][1] + (KOMMA_S if woerter[i - 1][2].rstrip().endswith((",", ";", ":")) else 0))
    return _teilen(woerter[:stelle]) + _teilen(woerter[stelle:])


def zeilen_aus(segmente: list[GehoertesSegment]) -> list[tuple[float, str]]:
    """Gehörtes als Zeilen (Beginn, Text). Die Grenzen der Abschnitte treffen Liedzeilen schlecht ("...here with you Despite"),
    die Wortzeiten gut: alle Wörter bilden einen Strom, eine neue Zeile beginnt nach einer Atempause oder einem Satzende,
    zu lange teilen sich an ihrer größten Pause. Abschnitte ohne Wortzeiten bleiben je eine Zeile."""
    roh: list[list[Wort] | tuple[float, str]] = []
    zeile: list[Wort] = []
    for s in segmente:
        if not s.woerter:
            if zeile:
                roh.append(zeile)
                zeile = []
            roh.append((s.start, s.text))
            continue
        for w in s.woerter:
            if zeile and (w.start - zeile[-1][1] >= PAUSE_S or SATZENDE.search(zeile[-1][2])):
                roh.append(zeile)
                zeile = []
            zeile.append((w.start, w.ende, w.wort))
    if zeile:
        roh.append(zeile)
    aus: list[tuple[float, str]] = []
    for teil in roh:
        aus += [teil] if isinstance(teil, tuple) else [(z[0][0], _text(z)) for z in _teilen(teil)]
    return [(round(a, 2), t.strip()) for a, t in aus if t.strip() and not ERFUNDEN.match(t.strip())]


# --- Zeilen setzen mit dem Textmodell -----------------------------------------------------------------------------------------
# Gesungen werden Töne gehalten (Pausen mitten in der Zeile) und Zeilen gehen ohne Pause ineinander über; Großschreibung
# hilft im Deutschen nicht. Ein Textmodell sieht, wo eine Liedzeile endet. Es setzt nur Umbrüche: die Wörter müssen danach
# genau dieselben sein (verglichen ohne Satzzeichen und Groß/klein), sonst gilt der einfache Umbruch. Text und Zeiten kommen
# immer aus dem Gehörten, nie vom Modell.

ANWEISUNG = ("Du setzt gehörten Liedtext in Zeilen, so wie man ihn abdruckt: eine Liedzeile je Eintrag, meist 3 bis 9 Wörter, "
             "Refrains und Wiederholungen bleiben stehen. Gib alle Wörter unverändert und in derselben Reihenfolge zurück. "
             "Ändere, ergänze, streiche, übersetze oder berichtige kein Wort, auch kein falsch gehörtes.")
_FORM = antwortform("liedzeilen", {"type": "object", "additionalProperties": False, "required": ["zeilen"],
                                   "properties": {"zeilen": {"type": "array", "items": {"type": "string"}}}})


def _kern(wort: str) -> list[str]:
    return re.findall(r"[^\W_]+", wort.lower())


def woerter_aus(segmente: list[GehoertesSegment]) -> list[Wort] | None:
    """Alle Wörter mit Zeiten; None, wenn ein Abschnitt keine Wortzeiten hat."""
    if any(not s.woerter for s in segmente):
        return None
    return [(w.start, w.ende, w.wort) for s in segmente for w in s.woerter]


def zeilen_nach(woerter: list[Wort], gesetzt: list[str]) -> list[tuple[float, str]] | None:
    """Die Zeilen des Modells auf die gehörten Wörter legen; None, wenn es Wörter verändert hat."""
    kerne = [_kern(w) for _, _, w in woerter]
    if [k for z in gesetzt for w in z.split() for k in _kern(w)] != [k for ks in kerne for k in ks]:
        return None
    aus, i = [], 0
    for z in gesetzt:
        brauch = sum(len(_kern(w)) for w in z.split())
        if not brauch:
            continue
        anfang = i
        while brauch > 0 or (i < len(woerter) and not kerne[i]):
            brauch -= len(kerne[i])
            i += 1
        aus += [(round(z[0][0], 2), _text(z).strip()) for z in _teilen(woerter[anfang:i])]
    return [(a, t) for a, t in aus if t and not ERFUNDEN.match(t)]


async def zeilen_setzen(ls: Leitstelle, modell: str, woerter: list[Wort], name: str) -> list[tuple[float, str]] | None:
    antwort = await ls.chat([Nachricht.system(ANWEISUNG), Nachricht.nutzer(_text(woerter))], modell=modell,
                            titel=f"{name} (Zeilen)", temperature=0, response_format=_FORM)
    try:
        gesetzt = [str(z) for z in json_lesen(antwort.text).get("zeilen", [])]
    except (ValueError, AttributeError):
        return None
    return zeilen_nach(woerter, gesetzt)


def als_lrc(zeilen: list[tuple[float, str]]) -> str:
    return "\n".join(f"{_marke(a)}{t}" for a, t in zeilen)


# --- Ablage des Vorschlags --------------------------------------------------------------------------------------------------

def vorschlag(titel_id: str) -> Optional[Vorschlag]:
    with db_session() as conn:
        z = conn.execute("SELECT text, sprache, modell, gehoert_am FROM musik_liedtext_gehoert WHERE titel_id = ?",
                         (titel_id,)).fetchone()
    if z is None:
        return None
    return Vorschlag(text=z[0], zeilen=zerlegen(z[0]), sprache=z[1], modell=z[2], gehoert_am=z[3])


def _merken(titel_id: str, text: str, sprache: str, modell: str) -> None:
    with db_session() as conn:
        conn.execute("""INSERT INTO musik_liedtext_gehoert (titel_id, text, sprache, modell, gehoert_am) VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(titel_id) DO UPDATE SET text = excluded.text, sprache = excluded.sprache,
                        modell = excluded.modell, gehoert_am = excluded.gehoert_am""",
                     (titel_id, text, sprache, modell, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        conn.commit()


# --- der Auftrag ------------------------------------------------------------------------------------------------------------

def _titel(titel_id: str) -> tuple[str, str, str]:
    """Pfad der besten Fassung (dieselbe Wahl wie beim Abspielen), Titel und Künstler."""
    with db_session() as conn:
        z = conn.execute("""SELECT t.titel, k.name FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                            WHERE t.id = ?""", (titel_id,)).fetchone()
    beste = bestand.fassungen(titel_id) if z else []
    if not beste:
        raise AuftragFehler("Den Titel gibt es nicht mehr")
    return beste[0].pfad, z[0], z[1]



async def _dauer(datei: Path) -> float:
    proc = await asyncio.create_subprocess_exec("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                                str(datei), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    aus, _ = await proc.communicate()
    try:
        return float(aus.decode().strip())
    except ValueError:
        return 0.0


async def _sprache(ls: Leitstelle, dienst: str, datei: Path, probe: Path, name: str) -> str:
    """Whisper bestimmt die Sprache aus den ersten 30 s; ist das nur Musik, rät es Englisch und übersetzt dann (gemessen:
    der deutsche Remix von "Mein Weg" kam englisch heraus). Darum entscheidet ein Ausschnitt aus der Mitte; ist auch der
    still, bleibt es bei "auto"."""
    dauer = await _dauer(datei)
    if dauer <= PROBE_S:
        return "auto"
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{dauer * PROBE_AB:.1f}", "-i", str(datei), "-t", f"{PROBE_S:.0f}",
        "-ac", "1", "-ar", "16000", str(probe), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    if await proc.wait() != 0 or not probe.exists():
        return "auto"
    gehoert = await hoeren(ls, dienst, probe, "auto", titel=f"{name} (Sprache)")
    sprache = gehoert.sprache if gehoert.segmente and gehoert.sprache else "auto"
    logger.info("Sprache von %s: %s", name, sprache)
    return sprache


async def _hoeren(k: Kontext) -> dict:
    e: HoerenEingabe = k.eingabe
    ls = leitstelle()
    if ls is None:
        raise AuftragFehler("Ohne Leitstelle kann die Musik nicht hören")
    pfad, titel, kuenstler = _titel(e.titel_id)
    await k.fortschritt(None, "Ton holen", phase="holen")
    with tempfile.TemporaryDirectory(prefix="liedtext-") as ordner:
        datei = Path(ordner) / f"lied{Path(pfad).suffix.lower()}"
        try:
            with open(datei, "wb") as aus:
                async for stueck in ablage().lesen(pfad):
                    aus.write(stueck)
        except AblageFehler as f:
            raise AuftragFehler(f"Ton nicht lesbar: {f}") from f
        await k.pruefen()
        name, dienst = f"Liedtext: {kuenstler} - {titel}", einstellungen_stand().musik_hoerdienst.strip()
        try:
            await k.fortschritt(None, "Sprache bestimmen", phase="hoeren")
            sprache = await _sprache(ls, dienst, datei, Path(ordner) / "probe.wav", name)
            await k.pruefen()
            await k.fortschritt(None, f"Hört zu ({sprache})", phase="hoeren")
            gehoert = await hoeren(ls, dienst, datei, sprache, titel=name)
        except LeitstellenFehler as f:
            raise AuftragFehler(f"Hördienst: {f}") from f
    zeilen, weg = None, "Textmodell"
    woerter = woerter_aus(gehoert.segmente)
    if woerter:
        await k.fortschritt(None, "Zeilen setzen", phase="zeilen")
        try:
            zeilen = await zeilen_setzen(ls, einstellungen_stand().musik_textmodell.strip(), woerter, name)
        except LeitstellenFehler as f:
            logger.info("Zeilen setzen für %s ging nicht: %s", name, f)
    if not zeilen:
        zeilen, weg = zeilen_aus(gehoert.segmente), "Pausen"
    logger.info("Liedtext gehört %s: %d Abschnitte, %d Zeilen (%s), Sprache %s", name, len(gehoert.segmente), len(zeilen), weg,
                gehoert.sprache)
    if not zeilen:
        raise AuftragFehler("Kein Gesang erkannt")
    _merken(e.titel_id, als_lrc(zeilen), gehoert.sprache or "", gehoert.modell or "")
    return {"zeilen": len(zeilen), "sprache": gehoert.sprache or ""}


def art() -> Art:
    return Art(name=ART, titel="Liedtext hören", arbeit=_hoeren, eingabe=HoerenEingabe, fortsetzbar=True,
               nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: f"lied:{e.get('titel_id')}",
               phasen=[Phase(schluessel="holen", titel="Ton holen", symbol="cloud-arrow-down"),
                       Phase(schluessel="hoeren", titel="Hören", symbol="ear-listen"),
                       Phase(schluessel="zeilen", titel="Zeilen setzen", symbol="align-left")])
