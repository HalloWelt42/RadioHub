"""Tondateien von Folgen prüfen (RAD-175): Endung aus Adresse oder Name, Art am Dateikopf, erwartete Größe.

Eine Datei aus dem Archiv oder vom Gerät des Nutzers kommt nur in die Ablage, wenn ihr Kopf zur Endung passt (ein MP3
beginnt mit ID3 oder einem Frame-Sync, MP4 und QuickTime tragen ihren Box-Typ an Byte 4 bis 8) und, wo die Größe
bekannt ist, die Größe stimmt. So landet keine Fehlerseite und kein abgerissenes Stück als Folge in der Ablage.

Passt der Kopf nicht, wird die Datei nicht gleich verworfen (RAD-194): `aufbereiten` nimmt die Art, die der Kopf zeigt
(etwa Ogg unter .mp3), oder holt MP3-Ton ohne Neukodierung heraus, wenn Füllbytes davor stehen oder er in einer
WAV-Hülle steckt. Erst wenn kein Ton zu finden ist, taugt die Datei nicht.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path, PurePosixPath
from typing import NamedTuple
from urllib.parse import urlsplit

from ..config import AUDIO_MIMETYPES

#: Endungen, unter denen eine Folge abgelegt wird; eine fremde wird zu `VORGABE`
ENDUNGEN = frozenset(AUDIO_MIMETYPES)
VORGABE = ".mp3"
#: Box-Typen, mit denen MP4- und QuickTime-Dateien beginnen
_BOXEN = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"}
#: Endung je Art am Dateikopf
_ENDUNG_DER_ART = {"mpeg": ".mp3", "adts": ".aac", "mp4": ".m4a", "ogg": ".ogg", "flac": ".flac", "riff": ".wav"}
#: so lange darf das Herausholen des Tons dauern
_FRIST_S = 600
_ARTEN = {".mp3": "mpeg", ".aac": "adts", ".m4a": "mp4", ".mp4": "mp4", ".m4v": "mp4", ".mov": "mp4",
          ".ogg": "ogg", ".opus": "ogg", ".flac": "flac", ".wav": "riff"}


def endung(adresse_oder_name: str, vorgabe: str = VORGABE) -> str:
    """Endung einer Adresse oder eines Dateinamens, wenn sie eine bekannte Tonendung ist, sonst `vorgabe`."""
    pfad = urlsplit(adresse_oder_name).path if "://" in adresse_oder_name else adresse_oder_name
    e = PurePosixPath(pfad).suffix.lower()
    return e if e in ENDUNGEN else vorgabe


def art(kopf: bytes) -> str | None:
    """Art der Datei an ihren ersten Bytes (mpeg, adts, mp4, ogg, flac, riff); None: keine Tondatei, die wir kennen."""
    if kopf[:3] == b"ID3":
        return "mpeg"                     # ID3 steht vor MP3 und manchmal vor AAC; beides spielt
    if len(kopf) >= 2 and kopf[0] == 0xFF and kopf[1] & 0xE0 == 0xE0:
        return "adts" if kopf[1] & 0x06 == 0 else "mpeg"   # Layer 0 heißt ADTS (AAC), sonst MPEG-Audio
    if kopf[4:8] in _BOXEN:
        return "mp4"
    if kopf[:4] == b"OggS":
        return "ogg"
    if kopf[:4] == b"fLaC":
        return "flac"
    if kopf[:4] == b"RIFF":
        return "riff"
    return None


def passt(kopf: bytes, dateiendung: str) -> bool:
    gefunden = art(kopf)
    erwartet = _ARTEN.get(dateiendung)
    return gefunden is not None and (gefunden == erwartet or (gefunden == "mpeg" and erwartet == "adts"))


class Tondatei(NamedTuple):
    """Ergebnis von `aufbereiten`: die Datei und die Endung, unter der sie abgelegt wird."""

    datei: Path
    endung: str


class Untauglich(Exception):
    """In der Datei steckt kein Ton, den die App ablegen kann (oder ihre Größe stimmt nicht)."""


def aufbereiten(datei: Path, dateiendung: str, erwartet: int = 0) -> Tondatei:
    """Die Datei so, wie sie abgelegt wird. Passt der Kopf zur Endung, bleibt alles; zeigt der Kopf eine andere bekannte
    Art, gilt deren Endung; sonst (Füllbytes, MP3 in einer WAV-Hülle) wird MP3-Ton ohne Neukodierung in eine neue Datei
    daneben geholt. Untauglich: leer, falsche Größe oder kein Ton. Läuft blockierend (ffmpeg), also in einem Thread."""
    groesse = datei.stat().st_size if datei.exists() else 0
    if groesse == 0:
        raise Untauglich("Die Datei ist leer")
    if erwartet and groesse != erwartet:
        raise Untauglich(f"Die Größe passt nicht ({groesse} statt {erwartet} Bytes)")
    with datei.open("rb") as f:
        kopf = f.read(16)
    if passt(kopf, dateiendung):
        return Tondatei(datei, dateiendung)
    gefunden = art(kopf)
    if gefunden is not None and gefunden != "riff":
        return Tondatei(datei, _ENDUNG_DER_ART[gefunden])
    codec = _codec(datei)
    if codec == "mp3":
        return Tondatei(_mp3_herausholen(datei), ".mp3")
    if gefunden == "riff" and codec:
        return Tondatei(datei, ".wav")
    raise Untauglich(f"Der Dateikopf passt nicht zu {dateiendung}, und es steckt kein Ton darin")


def _codec(datei: Path) -> str:
    """Codec der ersten Tonspur laut ffprobe; leer, wenn es keine gibt (oder ffprobe fehlt)."""
    if not shutil.which("ffprobe"):
        return ""
    lauf = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name",
                           "-of", "json", str(datei)], capture_output=True, text=True, timeout=_FRIST_S)
    try:
        spuren = json.loads(lauf.stdout or "{}").get("streams") or []
    except json.JSONDecodeError:
        return ""
    return str(spuren[0].get("codec_name") or "") if spuren else ""


def _mp3_herausholen(datei: Path) -> Path:
    ziel = datei.with_name(datei.name + ".ton.mp3")
    lauf = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(datei), "-map", "0:a:0", "-c", "copy",
                           "-write_xing", "1", "-f", "mp3", str(ziel)], capture_output=True, text=True, timeout=_FRIST_S)
    if lauf.returncode != 0 or not ziel.exists() or ziel.stat().st_size == 0:
        ziel.unlink(missing_ok=True)
        raise Untauglich("Der MP3-Ton lässt sich nicht aus der Datei holen")
    return ziel
