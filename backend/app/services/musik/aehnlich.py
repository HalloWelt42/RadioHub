"""Ähnliches zu einem Titel oder Künstler (RAD-182, Nutzer 18.12.2026: "falls Ähnlichkeitsvorschläge greifen ... wenn die
KI das kann, Fallback ist konventionell. Ich muss aber immer wissen, was greift").

Die Methode wählt der Nutzer (zweite Tastenzeile der Ansicht), die Antwort nennt immer, was greift und warum:
- Merkmale (KI): jeder Titel hat eine Einbettung seiner Merkmale (Titel, Künstler, Gäste, Album, Jahr, Genre) vom
  Einbettungsmodell der Leitstelle. Ähnlich heißt nah im Raum (Kosinus).
- Liedtext (KI): derselbe Weg über die Liedtexte; nur Titel mit Text, ähnlich im Inhalt und in der Sprache.
- Verlauf: was in der Nähe gehört wurde (davor und danach, je näher, desto mehr) und was mit ihm in einer Liste steht.
- Konventionell: gleiches Genre, nahes Jahr, gemeinsame Gäste, derselbe Künstler.
Greift die gewählte Methode nicht (zu wenig gehört, kein Liedtext, noch nicht gelernt), springen die Merkmale ein und die
Antwort sagt warum (`ausweich`); greift die KI nicht, der konventionelle Weg (`grund`).
Fehlende Einbettungen holt je Raum ein Lauf im Hintergrund nach (einer zugleich, in Stapeln), angestoßen von der ersten Frage.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import Callable, Literal, Optional

import numpy as np

from pydantic import BaseModel, Field

from ...database import db_session
from .bestand import _TITEL_SPALTEN, MusikFehler, _titel
from .liedtext import zerlegen
from .modell import Titel

log = logging.getLogger("radiohub.musik.aehnlich")

Methode = Literal["merkmale", "verlauf", "liedtext"]
Weg = Literal["ki", "verlauf", "liedtext", "konventionell"]
STAPEL = 64
ANZAHL = 30
#: so oft prüft ein Lauf, ob sich Merkmale geändert haben (Bearbeiten, Zusammenführen), auch wenn keiner fehlt
NACHSEHEN_S = 600
#: nach einem Fehlschlag (Leitstelle aus, Modell fehlt) erst so spät wieder versuchen, statt bei jedem Abruf
NACH_FEHLER_S = 60
#: Verlauf: was so nah davor oder danach lief, zählt (linear weniger, je weiter weg)
FENSTER = timedelta(minutes=45)
#: Verlauf: so viel zählt ein gemeinsamer Platz in einer Liste (ein Abspielen direkt daneben zählt fast 1)
LISTE_GEWICHT = 0.5
#: Liedtext: so viele Zeichen gehen ins Modell (Strophen und Refrain, ohne Zeitmarken)
LIEDTEXT_ZEICHEN = 2000

#: von betrieb.py gesetzt
leitstelle: Callable[[], object | None] = lambda: None
modell: Callable[[], str] = lambda: ""
ki_an: Callable[[], bool] = lambda: True


class Lernstand(BaseModel):
    gelernt: int = Field(0, description="Titel mit Einbettung")
    gesamt: int = Field(0, description="Titel, die eine haben sollen")
    meldung: str = Field("", description="letzter Fehler des Lernlaufs, bis ein Stapel gelingt")


class Aehnliches(BaseModel):
    methode: Methode = "merkmale"
    weg: Weg
    ausweich: str = Field("", description="warum die gewählte Methode nicht greift (leer, wenn sie greift)")
    grund: str = Field("", description="warum der konventionelle Weg greift (leer, wenn er nicht greift)")
    modell: str = ""
    merkmale: Lernstand = Field(default_factory=Lernstand)
    liedtext: Optional[Lernstand] = None
    titel: list[Titel] = Field(default_factory=list)


# --- Texte je Raum -------------------------------------------------------------------------------------------------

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


def _merkmale(conn) -> dict[str, str]:
    return {z["id"]: merkmal(dict(z)) for z in conn.execute(_MERKMAL_SQL).fetchall()}


def liedtext_text(roh: str) -> str:
    """Der Liedtext ohne Zeitmarken und Kopfangaben, Zeilen mit " / " verbunden, gekürzt."""
    return " / ".join(z.text for z in zerlegen(roh) if z.text)[:LIEDTEXT_ZEICHEN]


def _liedtexte(conn) -> dict[str, str]:
    roh = conn.execute("SELECT titel_id, text FROM musik_liedtext WHERE herkunft != 'keiner' AND text != ''").fetchall()
    return {z["titel_id"]: t for z in roh if (t := liedtext_text(z["text"]))}


# --- Räume: Einbettungen eines Modells für eine Art Text -------------------------------------------------------------

class _Matrix:
    """Alle Einbettungen eines Raums als normierte Matrix (eine Zeile je Titel) mit der Lage jeder Kennung."""

    def __init__(self, ids: list[str], matrix: np.ndarray) -> None:
        self.ids = ids
        self.matrix = matrix
        self.stelle = {i: n for n, i in enumerate(ids)}


class Raum:
    """Einbettungen einer Art Text (Merkmale, Liedtext) in musik_einbettung, Schlüssel `vorsilbe + modell`; der Lauf holt
    fehlende und geänderte nach und räumt die weg, deren Text es nicht mehr gibt."""

    def __init__(self, art: str, vorsilbe: str, texte: Callable[[object], dict[str, str]], gesamt_sql: str) -> None:
        self.art, self.vorsilbe, self.texte, self.gesamt_sql = art, vorsilbe, texte, gesamt_sql
        self.lauf: Optional[object] = None
        self.fehler = ""
        self.zuletzt = 0.0
        self.matrix: dict[str, _Matrix] = {}

    def schluessel(self, name: str) -> str:
        return self.vorsilbe + name

    def offen(self, name: str) -> tuple[list[tuple[str, str]], list[str]]:
        """Titel ohne gültige Einbettung (fehlt oder Text geändert) und Einbettungen ohne Text mehr."""
        with db_session() as conn:
            texte = self.texte(conn)
            da = {z["titel_id"]: z["merkmal"] for z in conn.execute(
                "SELECT titel_id, merkmal FROM musik_einbettung WHERE modell = ?", (self.schluessel(name),)).fetchall()}
        return [(i, t) for i, t in texte.items() if da.get(i) != t], [i for i in da if i not in texte]

    def zaehlen(self, name: str) -> tuple[int, int]:
        """Titel mit Einbettung und alle, die eine haben sollen; billig genug für jede Frage."""
        with db_session() as conn:
            gesamt = conn.execute(self.gesamt_sql).fetchone()[0]
            da = conn.execute("""SELECT COUNT(*) FROM musik_einbettung e JOIN musik_titel t ON t.id = e.titel_id
                                 WHERE e.modell = ?""", (self.schluessel(name),)).fetchone()[0]
        return da, gesamt

    def _schreiben(self, name: str, offen: list[tuple[str, str]], vektoren: list[list[float]]) -> None:
        with db_session() as conn:
            for (titel_id, m), v in zip(offen, vektoren):
                conn.execute("""INSERT INTO musik_einbettung (titel_id, modell, merkmal, vektor) VALUES (?, ?, ?, ?)
                                ON CONFLICT(titel_id, modell) DO UPDATE SET merkmal = excluded.merkmal, vektor = excluded.vektor""",
                             (titel_id, self.schluessel(name), m, np.asarray(v, dtype=np.float32).tobytes()))

    def _wegraeumen(self, name: str, ids: list[str]) -> None:
        with db_session() as conn:
            conn.executemany("DELETE FROM musik_einbettung WHERE titel_id = ? AND modell = ?",
                             [(i, self.schluessel(name)) for i in ids])

    async def nachholen(self, name: str) -> None:
        ls = leitstelle()
        from appkern.leitstelle import als_masse
        offen, weg = await asyncio.to_thread(self.offen, name)
        if weg:
            await asyncio.to_thread(self._wegraeumen, name, weg)
            self.matrix.clear()
        gesamt = len(offen)
        log.info("Ähnliches (%s): %d Titel ohne Einbettung, lerne mit %s", self.art, gesamt, name)
        fertig = 0
        while stapel := (await asyncio.to_thread(self.offen, name))[0][:STAPEL]:
            with als_masse():
                antwort = await ls.einbetten([m for _, m in stapel], modell=name,  # type: ignore[attr-defined]
                                             titel=f"RadioHub: Musik ähnlich ({self.art})")
            self.fehler = ""
            fertig += len(stapel)
            if fertig % (STAPEL * 20) < STAPEL:
                log.info("Ähnliches (%s): %d von %d gelernt", self.art, fertig, gesamt)
            await asyncio.to_thread(self._schreiben, name, stapel, antwort.vektoren)
            self.matrix.clear()
        log.info("Ähnliches (%s): fertig, %d Titel gelernt", self.art, fertig)

    def anstossen(self, name: str, fehlt: bool, schleife: asyncio.AbstractEventLoop) -> None:
        """Lauf starten, wenn Titel fehlen oder die letzte Prüfung auf geänderte Texte länger her ist."""
        if self.lauf is not None and not self.lauf.done():  # type: ignore[attr-defined]
            return
        seit = time.monotonic() - self.zuletzt
        if self.fehler and seit < NACH_FEHLER_S:
            return
        if not fehlt and not self.fehler and seit < NACHSEHEN_S:
            return
        self.zuletzt = time.monotonic()

        async def lauf() -> None:
            try:
                await self.nachholen(name)
            except Exception as f:  # noqa: BLE001 - die Antwort nennt den Grund, der nächste Versuch kommt nach NACH_FEHLER_S
                self.fehler = str(getattr(f, "meldung", "") or f) or type(f).__name__
                log.warning("Ähnliches (%s): Einbettungen nicht geholt: %s", self.art, self.fehler)

        # der letzte Fehler bleibt sichtbar, bis ein Stapel gelingt; aehnliches() läuft in einem Arbeitsfaden, der Lauf in
        # der Ereignisschleife des Servers
        self.lauf = asyncio.run_coroutine_threadsafe(lauf(), schleife)

    def alle(self, name: str) -> _Matrix:
        """Im Speicher, bis ein Lauf neue Einbettungen schreibt."""
        if name not in self.matrix:
            with db_session() as conn:
                roh = conn.execute("SELECT titel_id, vektor FROM musik_einbettung WHERE modell = ?",
                                   (self.schluessel(name),)).fetchall()
            ids = [z["titel_id"] for z in roh]
            if roh:
                m = np.stack([np.frombuffer(z["vektor"], dtype=np.float32) for z in roh])
                m /= np.linalg.norm(m, axis=1, keepdims=True).clip(min=1e-9)
            else:
                m = np.zeros((0, 0), dtype=np.float32)
            self.matrix[name] = _Matrix(ids, m)
        return self.matrix[name]

    def naechste(self, name: str, bezug: list[str], ohne: set[str]) -> Optional[list[str]]:
        """Die nächsten Titel zur Mitte des Bezugs; None, wenn kein Bezugstitel eine Einbettung hat."""
        raum = self.alle(name)
        zeilen = [raum.stelle[i] for i in bezug if i in raum.stelle]
        if not zeilen:
            return None
        mitte = raum.matrix[zeilen].mean(axis=0)
        naehe = raum.matrix @ (mitte / max(float(np.linalg.norm(mitte)), 1e-9))
        return [raum.ids[n] for n in np.argsort(-naehe) if raum.ids[n] not in ohne][:ANZAHL]


#: der Schlüssel der Merkmale ist das Modell allein (so liegen sie seit Anfang)
MERKMALE = Raum("Merkmale", "", _merkmale, "SELECT COUNT(*) FROM musik_titel")
LIEDTEXT = Raum("Liedtext", "liedtext:", _liedtexte,
                "SELECT COUNT(*) FROM musik_liedtext WHERE herkunft != 'keiner' AND text != ''")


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


def _verlauf(bezug: list[str], ohne: set[str]) -> list[str]:
    """Was in der Nähe der Bezugstitel lief (je näher, desto mehr) und was mit ihnen in einer Liste steht."""
    plaetze = ",".join("?" * len(bezug))
    with db_session() as conn:
        zeiten = [datetime.fromisoformat(z["zeit"]) for z in conn.execute(
            f"SELECT zeit FROM musik_abspiel WHERE titel_id IN ({plaetze})", bezug)]
        wert: dict[str, float] = {}
        for t in zeiten:
            for z in conn.execute("SELECT titel_id, zeit FROM musik_abspiel WHERE zeit BETWEEN ? AND ?",
                                  ((t - FENSTER).isoformat(" "), (t + FENSTER).isoformat(" "))):
                abstand = abs((datetime.fromisoformat(z["zeit"]) - t).total_seconds())
                wert[z["titel_id"]] = wert.get(z["titel_id"], 0.0) + 1 - abstand / FENSTER.total_seconds()
        for z in conn.execute(f"""SELECT DISTINCT b.liste_id, b.titel_id FROM musik_listenplatz a
                                  JOIN musik_listenplatz b ON b.liste_id = a.liste_id WHERE a.titel_id IN ({plaetze})""", bezug):
            wert[z["titel_id"]] = wert.get(z["titel_id"], 0.0) + LISTE_GEWICHT
    return [i for i, w in sorted(wert.items(), key=lambda x: -x[1]) if i not in ohne and w > 0][:ANZAHL]


def _ki_grund(name: str) -> str:
    if not ki_an():
        return "abgeschaltet"
    if leitstelle() is None or not name:
        return "ohne_leitstelle"
    return ""


def _stand(raum: Raum, name: str, schleife: asyncio.AbstractEventLoop) -> Lernstand:
    gelernt, gesamt = raum.zaehlen(name)
    raum.anstossen(name, gelernt < gesamt, schleife)
    return Lernstand(gelernt=gelernt, gesamt=gesamt, meldung=raum.fehler)


def aehnliches(schleife: asyncio.AbstractEventLoop, titel_id: Optional[str] = None, kuenstler_id: Optional[str] = None,
               methode: Methode = "merkmale") -> Aehnliches:
    """Blockiert (Datenbank, Rechnen): im Arbeitsfaden aufrufen; `schleife` ist die des Servers für die Lernläufe."""
    if not titel_id and not kuenstler_id:
        raise MusikFehler("Titel oder Künstler fehlt", 422)
    bezug, ohne = _bezug(titel_id, kuenstler_id)
    name = modell().strip()
    ki_grund = _ki_grund(name)
    antwort = Aehnliches(methode=methode, weg="konventionell", modell=name)

    if methode == "verlauf":
        if reihe := _verlauf(bezug, ohne):
            antwort.weg, antwort.titel = "verlauf", _titel_liste(reihe)
            return antwort
        antwort.ausweich = "wenig_verlauf"
    elif methode == "liedtext":
        if ki_grund:
            antwort.ausweich = ki_grund
        else:
            antwort.liedtext = _stand(LIEDTEXT, name, schleife)
            fertig = antwort.liedtext.gelernt >= antwort.liedtext.gesamt * 0.9
            reihe = LIEDTEXT.naechste(name, bezug, ohne) if fertig else None
            if reihe:
                antwort.weg, antwort.titel = "liedtext", _titel_liste(reihe)
                return antwort
            if not fertig:
                antwort.ausweich = "liedtext_fehler" if LIEDTEXT.fehler else "liedtext_lernt"
            else:
                antwort.ausweich = "ohne_liedtext"

    # Merkmale: gewählt oder eingesprungen
    if ki_grund:
        antwort.grund = ki_grund
    else:
        antwort.merkmale = _stand(MERKMALE, name, schleife)
        reihe = MERKMALE.naechste(name, bezug, ohne)
        if MERKMALE.fehler and reihe is None:
            antwort.grund = "fehler"
        elif reihe is None or antwort.merkmale.gelernt < antwort.merkmale.gesamt * 0.9:
            antwort.grund = "lernt"
        else:
            antwort.weg, antwort.titel = "ki", _titel_liste(reihe)
            return antwort
    antwort.titel = _titel_liste(_konventionell(bezug, ohne))
    return antwort
