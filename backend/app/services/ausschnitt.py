"""Ausschnitt einer Podcast-Folge als Audiodatei (RAD-172): ffmpeg schneidet zeitgenau und ohne Neukodierung, wo das
Format es erlaubt.

Quelle ist die gespeicherte Datei der Folge (oder ihrer vertonten Fassung) aus der Ablage, sonst die Adresse des
Anbieters aus der Datenbank. Die Oberfläche nennt nur Folge und Stelle, nie eine Adresse (Regel B1). Weiterleitungen
löst der Durchleiter mit seinen Prüfungen auf (nur http und https, TLS geprüft); ffmpeg bekommt die letzte Adresse,
ebenfalls nur über http und https und mit Prüfung des Zertifikats. Das Ergebnis liegt bis zur Auslieferung im
Arbeitsordner und wird danach gelöscht.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import certifi

from ..ablage import ablage
from ..config import get_arbeit_dir
from . import durchleiter
from .podcast import PodcastFehler, podcast_service

logger = logging.getLogger("radiohub.ausschnitt")

HOECHSTENS_S = 600
FRIST_S = 180.0


class AusschnittFehler(Exception):
    status = 422


class Unbekannt(AusschnittFehler):
    status = 404


class NichtGeschnitten(AusschnittFehler):
    status = 502


@dataclass(frozen=True)
class Ergebnis:
    datei: Path
    inhaltstyp: str


@dataclass(frozen=True)
class _Ziel:
    """wie ffmpeg schreibt: Endung, Inhaltstyp, Kodierung"""

    endung: str
    inhaltstyp: str
    kodierung: list[str]


_MP3 = _Ziel(".mp3", "audio/mpeg", ["-c:a", "copy", "-f", "mp3"])
_M4A = _Ziel(".m4a", "audio/mp4", ["-c:a", "copy", "-f", "ipod", "-movflags", "+faststart"])
_UMWANDELN = _Ziel(".mp3", "audio/mpeg", ["-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3"])


def _ziel_fuer(endung: str) -> _Ziel:
    """MP3 bleibt MP3, AAC kommt in M4A, beides ohne Neukodierung; andere Formate werden MP3"""
    if endung == ".mp3":
        return _MP3
    if endung in (".m4a", ".mp4", ".aac"):
        return _M4A
    return _UMWANDELN


def stelle_pruefen(ab: float, bis: float) -> None:
    if ab < 0 or bis <= ab:
        raise AusschnittFehler("Bis muss hinter Ab liegen")
    if bis - ab > HOECHSTENS_S + 0.5:
        raise AusschnittFehler(f"Ein Ausschnitt ist höchstens {HOECHSTENS_S // 60} Minuten lang")


async def _anbieter_adresse(adresse: str) -> str:
    """letzte Adresse hinter den Weiterleitungen, geprüft wie beim Durchleiten"""
    client, antwort = await durchleiter.oeffnen(adresse, "bytes=0-0")
    try:
        return str(antwort.url)
    finally:
        await antwort.aclose()
        await client.aclose()


async def _ffmpeg(eingang: list[str], ab: float, bis: float, ziel: _Ziel, datei: Path) -> None:
    befehl = ["ffmpeg", "-nostdin", "-v", "error", "-y", *eingang[:-1], "-ss", f"{ab:.3f}", "-i", eingang[-1],
              "-t", f"{bis - ab:.3f}", "-map", "0:a:0", "-map_metadata", "-1", *ziel.kodierung, str(datei)]
    proc = await asyncio.create_subprocess_exec(*befehl, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    try:
        _, fehler = await asyncio.wait_for(proc.communicate(), timeout=FRIST_S)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise NichtGeschnitten("Der Schnitt dauerte zu lange") from None
    if proc.returncode != 0 or not datei.exists() or datei.stat().st_size == 0:
        meldung = fehler.decode("utf-8", errors="replace").strip()[-200:]
        logger.warning("Ausschnitt gescheitert: %s", meldung)
        raise NichtGeschnitten("Der Ausschnitt ließ sich nicht schneiden")


async def schneiden(folge_id: int, ab: float, bis: float, fassung: str = "") -> Ergebnis:
    """Ausschnitt der Folge von ab bis bis (Sekunden) als Datei im Arbeitsordner; der Aufrufer löscht sie."""
    stelle_pruefen(ab, bis)
    folge = await podcast_service.get_episode(folge_id)
    if not folge:
        raise Unbekannt("Folge nicht gefunden")
    ordner = get_arbeit_dir("ausschnitte")
    kennung = uuid.uuid4().hex
    gespeichert = podcast_service.get_episode_audio_path(folge_id, fassung)
    if fassung and not gespeichert:
        raise Unbekannt("Diese Fassung gibt es nicht")
    kopie: Path | None = None
    try:
        if gespeichert:
            endung = PurePosixPath(gespeichert).suffix.lower()
            kopie = await ablage().herunterladen(gespeichert, ordner / f"{kennung}-quelle{endung}")
            eingang = [str(kopie)]
        else:
            try:
                adresse = podcast_service.tonquelle(folge)     # bei Archiv-Abos die Datei im Archiv (RAD-175)
            except PodcastFehler as f:
                raise Unbekannt(str(f)) from f
            letzte = await _anbieter_adresse(adresse)
            endung = PurePosixPath(urlparse(letzte).path).suffix.lower() or PurePosixPath(urlparse(adresse).path).suffix.lower()
            eingang = ["-protocol_whitelist", "http,https,tls,tcp", "-user_agent", durchleiter.KENNUNG,
                       *(["-tls_verify", "1", "-ca_file", certifi.where()] if letzte.startswith("https") else []), letzte]
        ziel = _ziel_fuer(endung)
        datei = ordner / f"{kennung}{ziel.endung}"
        await _ffmpeg(eingang, ab, bis, ziel, datei)
        return Ergebnis(datei, ziel.inhaltstyp)
    except durchleiter.DurchleiterFehler as f:
        raise NichtGeschnitten(f"Anbieter nicht erreichbar: {f}") from f
    finally:
        if kopie:
            kopie.unlink(missing_ok=True)
