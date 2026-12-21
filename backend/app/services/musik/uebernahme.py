"""Eine Tondatei in die Sammlung nehmen: lesen, prüfen, in der Ablage ablegen, eintragen.

Reihenfolge: Prüfsumme (dieselbe Datei kommt nie zweimal), Sperrliste (abgelehnt, was gelöscht und gesperrt wurde), dann
Künstler über seine Schreibweise, Album, Titel (gleicher Name und passende Länge: neue Fassung eines vorhandenen Titels).
Die Datei liegt danach unter Musik/<Künstler>/<Album>/ in der Ablage; der Eintrag entsteht erst, wenn sie dort liegt.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import sqlite3
from pathlib import Path, PurePosixPath
from typing import Optional

from ...ablage import ablage, orte
from ...ablage.port import AblageFehler
from ...database import db_session
from ..podcast import EIGENES_BILD_HOECHSTENS as BILD_HOECHSTENS, PodcastService
from . import bestand, tags
from .modell import Angaben, Ergebnis, KuenstlerGeloescht
from .schluessel import kein_kuenstler, schluessel

log = logging.getLogger(__name__)

#: Albumkünstler, die für viele Künstler stehen: das Album ist ein Sampler und gehört keinem Künstler
SAMPLER = {"various artists", "various", "verschiedene", "verschiedene interpreten", "va"}


def pruefsumme(datei: Path) -> str:
    h = hashlib.sha256()
    with datei.open("rb") as d:
        for teil in iter(lambda: d.read(1 << 20), b""):
            h.update(teil)
    return h.hexdigest()


def _endung(dateiname: str, angaben: Angaben) -> str:
    e = PurePosixPath(dateiname).suffix.lower()
    return e if 2 <= len(e) <= 6 else f".{angaben.format.lower()}"


def _name_des_kuenstlers(text: str) -> str:
    """Der Name, unter dem die Schreibweise schon steht (für den Ordner), sonst der Text selbst."""
    with db_session() as conn:
        z = conn.execute("""SELECT k.name FROM musik_schreibweise s JOIN musik_kuenstler k ON k.id = s.kuenstler_id
                            WHERE s.schluessel = ?""", (schluessel(text),)).fetchone()
    return z[0] if z else text


async def eingebettetes_cover(datei: Path) -> tuple[bytes, str] | None:
    """Das Bild, das in der Tondatei steckt (Cover im Tag), oder None."""
    prozess = await asyncio.create_subprocess_exec(
        "ffmpeg", "-v", "quiet", "-i", str(datei), "-an", "-frames:v", "1", "-c:v", "copy", "-f", "image2pipe", "-",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        aus, _ = await asyncio.wait_for(prozess.communicate(), 30)
    except asyncio.TimeoutError:
        prozess.kill()
        return None
    typ = PodcastService.bildtyp(aus or b"")
    return (aus, typ) if typ and len(aus) <= BILD_HOECHSTENS else None


def _eintragen(a: Angaben, kuenstler: str, pfad: str, summe: str, groesse: int) -> tuple[str, str, bool, str | None]:
    aid = None
    with db_session() as conn:
        # "Fedez, Robert Miles": der bekannte Künstler, der Rest des Namens fällt weg (bestand.hauptkuenstler)
        kuenstler = bestand.hauptkuenstler(conn, kuenstler, a.albumkuenstler, a.titel)
        gaeste = a.gaeste
        kid, sch = bestand.kuenstler_fuer(conn, kuenstler)
        tid, neu = bestand.titel_fuer(conn, kid, sch, a.titel, a.dauer_s, a.zusatz, gaeste)
        if a.genre:
            conn.execute("UPDATE musik_titel SET genre = ? WHERE id = ? AND genre = ''", (a.genre, tid))
        if a.album:
            albumname = a.albumkuenstler or kuenstler
            if schluessel(albumname) in SAMPLER or kein_kuenstler(albumname):
                aid = bestand.album_fuer(conn, a.album, None, "", a.jahr)
            elif schluessel(albumname) == schluessel(kuenstler):
                aid = bestand.album_fuer(conn, a.album, kid, sch, a.jahr)
            else:
                akid, asch = bestand.kuenstler_fuer(conn, albumname)
                aid = bestand.album_fuer(conn, a.album, akid, asch, a.jahr)
            bestand.platz_setzen(conn, aid, tid, a.scheibe, a.nummer)
        bestand.sammelalbum_richten(conn, [kid])
        fid = bestand.fassung_eintragen(conn, tid, pfad, summe, groesse, a.model_dump())
    return tid, fid, neu, aid


# Gleichzeitige Übernahmen (mehrere Dateien parallel): Eintragen nur nacheinander, damit zwei Fassungen desselben Titels
# nicht zwei Titel anlegen; ein Zielpfad gehört während Wahl und Ablage nur einer Übernahme.
_EINTRAGEN = asyncio.Lock()
_ZIELE: dict[str, tuple[asyncio.Lock, int]] = {}


@contextlib.asynccontextmanager
async def _ziel_allein(ziel: str):
    """Ein Zielpfad gehört während Wahl und Ablage nur einer Übernahme; die Sperre verschwindet mit dem letzten Nutzer."""
    k = ziel.casefold()
    sperre, nutzer = _ZIELE.get(k, (asyncio.Lock(), 0))
    _ZIELE[k] = (sperre, nutzer + 1)
    try:
        async with sperre:
            yield
    finally:
        sperre, nutzer = _ZIELE[k]
        if nutzer <= 1:
            del _ZIELE[k]
        else:
            _ZIELE[k] = (sperre, nutzer - 1)


async def uebernehmen(datei: Path, dateiname: str = "", ordner: tuple[str, ...] = ()) -> Ergebnis:
    """Die lokale Datei in die Sammlung nehmen; sie selbst bleibt liegen (der Aufrufer räumt sie weg)."""
    summe = await asyncio.to_thread(pruefsumme, datei)
    angaben = await tags.lesen(datei, dateiname, ordner)
    kuenstler = angaben.kuenstler or angaben.albumkuenstler or "Unbekannt"
    with db_session() as conn:
        da = bestand.fassung_mit_summe(conn, summe)
        if da:
            return Ergebnis(art="schon_da", titel_id=da["titel_id"], fassung_id=da["id"], pfad=da["pfad"],
                            meldung="Diese Datei ist schon in der Sammlung")
        if bestand.gesperrt(conn, kuenstler, angaben.titel, summe):
            return Ergebnis(art="abgelehnt", meldung=f"{kuenstler} - {angaben.titel} steht auf der Sperrliste")
    ordnername = angaben.albumkuenstler if angaben.album and angaben.albumkuenstler else kuenstler
    dateititel = f"{angaben.titel} ({angaben.zusatz})" if angaben.zusatz else angaben.titel   # Fassungen unterscheidbar
    ziel = orte.musikdatei(_name_des_kuenstlers(ordnername), angaben.album or None, angaben.nummer, dateititel,
                           _endung(dateiname or datei.name, angaben))
    ablage_ = ablage()
    async with _ziel_allein(ziel):
        pfad = await ablage_.freier_pfad(ziel)
        eintrag = await ablage_.ablegen(pfad, datei)
    try:
        async with _EINTRAGEN:
            tid, fid, neu, album_id = await asyncio.to_thread(_eintragen, angaben, kuenstler, pfad, summe, eintrag.groesse)
    except sqlite3.IntegrityError:
        # gleichzeitig dieselbe Datei: die andere Übernahme hat gewonnen, diese Ablage war doppelt
        await ablage_.loeschen(pfad)
        log.info("Musik: %s kam gleichzeitig zweimal, die zweite Ablage liegt im Papierkorb", pfad)
        return Ergebnis(art="schon_da", meldung="Diese Datei ist schon in der Sammlung")
    if album_id and bestand.albumbild(album_id) is None and (bild := await eingebettetes_cover(datei)):
        bestand.albumbild_setzen(album_id, *bild, nur_wenn_leer=True)
    return Ergebnis(art="neu" if neu else "fassung", titel_id=tid, fassung_id=fid, pfad=pfad,
                    meldung="Neuer Titel" if neu else "Weitere Fassung eines vorhandenen Titels")


async def titel_loeschen(titel_id: str) -> list[str]:
    """Titel aus der Sammlung nehmen und seine Dateien in den Papierkorb der Ablage legen; liefert die Pfade."""
    pfade = await asyncio.to_thread(bestand.titel_entfernen, titel_id)
    for pfad in pfade:
        await ablage().loeschen(pfad)
    return pfade


#: so viele Dateien gehen zugleich in den Papierkorb der Ablage
ZUGLEICH_IN_DEN_PAPIERKORB = 4


async def kuenstler_loeschen(kuenstler_id: str, titel_ids: list[str]) -> KuenstlerGeloescht:
    """Alles eines Künstlers aus der Sammlung (RAD-197) und alle Dateien in den Papierkorb der Ablage. Die Sammlung ändert
    sich zuerst in einem Zug; geht eine Datei danach nicht in den Papierkorb, steht sie im Ergebnis und im Protokoll."""
    pfade = await asyncio.to_thread(bestand.kuenstler_entfernen, kuenstler_id, titel_ids)
    ablage_ = ablage()
    tor = asyncio.Semaphore(ZUGLEICH_IN_DEN_PAPIERKORB)

    async def weg(pfad: str) -> Optional[str]:
        async with tor:
            try:
                await ablage_.loeschen(pfad)
                return None
            except AblageFehler as f:   # die Datei bleibt liegen und wird genannt
                log.warning("Musik: %s ging nicht in den Papierkorb: %s", pfad, f)
                return pfad

    fehl = [p for p in await asyncio.gather(*(weg(p) for p in pfade)) if p]
    return KuenstlerGeloescht(titelzahl=len(titel_ids), pfade=[p for p in pfade if p not in fehl], fehlgeschlagen=fehl)


async def fassung_entfernen(fassung_id: str) -> str:
    """Schwächere Fassung aus der Sammlung, ihre Datei in den Papierkorb der Ablage."""
    pfad = await asyncio.to_thread(bestand.fassung_entfernen, fassung_id)
    await ablage().loeschen(pfad)
    return pfad
