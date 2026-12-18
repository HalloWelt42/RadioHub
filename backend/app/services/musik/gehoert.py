"""Liedtext aus dem Gesang hören (RAD-182, Nutzer 18.12.2026): für Titel, deren Text sich nirgends findet.

Der Hördienst der Leitstelle hört die beste Fassung des Titels mit dem Hinweis, dass es gesungener Liedtext ist (Titel und
Künstler dabei), und liefert Abschnitte mit Wortzeiten. Daraus werden Zeilen mit Zeitmarken (LRC). Das Ergebnis ist nur ein
Vorschlag: es liegt in einer eigenen Tabelle und gilt erst, wenn es im Abgleich geprüft und gespeichert ist; falsch
Verstandenes wird dort Zeile für Zeile berichtigt. Ein neues Hören ersetzt den Vorschlag des Titels.

Ein Auftrag je Titel (Fortschritt sichtbar, abbrechbar); höchstens einer zur Zeit, weil der Mac dafür rechnet.
"""

from __future__ import annotations

import logging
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
#: eine Zeile, die länger ist, wird an der größten Pause zwischen zwei Wörtern geteilt
ZEILE_HOECHSTENS = 60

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


def zeilen_aus(segmente: list[GehoertesSegment]) -> list[tuple[float, str]]:
    """Abschnitte des Hördiensts als Zeilen (Beginn, Text); gesungene Abschnitte sind meist schon Zeilen."""
    aus: list[tuple[float, str]] = []
    for s in segmente:
        woerter = [(w.start, w.wort) for w in s.woerter]
        aus += _teilen(woerter[0][0] if woerter else s.start, woerter, s.text) if woerter else [(s.start, s.text)]
    return [(round(a, 2), t.strip()) for a, t in aus if t.strip()]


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


def hinweis(titel: str, kuenstler: str) -> str:
    """Was der Hördienst hören soll: gesungener Text, nicht Gerede; Titel und Künstler helfen bei Namen und Schreibweise."""
    return f"Liedtext, gesungen. {kuenstler}: {titel}."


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
        # Mit Hinweis hört der Dienst in Fenstern an den Stellen, die seine Spracherkennung findet; die überhört Gesang über
        # Musik oft ganz. Ohne Hinweis hört Whisper die ganze Datei selbst: der zweite Weg, wenn der erste nichts bringt.
        dienst, name = einstellungen_stand().musik_hoerdienst.strip(), f"Liedtext: {kuenstler} - {titel}"
        zeilen, gehoert = [], None
        for weg, mit in (("mit Hinweis", hinweis(titel, kuenstler)), ("ganze Datei", "")):
            await k.fortschritt(None, f"Hört zu ({weg})", phase="hoeren")
            try:
                gehoert = await hoeren(ls, dienst, datei, "auto", titel=name, hinweis=mit)
            except LeitstellenFehler as f:
                raise AuftragFehler(f"Hördienst: {f}") from f
            zeilen = zeilen_aus(gehoert.segmente)
            logger.info("Liedtext gehört (%s) %s: %d Abschnitte, %d Zeilen, Sprache %s", weg, name, len(gehoert.segmente),
                        len(zeilen), gehoert.sprache)
            if zeilen:
                break
            await k.pruefen()
    if not zeilen:
        raise AuftragFehler("Kein Gesang erkannt")
    _merken(e.titel_id, als_lrc(zeilen), gehoert.sprache or "", gehoert.modell or "")
    return {"zeilen": len(zeilen), "sprache": gehoert.sprache or ""}


def art() -> Art:
    return Art(name=ART, titel="Liedtext hören", arbeit=_hoeren, eingabe=HoerenEingabe, fortsetzbar=True,
               nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: f"lied:{e.get('titel_id')}",
               phasen=[Phase(schluessel="holen", titel="Ton holen", symbol="cloud-arrow-down"),
                       Phase(schluessel="hoeren", titel="Hören", symbol="ear-listen")])
