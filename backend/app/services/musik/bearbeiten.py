"""Einen Titel von Hand bearbeiten (RAD-182, 18.12.2026).

Nutzer: "jede einzelne datei song sollte nochmal bearbeitbar gemacht werden titel usw. suche automatismen usw" und "im
track selber sind infos, da muss man das übernehmen können". Die Oberfläche zeigt die Angaben des Titels und daneben
Vorschläge aus drei Quellen, je Feld zum Übernehmen:
- die Angaben der Datei selbst (Tags der besten Fassung, gelesen wie bei der Übernahme)
- gedeutet aus dem jetzigen Titel ("Künstler - Titel (Zusatz)" im Titelfeld, wie bei Dateinamen)
- Treffer im Musikdienst (Titel mit passender Länge, sonst Alben mit dem Titel darin)

Gespeichert wird erst auf Wunsch. Heißt der Titel danach wie ein anderer desselben Künstlers mit passender Länge, werden
beide eins (bestand.titel_vereinen). Die Dateien ziehen danach an ihren neuen Ort in der Ablage; misslingt das, bleibt der
alte Pfad gültig (die Datenbank ist die Wahrheit, der Pfad nur ein lesbarer Ort).
"""
from __future__ import annotations

import asyncio
from collections import Counter
import logging
import re
import sqlite3
import tempfile
from pathlib import Path, PurePosixPath
from typing import Literal, Optional

import httpx
from pydantic import BaseModel, Field

from ...ablage import ablage, orte
from ...database import db_session
from . import bestand, dateiname, musikarchiv, netzbilder, tags
from .bestand import DAUER_SPIEL_S, MusikFehler
from .schluessel import kein_kuenstler, kompakt, kuenstler_zerlegen, schluessel, titel_zerlegen, titelschluessel
from .uebernahme import SAMPLER

log = logging.getLogger(__name__)

#: Treffer des Musikdiensts gelten als derselbe Titel, wenn die Länge höchstens so weit abweicht
DIENST_SPIEL_S = 3.0
#: Für so viele Treffer werden die Albumangaben (Jahr, Genre, Spur) nachgeladen
ALBEN_NACHLADEN = 4
#: Klammer am Ende eines Titels; im Bearbeiten ein Vorschlag für den Zusatz, auch wenn keine bekannte Art darin steht
_KLAMMER_HINTEN = re.compile(r"^(.+?)\s*[\(\[]([^\(\)\[\]]+)[\)\]]\s*$")
#: Größer wird keine Datei zum Lesen ihrer Angaben geholt
DATEI_HOECHSTENS = 400 * 1024 * 1024


class TitelAngaben(BaseModel):
    """Was sich an einem Titel bearbeiten lässt."""
    titel: str = Field(min_length=1, max_length=500)
    zusatz: str = Field("", max_length=200, description="Art der Fassung (Remastered, Radio Edit); gilt für die bearbeitete Fassung")
    kuenstler: str = Field(min_length=1, max_length=300)
    gaeste: str = Field("", max_length=300)
    album: str = Field("", max_length=500, description="leer: der Titel steht auf keinem Album")
    albumkuenstler: str = Field("", max_length=300, description="leer: derselbe wie der Künstler")
    nummer: int = Field(0, ge=0, le=999)
    scheibe: int = Field(1, ge=1, le=99)
    jahr: Optional[int] = Field(None, ge=1000, le=2999)
    genre: str = Field("", max_length=100)


class Vorschlag(BaseModel):
    """Angaben einer Quelle; was sie nicht kennt, bleibt leer (None)."""
    titel: Optional[str] = None
    zusatz: Optional[str] = None
    kuenstler: Optional[str] = None
    gaeste: Optional[str] = None
    album: Optional[str] = None
    albumkuenstler: Optional[str] = None
    nummer: Optional[int] = None
    scheibe: Optional[int] = None
    jahr: Optional[int] = None
    genre: Optional[str] = None


class Bearbeitung(BaseModel):
    titel_id: str
    album_id: Optional[str] = Field(None, description="das Album, dessen Platz bearbeitet wird")
    fassung_id: str = Field(description="die Fassung, deren Datei gelesen und deren Zusatz bearbeitet wird (die beste)")
    pfad: str
    guete: str
    dauer_s: float
    jetzt: TitelAngaben
    gedeutet: Vorschlag


class Treffer(BaseModel):
    art: Literal["titel", "album"]
    name: str
    kuenstler: str
    album: str = ""
    jahr: Optional[int] = None
    titelzahl: Optional[int] = None
    genre: str = ""
    dauer_s: Optional[float] = None
    bild: str = ""
    cover: str = Field("", description="das Albumcover groß, zum Übernehmen beim Speichern")
    passt: bool = Field(False, description="Titel: Länge passt; Album: der Titel steht darauf")
    angaben: Vorschlag


class Aenderung(BaseModel):
    angaben: TitelAngaben
    album_id: Optional[str] = Field(None, description="das bisherige Album, dessen Platz ersetzt wird")
    fassung_id: Optional[str] = Field(None, description="die Fassung, die den Zusatz trägt")
    cover: Optional[str] = Field(None, max_length=1000, description="Albumcover aus dem Netz, das das Album danach trägt")


# ----- Lesen -----------------------------------------------------------------------------------------------------------

def _beste_fassung(conn: sqlite3.Connection, titel_id: str) -> sqlite3.Row:
    z = conn.execute(f"""SELECT id, pfad, zusatz, format, verlustfrei, bits, rate, kbit FROM musik_fassung WHERE titel_id = ?
                         ORDER BY {bestand.BESTE_ZUERST} LIMIT 1""", (titel_id,)).fetchone()
    if z is None:
        raise MusikFehler("Titel ohne Fassung", 404)
    return z


def _guete(f: sqlite3.Row) -> str:
    if f["verlustfrei"]:
        return f"{f['format']} {f['bits'] or ''}/{round((f['rate'] or 0) / 1000)}".strip()
    return f"{f['format']} {f['kbit'] or ''}".strip()


def gedeutet(titel: str, kuenstler: str) -> Vorschlag:
    """Was die Regeln für Dateinamen aus dem jetzigen Titel lesen: "Künstler - Titel (Zusatz) feat. X"."""
    aus_name, rest, _ = dateiname.deuten(titel)
    rest, zusatz, gaeste_titel = titel_zerlegen(rest)
    if not zusatz and (m := _KLAMMER_HINTEN.match(rest)):
        rest, zusatz = m.group(1).strip(), m.group(2).strip()
    name = kuenstler_zerlegen(aus_name or kuenstler)[0]   # Gäste nur aus dem Titel, nie aus dem Künstlernamen
    return Vorschlag(titel=rest or None, zusatz=zusatz or None, kuenstler=name if aus_name else None, gaeste=gaeste_titel or None)


def bearbeitung(titel_id: str, album_id: Optional[str] = None) -> Bearbeitung:
    with db_session() as conn:
        t = conn.execute("""SELECT t.titel, t.gaeste, t.genre, t.dauer_s, k.name FROM musik_titel t
                            JOIN musik_kuenstler k ON k.id = t.kuenstler_id WHERE t.id = ?""", (titel_id,)).fetchone()
        if t is None:
            raise MusikFehler("Titel nicht gefunden", 404)
        platz = conn.execute(
            """SELECT p.album_id, p.scheibe, p.nummer, a.titel, a.jahr, ak.name AS albumkuenstler FROM musik_albumplatz p
               JOIN musik_album a ON a.id = p.album_id LEFT JOIN musik_kuenstler ak ON ak.id = a.kuenstler_id
               WHERE p.titel_id = ? AND a.sammel = 0 ORDER BY p.album_id = ? DESC, p.album_id LIMIT 1""",
            (titel_id, album_id or "")).fetchone()   # das Sammelalbum ergibt sich von selbst, es ist kein Album des Titels
        f = _beste_fassung(conn, titel_id)
    albumkuenstler = (platz["albumkuenstler"] or "") if platz else ""
    jetzt = TitelAngaben(
        titel=t["titel"], zusatz=f["zusatz"], kuenstler=t["name"], gaeste=t["gaeste"], genre=t["genre"],
        album=platz["titel"] if platz else "", albumkuenstler="" if albumkuenstler == t["name"] else albumkuenstler,
        nummer=platz["nummer"] if platz else 0, scheibe=platz["scheibe"] if platz else 1, jahr=platz["jahr"] if platz else None)
    return Bearbeitung(titel_id=titel_id, album_id=platz["album_id"] if platz else None, fassung_id=f["id"], pfad=f["pfad"],
                       guete=_guete(f), dauer_s=t["dauer_s"], jetzt=jetzt, gedeutet=gedeutet(t["titel"], t["name"]))


async def aus_datei(titel_id: str) -> Vorschlag:
    """Die Angaben, die in der besten Fassung stehen (Tags), gelesen wie bei der Übernahme."""
    with db_session() as conn:
        pfad = _beste_fassung(conn, titel_id)["pfad"]
    eintrag = await ablage().eintrag(pfad)
    if eintrag is None:
        raise MusikFehler("Die Datei liegt nicht mehr in der Ablage", 404)
    if eintrag.groesse > DATEI_HOECHSTENS:
        raise MusikFehler("Die Datei ist zu groß, um ihre Angaben zu lesen", 413)
    name = PurePosixPath(pfad).name
    with tempfile.TemporaryDirectory(prefix="musik-angaben-") as ordner:
        datei = Path(ordner) / f"ton{PurePosixPath(pfad).suffix}"
        with datei.open("wb") as aus:
            async for teil in ablage().lesen(pfad):
                aus.write(teil)
        a = await tags.lesen(datei, name)
    return Vorschlag(titel=a.titel or None, zusatz=a.zusatz or None, kuenstler=a.kuenstler or None, gaeste=a.gaeste or None,
                     album=a.album or None, albumkuenstler=a.albumkuenstler or None, nummer=a.nummer or None,
                     scheibe=a.scheibe if a.nummer else None, jahr=a.jahr, genre=a.genre or None)


# ----- Musikdienst ------------------------------------------------------------------------------------------------------

def _jahr(datum: str | None) -> Optional[int]:
    try:
        jahr = int((datum or "")[:4])
    except ValueError:
        return None
    return jahr if 1000 < jahr < 3000 else None


async def _albumangaben(c: httpx.AsyncClient, album_kennung: str, titel: str) -> tuple[dict, Optional[int], Optional[str]]:
    """(Album, Spur des Titels darauf, Künstler dieser Spur): Spur und Künstler None, wenn der Titel nicht darauf steht."""
    album = await netzbilder.dienst_holen(c, f"/album/{album_kennung}")
    gesucht = titelschluessel(titel_zerlegen(titel)[0]) if titel else ""
    for i, spur in enumerate((album.get("tracks") or {}).get("data", []), 1):
        if gesucht and titelschluessel(titel_zerlegen(spur.get("title", ""))[0]) == gesucht:
            return album, i, (spur.get("artist") or {}).get("name")
    return album, None, None


def _albumvorschlag(album: dict) -> Vorschlag:
    genres = [g.get("name", "") for g in (album.get("genres") or {}).get("data", [])]
    return Vorschlag(album=album.get("title") or None, albumkuenstler=(album.get("artist") or {}).get("name") or None,
                     jahr=_jahr(album.get("release_date")), genre=(genres[-1] if genres else None) or None)


async def suchen(text: str, dauer_s: float = 0, titel: str = "") -> list[Treffer]:
    """Titel und Alben im Musikdienst: Titel mit passender Länge zuerst, dann Alben, auf denen der Titel steht."""
    c = await netzbilder.client()
    # Der Dienst verlangt jedes Wort; findet er nichts, wird die Anfrage von hinten gekürzt (bis zwei Wörter), zuletzt
    # gilt der Titel allein (verdrehte Künstlernamen wie "乌多.林登贝格(Udo Lindenberg)"); die Länge sortiert dann
    woerter = text.split()
    fragen = [" ".join(woerter[:n]) for n in range(len(woerter), 1, -1)] or [text]
    if titel and titel not in fragen:
        fragen.append(titel)
    for frage in fragen:
        spuren, alben = await asyncio.gather(netzbilder.dienst_holen(c, "/search/track", q=frage, limit=12),
                                             netzbilder.dienst_holen(c, "/search/album", q=frage, limit=8))
        if spuren.get("data") or alben.get("data"):
            break
    gefunden: list[tuple[Treffer, str]] = []          # (Treffer, Kennung seines Albums beim Dienst)
    for s in spuren.get("data", []):
        name, zusatz, gaeste = titel_zerlegen(s.get("title", ""))
        dauer = float(s.get("duration") or 0)
        album = s.get("album") or {}
        kuenstler = (s.get("artist") or {}).get("name", "")
        gefunden.append((Treffer(
            art="titel", name=s.get("title", ""), kuenstler=kuenstler, album=album.get("title", ""), dauer_s=dauer or None,
            bild=album.get("cover_medium") or "", cover=album.get("cover_xl") or "", passt=bool(dauer_s and dauer and abs(dauer - dauer_s) <= DIENST_SPIEL_S),
            angaben=Vorschlag(titel=name, zusatz=zusatz or None, gaeste=gaeste or None, kuenstler=kuenstler or None,
                              album=album.get("title") or None)), str(album.get("id", ""))))
    for a in alben.get("data", []):
        gefunden.append((Treffer(art="album", name=a.get("title", ""), kuenstler=(a.get("artist") or {}).get("name", ""),
                                 titelzahl=a.get("nb_tracks"), bild=a.get("cover_medium") or "",
                                 cover=a.get("cover_xl") or "", angaben=Vorschlag()),
                         str(a.get("id", ""))))
    # passende Titel zuerst, dann Alben, dann die übrigen Titel; für die ersten wird das Album nachgeladen (Jahr, Genre, Spur)
    gefunden.sort(key=lambda g: 0 if g[0].passt else 1 if g[0].art == "album" else 2)
    for t, kennung in gefunden[:ALBEN_NACHLADEN]:
        if not kennung:
            continue
        try:
            album, nummer, kuenstler = await _albumangaben(c, kennung, titel or t.angaben.titel or text)
        except httpx.HTTPError as f:
            log.info("radio.musik: Album %s beim Musikdienst nicht gelesen (%s)", kennung, f)
            continue
        av = _albumvorschlag(album)
        t.jahr, t.genre, t.titelzahl = av.jahr, av.genre or "", t.titelzahl or album.get("nb_tracks")
        if t.art == "album":
            t.passt = nummer is not None
            t.angaben = av.model_copy(update={"nummer": nummer, "kuenstler": kuenstler} if nummer else {})
        else:
            t.angaben = t.angaben.model_copy(update={**av.model_dump(exclude_none=True, exclude={"album"}), "nummer": nummer})
    treffer = [t for t, _ in gefunden]
    return treffer


# ----- Speichern --------------------------------------------------------------------------------------------------------

def _gleicher_titel(conn: sqlite3.Connection, titel_id: str, kuenstler_id: str, titel: str, zusatz: str) -> Optional[str]:
    """Ein anderer Titel desselben Künstlers mit gleichem Namen und passender Länge (wie bei der Übernahme)."""
    dauer = conn.execute("SELECT dauer_s FROM musik_titel WHERE id = ?", (titel_id,)).fetchone()[0]
    for z in conn.execute("SELECT id, dauer_s FROM musik_titel WHERE kuenstler_id = ? AND schluessel = ? AND id <> ?",
                          (kuenstler_id, titelschluessel(titel), titel_id)):
        if zusatz or not dauer or not z[1] or abs(z[1] - dauer) <= DAUER_SPIEL_S:
            return z[0]
    return None


def _album_fuer(conn: sqlite3.Connection, a: TitelAngaben, kuenstler_id: str, schreibweise: str) -> str:
    """Das Album der Angaben (wie bei der Übernahme): Sampler ohne Künstler, sonst beim Albumkünstler."""
    albumname = a.albumkuenstler.strip() or a.kuenstler
    if schluessel(albumname) in SAMPLER or kein_kuenstler(albumname):
        return bestand.album_fuer(conn, a.album, None, "", a.jahr)
    if schluessel(albumname) == schluessel(a.kuenstler):
        return bestand.album_fuer(conn, a.album, kuenstler_id, schreibweise, a.jahr)
    akid, asch = bestand.kuenstler_fuer(conn, albumname)
    return bestand.album_fuer(conn, a.album, akid, asch, a.jahr)


class _Gespeichert(BaseModel):
    titel_id: str
    album_id: Optional[str]
    ordner: str
    album: str
    titel: str
    nummer: int
    fassungen: list[tuple[str, str, str]]       # (id, Pfad, Zusatz)


def _anwenden(titel_id: str, aenderung: Aenderung) -> _Gespeichert:
    a = aenderung.angaben
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_titel WHERE id = ?", (titel_id,)).fetchone() is None:
            raise MusikFehler("Titel nicht gefunden", 404)
        kid, sch = bestand.kuenstler_fuer(conn, a.kuenstler)
        if aenderung.fassung_id:
            conn.execute("UPDATE musik_fassung SET zusatz = ? WHERE id = ? AND titel_id = ?", (a.zusatz.strip(), aenderung.fassung_id, titel_id))
        if aenderung.album_id:
            conn.execute("DELETE FROM musik_albumplatz WHERE album_id = ? AND titel_id = ?", (aenderung.album_id, titel_id))
        if anderer := _gleicher_titel(conn, titel_id, kid, a.titel, a.zusatz):
            bestand.titel_vereinen(conn, titel_id, anderer)
            titel_id = anderer
        conn.execute("""UPDATE musik_titel SET kuenstler_id = ?, schreibweise = ?, titel = ?, schluessel = ?, gaeste = ?, genre = ?
                        WHERE id = ?""", (kid, sch, a.titel.strip(), titelschluessel(a.titel), a.gaeste.strip(), a.genre.strip(), titel_id))
        album_id = None
        if a.album.strip():
            album_id = _album_fuer(conn, a, kid, sch)
            conn.execute("""INSERT INTO musik_albumplatz (album_id, titel_id, scheibe, nummer) VALUES (?, ?, ?, ?)
                            ON CONFLICT(album_id, titel_id) DO UPDATE SET scheibe = excluded.scheibe, nummer = excluded.nummer""",
                         (album_id, titel_id, a.scheibe, a.nummer))
            if a.jahr:
                conn.execute("UPDATE musik_album SET jahr = ? WHERE id = ?", (a.jahr, album_id))
        bestand.aufraeumen(conn)
        ordner = conn.execute("""SELECT COALESCE(ak.name, k.name) FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                 LEFT JOIN musik_album al ON al.id = ? LEFT JOIN musik_kuenstler ak ON ak.id = al.kuenstler_id
                                 WHERE t.id = ?""", (album_id, titel_id)).fetchone()[0]
        album = conn.execute("SELECT titel FROM musik_album WHERE id = ?", (album_id,)).fetchone() if album_id else None
        fassungen = [(z[0], z[1], z[2]) for z in conn.execute("SELECT id, pfad, zusatz FROM musik_fassung WHERE titel_id = ?", (titel_id,))]
    return _Gespeichert(titel_id=titel_id, album_id=album_id, ordner=ordner, album=album[0] if album else "", titel=a.titel.strip(),
                        nummer=a.nummer if album_id else 0, fassungen=fassungen)


async def _umziehen(g: _Gespeichert) -> None:
    """Die Dateien an den Ort, der zu den neuen Angaben passt; misslingt es, bleibt der alte Pfad gültig."""
    for fid, pfad, zusatz in g.fassungen:
        dateititel = f"{g.titel} ({zusatz})" if zusatz else g.titel
        ziel = orte.musikdatei(g.ordner, g.album or None, g.nummer, dateititel, PurePosixPath(pfad).suffix or ".mp3")
        if ziel.casefold() == pfad.casefold():
            continue
        try:
            neu = await ablage().freier_pfad(ziel)
            await ablage().verschieben(pfad, neu)
        except Exception as f:            # noqa: BLE001 - jede Störung der Ablage lässt den alten Ort stehen
            log.warning("radio.musik: %s nicht nach %s verschoben (%s)", pfad, ziel, f)
            continue
        with db_session() as conn:
            conn.execute("UPDATE musik_fassung SET pfad = ? WHERE id = ?", (neu, fid))


async def speichern(titel_id: str, aenderung: Aenderung) -> str:
    """Angaben übernehmen; liefert die Kennung des Titels danach (bei Vereinigung die des anderen)."""
    g = await asyncio.to_thread(_anwenden, titel_id, aenderung)
    await _umziehen(g)
    if aenderung.cover and g.album_id:
        # das Cover des gewählten Treffers (Nutzer 18.12.2026: "albencover sollte er auch nehmen falls auswahl")
        try:
            bestand.albumbild_setzen(g.album_id, *await netzbilder.bild_laden(aenderung.cover))
        except (ValueError, httpx.HTTPError) as f:
            log.info("radio.musik: Cover %s nicht übernommen (%s)", aenderung.cover, f)
            raise MusikFehler(f"Angaben gespeichert, das Cover ließ sich nicht laden: {f}", 502) from f
    return g.titel_id


# ---- Künstler bearbeiten (RAD-182, 18.12.2026: "außerdem fehlt die auswahl der bearbeitung, wie sie bei den titel selbst ist
# inkl der gesamten suche mit vorschlägen"): Name mit Vorschlägen aus der Deutung, aus den Titeln und aus dem Musikdienst


class KuenstlerBearbeitung(BaseModel):
    kuenstler_id: str
    name: str
    titelzahl: int
    albenzahl: int
    gedeutet: Optional[str] = Field(None, description="Name nach den Schichten der Deutung (deutung.py), wenn er anders lautet")
    aus_titeln: Optional[str] = Field(None, description="In den Titeln genannter Künstler (\"Tom Holkenborg - ...\"), wenn die Hälfte ihn nennt")
    schreibweisen: list[str] = Field(default_factory=list, description="Andere bekannte Schreibweisen dieses Künstlers")


class KuenstlerTreffer(BaseModel):
    name: str
    vorschau: str
    bild: str
    alben: int
    fans: int
    #: gleicher Name wie der gesuchte (ohne Leerraum und Satzzeichen)
    passt: bool


def kuenstler_bearbeitung(kuenstler_id: str) -> KuenstlerBearbeitung:
    with db_session() as conn:
        k = conn.execute("SELECT name FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone()
        if k is None:
            raise MusikFehler("Künstler nicht gefunden", 404)
        titel = [z[0] for z in conn.execute("SELECT titel FROM musik_titel WHERE kuenstler_id = ?", (kuenstler_id,))]
        alben = conn.execute("""SELECT COUNT(DISTINCT p.album_id) FROM musik_albumplatz p JOIN musik_titel t ON t.id = p.titel_id
                                WHERE t.kuenstler_id = ?""", (kuenstler_id,)).fetchone()[0]
        gedeutet = bestand.hauptkuenstler(conn, k["name"], titel=titel[0] if titel else "")
        schreibweisen = [z[0] for z in conn.execute("SELECT text FROM musik_schreibweise WHERE kuenstler_id = ? ORDER BY text", (kuenstler_id,))]
    genannt = Counter(n for n in (dateiname.deuten(t)[0] for t in titel) if n and schluessel(n) != schluessel(k["name"]))
    aus_titeln = next((n for n, z in genannt.most_common(1) if z * 2 >= len(titel)), None)
    return KuenstlerBearbeitung(kuenstler_id=kuenstler_id, name=k["name"], titelzahl=len(titel), albenzahl=alben,
                                gedeutet=gedeutet if schluessel(gedeutet) != schluessel(k["name"]) else None, aus_titeln=aus_titeln,
                                schreibweisen=[s for s in dict.fromkeys(schreibweisen) if s != k["name"]])


async def kuenstler_suchen(text: str, name: str = "") -> list[KuenstlerTreffer]:
    """Künstler im Musikdienst; gleichnamige zuerst, sonst nach Bekanntheit."""
    daten = await netzbilder.dienst_holen(await netzbilder.client(), "/search/artist", q=text, limit=12)
    treffer = [KuenstlerTreffer(name=a.get("name") or "", vorschau=a.get("picture_medium") or "",
                                bild=a.get("picture_xl") if "/artist//" not in (a.get("picture_xl") or "/artist//") else "",
                                alben=int(a.get("nb_album") or 0), fans=int(a.get("nb_fan") or 0),
                                passt=bool(name) and kompakt(a.get("name") or "") == kompakt(name))
               for a in daten.get("data", []) if a.get("name")]
    return sorted(treffer, key=lambda x: (not x.passt, -x.fans))


# ---- Album bearbeiten (RAD-182, 18.12.2026: "albumname muss auch wie bei künstler bearbeitbar, suchbar sein um anzugleichen"):
# Name, Jahr und Albumkünstler mit Vorschlägen; Suche im Musikarchiv (Sampler und Nischen) und im Musikdienst, Cover dazu


class AlbumBearbeitung(BaseModel):
    album_id: str
    titel: str
    jahr: Optional[int]
    kuenstler: str = Field("", description="Albumkünstler, leer beim Sampler")
    titelzahl: int
    gedeutet: Optional[str] = Field(None, description="Name ohne Zusätze in Klammern (\"101 [live]\" wird \"101\"), wenn anders")


class AlbumTreffer(BaseModel):
    quelle: Literal["archiv", "dienst"]
    name: str
    kuenstler: str
    jahr: Optional[int] = None
    titelzahl: int = 0
    vorschau: str = ""
    bild: str = ""
    #: gleicher Name (ohne Klammerzusätze und Bandschreibweise) und gleicher Künstler oder Sampler
    passt: bool = False


class AlbumAngaben(BaseModel):
    titel: str = Field(min_length=1, max_length=300)
    jahr: Optional[int] = Field(None, ge=1000, le=2999)
    kuenstler: str = Field("", max_length=300, description="Albumkünstler; leer oder Various Artists: Sampler")
    cover: Optional[str] = Field(None, max_length=2000, description="Bild eines Treffers, das als Cover übernommen wird")


class AlbumFolge(BaseModel):
    """Was Speichern bewirkt: ein anderes Album desselben Künstlers trägt den Namen schon, dann werden beide eins."""
    ziel_id: Optional[str] = None
    ziel_titel: int = 0
    titelzahl: int = 0


def _sampler(name: str) -> bool:
    return not name.strip() or schluessel(name) in SAMPLER or kein_kuenstler(name)


def album_bearbeitung(album_id: str) -> AlbumBearbeitung:
    a = bestand.album(album_id)
    gedeutet = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]\s*$", "", a.titel).strip()
    return AlbumBearbeitung(album_id=album_id, titel=a.titel, jahr=a.jahr, kuenstler=a.kuenstler or "", titelzahl=len(a.titel_liste),
                            gedeutet=gedeutet if gedeutet and gedeutet != a.titel else None)


def _albumkuenstler(conn: sqlite3.Connection, name: str, anlegen: bool = True) -> Optional[str]:
    """Kennung des Albumkünstlers (None beim Sampler); ein unbekannter wird angelegt, außer beim bloßen Nachsehen ("")."""
    if _sampler(name):
        return None
    row = conn.execute("SELECT kuenstler_id FROM musik_schreibweise WHERE schluessel = ?", (schluessel(name),)).fetchone()
    return row[0] if row else (bestand.kuenstler_fuer(conn, name)[0] if anlegen else "")


def album_folge(album_id: str, titel: str, kuenstler: str) -> AlbumFolge:
    """Ziel ist ein gleichnamiges Album desselben Albumkünstlers, beim Sampler ein gleichnamiger Sampler; ein Künstler,
    den es noch nicht gibt (""), hat keine Alben."""
    with db_session() as conn:
        kid = _albumkuenstler(conn, kuenstler, anlegen=False)
        zahl = lambda aid: conn.execute("SELECT COUNT(*) FROM musik_albumplatz WHERE album_id = ?", (aid,)).fetchone()[0]  # noqa: E731
        ziel = conn.execute("""SELECT id FROM musik_album WHERE schluessel = ? AND kuenstler_id IS ? AND sammel = 0 AND id <> ?
                               """, (schluessel(titel), kid, album_id)).fetchone() if kid != "" else None
        return AlbumFolge(ziel_id=ziel[0] if ziel else None, ziel_titel=zahl(ziel[0]) if ziel else 0, titelzahl=zahl(album_id))


async def album_speichern(album_id: str, angaben: AlbumAngaben) -> str:
    """Name, Jahr und Albumkünstler setzen, gleichnamige Alben vereinen, Dateien umziehen; liefert die Kennung danach."""
    def anwenden() -> tuple[str, list[_Gespeichert]]:
        with db_session() as conn:
            if conn.execute("SELECT 1 FROM musik_album WHERE id = ?", (album_id,)).fetchone() is None:
                raise MusikFehler("Album nicht gefunden", 404)
            kid = _albumkuenstler(conn, angaben.kuenstler)
            conn.execute("UPDATE musik_album SET titel = ?, schluessel = ?, jahr = ?, kuenstler_id = ? WHERE id = ?",
                         (angaben.titel.strip(), schluessel(angaben.titel), angaben.jahr, kid, album_id))
            bestand.alben_vereinen(conn)
            bleibt = album_id if conn.execute("SELECT 1 FROM musik_album WHERE id = ?", (album_id,)).fetchone() else conn.execute(
                "SELECT id FROM musik_album WHERE schluessel = ? AND kuenstler_id IS ? AND sammel = 0", (schluessel(angaben.titel), kid)).fetchone()[0]
            bestand.aufraeumen(conn)
            umzug = []
            for p in conn.execute("""SELECT p.titel_id, p.nummer, t.titel, COALESCE(ak.name, k.name) AS ordner FROM musik_albumplatz p
                                     JOIN musik_titel t ON t.id = p.titel_id JOIN musik_kuenstler k ON k.id = t.kuenstler_id
                                     JOIN musik_album a ON a.id = p.album_id LEFT JOIN musik_kuenstler ak ON ak.id = a.kuenstler_id
                                     WHERE p.album_id = ?""", (bleibt,)).fetchall():
                fassungen = [(z[0], z[1], z[2]) for z in conn.execute("SELECT id, pfad, zusatz FROM musik_fassung WHERE titel_id = ?", (p["titel_id"],))]
                umzug.append(_Gespeichert(titel_id=p["titel_id"], album_id=bleibt, ordner=p["ordner"], album=angaben.titel.strip(),
                                          titel=p["titel"], nummer=p["nummer"], fassungen=fassungen))
        return bleibt, umzug

    bleibt, umzug = await asyncio.to_thread(anwenden)
    for g in umzug:
        await _umziehen(g)
    if angaben.cover:
        try:
            bestand.albumbild_setzen(bleibt, *await netzbilder.bild_laden(angaben.cover))
        except (ValueError, httpx.HTTPError) as f:
            raise MusikFehler(f"Angaben gespeichert, das Cover ließ sich nicht laden: {f}", 502) from f
    return bleibt


async def alben_suchen(text: str, kuenstler: str = "", titel: str = "") -> list[AlbumTreffer]:
    """Alben im Musikarchiv und im Musikdienst; passende (gleicher Name, gleicher Künstler oder Sampler) zuerst."""
    c = await netzbilder.client()
    archiv, dienst = await asyncio.gather(musikarchiv.alben_suchen(c, text),
                                          netzbilder.dienst_holen(c, "/search/album", q=text, limit=12), return_exceptions=True)
    treffer: list[AlbumTreffer] = []
    if not isinstance(archiv, BaseException):
        treffer += [AlbumTreffer(quelle="archiv", name=r["name"], kuenstler=r["kuenstler"], jahr=r["jahr"], titelzahl=r["titelzahl"],
                                 vorschau=musikarchiv.COVER.format(kennung=r["kennung"], groesse=250),
                                 bild=musikarchiv.COVER.format(kennung=r["kennung"], groesse=500)) for r in archiv]
    if not isinstance(dienst, BaseException):
        treffer += [AlbumTreffer(quelle="dienst", name=a.get("title") or "", kuenstler=(a.get("artist") or {}).get("name") or "",
                                 titelzahl=int(a.get("nb_tracks") or 0), vorschau=a.get("cover_medium") or "", bild=a.get("cover_xl") or "")
                    for a in dienst.get("data", []) if a.get("title")]
    # das Archiv führt jede Auflage einzeln: gleiche Angaben nur einmal
    gesehen: set[tuple] = set()
    treffer = [x for x in treffer if (k := (x.quelle, x.name, x.kuenstler, x.jahr, x.titelzahl)) not in gesehen and not gesehen.add(k)]
    for x in treffer:
        x.passt = bool(titel) and musikarchiv.gleicher_albumname(x.name, titel) and (
            kompakt(x.kuenstler) == kompakt(kuenstler) or _sampler(x.kuenstler) or x.kuenstler == musikarchiv.VERSCHIEDENE)
    return sorted(treffer, key=lambda x: not x.passt)
