"""Liedtext aus dem Gesang hören (RAD-182, Nutzer 18.12.2026): für Titel, deren Text sich nirgends findet.

Der Hördienst der Leitstelle hört die beste Fassung des Titels als ganze Datei und liefert Abschnitte mit Wortzeiten. Einen
Hinweis bekommt er nicht: mit Hinweis hört er nur dort, wo seine Spracherkennung Sprache findet, und die überhört Gesang über
Musik ganz (gemessen 18.12.2026: "!Distain - Mein Weg" mit Hinweis 0 Abschnitte, als ganze Datei 12 mit 24 Zeilen). Daraus werden Zeilen mit Zeitmarken (LRC). Das Ergebnis ist nur ein
Vorschlag: es liegt in einer eigenen Tabelle und gilt erst, wenn es im Abgleich geprüft und gespeichert ist; falsch
Verstandenes wird dort Zeile für Zeile berichtigt. Ein neues Hören ersetzt den Vorschlag des Titels.

Ein Auftrag je Titel (Fortschritt sichtbar, abbrechbar); höchstens einer zur Zeit, weil der Mac dafür rechnet.
"""

from __future__ import annotations

import logging
import re
import tempfile
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from appkern.auftraege import Art, AuftragFehler, Kontext, Phase
from appkern.leitstelle import GehoertesSegment, Leitstelle, LeitstellenFehler, hoeren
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


def _teilen(start: float, woerter: list[tuple[float, str]], text: str) -> list[tuple[float, str]]:
    """Zu lange Abschnitte an der größten Pause in ihrer Mitte teilen, bis jede Zeile kurz genug ist."""
    if len(text) <= ZEILE_HOECHSTENS or len(woerter) < 4:
        return [(start, text)]
    viertel = len(woerter) // 4
    stelle = max(range(viertel, len(woerter) - viertel), key=lambda i: woerter[i][0] - woerter[i - 1][0])
    links, rechts = woerter[:stelle], woerter[stelle:]
    return (_teilen(links[0][0], links, " ".join(w for _, w in links))
            + _teilen(rechts[0][0], rechts, " ".join(w for _, w in rechts)))


def _saetze(woerter: list[tuple[float, str]]) -> list[list[tuple[float, str]]]:
    """Ein Abschnitt endet oft mitten in der nächsten Zeile ("...verlässt mich nicht. Du"): nach jedem Satzende neu beginnen."""
    teile: list[list[tuple[float, str]]] = [[]]
    for w in woerter:
        teile[-1].append(w)
        if SATZENDE.search(w[1]):
            teile.append([])
    return [t for t in teile if t]


def zeilen_aus(segmente: list[GehoertesSegment]) -> list[tuple[float, str]]:
    """Abschnitte des Hördiensts als Zeilen (Beginn, Text): an Satzenden getrennt, zu lange an der größten Pause."""
    aus: list[tuple[float, str]] = []
    for s in segmente:
        if not s.woerter:
            aus.append((s.start, s.text))
            continue
        for satz in _saetze([(w.start, w.wort) for w in s.woerter]):
            aus += _teilen(satz[0][0], satz, " ".join(w for _, w in satz))
    return [(round(a, 2), t.strip()) for a, t in aus if t.strip() and not ERFUNDEN.match(t.strip())]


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
        name = f"Liedtext: {kuenstler} - {titel}"
        await k.fortschritt(None, "Hört zu", phase="hoeren")
        try:
            gehoert = await hoeren(ls, einstellungen_stand().musik_hoerdienst.strip(), datei, "auto", titel=name)
        except LeitstellenFehler as f:
            raise AuftragFehler(f"Hördienst: {f}") from f
    zeilen = zeilen_aus(gehoert.segmente)
    logger.info("Liedtext gehört %s: %d Abschnitte, %d Zeilen, Sprache %s", name, len(gehoert.segmente), len(zeilen), gehoert.sprache)
    if not zeilen:
        raise AuftragFehler("Kein Gesang erkannt")
    _merken(e.titel_id, als_lrc(zeilen), gehoert.sprache or "", gehoert.modell or "")
    return {"zeilen": len(zeilen), "sprache": gehoert.sprache or ""}


def art() -> Art:
    return Art(name=ART, titel="Liedtext hören", arbeit=_hoeren, eingabe=HoerenEingabe, fortsetzbar=True,
               nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: f"lied:{e.get('titel_id')}",
               phasen=[Phase(schluessel="holen", titel="Ton holen", symbol="cloud-arrow-down"),
                       Phase(schluessel="hoeren", titel="Hören", symbol="ear-listen")])
