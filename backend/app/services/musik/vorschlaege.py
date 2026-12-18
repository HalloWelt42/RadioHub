"""Vorschläge zur Bereinigung der Musik (RAD-182, 17.12.2026): eine Liste für Abgleich und Prüfung des Bestands.

Kein Werkzeug ändert die Sammlung von selbst. Jeder Unterschied wird ein Vorschlag (alt und neu, je Album oder Titel),
den man annimmt oder verwirft. Ein verworfener kommt nicht wieder, solange die Quelle dasselbe vorschlägt.

Felder: am Album Name und Jahr; am Platz eines Titels auf einem Album Spur und Scheibe; am Titel Name, Künstler und Gäste.
Beim Annehmen eines Künstlers wandert der Titel zum genannten (gefunden über die Schreibweisen oder neu), Alben gehen mit,
gleichnamige Alben und Titel desselben Künstlers werden eins (bestand.alben_vereinen, bestand.titel_vereinen).
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Literal, Optional

from pydantic import BaseModel, Field

from ...database import db_session
from . import bestand
from .schluessel import ohne_spurnummer, schluessel, titel_zerlegen, titelschluessel

Feld = Literal["album", "jahr", "nummer", "scheibe", "titel", "kuenstler", "gaeste"]
#: Reihenfolge beim Annehmen: Gäste zuerst (sie wandern beim Vereinen mit), dann der Künstler (der Titel wandert),
#: dann sein Name, zuletzt die Angaben am Album
_FOLGE = {"album": 3, "gaeste": 0, "kuenstler": 1, "titel": 2, "jahr": 3, "nummer": 3, "scheibe": 3}


class Aenderung(BaseModel):
    id: str
    feld: Feld
    titel_id: Optional[str] = None
    titel: str = Field("", description="Name des Titels (leer beim Jahr des Albums)")
    alt: str
    neu: str


class Vorschlagsgruppe(BaseModel):
    """Vorschläge eines Albums oder, für Titel ohne Albumbezug, eines Künstlers."""
    gruppe: str
    art: Literal["album", "kuenstler"]
    name: str
    kuenstler: str = ""
    aenderungen: list[Aenderung]


def vorschlagen(conn: sqlite3.Connection, album_id: Optional[str], titel_id: Optional[str], feld: str, alt: str, neu: str) -> bool:
    """Neuer oder geänderter Vorschlag; ein verworfener oder offener mit demselben Wert bleibt, wie er ist."""
    da = conn.execute("SELECT id, neu FROM musik_vorschlag WHERE album_id IS ? AND titel_id IS ? AND feld = ?",
                      (album_id, titel_id, feld)).fetchone()
    if da and da["neu"] == neu:
        return False
    if da:
        conn.execute("UPDATE musik_vorschlag SET alt = ?, neu = ?, stand = 'offen' WHERE id = ?", (alt, neu, da["id"]))
    else:
        conn.execute("INSERT INTO musik_vorschlag (id, album_id, titel_id, feld, alt, neu) VALUES (?, ?, ?, ?, ?, ?)",
                     (uuid.uuid4().hex, album_id, titel_id, feld, alt, neu))
    return True


def liste() -> list[Vorschlagsgruppe]:
    with db_session() as conn:
        zeilen = conn.execute("""
            SELECT v.id, v.album_id, v.titel_id, v.feld, v.alt, v.neu, COALESCE(t.titel, '') AS titel,
                   a.titel AS album, ak.name AS albumkuenstler, tk.id AS tk_id, tk.name AS titelkuenstler
            FROM musik_vorschlag v
            LEFT JOIN musik_album a ON a.id = v.album_id LEFT JOIN musik_kuenstler ak ON ak.id = a.kuenstler_id
            LEFT JOIN musik_titel t ON t.id = v.titel_id LEFT JOIN musik_kuenstler tk ON tk.id = t.kuenstler_id
            LEFT JOIN musik_albumplatz p ON p.album_id = v.album_id AND p.titel_id = v.titel_id
            WHERE v.stand = 'offen'
            ORDER BY COALESCE(ak.sortname, tk.sortname), a.titel, v.titel_id IS NOT NULL, p.scheibe, p.nummer, t.titel, v.feld""").fetchall()
    gruppen: dict[str, Vorschlagsgruppe] = {}
    for z in zeilen:
        if z["album_id"]:
            g = gruppen.setdefault(z["album_id"], Vorschlagsgruppe(gruppe=z["album_id"], art="album", name=z["album"] or "",
                                                                     kuenstler=z["albumkuenstler"] or "", aenderungen=[]))
        else:
            g = gruppen.setdefault(f"k:{z['tk_id']}", Vorschlagsgruppe(gruppe=z["tk_id"] or "", art="kuenstler",
                                                                         name=z["titelkuenstler"] or "", aenderungen=[]))
        g.aenderungen.append(Aenderung(id=z["id"], feld=z["feld"], titel_id=z["titel_id"], titel=z["titel"], alt=z["alt"], neu=z["neu"]))
    return list(gruppen.values())


def offen() -> int:
    with db_session() as conn:
        return conn.execute("SELECT COUNT(*) FROM musik_vorschlag WHERE stand = 'offen'").fetchone()[0]


def _doppel_vereinen(conn: sqlite3.Connection, titel_id: str) -> None:
    """Steht derselbe Titel (gleicher Name ohne Satzzeichen) beim Künstler schon, und ist er gleich lang oder eine der
    beiden Seiten eine bezeichnete Fassung (Remastered, Radio Edit), geht dieser in jenem auf."""
    t = conn.execute("SELECT id, kuenstler_id, schluessel, dauer_s FROM musik_titel WHERE id = ?", (titel_id,)).fetchone()
    if t is None:
        return
    for z in conn.execute("""SELECT id, dauer_s FROM musik_titel WHERE kuenstler_id = ? AND schluessel = ? AND id <> ?
                             ORDER BY angelegt""", (t["kuenstler_id"], t["schluessel"], t["id"])).fetchall():
        fassung = conn.execute("SELECT 1 FROM musik_fassung WHERE titel_id IN (?, ?) AND zusatz <> '' LIMIT 1",
                               (t["id"], z["id"])).fetchone()
        if fassung or not t["dauer_s"] or not z["dauer_s"] or abs(z["dauer_s"] - t["dauer_s"]) <= bestand.DAUER_SPIEL_S:
            bestand.titel_vereinen(conn, t["id"], z["id"])
            return


def _kuenstler(conn: sqlite3.Connection, titel_id: str, alt: str, neu: str) -> None:
    t = conn.execute("SELECT kuenstler_id FROM musik_titel WHERE id = ?", (titel_id,)).fetchone()
    if t is None:
        return
    vorher = t["kuenstler_id"]
    nach, _ = bestand.kuenstler_fuer(conn, neu)
    if nach == vorher:
        return
    if nummer := ohne_spurnummer(alt)[1]:   # "(07) And One": die Nummer war die Spur
        conn.execute("UPDATE musik_albumplatz SET nummer = ? WHERE titel_id = ? AND nummer = 0", (nummer, titel_id))
    conn.execute("UPDATE musik_titel SET kuenstler_id = ? WHERE id = ?", (nach, titel_id))
    # Alben des alten Künstlers, die nur noch Titel des neuen tragen, gehen mit
    conn.execute("""UPDATE musik_album SET kuenstler_id = ? WHERE kuenstler_id = ? AND id IN (
                      SELECT p.album_id FROM musik_albumplatz p WHERE p.titel_id = ?)
                    AND NOT EXISTS (SELECT 1 FROM musik_albumplatz q JOIN musik_titel x ON x.id = q.titel_id
                                    WHERE q.album_id = musik_album.id AND x.kuenstler_id <> ?)""", (nach, vorher, titel_id, nach))
    # hat der alte keine Titel mehr, zeigen seine Schreibweisen künftig auf den neuen (neue Dateien landen gleich richtig)
    if conn.execute("SELECT 1 FROM musik_titel WHERE kuenstler_id = ? LIMIT 1", (vorher,)).fetchone() is None:
        conn.execute("UPDATE musik_schreibweise SET kuenstler_id = ? WHERE kuenstler_id = ?", (nach, vorher))
    _doppel_vereinen(conn, titel_id)


def _titel(conn: sqlite3.Connection, titel_id: str, alt: str, neu: str) -> None:
    if zusatz := titel_zerlegen(alt)[1]:
        conn.execute("UPDATE musik_fassung SET zusatz = ? WHERE titel_id = ? AND zusatz = ''", (zusatz, titel_id))
    conn.execute("UPDATE musik_titel SET titel = ?, schluessel = ? WHERE id = ?", (neu, titelschluessel(neu), titel_id))
    _doppel_vereinen(conn, titel_id)


def annehmen(ids: list[str]) -> int:
    """Vorschläge übernehmen; liefert, wie viele es waren."""
    with db_session() as conn:
        auswahl = conn.execute(f"SELECT * FROM musik_vorschlag WHERE stand = 'offen' AND id IN ({','.join('?' * len(ids))})",
                               ids).fetchall()
        for v in sorted(auswahl, key=lambda v: _FOLGE[v["feld"]]):
            if conn.execute("SELECT 1 FROM musik_vorschlag WHERE id = ?", (v["id"],)).fetchone() is None:
                continue   # mit einem vereinten Titel schon verschwunden
            feld, neu = v["feld"], v["neu"]
            if feld == "album":
                conn.execute("UPDATE musik_album SET titel = ?, schluessel = ? WHERE id = ?", (neu, schluessel(neu), v["album_id"]))
            elif feld == "jahr":
                conn.execute("UPDATE musik_album SET jahr = ? WHERE id = ?", (int(neu), v["album_id"]))
            elif feld in ("nummer", "scheibe"):
                conn.execute(f"UPDATE musik_albumplatz SET {feld} = ? WHERE album_id = ? AND titel_id = ?",
                             (int(neu), v["album_id"], v["titel_id"]))
            elif feld == "kuenstler":
                _kuenstler(conn, v["titel_id"], v["alt"], neu)
            elif feld == "titel":
                _titel(conn, v["titel_id"], v["alt"], neu)
            else:
                conn.execute("UPDATE musik_titel SET gaeste = ? WHERE id = ?", (neu, v["titel_id"]))
            conn.execute("DELETE FROM musik_vorschlag WHERE id = ?", (v["id"],))
        bestand.alben_vereinen(conn)
        bestand.aufraeumen(conn)
    return len(auswahl)


def verwerfen(ids: list[str]) -> int:
    with db_session() as conn:
        return conn.execute(f"UPDATE musik_vorschlag SET stand = 'verworfen' WHERE stand = 'offen' AND id IN ({','.join('?' * len(ids))})",
                            ids).rowcount
