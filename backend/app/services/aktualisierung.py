"""Neue Versionen (RAD-199): was auf GitHub steht (Version, Sterne) und der Auftrag an den Helfer auf dem Rechner.

Die App aktualisiert sich nicht selbst und hat keinen Zugriff auf Docker. Sie legt nur `aktualisierung/auftrag` im
Datenordner an; der Helfer (`tools/aktualisieren.sh --einrichten`) sieht ihn, tut die Arbeit und schreibt seine Lage nach
`aktualisierung/helfer.json`. Gefragt wird GitHub höchstens alle paar Stunden und ohne Angaben über diese Installation.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import json
from pathlib import Path
import time
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from .. import einstellungen
from ..config import DATA_DIR, VERSION

REPO = "HalloWelt42/RadioHub"
QUELLEN = {"version": f"https://raw.githubusercontent.com/{REPO}/main/version.json", "repo": f"https://api.github.com/repos/{REPO}"}
FRISCH_S, NOCHMAL_S = 6 * 3600, 15 * 60
NACHTS = range(3, 5)                      # Stunden, in denen von selbst aktualisiert wird
AUFTRAG_VERFALLEN_S = 10 * 60             # so lange darf ein Auftrag liegen, dann gilt der Helfer als stumm


class Repostand(BaseModel):
    version: str = ""
    sterne: int | None = None


class Helferstand(BaseModel):
    zustand: Literal["bereit", "laeuft", "fehler"]
    meldung: str = ""
    zeit: int = 0


class Lage(BaseModel):
    version: str
    neueste: str
    neu: bool
    sterne: int | None
    helfer: bool
    ausgerollt: bool = False              # neue Versionen bringt hier das Ausrollen (compose.pi.yml), nicht der Helfer
    zustand: Literal["bereit", "laeuft", "fehler"] = "bereit"
    meldung: str = ""


class NichtMoeglich(Exception):
    """Gerade nicht, mit Grund in Klartext"""


def zahlen(version: str) -> tuple[int, ...]:
    return tuple(int(t) for t in version.split(".")) if version and all(t.isdigit() for t in version.split(".")) else ()


class Aktualisierung:
    def __init__(self, ordner: Path = DATA_DIR / "aktualisierung", version: str = VERSION,
                 transport: httpx.AsyncBaseTransport | None = None, uhr: Callable[[], float] = time.time) -> None:
        self.ordner, self.version, self._transport, self._uhr = ordner, version, transport, uhr
        self._stand, self._bis = Repostand(), 0.0
        self._sperre = asyncio.Lock()

    async def _fragen(self) -> None:
        """Beide Quellen einzeln: fällt eine aus, bleibt ihr letzter Wert und es wird bald wieder gefragt"""
        frist = FRISCH_S
        async with httpx.AsyncClient(timeout=8, transport=self._transport, headers={"User-Agent": "RadioHub"}) as c:
            for name, adresse in QUELLEN.items():
                try:
                    daten = (await c.get(adresse)).raise_for_status().json()
                    neu = {"version": str(daten["version"])} if name == "version" else {"sterne": int(daten["stargazers_count"])}
                    self._stand = Repostand.model_validate({**self._stand.model_dump(), **neu})
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    frist = NOCHMAL_S
        self._bis = self._uhr() + frist

    async def repostand(self) -> Repostand:
        if einstellungen.stand().updates_suchen:
            async with self._sperre:
                if self._uhr() >= self._bis:
                    await self._fragen()
        return self._stand

    def _helfer(self) -> Helferstand | None:
        try:
            return Helferstand.model_validate(json.loads((self.ordner / "helfer.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError):
            return None

    @property
    def _auftrag(self) -> Path:
        return self.ordner / "auftrag"

    async def lage(self) -> Lage:
        repo, helfer = await self.repostand(), self._helfer()
        if einstellungen.stand().ausgerollt:
            return Lage(version=self.version, neueste=repo.version, neu=False, sterne=repo.sterne, helfer=False, ausgerollt=True)
        lage = Lage(version=self.version, neueste=repo.version, neu=zahlen(repo.version) > zahlen(self.version), sterne=repo.sterne,
                    helfer=helfer is not None)
        if helfer is None:
            return lage
        lage.zustand, lage.meldung = helfer.zustand, helfer.meldung
        try:
            alter = self._uhr() - self._auftrag.stat().st_mtime
        except OSError:
            return lage
        lage.zustand = "laeuft" if alter < AUFTRAG_VERFALLEN_S else "fehler"
        lage.meldung = "" if alter < AUFTRAG_VERFALLEN_S else "Der Helfer antwortet nicht"
        return lage

    async def beauftragen(self, aufnahme: bool) -> Lage:
        lage = await self.lage()
        if not lage.helfer:
            raise NichtMoeglich("Der Helfer ist nicht eingerichtet")
        if aufnahme:
            raise NichtMoeglich("Eine Aufnahme läuft")
        if lage.zustand != "laeuft":
            self._auftrag.touch()
            lage = await self.lage()
        return lage

    async def nachts(self, stunde: int, beschaeftigt: bool) -> bool:
        """Von selbst, nur wenn gerade nichts läuft; nach einem Fehlschlag nicht noch einmal, das bleibt dem Nutzer"""
        if stunde not in NACHTS or beschaeftigt or not einstellungen.stand().updates_automatisch:
            return False
        lage = await self.lage()
        if not (lage.neu and lage.helfer and lage.zustand == "bereit"):
            return False
        await self.beauftragen(aufnahme=False)
        return True


aktualisierung = Aktualisierung()
