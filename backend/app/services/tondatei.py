"""Tondateien von Folgen prüfen (RAD-175): Endung aus Adresse oder Name, Art am Dateikopf, erwartete Größe.

Eine Datei aus dem Archiv oder vom Gerät des Nutzers kommt nur in die Ablage, wenn ihr Kopf zur Endung passt (ein MP3
beginnt mit ID3 oder einem Frame-Sync, MP4 und QuickTime tragen ihren Box-Typ an Byte 4 bis 8) und, wo die Größe
bekannt ist, die Größe stimmt. So landet keine Fehlerseite und kein abgerissenes Stück als Folge in der Ablage.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from ..config import AUDIO_MIMETYPES

#: Endungen, unter denen eine Folge abgelegt wird; eine fremde wird zu `VORGABE`
ENDUNGEN = frozenset(AUDIO_MIMETYPES)
VORGABE = ".mp3"
#: Box-Typen, mit denen MP4- und QuickTime-Dateien beginnen
_BOXEN = {b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"}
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


def pruefen(datei: Path, dateiendung: str, erwartet: int = 0) -> str | None:
    """Was an der Datei nicht stimmt, als Satz; None, wenn sie passt. `erwartet`: bekannte Größe in Bytes (0: unbekannt)."""
    groesse = datei.stat().st_size if datei.exists() else 0
    if groesse == 0:
        return "Die Datei ist leer"
    if erwartet and groesse != erwartet:
        return f"Die Größe passt nicht ({groesse} statt {erwartet} Bytes)"
    with datei.open("rb") as f:
        kopf = f.read(16)
    if not passt(kopf, dateiendung):
        return f"Der Dateikopf passt nicht zu {dateiendung}"
    return None
