"""Bilder ausliefern (RAD-200): das Original oder eine verkleinerte Fassung für Listen und Kacheln.

Cover kommen in bis zu 3000 x 3000 Punkten und mehreren MB, gezeigt werden sie meist in 40 bis 200 Punkten. Mit
`kante` gibt es eine kleine WebP-Fassung; sie entsteht beim ersten Abruf und liegt danach im Zwischenspeicher. Jede
Antwort trägt eine Prüfmarke (ETag): was der Browser schon hat, wird nicht noch einmal übertragen.
"""
from __future__ import annotations

from enum import IntEnum
import hashlib
import io
import logging
import os
from pathlib import Path
import threading
from typing import Annotated, Optional

from fastapi import Query, Request, Response
from PIL import Image

from ..config import get_cache_dir

logger = logging.getLogger("radiohub.vorschaubild")

class Kantenlaenge(IntEnum):
    klein = 160
    mittel = 480
    gross = 960


Kante = Annotated[Optional[Kantenlaenge], Query(description="Längste Seite der verkleinerten Fassung; ohne Angabe das Original")]
QUALITAET = 82
PUNKTE_HOECHSTENS = 60_000_000            # größere Vorlagen bleiben, wie sie sind (Arbeitsspeicher)
SPEICHER_HOECHSTENS = 500 * 1024 * 1024   # darüber fallen die am längsten nicht erneuerten Fassungen weg
AUFRAEUMEN_ALLE = 400                     # neue Fassungen

_neue = 0
_sperre = threading.Lock()


def _ordner() -> Path:
    ordner = get_cache_dir() / "vorschaubilder"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def verkleinern(inhalt: bytes, kante: int) -> bytes | None:
    """WebP mit höchstens `kante` Punkten je Seite; None, wenn das Original besser bleibt (bewegt, klein, unlesbar)."""
    try:
        with Image.open(io.BytesIO(inhalt)) as bild:
            if getattr(bild, "is_animated", False) or bild.width * bild.height > PUNKTE_HOECHSTENS:
                return None
            if max(bild.size) <= kante and len(inhalt) < 40_000:
                return None
            bild.thumbnail((kante, kante), Image.Resampling.LANCZOS)
            deckend = bild.convert("RGBA" if "transparency" in bild.info or bild.mode in ("RGBA", "LA", "PA") else "RGB")
            ziel = io.BytesIO()
            deckend.save(ziel, "WEBP", quality=QUALITAET, method=4)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as f:
        logger.debug("Bild nicht verkleinert: %s", f)
        return None
    return ziel.getvalue()


def _aufraeumen(ordner: Path) -> None:
    dateien = sorted(((d.stat().st_mtime, d.stat().st_size, d) for d in ordner.glob("*.webp")), key=lambda x: x[0])
    summe = sum(g for _, g, _ in dateien)
    for _, groesse, datei in dateien:
        if summe <= SPEICHER_HOECHSTENS * .8:
            break
        datei.unlink(missing_ok=True)
        summe -= groesse


def _fassung(marke: str, kante: int, lesen) -> bytes | None:
    """Die kleine Fassung aus dem Zwischenspeicher, sonst neu; leere Datei heißt: das Original bleibt."""
    global _neue
    datei = _ordner() / f"{marke}-{int(kante)}.webp"
    if datei.is_file():
        return datei.read_bytes() or None
    klein = verkleinern(lesen(), kante)
    halb = datei.with_suffix(f".{os.getpid()}-{threading.get_ident()}.teil")
    halb.write_bytes(klein or b"")
    halb.replace(datei)
    with _sperre:
        _neue += 1
        faellig = _neue % AUFRAEUMEN_ALLE == 0
    if faellig and sum(d.stat().st_size for d in _ordner().glob("*.webp")) > SPEICHER_HOECHSTENS:
        _aufraeumen(_ordner())
    return klein


def bildantwort(request: Request, quelle: bytes | Path, typ: str, kante: int | None = None, haltbar_s: int = 0) -> Response:
    """Antwort mit dem Bild aus dem Speicher oder einer Datei. `haltbar_s`: so lange fragt der Browser nicht nach; 0 für
    Bilder, die sich unter derselben Adresse ändern können (dann fragt er jedes Mal mit seiner Prüfmarke)."""
    if isinstance(quelle, Path):
        stand = quelle.stat()
        marke = hashlib.sha256(f"{quelle}|{stand.st_mtime_ns}|{stand.st_size}".encode()).hexdigest()[:32]
    else:
        marke = hashlib.sha256(quelle).hexdigest()[:32]
    etag = f'"{marke}{f"-{int(kante)}" if kante else ""}"'
    kopf = {"Cache-Control": f"private, max-age={haltbar_s}" if haltbar_s else "no-cache", "ETag": etag}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=kopf)

    def lesen() -> bytes:
        return quelle.read_bytes() if isinstance(quelle, Path) else quelle

    klein = _fassung(marke, kante, lesen) if kante else None
    return Response(klein, media_type="image/webp", headers=kopf) if klein else Response(lesen(), media_type=typ, headers=kopf)
