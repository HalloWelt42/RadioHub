"""
Seitenquellen (RAD-176): Abos, deren vollständige Folgenliste nicht im Feed steht, sondern auf einer Webseite des Anbieters.

Manche Sendungen führen im Feed nur die letzten Folgen, die ganze Reihe aber offen auf ihrer Seite (CC2: 5 im Feed, 712 auf
der Seite "Audiosendungen"). Für solche Adressen liest eine Seitenquelle die Seite und liefert dieselben Angaben wie ein
zerlegter Feed (Titel, Autor, Beschreibung, Bild, Folgen). Das Abo trägt die Adresse der Seite als feed_url; Abonnieren und
Aktualisieren laufen unverändert, nur das Lesen fragt zuerst, ob eine Seitenquelle die Adresse kennt.

Jede Quelle kennt ihre Seite: eine Klasse je Anbieter, eingetragen in QUELLEN. Das Zerlegen ist eine reine Funktion, damit
es sich ohne Netz prüfen lässt.

Große Bestände (das Portal freie-radios.net: rund 90.000 Beiträge auf 450 Seiten) liest eine Quelle nicht auf einmal: sie
bekommt die Kennungen (guid), die das Abo schon hat (`bekannt`), und liest je Abruf höchstens `seiten` Seiten, zuerst das
Neue oben, dann weiter unten, wo der Bestand endet. So füllt sich das Abo über mehrere Abrufe, schonend für den Anbieter.
"""
from __future__ import annotations

import html
import re
import logging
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

    async def lesen(self, client: httpx.AsyncClient, adresse: str, feed_zerlegen: FeedZerleger,
                    bekannt: frozenset[str] = frozenset(), seiten: int = 10) -> Optional[dict]:
        """Angaben und Folgen wie ein zerlegter Feed; None, wenn die Seite nicht zu lesen ist. `bekannt`: Kennungen, die das
        Abo schon hat; `seiten`: höchstens so viele Seiten je Abruf (für Quellen, die in Seiten blättern)."""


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

    async def lesen(self, client: httpx.AsyncClient, adresse: str, feed_zerlegen: FeedZerleger,
                    bekannt: frozenset[str] = frozenset(), seiten: int = 10) -> Optional[dict]:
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


# ----- freie-radios.net (Audioportal Freier Radios, RAD-177)

FRN_ARCHIV = "https://www.freie-radios.net/portal/archiv.php"
FRN_BASIS = "https://www.freie-radios.net"
FRN_JE_SEITE = 100                 # 200 je Seite brauchen beim Portal zeitweise über 30 s, 100 meist 3 s (gemessen 16.12.2026)
FRN_FRIST = httpx.Timeout(30.0, read=120.0)
FRN_VERSUCHE = 2
FRN_UEBERLAPPUNG = 20               # so viele Beiträge liest der Abruf unten doppelt, falls das Portal welche entfernt hat
log = logging.getLogger("radiohub.seitenquellen")

_FRN_KARTE = re.compile(r'<div class="card mx-2 my-2">(.*?)</div>\s*</div>', re.S)
_FRN_KOPF = re.compile(r'<span class="date">([^<]*)</span>\s*<h5 class="card-title (btitel\w*)"><a href=\'/(\d+)\'[^>]*>(.*?)</a>', re.S)
_FRN_RADIO = re.compile(r"<img [^>]*class='logo' alt='([^']*)'")
_FRN_TEXT = re.compile(r'<p class="card-text">(.*?)</p>', re.S)
_FRN_AUTOR = re.compile(r'<span class="left">\s*<b>(.*?)</b><br />(.*?)</span>', re.S)
_FRN_LAENGE = re.compile(r'<span class="right">\s*<b>([\d:]+)')


#: Datumsangaben, die das Portal als Platzhalter führt (kein echtes Datum)
FRN_KEIN_DATUM = {"00.00.0000", "01.01.1977"}


@dataclass(frozen=True)
class FrnBeitrag:
    """Ein Beitrag im Portal. Ton: `offen` (download.php leitet auf die Datei weiter), `intern` (nur für Radios freigegeben,
    btitel_restricted) oder `fehlt` (das Portal hat keine Datei, btitel_unknown)."""
    kennung: int
    titel: str
    datum: str                      # ISO 8601 oder leer (das Portal führt manche ohne Datum: 00.00.0000)
    radio: str = ""
    autor: str = ""
    text: str = ""
    dauer_s: int = 0
    ton: str = "offen"

    @property
    def guid(self) -> str:
        return f"{FRN_BASIS}/{self.kennung}"

    def als_folge(self, datum: str) -> dict:
        kopf = " · ".join(t for t in (self.radio, self.autor) if t)
        hinweis = {"intern": "Nur für Radios freigegeben, öffentlich nicht zu hören.",
                   "fehlt": "Das Portal hat zu diesem Beitrag keine Tondatei."}.get(self.ton, "")
        return {"guid": self.guid, "title": self.titel,
                "description": "\n\n".join(t for t in (kopf, self.text, hinweis) if t),
                "audio_url": f"{FRN_BASIS}/portal/download.php?id={self.kennung}" if self.ton == "offen" else "",
                "duration": self.dauer_s, "published_at": datum, "image_url": "", "transcript_url": "",
                "chapters_url": "", "groesse": 0}


def _klartext(roh: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", roh))).strip()


def _sekunden(laenge: str) -> int:
    teile = [int(t) for t in laenge.split(":") if t.isdigit()]
    wert = 0
    for t in teile:
        wert = wert * 60 + t
    return wert


def frn_beitraege(seite: str) -> list[FrnBeitrag]:
    """Beiträge einer Seite der Archivliste, in ihrer Reihenfolge."""
    beitraege = []
    for karte in _FRN_KARTE.finditer(seite):
        teil = karte.group(1)
        kopf = _FRN_KOPF.search(teil)
        if not kopf:
            continue
        datum_roh, klasse, kennung, titel = kopf.groups()
        try:
            tag = datetime.strptime(datum_roh.strip(), "%d.%m.%Y")
            datum = tag.isoformat() if datum_roh.strip() not in FRN_KEIN_DATUM and tag.year >= 1980 else ""
        except ValueError:
            datum = ""
        radio = _FRN_RADIO.search(teil)
        text = _FRN_TEXT.search(teil)
        autor = _FRN_AUTOR.search(karte.group(0))
        laenge = _FRN_LAENGE.search(karte.group(0))
        beitraege.append(FrnBeitrag(
            kennung=int(kennung), titel=_klartext(titel), datum=datum,
            radio=html.unescape(radio.group(1)) if radio else "",
            autor=", ".join(t for t in (_klartext(autor.group(1)), _klartext(autor.group(2))) if t) if autor else "",
            text=_klartext(re.sub(r"<img[^>]*>", "", text.group(1))) if text else "",
            dauer_s=_sekunden(laenge.group(1)) if laenge else 0,
            ton={"btitel": "offen", "btitel_restricted": "intern"}.get(klasse, "fehlt")))
    return beitraege


def frn_folgen(beitraege: list[FrnBeitrag]) -> list[dict]:
    """Folgen in der Reihenfolge der Liste (neueste Kennung zuerst); ein Beitrag ohne Datum bekommt das seines nächsten
    älteren Nachbarn mit Datum (Kennungen steigen mit dem Hochladen), sonst das des nächsten jüngeren."""
    folgen = []
    for i, b in enumerate(beitraege):
        datum = b.datum or next((x.datum for x in beitraege[i + 1:] if x.datum), "") or \
            next((x.datum for x in reversed(beitraege[:i]) if x.datum), "")
        folgen.append(b.als_folge(datum or None))
    return folgen


class FreieRadiosPortal:
    """Alle Beiträge des Portals als ein Abo: die Archivliste nach Kennung absteigend, FRN_JE_SEITE je Seite. Je Abruf
    erst das Neue (bis eine Seite nur Bekanntes zeigt), dann weiter ab dem Ende des Bestands; höchstens `seiten` Seiten,
    beim Abonnieren (noch nichts bekannt) nur eine, damit es schnell geht. Das Portal antwortet sehr ungleich schnell:
    jede Seite hat eine lange Lesefrist und einen zweiten Versuch; scheitert eine trotzdem, bleibt, was gelesen ist."""
    name = "freie-radios.net Portal"

    def passt(self, adresse: str) -> bool:
        return adresse.split("?", 1)[0].rstrip("/").split("://", 1)[-1] == FRN_ARCHIV.split("://", 1)[-1]

    @staticmethod
    def _seitenadresse(ab: int) -> str:
        return f"{FRN_ARCHIV}?&sort=1&down=1&dl={ab}&ul={FRN_JE_SEITE}"

    async def lesen(self, client: httpx.AsyncClient, adresse: str, feed_zerlegen: FeedZerleger,
                    bekannt: frozenset[str] = frozenset(), seiten: int = 10) -> Optional[dict]:
        gelesen: list[FrnBeitrag] = []
        rest = max(1, seiten) if bekannt else 1

        async def seite(ab: int) -> list[FrnBeitrag] | None:
            for versuch in range(FRN_VERSUCHE):
                try:
                    antwort = await client.get(self._seitenadresse(ab), follow_redirects=True, timeout=FRN_FRIST)
                    if antwort.status_code == 200:
                        return frn_beitraege(antwort.text)
                except httpx.HTTPError as f:
                    log.info("freie-radios.net: Seite ab %d, Versuch %d: %s", ab, versuch + 1, type(f).__name__)
            return None

        # 1. das Neue oben
        ab = 0
        neu = 0
        while rest > 0:
            teil = await seite(ab)
            rest -= 1
            if teil is None:
                return None if not gelesen and not bekannt else self._angaben(gelesen)
            gelesen += teil
            frisch = sum(b.guid not in bekannt for b in teil)
            neu += frisch
            if not teil or not frisch:
                break
            ab += FRN_JE_SEITE
        # 2. weiter unten, wo der Bestand endet: hinter allem Bekannten und dem Neuen von oben, mit etwas Überlappung
        ab = max(ab + FRN_JE_SEITE, len(bekannt) + neu - FRN_UEBERLAPPUNG)
        while rest > 0 and bekannt:
            teil = await seite(ab)
            rest -= 1
            if not teil:                    # Ende der Liste oder die Seite kam nicht: beim nächsten Abruf weiter
                break
            gelesen += teil
            ab += FRN_JE_SEITE
        log.info("freie-radios.net: %d Beiträge gelesen, %d bekannt", len(gelesen), len(bekannt))
        return self._angaben(gelesen)

    @staticmethod
    def _angaben(beitraege: list[FrnBeitrag]) -> dict:
        return {"title": "freie-radios.net", "author": "Audioportal Freier Radios",
                "description": "Alle Beiträge des Audioportals Freier Radios, von 2001 bis heute.",
                "image_url": "", "categories": [], "episodes": frn_folgen(beitraege)}


QUELLEN: list[Seitenquelle] = [CC2Audiosendungen(), FreieRadiosPortal()]


def quelle_fuer(adresse: str) -> Optional[Seitenquelle]:
    return next((q for q in QUELLEN if q.passt(adresse)), None)


__all__ = ["Seitenquelle", "SeitenFolge", "QUELLEN", "quelle_fuer", "cc2_folgen", "CC2_SEITE", "FRN_ARCHIV",
           "FrnBeitrag", "frn_beitraege", "frn_folgen", "FreieRadiosPortal"]
