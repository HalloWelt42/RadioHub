"""
Covervorschläge aus dem Netz (RAD-181): fehlt einem Abo das Bild (etwa einer eigenen Hörspielsammlung), sucht die App nach
dem Titel und zeigt Vorschläge zur Wahl; das gewählte wird das eigene Cover des Abos (PodcastService.eigenes_bild_setzen).

Quellen sind der iTunes-Katalog (Hörspiele stehen dort als Alben und Hörbücher, Bilder bis 600 Bildpunkte) und die
Wikipedia (Bild des Artikels). Jede Quelle ist eine Funktion in QUELLEN; was eine nicht liefert, fehlt nur in der Liste.
Übernommen wird ein Bild nur von den Bildservern dieser Quellen (ERLAUBTE_BILDSERVER), nie von beliebigen Adressen.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable
from urllib.parse import urlsplit

import httpx

log = logging.getLogger("radiohub.coversuche")

ITUNES = "https://itunes.apple.com/search"
WIKIPEDIA = "https://de.wikipedia.org/w/api.php"
#: Bildserver, von denen ein gewählter Vorschlag geladen werden darf (der Rechner selbst oder einer darunter)
ERLAUBTE_BILDSERVER = ("mzstatic.com", "upload.wikimedia.org", "dzcdn.net", "coverartarchive.org", "archive.org")
#: so viele Weiterleitungen folgt laden() (die Cover des Musikarchivs liegen hinter einer), jede nur zu erlaubten Servern
WEITERLEITUNGEN = 3
FRIST = httpx.Timeout(15.0)
KENNUNG = {"User-Agent": "RadioHub/1.0 (Coversuche)"}


@dataclass(frozen=True)
class Covervorschlag:
    quelle: str
    titel: str
    bild: str


Quelle = Callable[[httpx.AsyncClient, str], Awaitable[list[Covervorschlag]]]


async def _itunes(client: httpx.AsyncClient, suchtext: str) -> list[Covervorschlag]:
    vorschlaege = []
    for art in ("album", "audiobook"):
        antwort = await client.get(ITUNES, params={"term": suchtext, "entity": art, "country": "DE", "limit": 8},
                                   timeout=FRIST, headers=KENNUNG)
        for t in antwort.json().get("results", []) if antwort.status_code == 200 else []:
            bild = (t.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
            if bild:
                vorschlaege.append(Covervorschlag("iTunes", t.get("collectionName") or "", bild))
    return vorschlaege


async def _wikipedia(client: httpx.AsyncClient, suchtext: str) -> list[Covervorschlag]:
    antwort = await client.get(WIKIPEDIA, timeout=FRIST, headers=KENNUNG, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": suchtext, "gsrlimit": 6,
        "prop": "pageimages", "piprop": "original"})
    seiten = (antwort.json().get("query") or {}).get("pages", {}) if antwort.status_code == 200 else {}
    return [Covervorschlag("Wikipedia", s.get("title", ""), s["original"]["source"])
            for s in sorted(seiten.values(), key=lambda s: s.get("index", 0)) if s.get("original", {}).get("source")]


QUELLEN: dict[str, Quelle] = {"iTunes": _itunes, "Wikipedia": _wikipedia}


async def vorschlaege(client: httpx.AsyncClient, suchtext: str) -> list[Covervorschlag]:
    """Vorschläge aller Quellen, je Bild einmal; eine Quelle, die nicht antwortet, fehlt nur."""
    ergebnisse = await asyncio.gather(*(q(client, suchtext) for q in QUELLEN.values()), return_exceptions=True)
    gesehen, alle = set(), []
    for name, ergebnis in zip(QUELLEN, ergebnisse):
        if isinstance(ergebnis, BaseException):
            log.info("Coversuche %s: %s", name, ergebnis)
            continue
        for v in ergebnis:
            if v.bild not in gesehen:
                gesehen.add(v.bild)
                alle.append(v)
    return alle


def erlaubt(adresse: str) -> bool:
    """Nur https und nur die Bildserver der Quellen."""
    teile = urlsplit(adresse)
    rechner = teile.hostname or ""
    return teile.scheme == "https" and any(rechner == e or rechner.endswith("." + e) for e in ERLAUBTE_BILDSERVER)


async def laden(client: httpx.AsyncClient, adresse: str, hoechstens: int) -> bytes:
    """Das Bild eines Vorschlags; ValueError, wenn die Adresse nicht erlaubt oder das Bild zu groß ist."""
    if not erlaubt(adresse):
        raise ValueError("Bilder werden nur von den Bildservern der Coversuche übernommen")
    for _ in range(WEITERLEITUNGEN + 1):
        antwort = await client.get(adresse, timeout=FRIST, headers=KENNUNG, follow_redirects=False)
        if not antwort.is_redirect:
            break
        adresse = str(antwort.next_request.url) if antwort.next_request else ""
        if not erlaubt(adresse):
            raise ValueError("Die Weiterleitung führt nicht zu einem Bildserver der Coversuche")
    antwort.raise_for_status()
    if len(antwort.content) > hoechstens:
        raise ValueError("Das Bild ist zu groß")
    return antwort.content


__all__ = ["Covervorschlag", "QUELLEN", "vorschlaege", "erlaubt", "laden"]
