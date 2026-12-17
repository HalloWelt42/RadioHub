"""Ablage in der Kellerwolke über den Zugang des Appkerns (App-Schlüssel, Pfade unter dem Wurzelordner). Den Zugang
baut das Gerüst aus den Einstellungen; die Ablage nutzt ihn nur und schließt ihn nie.

Lesen, Listen, Verschieben und Löschen kommen aus der Oberfläche und warten nicht auf eine fehlende Kellerwolke;
Ablegen läuft im Hintergrund (nach Aufnahme, Download, Schnitt) und wartet so lange, wie die Einstellung
`geduld_s` erlaubt, damit ein Neustart der Kellerwolke keine Aufnahme kostet.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from collections.abc import AsyncIterator
from pathlib import Path

from appkern.kellerwolke import (
    Kellerwolke, KellerwolkeFehler, Knoten, Konflikt, StandVeraltet,
    KeinRecht as KwKeinRecht, NichtErreichbar as KwNichtErreichbar, NichtGefunden as KwNichtGefunden,
)

from .port import Ablage, AblageFehler, Anfragestand, Belegt, Eintrag, KeinRecht, NichtErreichbar, NichtGefunden, Platz, eltern, sauberer_pfad

log = logging.getLogger("radiohub.ablage")

PLATZ_GILT_S = 60.0


def _uebersetzt(fehler: KellerwolkeFehler) -> AblageFehler:
    if isinstance(fehler, KwNichtErreichbar):
        return NichtErreichbar(str(fehler))
    if isinstance(fehler, KwNichtGefunden):
        return NichtGefunden(str(fehler))
    if isinstance(fehler, KwKeinRecht):
        return KeinRecht(str(fehler))
    if isinstance(fehler, (Konflikt, StandVeraltet)):
        return Belegt(str(fehler))
    return AblageFehler(f"Kellerwolke: {fehler}")


def tls_pruefung(ca_datei: str) -> ssl.SSLContext | bool:
    """Übliche Zertifikatsstellen und dazu die eingestellte (Hausstelle im Heimnetz)."""
    if not ca_datei:
        return True
    kontext = ssl.create_default_context()
    kontext.load_verify_locations(ca_datei)
    return kontext


class KellerwolkeAblage(Ablage):
    def __init__(self, zugang: Kellerwolke, wurzel: str, geduld_s: float) -> None:
        self._wurzel = sauberer_pfad(wurzel)
        self._schreiben = zugang.mit_geduld(geduld_s)
        self._sofort = zugang.mit_geduld(0)
        self._zugang = zugang
        self._platz: Platz | None = None
        self._platz_seit = 0.0
        # Ordner nur nacheinander anlegen: legen zwei Ablagen gleichzeitig denselben neuen Ordner an, scheitert eine in der
        # Kellerwolke an deren eindeutigem Namen (500, gesehen bei der Musikübernahme, RAD-182)
        self._ordner_anlegen = asyncio.Lock()

    def __repr__(self) -> str:
        return f"KellerwolkeAblage({self._zugang.adresse!r}, {self._wurzel!r})"

    # --- Pfade ------------------------------------------------------------------------------------------------------

    def _voll(self, pfad: str) -> str:
        rel = sauberer_pfad(pfad)
        return f"{self._wurzel}/{rel}" if rel else self._wurzel

    def _eintrag(self, knoten: Knoten) -> Eintrag:
        voll = knoten.pfad.strip("/")
        rel = voll[len(self._wurzel):].lstrip("/") if voll.startswith(self._wurzel) else voll
        return Eintrag(rel, knoten.ist_ordner, knoten.groesse or 0, knoten.geaendert_am)

    async def _knoten(self, pfad: str) -> Knoten:
        try:
            return await self._sofort.pfad(self._voll(pfad))
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    # --- Lesen ------------------------------------------------------------------------------------------------------

    async def eintrag(self, pfad: str) -> Eintrag | None:
        try:
            knoten = await self._sofort.finden(self._voll(pfad))
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f
        return self._eintrag(knoten) if knoten else None

    async def liste(self, ordner: str) -> list[Eintrag]:
        try:
            knoten = await self._sofort.finden(self._voll(ordner))
            if knoten is None or not knoten.ist_ordner:
                return []
            return [self._eintrag(k) async for k in self._sofort.alle_kinder(knoten.id)]
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def lesen(self, pfad: str, start: int | None = None, ende: int | None = None) -> AsyncIterator[bytes]:
        knoten = await self._knoten(pfad)
        try:
            async for teil in self._sofort.lesen(knoten.id, start=start, ende=ende):
                yield teil
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    # --- Schreiben --------------------------------------------------------------------------------------------------

    async def _ablegen(self, pfad: str, inhalt: bytes | Path) -> Eintrag:
        voll = self._voll(pfad)
        try:
            vorhanden = await self._schreiben.finden(voll)
            if vorhanden is not None:
                if vorhanden.ist_ordner:
                    raise Belegt(f"{pfad} ist ein Ordner")
                knoten = await self._schreiben.neue_version(vorhanden.id, inhalt, stand=vorhanden.etag or "")
            else:
                async with self._ordner_anlegen:
                    await self._schreiben.ordner(eltern(voll))
                knoten = await self._schreiben.schreiben(voll, inhalt, nur_neu=True)
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f
        return self._eintrag(knoten)

    async def ablegen(self, pfad: str, quelle: Path) -> Eintrag:
        return await self._ablegen(pfad, quelle)

    async def schreiben(self, pfad: str, daten: bytes) -> Eintrag:
        return await self._ablegen(pfad, bytes(daten))

    async def begleiten(self, pfad: str, rolle: str, zusatz: str, daten: bytes | Path, inhaltstyp: str) -> Eintrag:
        try:
            haupt = await self._schreiben.pfad(self._voll(pfad))
            vorhanden = next((b for b in await self._schreiben.begleiter(haupt.id) if b.rolle == rolle), None)
            return self._eintrag(await self._schreiben.begleiter_schreiben(
                haupt.id, rolle, zusatz, daten, stand=vorhanden.etag if vorhanden else None, nur_neu=vorhanden is None, inhaltstyp=inhaltstyp))
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def begleiter_lesen(self, pfad: str, rolle: str) -> bytes | None:
        try:
            haupt = await self._sofort.finden(self._voll(pfad))
            b = next((b for b in await self._sofort.begleiter(haupt.id) if b.rolle == rolle), None) if haupt else None
            return await self._sofort.lesen_ganz(b.id) if b else None
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def begleiter(self, pfad: str) -> list[Eintrag]:
        try:
            haupt = await self._sofort.finden(self._voll(pfad))
            gefunden = await self._sofort.begleiter(haupt.id) if haupt else []
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f
        return sorted((self._eintrag(b) for b in gefunden), key=lambda e: e.name)

    async def weitergeben(self, pfad: str, app: str, aktion: str, optionen: dict[str, str]) -> str:
        try:
            haupt = await self._schreiben.pfad(self._voll(pfad))
            return str((await self._schreiben.weitergeben(app, aktion, haupt.id, optionen)).anfrage.id)
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def anfragestand(self, anfrage: str) -> Anfragestand:
        try:
            a = await self._sofort.anfrage(anfrage)
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f
        return Anfragestand(str(getattr(a.zustand, "value", a.zustand)), a.fortschritt, a.meldung or "")

    async def verschieben(self, pfad: str, neuer_pfad: str) -> Eintrag:
        knoten = await self._knoten(pfad)
        ziel = self._voll(neuer_pfad)
        try:
            if await self._sofort.finden(ziel) is not None:
                raise Belegt(f"{neuer_pfad} gibt es schon")
            ordner = await self._sofort.ordner(eltern(ziel))
            name = ziel.rsplit("/", 1)[-1]
            return self._eintrag(await self._sofort.umziehen(knoten.id, ordner.id, name))
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def loeschen(self, pfad: str) -> bool:
        try:
            knoten = await self._sofort.finden(self._voll(pfad))
            if knoten is None:
                return False
            await self._sofort.loeschen(knoten.id)
            return True
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    # --- Stand ------------------------------------------------------------------------------------------------------

    async def platz(self) -> Platz:
        """Aus der Kellerwolke, kurz gemerkt; kennt sie die Auskunft noch nicht oder ist sie weg, unbekannt."""
        if self._platz is not None and time.monotonic() - self._platz_seit < PLATZ_GILT_S:
            return self._platz
        try:
            s = await self._sofort.speicher()
            self._platz = Platz(s.gesamt, s.frei)
        except KellerwolkeFehler as f:
            log.info("Platz der Kellerwolke: %s", f)
            self._platz = Platz()
        self._platz_seit = time.monotonic()
        return self._platz

    async def zustand(self) -> dict:
        stand = {"art": "kellerwolke", "ziel": self._zugang.adresse, "wurzel": self._wurzel, "verbunden": False}
        try:
            ich = await self._sofort.ich()
        except KellerwolkeFehler as f:
            return {**stand, "meldung": str(_uebersetzt(f))}
        return {**stand, "verbunden": True, "app": ich.app, "konto": ich.konto,
                "meldung": f"Verbunden als App {ich.app} im Konto {ich.konto}"}

    async def schliessen(self) -> None:
        """Der Zugang gehört dem Gerüst; es schließt ihn selbst."""


class KellerwolkeWolke(KellerwolkeAblage):
    """Die ganze Kellerwolke des Kontos (RAD-17): Pfade ab der obersten Ebene, Lesen mit der Freigabe "Alles lesen"
    am App-Zugang. Schreiben nur, wo die Kellerwolke es der App erlaubt (`darf_schreiben`); der Schnitt legt
    Ergebnisse sonst im eigenen Ordner ab."""

    def __init__(self, zugang: Kellerwolke, geduld_s: float) -> None:
        super().__init__(zugang, "", geduld_s)

    def __repr__(self) -> str:
        return f"KellerwolkeWolke({self._zugang.adresse!r})"

    def _voll(self, pfad: str) -> str:
        return sauberer_pfad(pfad)

    def _eintrag(self, knoten: Knoten) -> Eintrag:
        return Eintrag(knoten.pfad.strip("/"), knoten.ist_ordner, knoten.groesse or 0, knoten.geaendert_am)

    async def liste(self, ordner: str) -> list[Eintrag]:
        if sauberer_pfad(ordner):
            return await super().liste(ordner)
        try:                                      # oberste Ebene: kein Knoten, eigene Abfrage
            eintraege, ab = [], 0
            while True:
                seite = await self._sofort.wurzel(ab, 200)
                eintraege += [self._eintrag(k) for k in seite]
                if len(seite) < 200:
                    return eintraege
                ab += 200
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f

    async def darf_schreiben(self, ordner: str) -> bool:
        ziel = sauberer_pfad(ordner)
        try:
            ich = await self._sofort.ich()
        except KellerwolkeFehler as f:
            raise _uebersetzt(f) from f
        erlaubt = [r.pfad.strip("/") for r in ich.rechte if r.recht == "schreiben"] + [ich.zweig]
        return any(ziel == p or ziel.startswith(f"{p}/") for p in erlaubt)
