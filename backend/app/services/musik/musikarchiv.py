"""Freies Musikarchiv als zweite Quelle des Abgleichs (RAD-182, 18.12.2026: "bessere weitere quelle").

Das Archiv führt Sammel-CDs vollständig mit Titelliste und nennt je Aufnahme die Veröffentlichungen, auf denen sie steht;
damit findet der Abgleich den Namen eines Albums mit Platzhalter ("<Unbekannt>") über seine Titel. Ohne Schlüssel und
Konto; das Archiv verlangt eine Kennung und höchstens eine Anfrage je Sekunde.
"""
from __future__ import annotations

import asyncio
import re
import time

import httpx

from .schluessel import kompakt

ARCHIV = "https://musicbrainz.org/ws/2"
KENNUNG = {"User-Agent": "RadioHub/1.0 (Musikabgleich)", "Accept": "application/json"}
FRIST = httpx.Timeout(20.0)
#: Abstand zweier Anfragen (das Archiv lässt eine je Sekunde zu)
ABSTAND_S = 1.1

_takt = asyncio.Lock()
_zuletzt = 0.0


#: "beschäftigt" (503) heißt beim Archiv: gleich noch einmal; so oft, mit wachsendem Abstand
VERSUCHE = 4


async def _holen(c: httpx.AsyncClient, weg: str, **params: object) -> dict:
    global _zuletzt
    for versuch in range(VERSUCHE):
        async with _takt:
            warten = _zuletzt + ABSTAND_S * (1 + versuch) - time.monotonic()
            if warten > 0:
                await asyncio.sleep(warten)
            try:
                antwort = await c.get(f"{ARCHIV}{weg}", params={**params, "fmt": "json"}, headers=KENNUNG, timeout=FRIST)
            finally:
                _zuletzt = time.monotonic()
        if antwort.status_code not in (429, 503):
            break
    daten = antwort.json() if antwort.status_code == 200 else {}
    return daten if isinstance(daten, dict) else {}


def _wort(text: str) -> str:
    """Für die Suche: in Anführungszeichen, ohne die Zeichen der Suchsprache."""
    return '"' + "".join(" " if z in '"\\' else z for z in text).strip() + '"'


async def alben_mit_titel(c: httpx.AsyncClient, kuenstler: str, titel: str) -> list[tuple[str, str]]:
    """(Kennung, Name) der Veröffentlichungen, auf denen die Aufnahme steht."""
    daten = await _holen(c, "/recording/", query=f"recording:{_wort(titel)} AND artist:{_wort(kuenstler)}", limit=10)
    return [(r["id"], r.get("title") or "") for a in daten.get("recordings", []) for r in a.get("releases", []) if r.get("id")]


async def spuren(c: httpx.AsyncClient, kennung: str) -> list[dict]:
    """Titelliste einer Veröffentlichung im Format des Abgleichs (title, track_position, disk_number)."""
    daten = await _holen(c, f"/release/{kennung}", inc="recordings")
    return [{"title": s.get("title") or "", "track_position": s.get("position") or 0, "disk_number": m.get("position") or 1}
            for m in daten.get("media", []) for s in m.get("tracks", [])]



_KLAMMER = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_BAND = re.compile(r"\b(?:volume|vol)\b\.?", re.IGNORECASE)
#: so heißt im Archiv der Künstler eines Samplers
VERSCHIEDENE = "Various Artists"


def gleicher_albumname(a: str, b: str) -> bool:
    """Gleich ohne Klammerzusätze, Satzzeichen und Schreibweise des Bandes ("Aderlass Vol.8" = "Aderlass, Volume 8")."""
    norm = lambda t: kompakt(_BAND.sub("vol", _KLAMMER.sub("", t or "")))  # noqa: E731
    return bool(norm(a)) and norm(a) == norm(b)


async def album_finden(c: httpx.AsyncClient, kuenstler: str, album: str) -> tuple[str, str, int | None] | None:
    """(Kennung, Name, Jahr) des Albums: vom Künstler oder, als Sampler, von verschiedenen Künstlern; nur bei gleichem Namen."""
    woerter = re.findall(r"\w+", _BAND.sub(" ", _KLAMMER.sub("", album)))
    if not woerter:
        return None
    name = "release:(" + " AND ".join(woerter) + ")"     # einzelne Wörter: "Vol.8" findet auch "Volume 8"
    for anfrage in (f"{name} AND artist:{_wort(kuenstler)}", name):
        daten = await _holen(c, "/release/", query=anfrage, limit=25)
        for r in daten.get("releases", []):
            urheber = " ".join(a.get("name") or "" for a in r.get("artist-credit", []))
            if gleicher_albumname(r.get("title") or "", album) and (kompakt(urheber) == kompakt(kuenstler) or urheber == VERSCHIEDENE):
                datum = str(r.get("date") or "")
                return r["id"], r.get("title") or "", int(datum[:4]) if datum[:4].isdigit() else None
    return None


#: Cover einer Veröffentlichung im Archiv (Weiterleitung zum Bildserver; fehlt es, antwortet die Adresse mit 404)
COVER = "https://coverartarchive.org/release/{kennung}/front-{groesse}"


async def alben_suchen(c: httpx.AsyncClient, text: str) -> list[dict]:
    """Veröffentlichungen zu einem Suchtext (Wörter, "Vol.8" findet "Volume 8"): Kennung, Name, Künstler, Jahr, Titelzahl."""
    woerter = re.findall(r"\w+", _BAND.sub(" ", _KLAMMER.sub("", text)))
    if not woerter:
        return []
    daten = await _holen(c, "/release/", query=" AND ".join(woerter), limit=15)
    return [{"kennung": r["id"], "name": r.get("title") or "", "jahr": int(str(r.get("date") or "")[:4]) if str(r.get("date") or "")[:4].isdigit() else None,
             "kuenstler": " ".join((a.get("name") or "") + (a.get("joinphrase") or "") for a in r.get("artist-credit", [])).strip(),
             "titelzahl": int(r.get("track-count") or 0)} for r in daten.get("releases", []) if r.get("id")]
