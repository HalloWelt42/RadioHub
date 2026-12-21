"""Die Sammlung in der Datenbank: Künstler mit Schreibweisen, Alben, Titel, Fassungen, Sperrliste und Listen.

Alle Funktionen arbeiten in einer Verbindung (`db_session`); was zusammengehört, geschieht in einer Transaktion.
"""
from __future__ import annotations

import re
import sqlite3
import uuid
from collections import Counter
from typing import Literal, Optional

from ...database import db_session
from .modell import (Umbenennung, Album, AlbumMitTiteln, AlbumVerweis, Doppel, Fassung, Kuenstler, KuenstlerLoeschung, KuenstlerSeite, Liste,
                     ListeMitTiteln, LoeschDatei, LoeschTitel, OffeneZuordnung, Schreibweise, Sperre, Stand, Titel, Zusammenfuehrung)
from .kodierung import reparieren
from . import deutung
from .schluessel import kein_kuenstler, schluessel, sortname, sperrschluessel, titelschluessel

#: Ein Titel gleichen Namens beim selben Künstler gilt als derselbe, wenn die Längen höchstens so weit auseinander liegen
DAUER_SPIEL_S = 4.0
#: Reihenfolge der Fassungen, beste zuerst (eine Stelle für "beste Fassung")
BESTE_ZUERST = "verlustfrei DESC, COALESCE(bits, 0) * COALESCE(rate, 0) DESC, COALESCE(kbit, 0) DESC"


class MusikFehler(Exception):
    def __init__(self, meldung: str, status: int = 400) -> None:
        super().__init__(meldung)
        self.status = status


def _neu() -> str:
    return uuid.uuid4().hex


# ----- Eintragen ---------------------------------------------------------------------------------------------------------

def kuenstler_fuer(conn: sqlite3.Connection, text: str) -> tuple[str, str]:
    """(Künstler, Schlüssel der Schreibweise): die zugeordnete oder ein neuer Künstler, der so heißt."""
    text = text.strip() or "Unbekannt"
    sch = schluessel(text)
    zeile = conn.execute("SELECT kuenstler_id FROM musik_schreibweise WHERE schluessel = ?", (sch,)).fetchone()
    if zeile:
        return zeile[0], sch
    kid = _neu()
    conn.execute("INSERT INTO musik_kuenstler (id, name, sortname) VALUES (?, ?, ?)", (kid, text, sortname(text)))
    conn.execute("INSERT INTO musik_schreibweise (schluessel, text, kuenstler_id) VALUES (?, ?, ?)", (sch, text, kid))
    return kid, sch


def album_fuer(conn: sqlite3.Connection, titel: str, kuenstler_id: Optional[str], schreibweise: str,
               jahr: Optional[int]) -> str:
    sch = schluessel(titel)
    zeile = conn.execute("SELECT id FROM musik_album WHERE schluessel = ? AND kuenstler_id IS ? AND sammel = 0",
                         (sch, kuenstler_id)).fetchone()
    if zeile:
        return zeile[0]
    aid = _neu()
    conn.execute("INSERT INTO musik_album (id, titel, schluessel, kuenstler_id, schreibweise, jahr) VALUES (?, ?, ?, ?, ?, ?)",
                 (aid, titel.strip(), sch, kuenstler_id, schreibweise, jahr))
    return aid


def titel_fuer(conn: sqlite3.Connection, kuenstler_id: str, schreibweise: str, titel: str, dauer_s: float,
               zusatz: str = "", gaeste: str = "") -> tuple[str, bool]:
    """(Titel, neu): derselbe Titel, wenn Name (ohne Satzzeichen) und Länge passen, sonst ein neuer. Trägt die Datei einen
    Zusatz der Fassung (Remastered, Radio Edit), zählt die Länge nicht: ein Radio Edit ist kürzer und doch dasselbe Stück."""
    sch = titelschluessel(titel)
    for zeile in conn.execute("SELECT id, dauer_s, gaeste FROM musik_titel WHERE kuenstler_id = ? AND schluessel = ?",
                              (kuenstler_id, sch)):
        if zusatz or not dauer_s or not zeile[1] or abs(zeile[1] - dauer_s) <= DAUER_SPIEL_S:
            if gaeste and not zeile[2]:
                conn.execute("UPDATE musik_titel SET gaeste = ? WHERE id = ?", (gaeste, zeile[0]))
            return zeile[0], False
    tid = _neu()
    conn.execute("""INSERT INTO musik_titel (id, kuenstler_id, schreibweise, titel, schluessel, dauer_s, gaeste)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""", (tid, kuenstler_id, schreibweise, titel.strip(), sch, dauer_s, gaeste))
    return tid, True


def platz_setzen(conn: sqlite3.Connection, album_id: str, titel_id: str, scheibe: int, nummer: int) -> None:
    conn.execute("INSERT OR IGNORE INTO musik_albumplatz (album_id, titel_id, scheibe, nummer) VALUES (?, ?, ?, ?)",
                 (album_id, titel_id, scheibe, nummer))


def fassung_eintragen(conn: sqlite3.Connection, titel_id: str, pfad: str, pruefsumme: str, groesse: int, f: dict) -> str:
    fid = _neu()
    conn.execute("""INSERT INTO musik_fassung (id, titel_id, pfad, pruefsumme, format, verlustfrei, bits, rate, kbit, groesse, dauer_s,
                    zusatz) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                 (fid, titel_id, pfad, pruefsumme, f["format"], int(f["verlustfrei"]), f.get("bits"), f.get("rate"),
                  f.get("kbit"), groesse, f.get("dauer_s") or 0, f.get("zusatz") or ""))
    return fid


def fassung_mit_summe(conn: sqlite3.Connection, pruefsumme: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT id, titel_id, pfad FROM musik_fassung WHERE pruefsumme = ?", (pruefsumme,)).fetchone()


def gesperrt(conn: sqlite3.Connection, kuenstler: str, titel: str, pruefsumme: str) -> bool:
    """Steht der Titel (nach Namen) oder genau diese Datei auf der Sperrliste?"""
    if conn.execute("SELECT 1 FROM musik_sperrsumme WHERE pruefsumme = ?", (pruefsumme,)).fetchone():
        return True
    namen = {kuenstler}
    sch = schluessel(kuenstler)
    zeile = conn.execute("""SELECT k.name FROM musik_schreibweise s JOIN musik_kuenstler k ON k.id = s.kuenstler_id
                            WHERE s.schluessel = ?""", (sch,)).fetchone()
    if zeile:
        namen.add(zeile[0])
    return any(conn.execute("SELECT 1 FROM musik_sperre WHERE schluessel = ?", (sperrschluessel(n, titel),)).fetchone()
               for n in namen)


# ----- Lesen -----------------------------------------------------------------------------------------------------------

_TITEL_SPALTEN = f"""t.id, t.titel, t.gaeste, t.kuenstler_id, k.name AS kuenstler, t.dauer_s, t.favorit, t.gespielt,
    (SELECT COUNT(*) FROM musik_fassung f WHERE f.titel_id = t.id) AS fassungen,
    (SELECT f.format || '|' || f.verlustfrei || '|' || COALESCE(f.bits, '') || '|' || COALESCE(f.rate, '') || '|' || COALESCE(f.kbit, '')
       FROM musik_fassung f WHERE f.titel_id = t.id ORDER BY {BESTE_ZUERST} LIMIT 1) AS beste,
    (SELECT p.album_id FROM musik_albumplatz p LEFT JOIN musik_albumbild b ON b.album_id = p.album_id
       WHERE p.titel_id = t.id ORDER BY b.album_id IS NULL LIMIT 1) AS album_id"""


def _guete(beste: Optional[str]) -> Optional[str]:
    if not beste:
        return None
    form, verlustfrei, bits, rate, kbit = beste.split("|")
    return Fassung(id="", format=form, verlustfrei=verlustfrei == "1", bits=int(bits) if bits else None,
                   rate=int(rate) if rate else None, kbit=int(kbit) if kbit else None, groesse=0, dauer_s=0, pfad="").guete


def _titel(zeile: sqlite3.Row) -> Titel:
    d = dict(zeile)
    d["beste"] = _guete(d.pop("beste"))
    d["favorit"] = bool(d["favorit"])
    return Titel(**d)


def _album(zeile: sqlite3.Row) -> Album:
    return Album(**{**dict(zeile), "bild": bool(zeile["bild"]), "sammel": bool(zeile["sammel"])})


_ALBUM_SPALTEN = """a.id, a.titel, a.kuenstler_id, k.name AS kuenstler, a.jahr, a.sammel,
    (SELECT COUNT(*) FROM musik_albumplatz p WHERE p.album_id = a.id) AS titelzahl,
    EXISTS (SELECT 1 FROM musik_albumbild b WHERE b.album_id = a.id) AS bild"""
_KUENSTLER_SPALTEN = """k.id, k.name,
    (SELECT COUNT(*) FROM musik_titel t WHERE t.kuenstler_id = k.id) AS titelzahl,
    (SELECT COUNT(*) FROM musik_album a WHERE a.kuenstler_id = k.id) AS albenzahl,
    (SELECT a.id FROM musik_album a JOIN musik_albumbild b ON b.album_id = a.id WHERE a.kuenstler_id = k.id
       ORDER BY a.jahr IS NULL, a.jahr DESC LIMIT 1) AS bild_album_id,
    EXISTS (SELECT 1 FROM musik_kuenstlerbild b WHERE b.kuenstler_id = k.id) AS bild"""


def stand() -> Stand:
    with db_session() as conn:
        z = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
        return Stand(kuenstler=z("SELECT COUNT(*) FROM musik_kuenstler"), alben=z("SELECT COUNT(*) FROM musik_album"),
                     titel=z("SELECT COUNT(*) FROM musik_titel"), fassungen=z("SELECT COUNT(*) FROM musik_fassung"),
                     groesse=z("SELECT COALESCE(SUM(groesse), 0) FROM musik_fassung"),
                     gesperrt=z("SELECT COUNT(*) FROM musik_sperre"))


#: Ordnungen der linken Leiste (Nutzer 18.12.2026: "mehr Sortier- und Würfelmöglichkeiten"); Zufall mischt nach einem Startwert,
#: damit seitenweises Nachladen dieselbe Folge fortsetzt (jeder Würfelwurf ist ein neuer Startwert)
Ordnung = Literal["name", "titel", "neu", "gehoert", "zuletzt", "jahr", "zufall"]
_GESPIELT_K = "(SELECT COALESCE(SUM(t.gespielt), 0) FROM musik_titel t WHERE t.kuenstler_id = k.id)"
_ZULETZT_K = "(SELECT MAX(t.zuletzt_gespielt) FROM musik_titel t WHERE t.kuenstler_id = k.id)"
_KUENSTLER_ORDNUNG: dict[str, str] = {
    "name": "k.sortname",
    "titel": "titelzahl DESC, k.sortname",
    "neu": "(SELECT MAX(t.angelegt) FROM musik_titel t WHERE t.kuenstler_id = k.id) DESC, k.sortname",
    "gehoert": f"{_GESPIELT_K} DESC, k.sortname",
    "zuletzt": f"{_ZULETZT_K} IS NULL, {_ZULETZT_K} DESC, k.sortname",
    "jahr": "(SELECT MIN(a.jahr) FROM musik_album a WHERE a.kuenstler_id = k.id) IS NULL, "
            "(SELECT MIN(a.jahr) FROM musik_album a WHERE a.kuenstler_id = k.id), k.sortname",
    "zufall": "(k.rowid * 2654435761 + :saat) % 4294967291",
}
_ALBUM_ORDNUNG: dict[str, str] = {
    "name": "a.schluessel",
    "titel": "titelzahl DESC, a.schluessel",
    "neu": "a.angelegt DESC, a.schluessel",
    "gehoert": f"(SELECT COALESCE(SUM(t.gespielt), 0) FROM musik_albumplatz p JOIN musik_titel t ON t.id = p.titel_id "
               f"WHERE p.album_id = a.id) DESC, a.schluessel",
    "zuletzt": "(SELECT MAX(t.zuletzt_gespielt) FROM musik_albumplatz p JOIN musik_titel t ON t.id = p.titel_id "
               "WHERE p.album_id = a.id) IS NULL, (SELECT MAX(t.zuletzt_gespielt) FROM musik_albumplatz p "
               "JOIN musik_titel t ON t.id = p.titel_id WHERE p.album_id = a.id) DESC, a.schluessel",
    "jahr": "a.jahr IS NULL, a.jahr DESC, a.schluessel",
    "zufall": "(a.rowid * 2654435761 + :saat) % 4294967291",
}
#: Künstlersuche: Name, eine Schreibweise oder ein eigenes Album (Nutzer 18.12.2026: "suchbegriff findet album nicht")
_KUENSTLER_SUCHE = """(:such = '%%' OR EXISTS (SELECT 1 FROM musik_schreibweise s WHERE s.kuenstler_id = k.id AND s.schluessel LIKE :such)
    OR EXISTS (SELECT 1 FROM musik_album a WHERE a.kuenstler_id = k.id AND a.schluessel LIKE :such))"""
_ALBUM_SUCHE = "(:such = '%%' OR a.schluessel LIKE :such OR lower(k.name) LIKE :such)"


def kuenstler_liste(suche: str = "", grenze: int = 200, ab: int = 0, ordnung: Ordnung = "name", saat: int = 0) -> list[Kuenstler]:
    """Künstler in der gewählten Ordnung, ab der Stelle `ab`; mit `suche` nur die, deren Name, Schreibweise oder Album passt."""
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT {_KUENSTLER_SPALTEN} FROM musik_kuenstler k WHERE {_KUENSTLER_SUCHE}
            ORDER BY {_KUENSTLER_ORDNUNG[ordnung]} LIMIT :grenze OFFSET :ab""",
                              {"such": f"%{schluessel(suche)}%", "saat": saat, "grenze": grenze, "ab": ab}).fetchall()
    return [Kuenstler(**dict(z)) for z in zeilen]


def kuenstler_zahl(suche: str = "") -> int:
    """So viele Künstler passen zur Suche (die ganze Liste, auch wenn erst ein Teil geladen ist)."""
    with db_session() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM musik_kuenstler k WHERE {_KUENSTLER_SUCHE}",
                            {"such": f"%{schluessel(suche)}%"}).fetchone()[0]


_GEHOERT = "t.favorit DESC, t.gespielt DESC, t.titel COLLATE NOCASE"
#: ORDER BY je Folge; "original" nach dem frühesten Album des Titels (Jahr, Scheibe, Nummer), Titel ohne Album am Ende
_FOLGE: dict[str, str] = {
    "gehoert": _GEHOERT,
    "original": """(SELECT printf('%d|%04d|%s|%03d|%04d', a.jahr IS NULL, COALESCE(a.jahr, 0), a.titel, p.scheibe, p.nummer)
                    FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id WHERE p.titel_id = t.id
                    ORDER BY a.jahr IS NULL, a.jahr, a.titel LIMIT 1) IS NULL,
                   (SELECT printf('%d|%04d|%s|%03d|%04d', a.jahr IS NULL, COALESCE(a.jahr, 0), a.titel, p.scheibe, p.nummer)
                    FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id WHERE p.titel_id = t.id
                    ORDER BY a.jahr IS NULL, a.jahr, a.titel LIMIT 1), t.titel COLLATE NOCASE""",
    "name": "t.titel COLLATE NOCASE",
    "eigene": f"""(SELECT f.platz FROM musik_kuenstlerfolge f WHERE f.titel_id = t.id AND f.kuenstler_id = t.kuenstler_id) IS NULL,
                 (SELECT f.platz FROM musik_kuenstlerfolge f WHERE f.titel_id = t.id AND f.kuenstler_id = t.kuenstler_id), {_GEHOERT}""",
}


def folge_setzen(kuenstler_id: str, titel_ids: list[str]) -> None:
    """Eigene Reihenfolge der Titel eines Künstlers; Titel anderer Künstler werden abgewiesen."""
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone() is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        eigene = {z[0] for z in conn.execute("SELECT id FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,))}
        if not set(titel_ids) <= eigene:
            raise MusikFehler("Titel gehört nicht zu diesem Künstler", 422)
        conn.execute("DELETE FROM musik_kuenstlerfolge WHERE kuenstler_id = ?", (kuenstler_id,))
        conn.executemany("INSERT OR REPLACE INTO musik_kuenstlerfolge (titel_id, kuenstler_id, platz) VALUES (?, ?, ?)",
                         [(tid, kuenstler_id, i) for i, tid in enumerate(titel_ids)])


def kuenstler_seite(kuenstler_id: str, folge: str = "gehoert", top: int = 500) -> KuenstlerSeite:
    with db_session() as conn:
        k = conn.execute(f"SELECT {_KUENSTLER_SPALTEN} FROM musik_kuenstler k WHERE k.id = ?", (kuenstler_id,)).fetchone()
        if k is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        schreib = conn.execute("SELECT text, herkunft FROM musik_schreibweise WHERE kuenstler_id = ? ORDER BY text",
                               (kuenstler_id,)).fetchall()
        alben = conn.execute(f"""SELECT {_ALBUM_SPALTEN} FROM musik_album a LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                                 WHERE a.kuenstler_id = ? ORDER BY a.jahr IS NULL, a.jahr, a.titel""", (kuenstler_id,)).fetchall()
        titel = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                 WHERE t.kuenstler_id = ? ORDER BY {_FOLGE[folge]} LIMIT ?""",
                             (kuenstler_id, top)).fetchall()
    return KuenstlerSeite(**dict(k), schreibweisen=[Schreibweise(**dict(s)) for s in schreib],
                          alben=[_album(a) for a in alben], top=[_titel(t) for t in titel], folge=folge)


def album(album_id: str) -> AlbumMitTiteln:
    with db_session() as conn:
        a = conn.execute(f"""SELECT {_ALBUM_SPALTEN} FROM musik_album a LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                             WHERE a.id = ?""", (album_id,)).fetchone()
        if a is None:
            raise MusikFehler("Album nicht gefunden", 404)
        titel = conn.execute(f"""SELECT {_TITEL_SPALTEN}, p.scheibe, p.nummer FROM musik_albumplatz p
                                 JOIN musik_titel t ON t.id = p.titel_id JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                 WHERE p.album_id = ? ORDER BY p.scheibe, p.nummer, t.titel""", (album_id,)).fetchall()
        auch: dict[str, list[AlbumVerweis]] = {}
        for z in conn.execute("""SELECT p.titel_id, b.id, b.titel FROM musik_albumplatz p JOIN musik_album b ON b.id = p.album_id
                                 WHERE p.album_id <> ? AND p.titel_id IN (SELECT titel_id FROM musik_albumplatz WHERE album_id = ?)
                                 ORDER BY b.jahr IS NULL, b.jahr, b.titel""", (album_id, album_id)):
            auch.setdefault(z[0], []).append(AlbumVerweis(id=z[1], titel=z[2]))
    liste_ = [_titel(t) for t in titel]
    for t in liste_:
        t.album_id = album_id
        t.auch_in = auch.get(t.id, [])
    return AlbumMitTiteln(**_album(a).model_dump(), titel_liste=liste_)


def alben(suche: str = "", grenze: int = 200, ab: int = 0, ordnung: Ordnung = "name", saat: int = 0) -> list[Album]:
    """Alben in der gewählten Ordnung, ab der Stelle `ab`; mit `suche` nur die, deren Titel oder Künstler sie enthält."""
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT {_ALBUM_SPALTEN} FROM musik_album a LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id
            WHERE {_ALBUM_SUCHE} ORDER BY {_ALBUM_ORDNUNG[ordnung]} LIMIT :grenze OFFSET :ab""",
                              {"such": f"%{schluessel(suche)}%", "saat": saat, "grenze": grenze, "ab": ab}).fetchall()
    return [_album(z) for z in zeilen]


def alben_zahl(suche: str = "") -> int:
    with db_session() as conn:
        return conn.execute(f"""SELECT COUNT(*) FROM musik_album a LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                                WHERE {_ALBUM_SUCHE}""", {"such": f"%{schluessel(suche)}%"}).fetchone()[0]


def titel(titel_id: str) -> Titel:
    with db_session() as conn:
        z = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                             WHERE t.id = ?""", (titel_id,)).fetchone()
    if z is None:
        raise MusikFehler("Titel nicht gefunden", 404)
    return _titel(z)


def titel_suche(suche: str = "", grenze: int = 100, ab: int = 0, kuenstler_id: Optional[str] = None) -> list[Titel]:
    """Titel nach Name, Künstler oder Album, mit `kuenstler_id` nur die eines Künstlers; ohne Suche die zuletzt aufgenommenen."""
    such = f"%{schluessel(suche)}%"
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
            WHERE (? IS NULL OR t.kuenstler_id = ?) AND (? = '%%' OR t.schluessel LIKE ? OR t.schreibweise LIKE ? OR lower(k.name) LIKE ?
               OR EXISTS (SELECT 1 FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id WHERE p.titel_id = t.id AND a.schluessel LIKE ?))
            ORDER BY CASE WHEN ? = '%%' THEN t.angelegt END DESC, k.sortname, t.titel LIMIT ? OFFSET ?""",
                              (kuenstler_id, kuenstler_id, such, f"%{titelschluessel(suche)}%", such, such, such, such, grenze, ab)).fetchall()
    return [_titel(z) for z in zeilen]


# ----- Magische Listen (Nutzer 17.12.2026): füllen sich selbst, man ändert sie nicht von Hand ------------------------------

MAGISCH_GRENZE = 50
#: Reihenfolge oben in jeder Übersicht der Listen; Kennung der Liste ist "magisch-<art>"
MAGISCH: dict[str, tuple[str, str]] = {
    "zuletzt": ("WHERE t.zuletzt_gespielt IS NOT NULL", "ORDER BY t.zuletzt_gespielt DESC"),
    "meist": ("WHERE t.gespielt > 0", "ORDER BY t.gespielt DESC, t.zuletzt_gespielt DESC"),
    "favoriten": ("WHERE t.favorit = 1", "ORDER BY k.sortname, t.titel"),
    "zufall": ("JOIN musik_zufall z ON z.titel_id = t.id", "ORDER BY z.platz"),
    "nie": ("WHERE t.gespielt = 0 AND t.zuletzt_gespielt IS NULL", "ORDER BY t.angelegt DESC, k.sortname, t.titel"),
}
_VORSILBE = "magisch-"
#: ohne die Grenze der übrigen (-1: ganz ohne): Favoriten sind eine Auswahl von Hand, "nie gehört" soll die ganze Sammlung
#: durchgehen lassen (Nutzer 18.12.2026, "ohne grenze der menge")
_GRENZE = {"favoriten": 5000, "nie": -1}


def _magisch(liste_id: str) -> Optional[str]:
    art = liste_id.removeprefix(_VORSILBE) if liste_id.startswith(_VORSILBE) else None
    if art is not None and art not in MAGISCH:
        raise MusikFehler("Liste nicht gefunden", 404)
    return art


def _magische_titel(conn: sqlite3.Connection, art: str) -> list[sqlite3.Row]:
    bedingung, ordnung = MAGISCH[art]
    return conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                            {bedingung} {ordnung} LIMIT ?""", (_GRENZE.get(art, MAGISCH_GRENZE),)).fetchall()


def _magische_zahl(conn: sqlite3.Connection, art: str) -> int:
    bedingung, _ = MAGISCH[art]
    return conn.execute(f"""SELECT COUNT(*) FROM (SELECT 1 FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                            {bedingung} LIMIT ?)""", (_GRENZE.get(art, MAGISCH_GRENZE),)).fetchone()[0]


def wuerfeln() -> ListeMitTiteln:
    """Die Liste Zufall neu füllen: 50 Titel der Sammlung, zufällig."""
    with db_session() as conn:
        conn.execute("DELETE FROM musik_zufall")
        conn.execute("INSERT INTO musik_zufall (platz, titel_id) SELECT ROW_NUMBER() OVER (), id FROM "
                     "(SELECT id FROM musik_titel ORDER BY RANDOM() LIMIT ?)", (MAGISCH_GRENZE,))
    return liste(_VORSILBE + "zufall")


def albumbild(album_id: str) -> tuple[bytes, str] | None:
    with db_session() as conn:
        z = conn.execute("SELECT inhalt, typ FROM musik_albumbild WHERE album_id = ?", (album_id,)).fetchone()
    return (z[0], z[1]) if z else None


def alben_des_titels(titel_id: str) -> list[Album]:
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_titel WHERE id = ?", (titel_id,)).fetchone() is None:
            raise MusikFehler("Titel nicht gefunden", 404)
        return [_album(z) for z in conn.execute(
            f"SELECT {_ALBUM_SPALTEN} FROM musik_album a LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id "
            "WHERE a.id IN (SELECT album_id FROM musik_albumplatz WHERE titel_id = ?) ORDER BY a.titel", (titel_id,))]


def albumbild_setzen(album_id: str, inhalt: bytes, typ: str, nur_wenn_leer: bool = False) -> bool:
    """Cover eines Albums; mit `nur_wenn_leer` nur, wenn es noch keins hat (Cover aus der Datei). True: gesetzt."""
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_album WHERE id = ?", (album_id,)).fetchone() is None:
            raise MusikFehler("Album nicht gefunden", 404)
        if nur_wenn_leer:
            return conn.execute("INSERT OR IGNORE INTO musik_albumbild (album_id, inhalt, typ) VALUES (?, ?, ?)",
                                (album_id, inhalt, typ)).rowcount > 0
        conn.execute("""INSERT INTO musik_albumbild (album_id, inhalt, typ) VALUES (?, ?, ?) ON CONFLICT(album_id)
                        DO UPDATE SET inhalt = excluded.inhalt, typ = excluded.typ, geaendert_am = CURRENT_TIMESTAMP""",
                     (album_id, inhalt, typ))
        return True


def offene_zuordnungen() -> list[OffeneZuordnung]:
    """Schreibweisen, die die App von selbst angelegt hat und die nach einem anderen Künstler aussehen: der eigene
    Künstler hat nur diese eine Schreibweise, und der Name eines anderen Künstlers steckt darin ("Depeche Mode - Topic",
    "DJ Antonio vs Depeche Mode"). Vorschlag ist der längste solche Name. Was von Hand zugeordnet ist, ist erledigt."""
    with db_session() as conn:
        # Schlüssel -> Künstler; geprüft werden nur die Teilstücke jedes Kandidaten (gemessen 18.12.2026: jeder Name
        # gegen jeden Kandidaten brauchte bei 3500 Künstlern 4,6 s)
        nach_schluessel: dict[str, list[tuple[str, str]]] = {}
        for kid, name in conn.execute("SELECT id, name FROM musik_kuenstler"):
            sch = schluessel(name)
            if len(sch) >= 3:
                nach_schluessel.setdefault(sch, []).append((kid, name))
        kandidaten = conn.execute("""SELECT s.schluessel, s.text, s.kuenstler_id,
                (SELECT COUNT(*) FROM musik_titel t WHERE t.schreibweise = s.schluessel) AS titelzahl,
                (SELECT t.titel FROM musik_titel t WHERE t.schreibweise = s.schluessel LIMIT 1) AS beispiel
            FROM musik_schreibweise s WHERE s.herkunft = 'auto'
              AND (SELECT COUNT(*) FROM musik_schreibweise x WHERE x.kuenstler_id = s.kuenstler_id) = 1""").fetchall()
    offen = []
    for k in kandidaten:
        eigen = k["schluessel"]
        teile = {eigen[a:b] for a in range(len(eigen)) for b in range(a + 3, len(eigen) + 1)} - {eigen}
        passend = [(len(sch), kid, name) for sch in teile for kid, name in nach_schluessel.get(sch, ())
                   if kid != k["kuenstler_id"]]
        if passend:
            _, vid, vname = max(passend)
            offen.append(OffeneZuordnung(text=k["text"], kuenstler_id=k["kuenstler_id"], titelzahl=k["titelzahl"],
                                         beispiel=k["beispiel"] or "", vorschlag_id=vid, vorschlag=vname))
    return sorted(offen, key=lambda o: o.text.casefold())


def doppel(grenze: int = 100) -> list[Doppel]:
    """Titel mit mehr als einer Fassung, die mit den meisten Fassungen zuerst."""
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                  WHERE (SELECT COUNT(*) FROM musik_fassung f WHERE f.titel_id = t.id) > 1
                                  ORDER BY fassungen DESC, k.sortname, t.titel LIMIT ?""", (grenze,)).fetchall()
    return [Doppel(titel=_titel(z), fassungen=fassungen(z["id"])) for z in zeilen]


def fassung_entfernen(fassung_id: str) -> str:
    """Eine schwächere Fassung aus der Sammlung nehmen (ohne Sperre); die letzte eines Titels bleibt. Liefert den Pfad."""
    with db_session() as conn:
        z = conn.execute("SELECT titel_id, pfad FROM musik_fassung WHERE id = ?", (fassung_id,)).fetchone()
        if z is None:
            raise MusikFehler("Fassung nicht gefunden", 404)
        if conn.execute("SELECT COUNT(*) FROM musik_fassung WHERE titel_id = ?", (z["titel_id"],)).fetchone()[0] < 2:
            raise MusikFehler("Die letzte Fassung eines Titels bleibt; zum Entfernen den Titel löschen", 409)
        conn.execute("DELETE FROM musik_fassung WHERE id = ?", (fassung_id,))
    return z["pfad"]


def fassungen(titel_id: str) -> list[Fassung]:
    """Alle Fassungen eines Titels, beste zuerst."""
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT id, format, verlustfrei, bits, rate, kbit, groesse, dauer_s, pfad, zusatz FROM musik_fassung
                                  WHERE titel_id = ? ORDER BY {BESTE_ZUERST}""", (titel_id,)).fetchall()
    return [Fassung(**{**dict(z), "verlustfrei": bool(z["verlustfrei"])}) for z in zeilen]


def fassung(fassung_id: str) -> Fassung:
    with db_session() as conn:
        z = conn.execute("SELECT id, format, verlustfrei, bits, rate, kbit, groesse, dauer_s, pfad, zusatz FROM musik_fassung WHERE id = ?",
                         (fassung_id,)).fetchone()
    if z is None:
        raise MusikFehler("Fassung nicht gefunden", 404)
    return Fassung(**{**dict(z), "verlustfrei": bool(z["verlustfrei"])})


# ----- Ändern ----------------------------------------------------------------------------------------------------------

def albumkuenstler_richten(conn: sqlite3.Connection) -> int:
    """Ein Künstler ohne eigenen Titel trägt kein Album (Nutzer 18.12.2026, "alle mit 0 titel kann an künstlern gelöscht
    werden"): solche Albumkünstler stammen aus Ordnernamen ("005 Elton John") oder Albumangaben ("V.A.", "Argy, TMB").
    Das Album geht an den Künstler seiner Titel; haben sie mehrere, ist es ein Sampler. Liefert, wie viele Alben wechselten.
    Läuft über den fertigen Bestand (Start, Annehmen von Vorschlägen), nicht je übernommener Datei: dort hätte ein Album
    beim ersten Titel erst einen Künstler und würde beim nächsten zerrissen."""
    zahl = 0
    # ein Platzhalter als Albumkünstler ("<Unbekannt>") nennt keinen: Sampler
    for album_id, name in conn.execute("""SELECT a.id, k.name FROM musik_album a JOIN musik_kuenstler k ON k.id = a.kuenstler_id""").fetchall():
        if kein_kuenstler(name):
            conn.execute("UPDATE musik_album SET kuenstler_id = NULL WHERE id = ?", (album_id,))
            zahl += 1
    for (album_id,) in conn.execute("""SELECT a.id FROM musik_album a WHERE a.kuenstler_id IS NOT NULL
                                       AND NOT EXISTS (SELECT 1 FROM musik_titel t WHERE t.kuenstler_id = a.kuenstler_id)""").fetchall():
        kuenstler = [z[0] for z in conn.execute("""SELECT DISTINCT t.kuenstler_id FROM musik_albumplatz p
                                                   JOIN musik_titel t ON t.id = p.titel_id WHERE p.album_id = ?""", (album_id,))]
        if not kuenstler:
            continue
        conn.execute("UPDATE musik_album SET kuenstler_id = ? WHERE id = ?", (kuenstler[0] if len(kuenstler) == 1 else None, album_id))
        zahl += 1
    return zahl


def alben_richten() -> int:
    """Beim Start: Alben von Künstlern ohne Titel richten (albumkuenstler_richten) und aufräumen."""
    with db_session() as conn:
        zahl = albumkuenstler_richten(conn)
        if zahl:
            alben_vereinen(conn)
            aufraeumen(conn)
    return zahl


#: Name des Sammelalbums (Nutzer 18.12.2026)
SAMMELALBUM = "Mixed"
#: Künstler mit eigenem Album: eines gehört ihm, oder einer seiner Titel steht auf einem anderen als dem Sammelalbum
_HAT_ALBUM = """(EXISTS (SELECT 1 FROM musik_album a WHERE a.kuenstler_id = t.kuenstler_id AND a.sammel = 0)
    OR EXISTS (SELECT 1 FROM musik_titel u JOIN musik_albumplatz p ON p.titel_id = u.id JOIN musik_album a ON a.id = p.album_id
               WHERE u.kuenstler_id = t.kuenstler_id AND a.sammel = 0))"""


def sammelalbum_richten(conn: sqlite3.Connection, kuenstler_ids: Optional[list[str]] = None) -> int:
    """Titel von Künstlern ohne eigenes Album stehen im Sammelalbum "Mixed", alle anderen nicht (bekommt ein Künstler ein
    Album, verlassen seine Titel es). Mit `kuenstler_ids` nur für diese Künstler. Liefert, wie viele Plätze sich änderten."""
    nur = f"AND t.kuenstler_id IN ({','.join('?' * len(kuenstler_ids))})" if kuenstler_ids else ""
    werte = tuple(kuenstler_ids or ())
    zeile = conn.execute("SELECT id FROM musik_album WHERE sammel = 1").fetchone()
    aid = zeile[0] if zeile else None
    weg = conn.execute(f"""DELETE FROM musik_albumplatz WHERE album_id = ? AND titel_id IN
                           (SELECT t.id FROM musik_titel t WHERE {_HAT_ALBUM} {nur})""", (aid, *werte)).rowcount if aid else 0
    rein = [z[0] for z in conn.execute(f"""SELECT t.id FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
        WHERE NOT {_HAT_ALBUM} {nur} AND NOT EXISTS (SELECT 1 FROM musik_albumplatz p WHERE p.titel_id = t.id)
        ORDER BY k.sortname, t.titel COLLATE NOCASE""", werte)]
    if rein and aid is None:
        aid = _neu()
        conn.execute("INSERT INTO musik_album (id, titel, schluessel, kuenstler_id, schreibweise, sammel) VALUES (?, ?, ?, NULL, '', 1)",
                     (aid, SAMMELALBUM, schluessel(SAMMELALBUM)))
    if rein:
        start = conn.execute("SELECT COALESCE(MAX(nummer), 0) FROM musik_albumplatz WHERE album_id = ?", (aid,)).fetchone()[0]
        conn.executemany("INSERT OR IGNORE INTO musik_albumplatz (album_id, titel_id, scheibe, nummer) VALUES (?, ?, 1, ?)",
                         [(aid, tid, start + i + 1) for i, tid in enumerate(rein)])
    return weg + len(rein)


def scheinalben_aufloesen(conn: sqlite3.Connection) -> int:
    """Alben, deren Name ein Ordnername mit Unterstrich ist ("_Einzeltitel"), lösen sich auf; ihre Titel bleiben und kommen,
    wenn ihr Künstler sonst kein Album hat, ins Sammelalbum. Nur auf ausdrücklichen Wunsch (Nutzer 18.12.2026: "ja ändern")."""
    zahl = conn.execute("DELETE FROM musik_albumplatz WHERE album_id IN (SELECT id FROM musik_album WHERE sammel = 0 AND substr(titel, 1, 1) = '_')").rowcount
    aufraeumen(conn)
    return zahl


def aufraeumen(conn: sqlite3.Connection) -> None:
    """Alben richten (Künstler ohne Titel tragen keine, gleichnamige werden eins), Sammelalbum richten, dann verschwinden
    Alben ohne Titel und Künstler ohne Titel, Alben und Schreibweisen von Hand."""
    if albumkuenstler_richten(conn):
        alben_vereinen(conn)
    # erst leere Alben weg (ein geleertes Scheinalbum zählt nicht als Album), dann das Sammelalbum, das sich dabei leeren kann
    conn.execute("DELETE FROM musik_album WHERE id NOT IN (SELECT album_id FROM musik_albumplatz)")
    sammelalbum_richten(conn)
    conn.execute("DELETE FROM musik_album WHERE id NOT IN (SELECT album_id FROM musik_albumplatz)")
    conn.execute("""DELETE FROM musik_kuenstler WHERE id NOT IN (SELECT kuenstler_id FROM musik_titel)
                    AND id NOT IN (SELECT kuenstler_id FROM musik_album WHERE kuenstler_id IS NOT NULL)
                    AND id NOT IN (SELECT kuenstler_id FROM musik_schreibweise WHERE herkunft = 'hand')""")


def alben_vereinen(conn: sqlite3.Connection) -> int:
    """Gleichnamige Alben desselben Künstlers werden eins (nach dem Zusammenführen von Künstlern oder dem Bearbeiten eines
    Albums): das mit Cover, sonst das älteste bleibt, Titelplätze und ein fehlendes Cover wandern dorthin. Sampler (ohne
    Albumkünstler) gelten untereinander als derselbe Künstler, wie bei der Übernahme (album_fuer); das Sammelalbum der
    Einzeltitel bleibt außen vor. Liefert, wie viele aufgingen."""
    weg = 0
    for gruppe in conn.execute("""SELECT kuenstler_id, schluessel FROM musik_album WHERE sammel = 0
                                  GROUP BY kuenstler_id, schluessel HAVING COUNT(*) > 1""").fetchall():
        ids = [z[0] for z in conn.execute(
            """SELECT a.id FROM musik_album a WHERE a.kuenstler_id IS ? AND a.schluessel = ? AND a.sammel = 0
               ORDER BY EXISTS (SELECT 1 FROM musik_albumbild b WHERE b.album_id = a.id) DESC, a.angelegt, a.id""", tuple(gruppe))]
        ziel = ids[0]
        for von in ids[1:]:
            conn.execute("""INSERT OR IGNORE INTO musik_albumplatz (album_id, titel_id, scheibe, nummer)
                            SELECT ?, titel_id, scheibe, nummer FROM musik_albumplatz WHERE album_id = ?""", (ziel, von))
            conn.execute("UPDATE OR IGNORE musik_albumbild SET album_id = ? WHERE album_id = ?", (ziel, von))
            conn.execute("""UPDATE musik_album SET jahr = COALESCE(jahr, (SELECT jahr FROM musik_album WHERE id = ?))
                            WHERE id = ?""", (von, ziel))
            conn.execute("DELETE FROM musik_album WHERE id = ?", (von,))
            weg += 1
    return weg


def titel_vereinen(conn: sqlite3.Connection, von: str, nach: str) -> None:
    """Titel `von` geht in `nach` auf: Fassungen, Albumplätze, Listen und Zählungen wandern mit, `von` verschwindet."""
    a = conn.execute("SELECT favorit, gespielt, zuletzt_gespielt, gaeste FROM musik_titel WHERE id = ?", (von,)).fetchone()
    conn.execute("UPDATE musik_fassung SET titel_id = ? WHERE titel_id = ?", (nach, von))
    conn.execute("""INSERT OR IGNORE INTO musik_albumplatz (album_id, titel_id, scheibe, nummer)
                    SELECT album_id, ?, scheibe, nummer FROM musik_albumplatz WHERE titel_id = ?""", (nach, von))
    conn.execute("UPDATE musik_listenplatz SET titel_id = ? WHERE titel_id = ?", (nach, von))
    conn.execute("UPDATE musik_abspiel SET titel_id = ? WHERE titel_id = ?", (nach, von))
    conn.execute("UPDATE musik_zufall SET titel_id = ? WHERE titel_id = ?", (nach, von))
    conn.execute("""UPDATE musik_titel SET favorit = MAX(favorit, ?), gespielt = gespielt + ?,
                    zuletzt_gespielt = MAX(COALESCE(zuletzt_gespielt, ''), COALESCE(?, '')),
                    gaeste = CASE WHEN gaeste = '' THEN ? ELSE gaeste END WHERE id = ?""",
                 (a["favorit"], a["gespielt"], a["zuletzt_gespielt"], a["gaeste"], nach))
    conn.execute("UPDATE musik_titel SET zuletzt_gespielt = NULL WHERE id = ? AND zuletzt_gespielt = ''", (nach,))
    conn.execute("DELETE FROM musik_titel WHERE id = ?", (von,))


def namen_reparieren() -> int:
    """Namen mit falsch gelesenen Zeichen (kodierung.reparieren) in Künstlern, Schreibweisen, Alben und Titeln richten;
    liefert, wie viele Einträge sich geändert haben. Wird eine Schreibweise dabei zu einer schon bekannten, gehen ihre
    Titel und Alben zu deren Künstler, so wie es eine neue Übernahme täte. Ändert nichts, wenn alles stimmt."""
    geaendert = 0
    with db_session() as conn:
        for zeile in conn.execute("SELECT schluessel, text, kuenstler_id FROM musik_schreibweise").fetchall():
            text = reparieren(zeile["text"])
            if text == zeile["text"]:
                continue
            geaendert += 1
            neu = schluessel(text)
            da = conn.execute("SELECT kuenstler_id FROM musik_schreibweise WHERE schluessel = ?", (neu,)).fetchone()
            if da and neu != zeile["schluessel"]:
                conn.execute("UPDATE musik_titel SET schreibweise = ?, kuenstler_id = ? WHERE schreibweise = ?",
                             (neu, da[0], zeile["schluessel"]))
                conn.execute("UPDATE musik_album SET schreibweise = ?, kuenstler_id = ? WHERE schreibweise = ?",
                             (neu, da[0], zeile["schluessel"]))
                conn.execute("DELETE FROM musik_schreibweise WHERE schluessel = ?", (zeile["schluessel"],))
            else:
                conn.execute("UPDATE musik_schreibweise SET schluessel = ?, text = ? WHERE schluessel = ?", (neu, text, zeile["schluessel"]))
                conn.execute("UPDATE musik_titel SET schreibweise = ? WHERE schreibweise = ?", (neu, zeile["schluessel"]))
                conn.execute("UPDATE musik_album SET schreibweise = ? WHERE schreibweise = ?", (neu, zeile["schluessel"]))
        for k in conn.execute("SELECT id, name FROM musik_kuenstler").fetchall():
            if (name := reparieren(k["name"])) != k["name"]:
                geaendert += 1
                conn.execute("UPDATE musik_kuenstler SET name = ?, sortname = ? WHERE id = ?", (name, sortname(name), k["id"]))
        for a in conn.execute("SELECT id, titel FROM musik_album").fetchall():
            if (titel := reparieren(a["titel"])) != a["titel"]:
                geaendert += 1
                conn.execute("UPDATE musik_album SET titel = ?, schluessel = ? WHERE id = ?", (titel, schluessel(titel), a["id"]))
        for t in conn.execute("SELECT id, titel FROM musik_titel").fetchall():
            if (titel := reparieren(t["titel"])) != t["titel"]:
                geaendert += 1
                conn.execute("UPDATE musik_titel SET titel = ?, schluessel = ? WHERE id = ?", (titel, titelschluessel(titel), t["id"]))
        if geaendert:
            aufraeumen(conn)
    return geaendert


def zuordnen(text: str, kuenstler_id: Optional[str]) -> KuenstlerSeite:
    """Eine Schreibweise von Hand einem Künstler geben (ohne Künstler: einem neuen, der so heißt). Alle Titel und Alben,
    die unter ihr kamen, ziehen mit; gleichnamige Alben werden eins. Gilt für alles, was künftig so geschrieben kommt."""
    sch = schluessel(text)
    if not sch:
        raise MusikFehler("Die Schreibweise ist leer", 422)
    with db_session() as conn:
        da = conn.execute("SELECT text, kuenstler_id FROM musik_schreibweise WHERE schluessel = ?", (sch,)).fetchone()
        text = da["text"] if da else text.strip()
        if kuenstler_id is None:
            kuenstler_id = _neu()
            conn.execute("INSERT INTO musik_kuenstler (id, name, sortname) VALUES (?, ?, ?)", (kuenstler_id, text, sortname(text)))
        elif conn.execute("SELECT 1 FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone() is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        conn.execute("""INSERT INTO musik_schreibweise (schluessel, text, kuenstler_id, herkunft) VALUES (?, ?, ?, 'hand')
                        ON CONFLICT(schluessel) DO UPDATE SET kuenstler_id = excluded.kuenstler_id, herkunft = 'hand'""",
                     (sch, text, kuenstler_id))
        conn.execute("UPDATE musik_titel SET kuenstler_id = ? WHERE schreibweise = ?", (kuenstler_id, sch))
        for a in conn.execute("SELECT id, schluessel FROM musik_album WHERE schreibweise = ? AND kuenstler_id IS NOT ?",
                              (sch, kuenstler_id)).fetchall():
            ziel = conn.execute("SELECT id FROM musik_album WHERE kuenstler_id = ? AND schluessel = ? AND id <> ?",
                                (kuenstler_id, a["schluessel"], a["id"])).fetchone()
            if ziel:
                conn.execute("UPDATE OR IGNORE musik_albumplatz SET album_id = ? WHERE album_id = ?", (ziel[0], a["id"]))
                conn.execute("DELETE FROM musik_album WHERE id = ?", (a["id"],))
            else:
                conn.execute("UPDATE musik_album SET kuenstler_id = ? WHERE id = ?", (kuenstler_id, a["id"]))
        if da and da["kuenstler_id"] != kuenstler_id:
            conn.execute("""DELETE FROM musik_kuenstler WHERE id = ? AND id NOT IN (SELECT kuenstler_id FROM musik_schreibweise)""",
                         (da["kuenstler_id"],))
        aufraeumen(conn)
    return kuenstler_seite(kuenstler_id)


# ----- Künstler mit Gästen, Titeln und Beiwerk im Namen (Nutzer 18.12.2026: "macht aus einem künstler duzende"); die Deutung
# selbst steht in deutung.py -----------------------------------------------------------------------------------------------

def hauptkuenstler(conn: sqlite3.Connection, name: str, albumkuenstler: str = "", titel: str = "") -> str:
    """Der Künstler einer neuen Übernahme nach deutung.deuten; ein Name, der so bleibt, kommt unverändert zurück."""
    d = deutung.deuten(name, [titel] if titel else [], [albumkuenstler], deutung.Anker(conn))
    return d.kuenstler if d else name


def zusammenfuehrungen() -> list[Zusammenfuehrung]:
    """Künstler, deren Name nach deutung.deuten ein anderer ist (fremder Inhalt, Titel oder Beiwerk). Der Grund nennt die Schicht."""
    with db_session() as conn:
        kuenstler = conn.execute("""SELECT k.id, k.name, (SELECT COUNT(*) FROM musik_titel t WHERE t.kuenstler_id = k.id) AS zahl
                                    FROM musik_kuenstler k ORDER BY k.sortname""").fetchall()
        anker = deutung.Anker(conn)
        titel: dict[str, list[str]] = {}
        for kid, t in conn.execute("SELECT kuenstler_id, titel FROM musik_titel"):
            titel.setdefault(kid, []).append(t)
        albumkuenstler: dict[str, list[str]] = {}
        for kid, name in conn.execute("""SELECT DISTINCT t.kuenstler_id, k.name FROM musik_titel t
                JOIN musik_albumplatz p ON p.titel_id = t.id JOIN musik_album a ON a.id = p.album_id
                JOIN musik_kuenstler k ON k.id = a.kuenstler_id WHERE a.sammel = 0"""):
            albumkuenstler.setdefault(kid, []).append(name)
    haeufig = Counter(schluessel(v) for k in kuenstler if k["zahl"] and (v := deutung.erster_teil(k["name"])))
    liste: list[Zusammenfuehrung] = []
    for k in kuenstler:
        if not k["zahl"] or (d := deutung.deuten(k["name"], titel.get(k["id"], []), albumkuenstler.get(k["id"], []), anker, haeufig)) is None:
            continue
        ziel = anker.finden(d.kuenstler)
        if ziel is not None and ziel[0] == k["id"]:
            continue
        liste.append(Zusammenfuehrung(kuenstler_id=k["id"], name=k["name"], ziel=ziel[1] if ziel else d.kuenstler,
                                      ziel_id=ziel[0] if ziel else None, titelzahl=k["zahl"], titel=d.titel,
                                      grund=d.grund))
    return liste


def _verschmelzen(conn: sqlite3.Connection, von: str, ziel: str, titel_neu: str = "") -> None:
    """Künstler `von` geht in `ziel` auf: Titel, Alben, Bild und Schreibweisen wandern, gleiche Titel werden eins (wie bei
    der Übernahme). `titel_neu` ersetzt Platzhaltertitel ("Unknown"), deren Name im Künstlernamen stand."""
    if von == ziel:
        raise MusikFehler("Ein Künstler kann nicht in sich selbst aufgehen", 422)
    for t in conn.execute("SELECT id, titel, dauer_s FROM musik_titel WHERE kuenstler_id = ?", (von,)).fetchall():
        conn.execute("UPDATE musik_titel SET kuenstler_id = ? WHERE id = ?", (ziel, t["id"]))
        if titel_neu and deutung.platzhalter(t["titel"]):
            conn.execute("UPDATE musik_titel SET titel = ?, schluessel = ? WHERE id = ?", (titel_neu, titelschluessel(titel_neu), t["id"]))
            t = {**dict(t), "titel": titel_neu}
        for (anderer, dauer) in conn.execute("SELECT id, dauer_s FROM musik_titel WHERE kuenstler_id = ? AND schluessel = ? AND id <> ?",
                                             (ziel, titelschluessel(t["titel"]), t["id"])).fetchall():
            if not dauer or not t["dauer_s"] or abs(dauer - t["dauer_s"]) <= DAUER_SPIEL_S:
                titel_vereinen(conn, t["id"], anderer)
                break
    conn.execute("UPDATE musik_schreibweise SET kuenstler_id = ?, herkunft = 'hand' WHERE kuenstler_id = ?", (ziel, von))
    for a in conn.execute("SELECT id, schluessel FROM musik_album WHERE kuenstler_id = ?", (von,)).fetchall():
        da = conn.execute("SELECT id FROM musik_album WHERE kuenstler_id = ? AND schluessel = ?", (ziel, a["schluessel"])).fetchone()
        if da:
            conn.execute("UPDATE OR IGNORE musik_albumplatz SET album_id = ? WHERE album_id = ?", (da[0], a["id"]))
            conn.execute("DELETE FROM musik_album WHERE id = ?", (a["id"],))
        else:
            conn.execute("UPDATE musik_album SET kuenstler_id = ? WHERE id = ?", (ziel, a["id"]))
    conn.execute("UPDATE OR IGNORE musik_kuenstlerbild SET kuenstler_id = ? WHERE kuenstler_id = ?", (ziel, von))
    conn.execute("DELETE FROM musik_kuenstlerfolge WHERE kuenstler_id = ?", (von,))
    conn.execute("DELETE FROM musik_kuenstler WHERE id = ?", (von,))


def zusammenfuehren(kuenstler_ids: list[str]) -> int:
    """Die gewählten Zusammenführungen ausführen: Titel und Alben gehen zum Hauptkünstler (der Rest des Namens fällt weg),
    die Schreibweise zeigt künftig auf ihn. Liefert die Anzahl."""
    gewaehlt = [z for z in zusammenfuehrungen() if z.kuenstler_id in set(kuenstler_ids)]
    with db_session() as conn:
        for z in gewaehlt:
            ziel = z.ziel_id or kuenstler_fuer(conn, z.ziel)[0]
            _verschmelzen(conn, z.kuenstler_id, ziel, z.titel)
        if gewaehlt:
            aufraeumen(conn)
    return len(gewaehlt)


def umbenennen_vorschau(kuenstler_id: str, name: str) -> Umbenennung:
    """Was ein neuer Name bewirkt: nur umbenennen oder mit einem vorhandenen Künstler zusammenführen (Folgenvorschau)."""
    name = name.strip()
    with db_session() as conn:
        k = conn.execute("SELECT name FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone()
        if k is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        if not name:
            raise MusikFehler("Name fehlt", 422)
        ziel = conn.execute("""SELECT k.id, k.name, (SELECT COUNT(*) FROM musik_titel t WHERE t.kuenstler_id = k.id) FROM musik_schreibweise s
                               JOIN musik_kuenstler k ON k.id = s.kuenstler_id WHERE s.schluessel = ? AND k.id <> ?""",
                            (schluessel(name), kuenstler_id)).fetchone()
        eigene = conn.execute("SELECT COUNT(*) FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,)).fetchone()[0]
    return Umbenennung(alt=k["name"], neu=ziel[1] if ziel else name, ziel_id=ziel[0] if ziel else None,
                       ziel_titel=ziel[2] if ziel else 0, titelzahl=eigene)


def umbenennen(kuenstler_id: str, name: str) -> Umbenennung:
    """Künstler umbenennen (Nutzer 18.12.2026: "baue bitte bearbeitung ein, es gibt künstler 04 nicht"); trägt schon ein
    anderer diesen Namen, gehen beide zusammen. Der neue Name gilt als von Hand und wird nie mehr umgedeutet."""
    v = umbenennen_vorschau(kuenstler_id, name)
    with db_session() as conn:
        if v.ziel_id:
            _verschmelzen(conn, kuenstler_id, v.ziel_id)
        else:
            conn.execute("UPDATE musik_kuenstler SET name = ?, sortname = ? WHERE id = ?", (v.neu, sortname(v.neu), kuenstler_id))
            conn.execute("UPDATE musik_schreibweise SET herkunft = 'hand' WHERE kuenstler_id = ?", (kuenstler_id,))
            conn.execute("""INSERT INTO musik_schreibweise (schluessel, text, kuenstler_id, herkunft) VALUES (?, ?, ?, 'hand')
                            ON CONFLICT (schluessel) DO UPDATE SET kuenstler_id = excluded.kuenstler_id, herkunft = 'hand'""",
                         (schluessel(v.neu), v.neu, kuenstler_id))
        aufraeumen(conn)
    return v


def titel_entfernen(titel_id: str) -> list[str]:
    """Titel aus der Sammlung nehmen; liefert die Pfade seiner Fassungen, die danach in den Papierkorb der Ablage gehen.
    Gesperrt wird dabei nicht mehr (Nutzer 17.12.2026); frühere Sperren gelten weiter, bis man sie zurücknimmt."""
    with db_session() as conn:
        t = conn.execute("""SELECT t.titel, k.name FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                            WHERE t.id = ?""", (titel_id,)).fetchone()
        if t is None:
            raise MusikFehler("Titel nicht gefunden", 404)
        fass = conn.execute("SELECT pfad FROM musik_fassung WHERE titel_id = ?", (titel_id,)).fetchall()
        conn.execute("DELETE FROM musik_titel WHERE id = ?", (titel_id,))
        aufraeumen(conn)
    return [f["pfad"] for f in fass]


def kuenstler_loeschvorschau(kuenstler_id: str) -> KuenstlerLoeschung:
    """Was "Alles von diesem Künstler löschen" träfe (RAD-197, Nutzer 21.12.2026: "alles von einem künstler zu löschen"):
    seine eigenen Titel mit allen Fassungen und Pfaden, Alben, die dabei leer werden oder Titel verlieren, und Listen.
    Titel, in denen er nur Gast ist (feat.), gehören dem anderen Künstler und bleiben."""
    with db_session() as conn:
        k = conn.execute("SELECT name FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone()
        if k is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        titel = conn.execute("""SELECT id, titel, favorit FROM musik_titel WHERE kuenstler_id = ?
                                ORDER BY titel COLLATE NOCASE, id""", (kuenstler_id,)).fetchall()
        dateien: dict[str, list[LoeschDatei]] = {}
        for z in conn.execute("""SELECT f.titel_id, f.pfad, f.format, f.groesse FROM musik_fassung f
                                 JOIN musik_titel t ON t.id = f.titel_id WHERE t.kuenstler_id = ? ORDER BY f.pfad""", (kuenstler_id,)):
            dateien.setdefault(z["titel_id"], []).append(LoeschDatei(pfad=z["pfad"], format=z["format"], groesse=z["groesse"]))
        alben: dict[str, list[str]] = {}
        for z in conn.execute("""SELECT p.titel_id, a.titel FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id
                                 JOIN musik_titel t ON t.id = p.titel_id WHERE t.kuenstler_id = ? ORDER BY a.titel COLLATE NOCASE""",
                              (kuenstler_id,)):
            alben.setdefault(z["titel_id"], []).append(z["titel"])
        betroffen = """SELECT a.titel, EXISTS (SELECT 1 FROM musik_albumplatz q JOIN musik_titel u ON u.id = q.titel_id
                                                 WHERE q.album_id = a.id AND u.kuenstler_id <> ?) AS andere
                       FROM musik_album a WHERE EXISTS (SELECT 1 FROM musik_albumplatz p JOIN musik_titel t ON t.id = p.titel_id
                                                        WHERE p.album_id = a.id AND t.kuenstler_id = ?)
                       ORDER BY a.titel COLLATE NOCASE"""
        album_folgen = conn.execute(betroffen, (kuenstler_id, kuenstler_id)).fetchall()
        listen = [z[0] for z in conn.execute("""SELECT DISTINCT l.name FROM musik_liste l JOIN musik_listenplatz p ON p.liste_id = l.id
                                               JOIN musik_titel t ON t.id = p.titel_id WHERE t.kuenstler_id = ?
                                               ORDER BY l.name COLLATE NOCASE""", (kuenstler_id,))]
    eintraege = [LoeschTitel(id=t["id"], titel=t["titel"], alben=alben.get(t["id"], []), dateien=dateien.get(t["id"], [])) for t in titel]
    alle = [d for e in eintraege for d in e.dateien]
    return KuenstlerLoeschung(kuenstler_id=kuenstler_id, name=k["name"], titel=eintraege, dateizahl=len(alle),
                              groesse=sum(d.groesse for d in alle),
                              alben_weg=[a["titel"] for a in album_folgen if not a["andere"]],
                              alben_kuerzer=[a["titel"] for a in album_folgen if a["andere"]],
                              listen=listen, favoriten=sum(1 for t in titel if t["favorit"]))


def kuenstler_entfernen(kuenstler_id: str, titel_ids: list[str]) -> list[str]:
    """Nimmt alle Titel des Künstlers aus der Sammlung und dann ihn selbst (mit seinen Schreibweisen, auch von Hand);
    liefert die Pfade aller Fassungen, die danach in den Papierkorb der Ablage gehen. `titel_ids` sind die Titel, die die
    bestätigte Vorschau zeigte: hat sich der Bestand seither geändert, geschieht nichts, damit nie mehr verschwindet,
    als der Nutzer gesehen hat. Gesperrt wird nicht (wie beim einzelnen Titel, Nutzer 17.12.2026)."""
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone() is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        jetzt = {z[0] for z in conn.execute("SELECT id FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,))}
        if jetzt != set(titel_ids):
            raise MusikFehler("Seit der Vorschau haben sich die Titel des Künstlers geändert; bitte die Vorschau neu ansehen", 409)
        pfade = [z[0] for z in conn.execute("""SELECT f.pfad FROM musik_fassung f JOIN musik_titel t ON t.id = f.titel_id
                                               WHERE t.kuenstler_id = ? ORDER BY f.pfad""", (kuenstler_id,))]
        conn.execute("DELETE FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,))
        conn.execute("DELETE FROM musik_schreibweise WHERE kuenstler_id = ?", (kuenstler_id,))
        aufraeumen(conn)
        conn.execute("UPDATE musik_album SET kuenstler_id = NULL WHERE kuenstler_id = ?", (kuenstler_id,))
        conn.execute("DELETE FROM musik_kuenstler WHERE id = ?", (kuenstler_id,))
    return pfade


def sperrliste() -> list[Sperre]:
    with db_session() as conn:
        zeilen = conn.execute("SELECT id, kuenstler, titel, gesperrt_am FROM musik_sperre ORDER BY gesperrt_am DESC").fetchall()
    return [Sperre(**dict(z)) for z in zeilen]


def sperre_aufheben(sperre_id: str) -> None:
    """Zurücknehmen: der Titel darf wieder in die Sammlung; seine Dateien liegen im Papierkorb der Kellerwolke."""
    with db_session() as conn:
        if conn.execute("DELETE FROM musik_sperre WHERE id = ?", (sperre_id,)).rowcount == 0:
            raise MusikFehler("Sperre nicht gefunden", 404)


def gespielt(titel_id: str) -> None:
    with db_session() as conn:
        if conn.execute("UPDATE musik_titel SET gespielt = gespielt + 1, zuletzt_gespielt = CURRENT_TIMESTAMP WHERE id = ?",
                        (titel_id,)).rowcount == 0:
            raise MusikFehler("Titel nicht gefunden", 404)
        conn.execute("INSERT INTO musik_abspiel (id, titel_id) VALUES (?, ?)", (uuid.uuid4().hex, titel_id))


def favorit(titel_id: str, an: bool) -> None:
    with db_session() as conn:
        if conn.execute("UPDATE musik_titel SET favorit = ? WHERE id = ?", (int(an), titel_id)).rowcount == 0:
            raise MusikFehler("Titel nicht gefunden", 404)


# ----- Listen ------------------------------------------------------------------------------------------------------------

def listen() -> list[Liste]:
    """Erst die magischen Listen in fester Reihenfolge, dann die eigenen nach Namen."""
    with db_session() as conn:
        magisch = [Liste(id=_VORSILBE + art, name=art, titelzahl=_magische_zahl(conn, art), magisch=art) for art in MAGISCH]
        zeilen = conn.execute("""SELECT l.id, l.name, (SELECT COUNT(*) FROM musik_listenplatz p WHERE p.liste_id = l.id) AS titelzahl
                                 FROM musik_liste l ORDER BY l.name""").fetchall()
    return magisch + [Liste(**dict(z)) for z in zeilen]


def liste_anlegen(name: str) -> Liste:
    name = name.strip()
    if not name:
        raise MusikFehler("Die Liste braucht einen Namen", 422)
    lid = _neu()
    with db_session() as conn:
        conn.execute("INSERT INTO musik_liste (id, name) VALUES (?, ?)", (lid, name))
    return Liste(id=lid, name=name, titelzahl=0)


def liste(liste_id: str) -> ListeMitTiteln:
    if art := _magisch(liste_id):
        with db_session() as conn:
            titel = [_titel(t) for t in _magische_titel(conn, art)]
        return ListeMitTiteln(id=liste_id, name=art, titelzahl=len(titel), magisch=art, titel_liste=titel)
    with db_session() as conn:
        l = conn.execute("SELECT id, name FROM musik_liste WHERE id = ?", (liste_id,)).fetchone()  # noqa: E741
        if l is None:
            raise MusikFehler("Liste nicht gefunden", 404)
        titel = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_listenplatz p JOIN musik_titel t ON t.id = p.titel_id
                                 JOIN musik_kuenstler k ON k.id = t.kuenstler_id WHERE p.liste_id = ? ORDER BY p.platz""",
                             (liste_id,)).fetchall()
    return ListeMitTiteln(id=l["id"], name=l["name"], titelzahl=len(titel), titel_liste=[_titel(t) for t in titel])


def _nicht_magisch(liste_id: str) -> None:
    if _magisch(liste_id):
        raise MusikFehler("Diese Liste füllt sich von selbst", 409)


def liste_erweitern(liste_id: str, titel_ids: list[str]) -> ListeMitTiteln:
    _nicht_magisch(liste_id)
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_liste WHERE id = ?", (liste_id,)).fetchone() is None:
            raise MusikFehler("Liste nicht gefunden", 404)
        platz = conn.execute("SELECT COALESCE(MAX(platz), 0) FROM musik_listenplatz WHERE liste_id = ?", (liste_id,)).fetchone()[0]
        for tid in titel_ids:
            if conn.execute("SELECT 1 FROM musik_titel WHERE id = ?", (tid,)).fetchone() is None:
                raise MusikFehler("Titel nicht gefunden", 404)
            platz += 1
            conn.execute("INSERT INTO musik_listenplatz (liste_id, platz, titel_id) VALUES (?, ?, ?)", (liste_id, platz, tid))
    return liste(liste_id)


def aus_liste(liste_id: str, stelle: int) -> ListeMitTiteln:
    """Nimmt den Titel an Stelle `stelle` (ab 0, in Listenfolge) aus der Liste; er bleibt in der Sammlung."""
    _nicht_magisch(liste_id)
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_liste WHERE id = ?", (liste_id,)).fetchone() is None:
            raise MusikFehler("Liste nicht gefunden", 404)
        platz = conn.execute("SELECT platz FROM musik_listenplatz WHERE liste_id = ? ORDER BY platz LIMIT 1 OFFSET ?",
                             (liste_id, stelle)).fetchone()
        if platz is None:
            raise MusikFehler("Diese Stelle gibt es in der Liste nicht", 404)
        conn.execute("DELETE FROM musik_listenplatz WHERE liste_id = ? AND platz = ?", (liste_id, platz[0]))
    return liste(liste_id)


def liste_loeschen(liste_id: str) -> None:
    """Nur die Liste; ihre Titel bleiben in der Sammlung."""
    _nicht_magisch(liste_id)
    with db_session() as conn:
        if conn.execute("DELETE FROM musik_liste WHERE id = ?", (liste_id,)).rowcount == 0:
            raise MusikFehler("Liste nicht gefunden", 404)
