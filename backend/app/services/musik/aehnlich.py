"""Ähnliches zu einem Titel oder Künstler (RAD-182, Nutzer 18.12.2026: "falls Ähnlichkeitsvorschläge greifen ... wenn die
KI das kann, Fallback ist konventionell. Ich muss aber immer wissen, was greift").

Zwei Wege hinter einer Schnittstelle, die Antwort nennt immer, welcher greift und warum:
- KI: jeder Titel hat eine Einbettung seiner Merkmale (Titel, Künstler, Gäste, Album, Jahr, Genre) vom Einbettungsmodell
  der Leitstelle, gespeichert in musik_einbettung je Modell. Ähnlich heißt nah im Raum (Kosinus).
- Konventionell: gleiches Genre, nahes Jahr, gemeinsame Gäste, derselbe Künstler; greift, solange die KI abgeschaltet,
  nicht erreichbar oder mit der Sammlung noch nicht durch ist.
Fehlende Einbettungen holt ein Lauf im Hintergrund nach (einer zugleich, in Stapeln), angestoßen von der ersten Frage.
"""
from __future__ import annotations

import asyncio
import logging
import math
from array import array
from typing import Callable, Literal, Optional

from pydantic import BaseModel, Field

from ...database import db_session
from .bestand import _TITEL_SPALTEN, MusikFehler, _titel
from .modell import Titel

log = logging.getLogger(__name__)

Weg = Literal["ki", "konventionell"]
STAPEL = 64
ANZAHL = 30

#: von betrieb.py gesetzt
leitstelle: Callable[[], object | None] = lambda: None
modell: Callable[[], str] = lambda: ""
ki_an: Callable[[], bool] = lambda: True


class Aehnliches(BaseModel):
    weg: Weg
    grund: str = Field("", description="warum der konventionelle Weg greift (leer, wenn die KI greift)")
    modell: str = ""
    gelernt: int = Field(0, description="Titel mit Einbettung")
    gesamt: int = 0
    titel: list[Titel] = Field(default_factory=list)


# --- Merkmale und Einbettungen -------------------------------------------------------------------------------------

_MERKMAL_SQL = """SELECT t.id, t.titel, t.gaeste, t.genre, k.name AS kuenstler,
        (SELECT a.titel FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id WHERE p.titel_id = t.id
          ORDER BY a.jahr IS NULL, a.jahr LIMIT 1) AS album,
        (SELECT MIN(a.jahr) FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id WHERE p.titel_id = t.id) AS jahr
    FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id"""


def merkmal(z: dict) -> str:
    """Der Text, den das Modell einbettet: alles, was den Charakter eines Titels beschreibt."""
    teile = [f"{z['titel']} von {z['kuenstler']}"]
    if z.get("gaeste"):
        teile.append(f"mit {z['gaeste']}")
    if z.get("album"):
        teile.append(f"Album {z['album']}")
    if z.get("jahr"):
        teile.append(f"Jahr {z['jahr']}")
    if z.get("genre"):
        teile.append(f"Genre {z['genre']}")
    return ". ".join(teile)


def _offen(name: str) -> list[tuple[str, str]]:
    """Titel ohne gültige Einbettung für dieses Modell (fehlt oder Merkmal geändert)."""
    with db_session() as conn:
        zeilen = [dict(z) for z in conn.execute(_MERKMAL_SQL).fetchall()]
        da = {z["titel_id"]: z["merkmal"] for z in conn.execute(
            "SELECT titel_id, merkmal FROM musik_einbettung WHERE modell = ?", (name,)).fetchall()}
    return [(z["id"], m) for z in zeilen if da.get(z["id"]) != (m := merkmal(z))]


def _zaehlen(name: str) -> tuple[int, int]:
    with db_session() as conn:
        gesamt = conn.execute("SELECT COUNT(*) FROM musik_titel").fetchone()[0]
    return gesamt - len(_offen(name)), gesamt


_lauf: Optional[asyncio.Task] = None


async def _nachholen(name: str) -> None:
    ls = leitstelle()
    from appkern.leitstelle import als_masse
    while offen := _offen(name)[:STAPEL]:
        with als_masse():
            antwort = await ls.einbetten([m for _, m in offen], modell=name, titel="RadioHub: Musik ähnlich")  # type: ignore[attr-defined]
        with db_session() as conn:
            for (titel_id, m), v in zip(offen, antwort.vektoren):
                conn.execute("""INSERT INTO musik_einbettung (titel_id, modell, merkmal, vektor) VALUES (?, ?, ?, ?)
                                ON CONFLICT(titel_id, modell) DO UPDATE SET merkmal = excluded.merkmal, vektor = excluded.vektor""",
                             (titel_id, name, m, array("f", v).tobytes()))
        _vektoren.clear()


def _anstossen(name: str) -> None:
    global _lauf
    if _lauf is not None and not _lauf.done():
        return

    async def lauf() -> None:
        try:
            await _nachholen(name)
        except Exception as f:  # noqa: BLE001 - die Antwort sagt es; der nächste Abruf versucht es wieder
            log.info("radio.musik: Einbettungen nicht geholt (%s)", f)
            global _fehler
            _fehler = str(getattr(f, "meldung", "") or f)

    global _fehler
    _fehler = ""
    _lauf = asyncio.get_running_loop().create_task(lauf())


_fehler = ""
_vektoren: dict[str, dict[str, list[float]]] = {}


def _alle(name: str) -> dict[str, list[float]]:
    """Normierte Vektoren aller Titel dieses Modells (im Speicher, bis neue dazukommen)."""
    if name not in _vektoren:
        with db_session() as conn:
            roh = conn.execute("SELECT titel_id, vektor FROM musik_einbettung WHERE modell = ?", (name,)).fetchall()
        aus: dict[str, list[float]] = {}
        for z in roh:
            v = array("f")
            v.frombytes(z["vektor"])
            laenge = math.sqrt(sum(x * x for x in v)) or 1.0
            aus[z["titel_id"]] = [x / laenge for x in v]
        _vektoren[name] = aus
    return _vektoren[name]


def _mitte(vs: list[list[float]]) -> list[float]:
    m = [sum(s) / len(vs) for s in zip(*vs)]
    laenge = math.sqrt(sum(x * x for x in m)) or 1.0
    return [x / laenge for x in m]


# --- Antwort -------------------------------------------------------------------------------------------------------

def _titel_liste(ids: list[str]) -> list[Titel]:
    if not ids:
        return []
    with db_session() as conn:
        zeilen = conn.execute(f"""SELECT {_TITEL_SPALTEN} FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                  WHERE t.id IN ({",".join("?" * len(ids))})""", ids).fetchall()
    nach = {z["id"]: _titel(z) for z in zeilen}
    return [nach[i] for i in ids if i in nach]


def _bezug(titel_id: Optional[str], kuenstler_id: Optional[str]) -> tuple[list[str], set[str]]:
    """Titel, von denen aus gesucht wird, und Titel, die nicht vorgeschlagen werden (der Bezug selbst, gleich Benanntes)."""
    with db_session() as conn:
        if titel_id:
            z = conn.execute("SELECT kuenstler_id, schluessel FROM musik_titel WHERE id = ?", (titel_id,)).fetchone()
            if z is None:
                raise MusikFehler("Titel nicht gefunden", 404)
            weg = {r["id"] for r in conn.execute("SELECT id FROM musik_titel WHERE kuenstler_id = ? AND schluessel = ?",
                                                 (z["kuenstler_id"], z["schluessel"]))}
            return [titel_id], weg | {titel_id}
        ids = [r["id"] for r in conn.execute("SELECT id FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,))]
        if not ids:
            raise MusikFehler("Künstler nicht gefunden", 404)
        return ids, set(ids)


def _konventionell(bezug: list[str], ohne: set[str]) -> list[str]:
    with db_session() as conn:
        alle = {z["id"]: dict(z) for z in conn.execute(_MERKMAL_SQL.replace("t.genre,", "t.genre, t.kuenstler_id, t.gespielt,"))}
    b = [alle[i] for i in bezug if i in alle]
    genres = {x["genre"].lower() for x in b if x["genre"]}
    jahre = [x["jahr"] for x in b if x["jahr"]]
    jahr = sum(jahre) / len(jahre) if jahre else None
    namen = {n.strip().lower() for x in b for n in (x["kuenstler"] + "," + x["gaeste"]).split(",") if n.strip()}
    kuenstler = {x["kuenstler_id"] for x in b}

    def wert(x: dict) -> float:
        w = 3.0 if x["genre"] and x["genre"].lower() in genres else 0.0
        if jahr and x["jahr"]:
            w += max(0.0, 2.0 - abs(x["jahr"] - jahr) / 5)
        andere = {n.strip().lower() for n in (x["kuenstler"] + "," + x["gaeste"]).split(",") if n.strip()}
        w += 2.0 if namen & andere else 0.0
        w += 1.0 if x["kuenstler_id"] in kuenstler else 0.0
        return w + min(x["gespielt"], 50) / 500

    kandidaten = sorted((x for i, x in alle.items() if i not in ohne), key=wert, reverse=True)
    return [x["id"] for x in kandidaten[:ANZAHL] if wert(x) >= 1.0]


def aehnliches(titel_id: Optional[str] = None, kuenstler_id: Optional[str] = None) -> Aehnliches:
    if not titel_id and not kuenstler_id:
        raise MusikFehler("Titel oder Künstler fehlt", 422)
    bezug, ohne = _bezug(titel_id, kuenstler_id)
    name = modell().strip()
    grund = ""
    gelernt = gesamt = 0
    if not ki_an():
        grund = "abgeschaltet"
    elif leitstelle() is None or not name:
        grund = "ohne_leitstelle"
    else:
        gelernt, gesamt = _zaehlen(name)
        if gelernt < gesamt:
            _anstossen(name)
        vs = _alle(name)
        quelle = [vs[i] for i in bezug if i in vs]
        if _fehler and not quelle:
            grund = "fehler"
        elif not quelle or gelernt < gesamt * 0.9:
            grund = "lernt"
        else:
            mitte = _mitte(quelle)
            nah = sorted(((sum(a * b for a, b in zip(mitte, v)), i) for i, v in vs.items() if i not in ohne), reverse=True)
            return Aehnliches(weg="ki", modell=name, gelernt=gelernt, gesamt=gesamt,
                              titel=_titel_liste([i for _, i in nah[:ANZAHL]]))
    return Aehnliches(weg="konventionell", grund=grund, modell=name, gelernt=gelernt, gesamt=gesamt,
                      titel=_titel_liste(_konventionell(bezug, ohne)))
