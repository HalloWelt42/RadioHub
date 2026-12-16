"""Webarchiv als Quelle abgeschalteter Podcasts (RAD-175).

Ist der Server eines Podcasts abgeschaltet, liegen Feed und Folgen oft noch in einem Webarchiv. Die Schnittstelle
`Webarchiv` ist schmal: die beste Aufnahme eines Feeds finden, alle archivierten Dateien zu einer Reihe von Adressen
finden, eine Aufnahme lesen und die Abrufadresse bauen. Umgesetzt ist sie für die Wayback Machine (`Wayback`): ihr
Index (CDX) nennt je Aufnahme Zeitstempel, Originaladresse und Länge; die Adresse `/web/<zeitstempel>id_/<original>`
liefert die Datei unverändert, mit Range.

Bei der Wahl der Feed-Aufnahme zählt die Länge vor dem Datum: spätere Aufnahmen eines abgeschalteten Feeds sind oft
fast leer. Je Datei gilt ebenso die längste Aufnahme. http und https derselben Adresse sind eine Datei (`schluessel`).

Das Archiv ist langsam und drosselt (429, 503). Jede Anfrage wiederholt darum bei vorübergehenden Fehlern mit
wachsender Pause; die Lesefrist kommt aus den Einstellungen (`archiv_lesefrist_s`).
"""
from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

from ..einstellungen import stand as einstellungen_stand

log = logging.getLogger("radiohub.archiv")

KENNUNG = "RadioHub/1.0"
#: Felder, die der Index je Aufnahme liefert
FELDER = "original,timestamp,statuscode,mimetype,length"
VERBINDEN_S = 30.0
VERSUCHE = 4                      # je Anfrage, mit wachsender Pause dazwischen
ERSTE_PAUSE_S = 5.0
HOECHSTE_PAUSE_S = 120.0


class ArchivFehler(Exception):
    """Das Archiv lieferte nicht. `voruebergehend`: ein späterer Versuch kann gelingen (Drosselung, Ausfall, Frist)."""

    def __init__(self, text: str, *, voruebergehend: bool, status: int | None = None) -> None:
        super().__init__(text)
        self.voruebergehend = voruebergehend
        self.status = status


def voruebergehend(status: int) -> bool:
    """HTTP-Status, bei dem ein späterer Versuch gelingen kann: gedrosselt, verweigert (auch das tut das Archiv unter
    Last), Frist, Fehler des Servers."""
    return status in (403, 408, 425, 429) or status >= 500


def schluessel(adresse: str) -> str:
    """Adresse ohne Schema und Standardport, Rechnername klein: http und https derselben Datei sind ein Schlüssel."""
    teile = urlsplit(adresse.strip())
    rechner = (teile.hostname or "").lower()
    if teile.port and teile.port not in (80, 443):
        rechner += f":{teile.port}"
    return rechner + (teile.path or "/") + (f"?{teile.query}" if teile.query else "")


def verzeichnis(adresse: str) -> str:
    """Schlüssel des Verzeichnisses, in dem die Datei liegt (Präfix für die Abfrage im Index)."""
    s = schluessel(adresse).split("?", 1)[0]
    return s[: s.rfind("/") + 1]


@dataclass(frozen=True)
class Aufnahme:
    """Eine Aufnahme im Archiv. `laenge`: Größe der Aufnahme im Archiv (Maß für Vollständigkeit, nicht die Dateigröße)."""

    original: str
    zeitstempel: str
    laenge: int

    @property
    def rang(self) -> tuple[int, str]:
        """Die längste zuerst, bei Gleichstand die neueste."""
        return self.laenge, self.zeitstempel


class Webarchiv(Protocol):
    async def feed_aufnahme(self, feed_url: str) -> Aufnahme | None:
        """Die vollständigste Aufnahme des Feeds (None: keine)."""

    async def dateien(self, adressen: Iterable[str]) -> dict[str, Aufnahme]:
        """Je Schlüssel einer der Adressen ihre beste Aufnahme; fehlt ein Schlüssel, ist die Datei nicht im Archiv."""

    async def lesen(self, adresse: str) -> bytes:
        """Inhalt einer Abrufadresse (etwa des Feeds), geduldig wiederholt."""

    async def aufnahmen(self, adresse: str) -> list[Aufnahme]:
        """Alle Aufnahmen einer Datei, die beste zuerst (eine liefert vielleicht, wenn der Speicher einer anderen ruht)."""

    async def erreichbar(self) -> bool:
        """Eine kleine Anfrage an den Index, ohne Wiederholung: antwortet das Archiv gerade?"""

    def abrufadresse(self, aufnahme: Aufnahme) -> str:
        """Adresse, unter der die Aufnahme unverändert zu holen ist."""

    def nahe_adresse(self, original: str, bezug: str) -> str:
        """Abrufadresse von `original` zur Zeit der Aufnahme `bezug` (etwa ein Cover zur Zeit des Feeds); das Archiv
        nimmt die nächstgelegene Aufnahme."""


class Wayback:
    """Webarchiv über die Wayback Machine. `transport` und die Pausen nur für Tests."""

    BASIS = "https://web.archive.org"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, *, versuche: int = VERSUCHE,
                 erste_pause_s: float = ERSTE_PAUSE_S, basis: str = BASIS) -> None:
        self._transport = transport
        self._versuche = max(1, versuche)
        self._erste_pause_s = erste_pause_s
        self._basis = basis.rstrip("/")

    # --- Schnittstelle --------------------------------------------------------------------------------------------

    async def feed_aufnahme(self, feed_url: str) -> Aufnahme | None:
        aufnahmen = [_aufnahme(z) for z in await self._index({"url": schluessel(feed_url), "filter": "statuscode:200"})]
        return max(aufnahmen, key=lambda a: a.rang, default=None)

    async def dateien(self, adressen: Iterable[str]) -> dict[str, Aufnahme]:
        gesucht = {schluessel(a) for a in adressen if a}
        beste: dict[str, Aufnahme] = {}
        for ordner in sorted({verzeichnis(a) for a in adressen if a}):
            for zeile in await self._index({"url": ordner, "matchType": "prefix", "filter": "statuscode:200"}):
                a = _aufnahme(zeile)
                k = schluessel(a.original)
                if k in gesucht and (k not in beste or a.rang > beste[k].rang):
                    beste[k] = a
        return beste

    async def lesen(self, adresse: str) -> bytes:
        return (await self._holen(adresse)).content

    async def aufnahmen(self, adresse: str) -> list[Aufnahme]:
        zeilen = await self._index({"url": schluessel(adresse), "filter": "statuscode:200"})
        return sorted((_aufnahme(z) for z in zeilen), key=lambda a: a.rang, reverse=True)

    async def erreichbar(self) -> bool:
        try:
            async with self._client() as client:
                antwort = await client.get(f"{self._basis}/cdx/search/cdx",
                                           params={"url": "archive.org", "limit": "1", "output": "json"})
        except httpx.HTTPError:
            return False
        return antwort.status_code == 200 and antwort.content.lstrip().startswith(b"[")

    def abrufadresse(self, aufnahme: Aufnahme) -> str:
        return f"{self._basis}/web/{aufnahme.zeitstempel}id_/{aufnahme.original}"

    def nahe_adresse(self, original: str, bezug: str) -> str:
        zeit = re.search(r"/web/(\d{4,14})(?:id_)?/", bezug)
        return f"{self._basis}/web/{zeit.group(1)}id_/{original}" if zeit else original

    # --- Innen ----------------------------------------------------------------------------------------------------

    def _client(self) -> httpx.AsyncClient:
        frist = einstellungen_stand().archiv_lesefrist_s
        return httpx.AsyncClient(transport=self._transport, follow_redirects=True, headers={"User-Agent": KENNUNG},
                                 timeout=httpx.Timeout(VERBINDEN_S, read=frist))

    async def _holen(self, adresse: str, werte: dict[str, str] | None = None) -> httpx.Response:
        """GET mit Wiederholung: bei vorübergehenden Fehlern wächst die Pause (oder gilt Retry-After, wenn länger)."""
        pause = self._erste_pause_s
        fehler: ArchivFehler | None = None
        for versuch in range(1, self._versuche + 1):
            warten = pause
            try:
                async with self._client() as client:
                    antwort = await client.get(adresse, params=werte)
            except httpx.TimeoutException:
                fehler = ArchivFehler("Das Archiv antwortet nicht in der Frist", voruebergehend=True)
            except httpx.TransportError as f:
                fehler = ArchivFehler(f"Das Archiv ist nicht erreichbar ({type(f).__name__})", voruebergehend=True)
            else:
                if antwort.status_code < 400:
                    return antwort
                status = antwort.status_code
                fehler = ArchivFehler(f"Das Archiv antwortet {status}", voruebergehend=voruebergehend(status), status=status)
                if not fehler.voruebergehend:
                    raise fehler
                warten = max(pause, _retry_after(antwort))
            if versuch < self._versuche:
                log.info("Archiv: %s, neuer Versuch in %.0f s (%s)", fehler, warten, adresse)
                await asyncio.sleep(min(warten, HOECHSTE_PAUSE_S))
                pause *= 2
        assert fehler is not None
        raise fehler

    async def _index(self, werte: dict[str, str]) -> list[dict[str, str]]:
        """Zeilen des Index (CDX) als Wörterbücher, über alle Seiten: nach einer leeren Zeile folgt der Schlüssel, mit dem
        die nächste Seite beginnt."""
        zeilen: list[dict[str, str]] = []
        weiter: str | None = None
        while True:
            abfrage = {**werte, "fl": FELDER, "output": "json", "showResumeKey": "true"}
            if weiter:
                abfrage["resumeKey"] = weiter
            antwort = await self._holen(f"{self._basis}/cdx/search/cdx", abfrage)
            try:
                daten: list[list[Any]] = antwort.json() if antwort.content.strip() else []
            except ValueError as f:
                raise ArchivFehler("Der Index des Archivs antwortet unlesbar", voruebergehend=True) from f
            if not daten:
                return zeilen
            kopf, *rest = daten
            weiter = None
            for i, zeile in enumerate(rest):
                if not zeile:
                    folgende = rest[i + 1] if i + 1 < len(rest) else []
                    weiter = str(folgende[0]) if folgende else None
                    break
                zeilen.append(dict(zip(kopf, zeile)))
            if not weiter:
                return zeilen


def _aufnahme(zeile: dict[str, str]) -> Aufnahme:
    try:
        laenge = int(zeile.get("length") or 0)
    except ValueError:
        laenge = 0
    return Aufnahme(original=zeile["original"], zeitstempel=zeile["timestamp"], laenge=laenge)


def _retry_after(antwort: httpx.Response) -> float:
    try:
        return float(antwort.headers.get("retry-after", "0"))
    except ValueError:
        return 0.0


_archiv: Webarchiv = Wayback()


def webarchiv() -> Webarchiv:
    return _archiv


def vorgeben(archiv: Webarchiv | None) -> Webarchiv:
    """Ein anderes Webarchiv (Tests); None setzt die Wayback Machine wieder ein."""
    global _archiv
    _archiv = archiv if archiv is not None else Wayback()
    return _archiv
