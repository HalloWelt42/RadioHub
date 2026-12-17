"""Abgleich der Albumangaben mit einem freien Musikdienst (RAD-182, 17.12.2026).

Für jedes Album eines Künstlers sucht der Auftrag das passende Album beim Musikdienst (gleicher Künstler, gleicher Name
ohne Klammerzusätze, genau gleich bevorzugt) und vergleicht, vorsichtig, weil der Dienst oft Neuauflagen führt:
- Jahr: nur ein früheres (das Original ist das älteste) oder eines, wo keins steht
- Spur und Scheibe: nur, wenn der Albumname genau passt (eine Deluxe-Ausgabe ordnet anders)
- Schreibweise eines Titels: nur, wenn sie sich bloß in Groß- und Kleinschreibung oder Satzzeichen unterscheidet und
  keine Satzzeichen verliert ("Nothing S Impossible" wird "Nothing's Impossible", "Mirror I: Birth" bleibt)
Geändert wird nichts von selbst: Unterschiede werden Vorschläge (musik_vorschlag), die man annimmt oder verwirft. Ein
verworfener Vorschlag kommt beim nächsten Abgleich nicht wieder, solange der Dienst dasselbe sagt.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Literal, Optional

import httpx
from appkern.auftraege import Art, Kontext, Phase
from pydantic import BaseModel, Field

from ...database import db_session
from . import netzbilder
from collections import Counter

from .schluessel import schluessel, titel_zerlegen, titelschluessel

log = logging.getLogger(__name__)

ART_ABGLEICH = "musik_abgleichen"
Feld = Literal["jahr", "nummer", "scheibe", "titel"]


class Aenderung(BaseModel):
    id: str
    feld: Feld
    titel_id: Optional[str] = None
    titel: str = Field("", description="Name des Titels (leer beim Jahr des Albums)")
    alt: str
    neu: str


class Albumvorschlag(BaseModel):
    album_id: str
    album: str
    kuenstler: str
    aenderungen: list[Aenderung]


class AbgleichEingabe(BaseModel):
    #: auch Alben, die schon abgeglichen wurden
    alle: bool = False


class AbgleichErgebnis(BaseModel):
    geprueft: int
    gefunden: int
    vorschlaege: int


def _vorschlagen(conn, album_id: str, titel_id: Optional[str], feld: str, alt: str, neu: str) -> bool:
    """Neuer oder geänderter Vorschlag; ein verworfener mit demselben Wert bleibt verworfen."""
    da = conn.execute("SELECT id, neu, stand FROM musik_vorschlag WHERE album_id = ? AND titel_id IS ? AND feld = ?",
                      (album_id, titel_id, feld)).fetchone()
    if da and da["neu"] == neu:
        return False
    if da:
        conn.execute("UPDATE musik_vorschlag SET alt = ?, neu = ?, stand = 'offen' WHERE id = ?", (alt, neu, da["id"]))
    else:
        conn.execute("INSERT INTO musik_vorschlag (id, album_id, titel_id, feld, alt, neu) VALUES (?, ?, ?, ?, ?, ?)",
                     (uuid.uuid4().hex, album_id, titel_id, feld, alt, neu))
    return True


def _zeichen(text: str) -> Counter[str]:
    return Counter(z for z in text if not z.isalnum() and not z.isspace())


def bessere_schreibweise(alt: str, neu: str) -> bool:
    """Gleicher Titel, nur anders geschrieben, und kein Satzzeichen von `alt` fehlt in `neu`."""
    return bool(neu) and neu != alt and titelschluessel(neu) == titelschluessel(alt) and not (_zeichen(alt) - _zeichen(neu))


def vergleichen(album_id: str, jahr: Optional[int], spuren: list[dict], genau: bool = True) -> int:
    """Albumangaben des Dienstes (Jahr, Spuren mit title, track_position, disk_number) mit dem Bestand vergleichen;
    `genau`: der Albumname passt genau (sonst keine Spurnummern). Liefert die Zahl neuer Vorschläge."""
    neu = 0
    with db_session() as conn:
        a = conn.execute("SELECT jahr FROM musik_album WHERE id = ?", (album_id,)).fetchone()
        if a is None:
            return 0
        if jahr and (not a["jahr"] or jahr < a["jahr"]):
            neu += _vorschlagen(conn, album_id, None, "jahr", str(a["jahr"] or ""), str(jahr))
        nach_schluessel = {titelschluessel(titel_zerlegen(s.get("title") or "")[0]): s for s in spuren}
        for p in conn.execute("""SELECT p.titel_id, p.scheibe, p.nummer, t.titel, t.schluessel FROM musik_albumplatz p
                                 JOIN musik_titel t ON t.id = p.titel_id WHERE p.album_id = ?""", (album_id,)).fetchall():
            s = nach_schluessel.get(p["schluessel"])
            if not s:
                continue
            nummer, scheibe = int(s.get("track_position") or 0), int(s.get("disk_number") or 1)
            if genau and nummer and nummer != p["nummer"]:
                neu += _vorschlagen(conn, album_id, p["titel_id"], "nummer", str(p["nummer"] or ""), str(nummer))
            if genau and scheibe != p["scheibe"]:
                neu += _vorschlagen(conn, album_id, p["titel_id"], "scheibe", str(p["scheibe"]), str(scheibe))
            name = titel_zerlegen(s.get("title") or "")[0]
            if bessere_schreibweise(p["titel"], name):
                neu += _vorschlagen(conn, album_id, p["titel_id"], "titel", p["titel"], name)
    return neu


def vorschlaege() -> list[Albumvorschlag]:
    with db_session() as conn:
        zeilen = conn.execute("""SELECT v.id, v.album_id, v.titel_id, v.feld, v.alt, v.neu, a.titel AS album,
                                        COALESCE(k.name, '') AS kuenstler, COALESCE(t.titel, '') AS titel
                                 FROM musik_vorschlag v JOIN musik_album a ON a.id = v.album_id
                                 LEFT JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                                 LEFT JOIN musik_titel t ON t.id = v.titel_id
                                 LEFT JOIN musik_albumplatz p ON p.album_id = v.album_id AND p.titel_id = v.titel_id
                                 WHERE v.stand = 'offen'
                                 ORDER BY k.sortname, a.titel, v.titel_id IS NOT NULL, p.scheibe, p.nummer, v.feld""").fetchall()
    alben: dict[str, Albumvorschlag] = {}
    for z in zeilen:
        a = alben.setdefault(z["album_id"], Albumvorschlag(album_id=z["album_id"], album=z["album"], kuenstler=z["kuenstler"],
                                                           aenderungen=[]))
        a.aenderungen.append(Aenderung(id=z["id"], feld=z["feld"], titel_id=z["titel_id"], titel=z["titel"], alt=z["alt"], neu=z["neu"]))
    return list(alben.values())


def annehmen(ids: list[str]) -> int:
    """Vorschläge übernehmen; liefert, wie viele es waren."""
    with db_session() as conn:
        n = 0
        for v in conn.execute(f"SELECT * FROM musik_vorschlag WHERE stand = 'offen' AND id IN ({','.join('?' * len(ids))})",
                              ids).fetchall():
            if v["feld"] == "jahr":
                conn.execute("UPDATE musik_album SET jahr = ? WHERE id = ?", (int(v["neu"]), v["album_id"]))
            elif v["feld"] in ("nummer", "scheibe"):
                conn.execute(f"UPDATE musik_albumplatz SET {v['feld']} = ? WHERE album_id = ? AND titel_id = ?",
                             (int(v["neu"]), v["album_id"], v["titel_id"]))
            else:
                conn.execute("UPDATE musik_titel SET titel = ?, schluessel = ? WHERE id = ?",
                             (v["neu"], titelschluessel(v["neu"]), v["titel_id"]))
            conn.execute("DELETE FROM musik_vorschlag WHERE id = ?", (v["id"],))
            n += 1
    return n


def verwerfen(ids: list[str]) -> int:
    with db_session() as conn:
        return conn.execute(f"UPDATE musik_vorschlag SET stand = 'verworfen' WHERE stand = 'offen' AND id IN ({','.join('?' * len(ids))})",
                            ids).rowcount


def zu_pruefen(alle: bool) -> list[tuple[str, str, str]]:
    """(id, Künstler, Album) der Alben eines Künstlers, die noch nicht abgeglichen sind (mit `alle` jedes), nach id."""
    with db_session() as conn:
        return [(z[0], z[1], z[2]) for z in conn.execute(
            f"""SELECT a.id, k.name, a.titel FROM musik_album a JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                {'' if alle else 'WHERE a.id NOT IN (SELECT album_id FROM musik_abgleich)'} ORDER BY a.id""")]


async def _abgleichen(k: Kontext) -> AbgleichErgebnis:
    e: AbgleichEingabe = k.eingabe
    z = k.zwischenstand
    gefunden, neu = int(z.get("gefunden", 0)), int(z.get("vorschlaege", 0))
    alben = [a for a in zu_pruefen(e.alle) if a[0] > str(z.get("ab", ""))]
    c = await netzbilder.client()
    for i, (album_id, name, titel) in enumerate(alben):
        await k.pruefen()
        await k.fortschritt(i / max(1, len(alben)), f"{name}: {titel}", phase="abgleichen" if i == 0 else None)
        treffer = None
        try:
            passende = [f for f in await netzbilder.dienst_alben(c, f"{name} {titel}") if netzbilder.album_passt(name, titel, f)]
            treffer = next((f for f in passende if schluessel(f.name) == schluessel(titel)), passende[0] if passende else None)
            if treffer and treffer.kennung:
                album = await netzbilder.dienst_holen(c, f"/album/{treffer.kennung}")
                spuren = (await netzbilder.dienst_holen(c, f"/album/{treffer.kennung}/tracks", limit=300)).get("data", [])
                datum = str(album.get("release_date") or "")
                jahr = int(datum[:4]) if datum[:4].isdigit() and datum[:4] != "0000" else None
                neu += await asyncio.to_thread(vergleichen, album_id, jahr, spuren, schluessel(treffer.name) == schluessel(titel))
                gefunden += 1
        except (httpx.HTTPError, ValueError) as f:
            log.info("radio.musik: Abgleich für %s nicht möglich (%s)", titel, f)
            continue
        with db_session() as conn:
            conn.execute("INSERT OR REPLACE INTO musik_abgleich (album_id, gefunden) VALUES (?, ?)", (album_id, int(bool(treffer))))
        await k.merken(ab=album_id, gefunden=gefunden, vorschlaege=neu)
        await asyncio.sleep(netzbilder.PAUSE_S * 3)
    return AbgleichErgebnis(geprueft=len(alben), gefunden=gefunden, vorschlaege=neu)


def arten() -> list[Art]:
    return [Art(name=ART_ABGLEICH, titel="Albumangaben abgleichen", arbeit=_abgleichen, eingabe=AbgleichEingabe,
                fortsetzbar=True, nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: "musik:abgleich",
                phasen=[Phase(schluessel="abgleichen", titel="Abgleichen", symbol="scale-balanced")])]
