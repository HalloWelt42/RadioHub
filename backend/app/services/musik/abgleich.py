"""Abgleich der Albumangaben mit einem freien Musikdienst (RAD-182, 17.12.2026).

Für jedes Album eines Künstlers sucht der Auftrag das passende Album beim Musikdienst (gleicher Künstler, gleicher Name
ohne Klammerzusätze, genau gleich bevorzugt) und vergleicht, vorsichtig, weil der Dienst oft Neuauflagen führt:
- Jahr: nur ein früheres (das Original ist das älteste) oder eines, wo keins steht
- Spur und Scheibe: nur, wenn der Albumname genau passt (eine Deluxe-Ausgabe ordnet anders)
- Schreibweise eines Titels: nur, wenn sie sich bloß in Groß- und Kleinschreibung oder Satzzeichen unterscheidet und
  keine Satzzeichen verliert ("Nothing S Impossible" wird "Nothing's Impossible", "Mirror I: Birth" bleibt)
Alben mit Platzhalter statt Namen ("<Unbekannt>", "Unbekanntes Album (27.08.2018 00:52:14)", meist Sammel-CDs) sucht der
Auftrag über ihre Titelliste: je Titel die Alben, die ihn führen, zuerst im freien Musikarchiv (es kennt Sammel-CDs
vollständig, musikarchiv.py), sonst beim Dienst; das Album, das die meisten trägt (mindestens
zwei und die Hälfte der gefragten), wird als Name vorgeschlagen (Nutzer 18.12.2026: "was fehlt ist der albentitel").
Geändert wird nichts von selbst: Unterschiede werden Vorschläge (vorschlaege.py).
"""
from __future__ import annotations

import asyncio
import logging
from collections import Counter
from typing import Optional

import httpx
from appkern.auftraege import Art, Kontext, Phase
from pydantic import BaseModel

from ...database import db_session
from . import dateiname, musikarchiv, netzbilder

from .schluessel import kein_albumname, kein_kuenstler, schluessel, titel_zerlegen, titelschluessel
from .vorschlaege import vorschlagen

log = logging.getLogger(__name__)

ART_ABGLEICH = "musik_abgleichen"


class AbgleichEingabe(BaseModel):
    #: auch Alben, die schon abgeglichen wurden
    alle: bool = False


class AbgleichErgebnis(BaseModel):
    geprueft: int
    gefunden: int
    vorschlaege: int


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
            neu += vorschlagen(conn, album_id, None, "jahr", str(a["jahr"] or ""), str(jahr))
        nach_schluessel = {titelschluessel(titel_zerlegen(s.get("title") or "")[0]): s for s in spuren}
        for p in conn.execute("""SELECT p.titel_id, p.scheibe, p.nummer, t.titel, t.schluessel FROM musik_albumplatz p
                                 JOIN musik_titel t ON t.id = p.titel_id WHERE p.album_id = ?""", (album_id,)).fetchall():
            s = nach_schluessel.get(p["schluessel"])
            if not s:
                continue
            nummer, scheibe = int(s.get("track_position") or 0), int(s.get("disk_number") or 1)
            if genau and nummer and nummer != p["nummer"]:
                neu += vorschlagen(conn, album_id, p["titel_id"], "nummer", str(p["nummer"] or ""), str(nummer))
            if genau and scheibe != p["scheibe"]:
                neu += vorschlagen(conn, album_id, p["titel_id"], "scheibe", str(p["scheibe"]), str(scheibe))
            name = titel_zerlegen(s.get("title") or "")[0]
            if bessere_schreibweise(p["titel"], name):
                neu += vorschlagen(conn, album_id, p["titel_id"], "titel", p["titel"], name)
    return neu


#: so viele Titel eines Albums ohne Namen werden beim Dienst gesucht
TITEL_JE_SUCHE = 10


def zu_pruefen(alle: bool) -> list[tuple[str, str, str]]:
    """(id, Künstler, Album) der Alben eines Künstlers, die noch nicht gefunden wurden (mit `alle` jedes; nicht gefundene
    kommen wieder, die Quellen wachsen), nach id; Alben
    mit Platzhalter statt Namen sucht ohne_namen()."""
    with db_session() as conn:
        return [(z[0], z[1], z[2]) for z in conn.execute(
            f"""SELECT a.id, k.name, a.titel FROM musik_album a JOIN musik_kuenstler k ON k.id = a.kuenstler_id
                {'' if alle else 'WHERE a.id NOT IN (SELECT album_id FROM musik_abgleich WHERE gefunden = 1)'} ORDER BY a.id""")
                if not kein_albumname(z[2])]


def ohne_namen(alle: bool) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """(id, Platzhalter, [(Künstler, Titel)]) der Alben ohne Namen, nach id; der Künstler eines Titels unter einem
    Platzhalter steht im Titel ("Alice Cooper - Poison")."""
    with db_session() as conn:
        alben = conn.execute(f"""SELECT id, titel FROM musik_album
                                 {'' if alle else 'WHERE id NOT IN (SELECT album_id FROM musik_abgleich WHERE gefunden = 1)'} ORDER BY id""").fetchall()
        ergebnis = []
        for a in alben:
            if not kein_albumname(a["titel"]):
                continue
            spuren = []
            for t in conn.execute("""SELECT t.titel, k.name FROM musik_albumplatz p JOIN musik_titel t ON t.id = p.titel_id
                                     JOIN musik_kuenstler k ON k.id = t.kuenstler_id WHERE p.album_id = ?
                                     ORDER BY p.scheibe, p.nummer LIMIT ?""", (a["id"], TITEL_JE_SUCHE)):
                kuenstler, titel = t["name"], titel_zerlegen(t["titel"])[0]
                if kein_kuenstler(kuenstler) or dateiname.nummer_als_kuenstler(kuenstler, t["titel"]):
                    kuenstler, titel, _ = dateiname.deuten(t["titel"])
                if kuenstler and titel:
                    spuren.append((kuenstler, titel))
            ergebnis.append((a["id"], a["titel"], spuren))
    return ergebnis


def album_waehlen(treffer: list[list[tuple[str, str]]]) -> tuple[str, str] | None:
    """Aus den Alben je gesuchtem Titel ([(Kennung, Name)]) das, welches die meisten trägt: mindestens zwei Titel und die
    Hälfte der gefragten, sonst keins (ein Hit steht auf hundert Samplern)."""
    stimmen: Counter[tuple[str, str]] = Counter()
    for alben in treffer:
        stimmen.update(set(alben))
    if not stimmen:
        return None
    (album, zahl), = stimmen.most_common(1)
    return album if zahl >= 2 and zahl * 2 >= len(treffer) else None


#: Kennungen aus dem Musikarchiv tragen diese Vorsilbe (die übrigen stammen vom Dienst)
ARCHIV = "archiv:"


async def _albumname_suchen(c: httpx.AsyncClient, spuren: list[tuple[str, str]]) -> tuple[str, str] | None:
    """(Kennung, Name) des Albums mit den meisten Titeln, zuerst im Musikarchiv, sonst beim Dienst."""
    archiv = [[(ARCHIV + k, n) for k, n in await musikarchiv.alben_mit_titel(c, kuenstler, titel)] for kuenstler, titel in spuren]
    if gefunden := album_waehlen(archiv):
        return gefunden
    treffer = []
    for kuenstler, titel in spuren:
        daten = await netzbilder.dienst_holen(c, "/search", q=f'artist:"{kuenstler}" track:"{titel}"', limit=25)
        treffer.append([(str(a.get("id")), a.get("title") or "") for d in daten.get("data", []) if (a := d.get("album") or {}).get("id")])
        await asyncio.sleep(netzbilder.PAUSE_S)
    return album_waehlen(treffer)


def _namen_vorschlagen(album_id: str, alt: str, neu: str) -> int:
    with db_session() as conn:
        return int(vorschlagen(conn, album_id, None, "album", alt, neu))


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
            if not treffer and (archiv := await musikarchiv.album_finden(c, name, titel)):
                # Nischen und Sampler (Indie, Gothic, Elektro) kennt oft nur das Archiv (Nutzer 18.12.2026)
                neu += await asyncio.to_thread(vergleichen, album_id, archiv[2], await musikarchiv.spuren(c, archiv[0]),
                                               musikarchiv.gleicher_albumname(archiv[1], titel))
                treffer = archiv
                gefunden += 1
        except (httpx.HTTPError, ValueError) as f:
            log.info("radio.musik: Abgleich für %s nicht möglich (%s)", titel, f)
            continue
        with db_session() as conn:
            conn.execute("INSERT OR REPLACE INTO musik_abgleich (album_id, gefunden) VALUES (?, ?)", (album_id, int(bool(treffer))))
        await k.merken(ab=album_id, gefunden=gefunden, vorschlaege=neu)
        await asyncio.sleep(netzbilder.PAUSE_S * 3)
    ohne = [a for a in ohne_namen(e.alle) if a[0] > str(z.get("ab_ohne", ""))]
    for i, (album_id, platzhalter, spuren) in enumerate(ohne):
        await k.pruefen()
        await k.fortschritt(i / max(1, len(ohne)), platzhalter, phase="namen" if i == 0 else None)
        treffer = None
        try:
            treffer = await _albumname_suchen(c, spuren) if len(spuren) >= 2 else None
            if treffer:
                neu += await asyncio.to_thread(_namen_vorschlagen, album_id, platzhalter, treffer[1])
                spuren_dienst = (await musikarchiv.spuren(c, treffer[0].removeprefix(ARCHIV)) if treffer[0].startswith(ARCHIV)
                                 else (await netzbilder.dienst_holen(c, f"/album/{treffer[0]}/tracks", limit=300)).get("data", []))
                neu += await asyncio.to_thread(vergleichen, album_id, None, spuren_dienst, True)
                gefunden += 1
        except (httpx.HTTPError, ValueError) as f:
            log.info("radio.musik: Albumname für %s nicht zu finden (%s)", platzhalter, f)
            continue
        with db_session() as conn:
            conn.execute("INSERT OR REPLACE INTO musik_abgleich (album_id, gefunden) VALUES (?, ?)", (album_id, int(bool(treffer))))
        await k.merken(ab_ohne=album_id, gefunden=gefunden, vorschlaege=neu)
    return AbgleichErgebnis(geprueft=len(alben) + len(ohne), gefunden=gefunden, vorschlaege=neu)


def arten() -> list[Art]:
    return [Art(name=ART_ABGLEICH, titel="Albumangaben abgleichen", arbeit=_abgleichen, eingabe=AbgleichEingabe,
                fortsetzbar=True, nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: "musik:abgleich",
                phasen=[Phase(schluessel="abgleichen", titel="Abgleichen", symbol="scale-balanced"),
                        Phase(schluessel="namen", titel="Albumnamen suchen", symbol="compact-disc")])]
