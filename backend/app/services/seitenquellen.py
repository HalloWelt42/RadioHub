"""
Seitenquellen (RAD-176): Abos, deren vollständige Folgenliste nicht im Feed steht, sondern auf einer Webseite des Anbieters.

Manche Sendungen führen im Feed nur die letzten Folgen, die ganze Reihe aber offen auf ihrer Seite (CC2: 5 im Feed, 712 auf
der Seite "Audiosendungen"). Für solche Adressen liest eine Seitenquelle die Seite und liefert dieselben Angaben wie ein
zerlegter Feed (Titel, Autor, Beschreibung, Bild, Folgen). Das Abo trägt die Adresse der Seite als feed_url; Abonnieren und
Aktualisieren laufen unverändert, nur das Lesen fragt zuerst, ob eine Seitenquelle die Adresse kennt.

Jede Quelle kennt ihre Seite: eine Klasse je Anbieter, eingetragen in QUELLEN. Das Zerlegen ist eine reine Funktion, damit
es sich ohne Netz prüfen lässt.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional, Protocol

import httpx

#: zerlegt einen RSS-Feed in Angaben und Folgen (PodcastService._feed_zerlegen); für Angaben aus dem Feed des Anbieters
FeedZerleger = Callable[[bytes], Optional[dict]]


class Seitenquelle(Protocol):
    name: str

    def passt(self, adresse: str) -> bool:
        """True, wenn diese Quelle die Seite unter `adresse` liest."""

    async def lesen(self, client: httpx.AsyncClient, adresse: str, feed_zerlegen: FeedZerleger) -> Optional[dict]:
        """Angaben und Folgen wie ein zerlegter Feed; None, wenn die Seite nicht zu lesen ist."""


@dataclass(frozen=True)
class SeitenFolge:
    nummer: str
    datum: str                      # ISO 8601, Ortszeit ohne Zone wie published_at
    themen: list[str] = field(default_factory=list)
    ton: str = ""

    def als_folge(self) -> dict:
        titel = f"Folge {self.nummer}" + (f" - {self.themen[0]}" if self.themen else "")
        return {"guid": self.ton, "title": titel, "description": "\n".join(self.themen), "audio_url": self.ton,
                "duration": 0, "published_at": self.datum, "image_url": "", "transcript_url": "", "chapters_url": "",
                "groesse": 0}


# ----- CC2 (Computerclub Zwei)

CC2_SEITE = "https://cc2.tv/daten/20161213180453.php"
CC2_FEED = "https://cc2.tv/feed.xml"
CC2_DATEIEN = "https://cczwei.mirror.speedpartner.de/cc2audio/"
_CC2_EINTRAG = re.compile(r'<ul class="blockchen">\s*([0-9.\-]+):\s*Folge\s+(\d+)(.*?)</ul>', re.S)
#: Hauptfassung einer Folge (MP3, 128 kBit/s): CC-Zwei-N, 550 bis 555 auch CC2-N; -low (32 kBit/s) und Teile (500a) nicht
_CC2_DATEI = re.compile(r"^CC(?:-Zwei|2)-(\d+)\.mp3$")
_VERZEICHNISZEILE = re.compile(r'<a href="([^"/?]+)">[^<]*</a>\s*</td><td align="right">(\d{4}-\d\d-\d\d)')
_LINK = re.compile(r"<a\b[^>]*>.*?</a>", re.S)


def _datum(text: str) -> str:
    """2026-12-7, 2026-12-07 oder 27.02.2017 nach ISO; leer, wenn es keins ist."""
    for muster in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text.strip(), muster).strftime("%Y-%m-%dT00:00:00")
        except ValueError:
            pass
    return ""


@dataclass(frozen=True)
class _Eintrag:
    datum: str
    themen: list[str]
    dateien: list[str]


def _cc2_eintraege(seite: str) -> dict[int, _Eintrag]:
    """Einträge der Seite je Nummer. Eine Wiederholung (416 im Januar 2026) zählt mit ihrem ersten Datum; Themen kommen
    von dem Eintrag, der welche hat."""
    je_nummer: dict[int, _Eintrag] = {}
    for datum, nummer, rest in _CC2_EINTRAG.findall(seite):
        themen = [t for t in (html.unescape(re.sub(r"<[^>]+>", "", z)).strip()
                              for z in re.split(r"<br\s*/?>|</li>|<li>", _LINK.sub("", rest))) if t]
        dateien = [d.rsplit("/", 1)[-1] for d in re.findall(r'href="([^"]+\.mp3)"', rest)]
        neu, alt = _Eintrag(_datum(datum), themen, dateien), je_nummer.get(int(nummer))
        if alt is not None:
            frueher, spaeter = sorted((alt, neu), key=lambda e: e.datum or "9")
            neu = _Eintrag(frueher.datum, frueher.themen or spaeter.themen, frueher.dateien + spaeter.dateien)
        je_nummer[int(nummer)] = neu
    return je_nummer


def cc2_folgen(seite: str, verzeichnis: str) -> list[SeitenFolge]:
    """Folgen von CC2: welche es gibt, sagt das Dateiverzeichnis (die Seite verlinkt 695 falsch, führt 431 im Eintrag
    von 432 und 8 gar nicht); Datum und Themen sagt die Seite. Ohne Eintrag liegt die Folge zeitlich zwischen ihren
    Nachbarn (das Datum der Datei ist oft das eines späteren Hochladens), ohne Nachbarn gilt das Datum der Datei."""
    dateien: dict[int, list[tuple[str, str]]] = {}
    for name, geaendert in _VERZEICHNISZEILE.findall(verzeichnis):
        treffer = _CC2_DATEI.match(name)
        if treffer:
            dateien.setdefault(int(treffer.group(1)), []).append((name, geaendert))
    eintraege = _cc2_eintraege(seite)
    folgen = []
    for nummer in sorted(dateien):
        eintrag = eintraege.get(nummer)
        vorhanden = dict(dateien[nummer])
        # die Datei, die die Seite nennt; sonst CC-Zwei-N vor CC2-N
        name = next((d for d in (eintrag.dateien if eintrag else []) if d in vorhanden),
                    min(vorhanden, key=lambda n: (not n.startswith("CC-Zwei-"), n)))
        datum = (eintrag.datum if eintrag else "") or _zwischen(eintraege.get(nummer - 1), eintraege.get(nummer + 1))
        folgen.append(SeitenFolge(nummer=str(nummer), datum=datum or _datum(vorhanden[name]),
                                  themen=eintrag.themen if eintrag else [], ton=CC2_DATEIEN + name))
    return folgen


def _zwischen(vorher: Optional[_Eintrag], nachher: Optional[_Eintrag]) -> str:
    if not (vorher and nachher and vorher.datum and nachher.datum):
        return ""
    a, b = datetime.fromisoformat(vorher.datum), datetime.fromisoformat(nachher.datum)
    return (a + (b - a) / 2).strftime("%Y-%m-%dT%H:%M:%S")


class CC2Audiosendungen:
    name = "CC2 Audiosendungen"

    def passt(self, adresse: str) -> bool:
        return adresse.rstrip("/").split("://", 1)[-1] == CC2_SEITE.split("://", 1)[-1]

    async def lesen(self, client: httpx.AsyncClient, adresse: str, feed_zerlegen: FeedZerleger) -> Optional[dict]:
        seite = await client.get(CC2_SEITE, follow_redirects=True)
        verzeichnis = await client.get(CC2_DATEIEN, follow_redirects=True)
        if seite.status_code != 200 or verzeichnis.status_code != 200:
            return None
        folgen = cc2_folgen(seite.text, verzeichnis.text)
        if not folgen:
            return None
        # Titel, Autor und Bild stehen im Feed des Anbieters; fehlt er, reichen die Folgen
        angaben: dict = {}
        try:
            feed = await client.get(CC2_FEED, follow_redirects=True)
            angaben = (feed_zerlegen(feed.content) if feed.status_code == 200 else None) or {}
        except httpx.HTTPError:
            pass
        return {"title": angaben.get("title") or "CC2tv-Audio", "author": angaben.get("author") or "Wolfgang Rudolph",
                "description": angaben.get("description") or "Computerclub Zwei",
                "image_url": angaben.get("image_url", ""), "categories": angaben.get("categories", []),
                "episodes": [f.als_folge() for f in folgen]}


QUELLEN: list[Seitenquelle] = [CC2Audiosendungen()]


def quelle_fuer(adresse: str) -> Optional[Seitenquelle]:
    return next((q for q in QUELLEN if q.passt(adresse)), None)


__all__ = ["Seitenquelle", "SeitenFolge", "QUELLEN", "quelle_fuer", "cc2_folgen", "CC2_SEITE"]
