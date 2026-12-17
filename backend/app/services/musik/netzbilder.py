"""Bilder aus dem Netz für die Musik (RAD-182, 17.12.2026): Albumcover und Künstlerbilder.

Vorschläge zeigt die Oberfläche zur Wahl. Die Suche für alle fehlenden läuft als Auftrag (Fortschritt, abbrechbar, nach
einem Neustart fortgesetzt) und übernimmt nur, was eindeutig passt: gleicher Künstler und gleiches Album (Zusätze in
Klammern wie "(Deluxe)" zählen nicht). Alles andere bleibt für die Wahl von Hand.

Quellen, alle ohne Schlüssel: ein freier Musikdienst (Alben und Künstler mit großen Bildern), der Musikkatalog der
Coversuche und die Wikipedia. Geladen wird nur von deren Bildservern (coversuche.erlaubt).
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Awaitable, Callable

import httpx
from appkern.auftraege import Art, Kontext, Phase
from pydantic import BaseModel

from ...database import db_session
from .. import coversuche
from ..podcast import EIGENES_BILD_HOECHSTENS as BILD_HOECHSTENS, PodcastService
from . import bestand
from .schluessel import schluessel

log = logging.getLogger(__name__)

ART_BILDER = "musik_bilder_suchen"
MUSIKDIENST = "https://api.deezer.com"
#: Pause zwischen zwei Anfragen der Suche für alle (der Dienst lässt 50 in 5 Sekunden zu, wir bleiben weit darunter)
PAUSE_S = 0.5
_KLAMMER = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_LEERES_BILD = "/artist//"         # so sieht die Adresse aus, wenn der Dienst kein Künstlerbild hat


class Netzbild(BaseModel):
    quelle: str
    titel: str
    bild: str
    #: Künstler (und Album) stimmen mit dem gesuchten überein
    passt: bool = False


@dataclass(frozen=True)
class Fund:
    kuenstler: str
    name: str                 # Album oder Künstler
    bild: str
    kennung: str = ""         # Kennung beim Musikdienst (für den Abgleich)


def vergleichsname(text: str) -> str:
    """Für den Abgleich: ohne Zusätze in Klammern ("Bodypop (Special Edition)" = "Bodypop")."""
    return schluessel(_KLAMMER.sub("", text or ""))


def album_passt(kuenstler: str, album: str, f: Fund) -> bool:
    return schluessel(f.kuenstler) == schluessel(kuenstler) and vergleichsname(f.name) == vergleichsname(album)


#: Netzclient (von betrieb gesetzt: der gemeinsame der App)
netz: Callable[[], Awaitable[httpx.AsyncClient]] | None = None


async def client() -> httpx.AsyncClient:
    if netz is None:
        raise RuntimeError("Kein Netzzugang eingerichtet")
    return await netz()


async def dienst_holen(c: httpx.AsyncClient, weg: str, **params: object) -> dict:
    antwort = await c.get(f"{MUSIKDIENST}{weg}", params=params, timeout=coversuche.FRIST, headers=coversuche.KENNUNG)
    daten = antwort.json() if antwort.status_code == 200 else {}
    return daten if isinstance(daten, dict) and not daten.get("error") else {}


async def dienst_alben(c: httpx.AsyncClient, suchtext: str) -> list[Fund]:
    daten = await dienst_holen(c, "/search/album", q=suchtext, limit=12)
    return [Fund((a.get("artist") or {}).get("name", ""), a.get("title", ""), a.get("cover_xl") or "", str(a.get("id", "")))
            for a in daten.get("data", []) if a.get("cover_xl")]


async def dienst_kuenstler(c: httpx.AsyncClient, name: str) -> list[Fund]:
    daten = await dienst_holen(c, "/search/artist", q=name, limit=8)
    return [Fund(k.get("name", ""), k.get("name", ""), k.get("picture_xl") or "", str(k.get("id", "")))
            for k in daten.get("data", []) if k.get("picture_xl") and _LEERES_BILD not in k["picture_xl"]]


async def katalog_alben(c: httpx.AsyncClient, suchtext: str) -> list[Fund]:
    antwort = await c.get(coversuche.ITUNES, params={"term": suchtext, "entity": "album", "country": "DE", "limit": 12},
                          timeout=coversuche.FRIST, headers=coversuche.KENNUNG)
    if antwort.status_code != 200:
        return []
    return [Fund(t.get("artistName") or "", t.get("collectionName") or "", b.replace("100x100bb", "600x600bb"))
            for t in antwort.json().get("results", []) if (b := t.get("artworkUrl100") or "")]


def _eindeutig(bilder: list[Netzbild]) -> list[Netzbild]:
    gesehen: set[str] = set()
    return sorted((b for b in bilder if not (b.bild in gesehen or gesehen.add(b.bild))), key=lambda b: not b.passt)


async def album_vorschlaege(album_id: str, suchtext: str | None = None) -> list[Netzbild]:
    a = bestand.album(album_id)
    kuenstler = a.kuenstler or ""
    such = (suchtext or f"{kuenstler} {a.titel}").strip()
    c = await client()
    dienst, katalog, netzweit = await asyncio.gather(dienst_alben(c, such), katalog_alben(c, such),
                                                     coversuche.vorschlaege(c, such), return_exceptions=True)
    alle: list[Netzbild] = []
    for name, funde in (("Musikdienst", dienst), ("Katalog", katalog)):
        if not isinstance(funde, BaseException):
            alle += [Netzbild(quelle=name, titel=f"{f.kuenstler}: {f.name}", bild=f.bild, passt=album_passt(kuenstler, a.titel, f))
                     for f in funde]
    if not isinstance(netzweit, BaseException):
        alle += [Netzbild(quelle=v.quelle, titel=v.titel, bild=v.bild) for v in netzweit if v.quelle != "iTunes"]
    return _eindeutig(alle)


async def kuenstler_vorschlaege(kuenstler_id: str, suchtext: str | None = None) -> list[Netzbild]:
    k = bestand.kuenstler_seite(kuenstler_id, top=1)
    such = (suchtext or k.name).strip()
    c = await client()
    dienst, netzweit = await asyncio.gather(dienst_kuenstler(c, such), coversuche.vorschlaege(c, such), return_exceptions=True)
    alle: list[Netzbild] = []
    if not isinstance(dienst, BaseException):
        alle += [Netzbild(quelle="Musikdienst", titel=f.name, bild=f.bild, passt=schluessel(f.name) == schluessel(k.name))
                 for f in dienst]
    if not isinstance(netzweit, BaseException):
        alle += [Netzbild(quelle=v.quelle, titel=v.titel, bild=v.bild) for v in netzweit if v.quelle == "Wikipedia"]
    return _eindeutig(alle)


async def bild_laden(adresse: str) -> tuple[bytes, str]:
    inhalt = await coversuche.laden(await client(), adresse, BILD_HOECHSTENS)
    typ = PodcastService.bildtyp(inhalt)
    if typ is None:
        raise ValueError("Das ist kein Bild")
    return inhalt, typ


def alben_ohne_bild() -> list[tuple[str, str, str]]:
    """(id, Künstler, Album) der Alben eines Künstlers ohne Bild, nach id (feste Reihenfolge fürs Fortsetzen)."""
    with db_session() as conn:
        return [(z[0], z[1], z[2]) for z in conn.execute(
            """SELECT a.id, k.name, a.titel FROM musik_album a JOIN musik_kuenstler k ON k.id = a.kuenstler_id
               WHERE a.id NOT IN (SELECT album_id FROM musik_albumbild) ORDER BY a.id""")]


def kuenstler_ohne_bild() -> list[tuple[str, str]]:
    with db_session() as conn:
        return [(z[0], z[1]) for z in conn.execute(
            "SELECT id, name FROM musik_kuenstler WHERE id NOT IN (SELECT kuenstler_id FROM musik_kuenstlerbild) ORDER BY id")]


class BilderErgebnis(BaseModel):
    cover: int
    kuenstlerbilder: int
    alben_ohne_bild: int
    kuenstler_ohne_bild: int


async def _uebernehmen(c: httpx.AsyncClient, adresse: str) -> tuple[bytes, str] | None:
    inhalt = await coversuche.laden(c, adresse, BILD_HOECHSTENS)
    typ = PodcastService.bildtyp(inhalt)
    return (inhalt, typ) if typ else None


async def _bilder_suchen(k: Kontext) -> BilderErgebnis:
    """Erst die Cover, dann die Künstlerbilder; je Schritt wird gemerkt, wie weit es ist."""
    z = k.zwischenstand
    c = await client()
    cover, bilder = int(z.get("cover", 0)), int(z.get("kuenstlerbilder", 0))
    alben = [a for a in alben_ohne_bild() if a[0] > str(z.get("album_ab", ""))]
    kuenstler = [x for x in kuenstler_ohne_bild() if x[0] > str(z.get("kuenstler_ab", ""))]
    gesamt = max(1, len(alben) + len(kuenstler))
    for i, (album_id, name, titel) in enumerate(alben):
        await k.pruefen()
        await k.fortschritt(i / gesamt, f"{name}: {titel}", phase="cover" if i == 0 else None)
        try:
            treffer = next((f for f in await dienst_alben(c, f"{name} {titel}") if album_passt(name, titel, f)), None)
            if treffer and (b := await _uebernehmen(c, treffer.bild)) and bestand.albumbild_setzen(album_id, *b, nur_wenn_leer=True):
                cover += 1
        except (httpx.HTTPError, ValueError) as f:
            log.info("radio.musik: Cover für %s nicht geholt (%s)", titel, f)
        await k.merken(album_ab=album_id, cover=cover)
        await asyncio.sleep(PAUSE_S)
    for i, (kuenstler_id, name) in enumerate(kuenstler):
        await k.pruefen()
        await k.fortschritt((len(alben) + i) / gesamt, name, phase="kuenstler" if i == 0 else None)
        try:
            treffer = next((f for f in await dienst_kuenstler(c, name) if schluessel(f.name) == schluessel(name)), None)
            if treffer and (b := await _uebernehmen(c, treffer.bild)) and kuenstlerbild_setzen(kuenstler_id, *b, nur_wenn_leer=True):
                bilder += 1
        except (httpx.HTTPError, ValueError) as f:
            log.info("radio.musik: Bild für %s nicht geholt (%s)", name, f)
        await k.merken(kuenstler_ab=kuenstler_id, kuenstlerbilder=bilder)
        await asyncio.sleep(PAUSE_S)
    return BilderErgebnis(cover=cover, kuenstlerbilder=bilder, alben_ohne_bild=len(alben_ohne_bild()),
                          kuenstler_ohne_bild=len(kuenstler_ohne_bild()))


def kuenstlerbild(kuenstler_id: str) -> tuple[bytes, str] | None:
    with db_session() as conn:
        z = conn.execute("SELECT inhalt, typ FROM musik_kuenstlerbild WHERE kuenstler_id = ?", (kuenstler_id,)).fetchone()
    return (z[0], z[1]) if z else None


def kuenstlerbild_setzen(kuenstler_id: str, inhalt: bytes, typ: str, nur_wenn_leer: bool = False) -> bool:
    with db_session() as conn:
        if conn.execute("SELECT 1 FROM musik_kuenstler WHERE id = ?", (kuenstler_id,)).fetchone() is None:
            raise bestand.MusikFehler("Künstler nicht gefunden", 404)
        if nur_wenn_leer:
            return conn.execute("INSERT OR IGNORE INTO musik_kuenstlerbild (kuenstler_id, inhalt, typ) VALUES (?, ?, ?)",
                                (kuenstler_id, inhalt, typ)).rowcount > 0
        conn.execute("""INSERT INTO musik_kuenstlerbild (kuenstler_id, inhalt, typ) VALUES (?, ?, ?) ON CONFLICT(kuenstler_id)
                        DO UPDATE SET inhalt = excluded.inhalt, typ = excluded.typ""", (kuenstler_id, inhalt, typ))
        return True


def arten() -> list[Art]:
    return [Art(name=ART_BILDER, titel="Cover und Künstlerbilder suchen", arbeit=_bilder_suchen, fortsetzbar=True,
                nach_neustart="fortsetzen", hoechstens=1, gegenstand=lambda e: "musik:bilder",
                phasen=[Phase(schluessel="cover", titel="Albumcover", symbol="compact-disc"),
                        Phase(schluessel="kuenstler", titel="Künstlerbilder", symbol="user")])]
