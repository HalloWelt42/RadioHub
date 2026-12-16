"""Zusatzmaterial zu einem Abo oder einer Folge (RAD-181): was zu einem Werk gehört, aber nicht der Ton ist, etwa Vorder- und
Rückseite einer Kassette, das Booklet einer CD oder eine Inhaltsangabe. Nutzerdatum: in der Datenbank und mit ihr gesichert.

Ein Stück gehört genau einem Abo oder genau einer Folge. Dasselbe Stück (gleicher Inhalt) gibt es je Besitzer nur einmal;
wer es erneut anlegt, bekommt das vorhandene zurück, so bleibt eine Übernahme wiederholbar.
"""
from __future__ import annotations

import hashlib
from typing import Literal, Optional

from pydantic import BaseModel

from ..database import db_session
from .podcast import PodcastFehler, PodcastService

HOECHSTENS = 25_000_000
Besitzer = Literal["abo", "folge"]
SPALTE = {"abo": ("podcast_id", "podcast_subscriptions", "Podcast"), "folge": ("folge_id", "podcast_episodes", "Folge")}


class Stueck(BaseModel):
    """ein Stück Zusatzmaterial ohne Inhalt, für Listen"""
    id: int
    titel: str
    typ: str
    groesse: int
    gruppe: str = ""


class StueckMitInhalt(BaseModel):
    typ: str
    inhalt: bytes


def typ_von(inhalt: bytes) -> Optional[str]:
    """Bild (wie Cover), PDF oder Text in UTF-8; sonst None"""
    bild = PodcastService.bildtyp(inhalt)
    if bild:
        return bild
    if inhalt.startswith(b"%PDF-"):
        return "application/pdf"
    try:
        inhalt.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return "text/plain; charset=utf-8"


def liste(besitzer: Besitzer, kennung: int) -> list[Stueck]:
    spalte = SPALTE[besitzer][0]
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT id, titel, typ, gruppe, length(inhalt) AS groesse FROM zusatzmaterial
                                  WHERE {spalte} = ? ORDER BY reihenfolge, id""", (kennung,)).fetchall()
    return [Stueck(**dict(z)) for z in zeilen]


def anlegen(besitzer: Besitzer, kennung: int, titel: str, inhalt: bytes, gruppe: str = "") -> Stueck:
    """PodcastFehler 404 ohne Besitzer, 413 zu groß, 415 unbekannte Art, 422 ohne Titel"""
    spalte, tabelle, name = SPALTE[besitzer]
    titel = titel.strip()
    if not titel:
        raise PodcastFehler("Ein Titel fehlt", 422)
    if len(inhalt) > HOECHSTENS:
        raise PodcastFehler(f"Größer als {HOECHSTENS // 1_000_000} MB", 413)
    typ = typ_von(inhalt)
    if typ is None:
        raise PodcastFehler("Nur Bilder, PDF oder Text", 415)
    summe = hashlib.sha256(inhalt).hexdigest()
    with db_session() as conn:
        if conn.execute(f"SELECT 1 FROM {tabelle} WHERE id = ?", (kennung,)).fetchone() is None:
            raise PodcastFehler(f"{name} nicht gefunden", 404)
        da = conn.execute(f"SELECT id, titel, typ, gruppe, length(inhalt) AS groesse FROM zusatzmaterial WHERE {spalte} = ? AND pruefsumme = ?",
                          (kennung, summe)).fetchone()
        if da:
            return Stueck(**dict(da))
        reihe = conn.execute(f"SELECT COALESCE(MAX(reihenfolge), 0) + 1 FROM zusatzmaterial WHERE {spalte} = ?", (kennung,)).fetchone()[0]
        c = conn.execute(f"""INSERT INTO zusatzmaterial ({spalte}, titel, typ, inhalt, pruefsumme, reihenfolge, gruppe)
                             VALUES (?, ?, ?, ?, ?, ?, ?)""", (kennung, titel, typ, inhalt, summe, reihe, gruppe.strip()))
        return Stueck(id=c.lastrowid, titel=titel, typ=typ, groesse=len(inhalt), gruppe=gruppe.strip())


def lesen(stueck_id: int) -> Optional[StueckMitInhalt]:
    with db_session() as conn:
        z = conn.execute("SELECT typ, inhalt FROM zusatzmaterial WHERE id = ?", (stueck_id,)).fetchone()
    return StueckMitInhalt(typ=z["typ"], inhalt=z["inhalt"]) if z else None


def entfernen(stueck_id: int) -> bool:
    with db_session() as conn:
        return conn.execute("DELETE FROM zusatzmaterial WHERE id = ?", (stueck_id,)).rowcount > 0
