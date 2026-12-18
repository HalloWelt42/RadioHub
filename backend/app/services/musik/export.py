"""Musik herunterladen (RAD-182, 18.12.2026): ein Titel, ein Album oder eine Liste, im Original oder als MP3.

Je Titel kommt seine beste Fassung. Als MP3 werden nur verlustfreie Fassungen (FLAC, WAV, ALAC) umgewandelt, mit der
eingestellten Datenrate, Angaben und Cover bleiben drin; verlustbehaftete gehen unverändert mit, eine zweite verlustbehaftete
Kodierung machte sie nur schlechter. Fehlt eine Datei in der Ablage, bleibt nur dieser Titel weg (das Ergebnis nennt ihn). Ein Titel wird eine Datei, mehrere werden ein ZIP mit Wiedergabeliste (M3U8) und beim
Album dem Cover. Das Ergebnis liegt im Datenordner unter musik-export/<Auftrag>, bis es die eingestellte Zeit alt ist.
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import time
import zipfile
from pathlib import Path
from typing import Literal, Optional

from appkern.auftraege import Art, AuftragFehler, Kontext, Phase
from pydantic import BaseModel

from ...ablage import AblageFehler, ablage
from ...einstellungen import stand as einstellungen_stand
from ...ort import daten_ordner
from . import bestand
from .modell import Fassung, Titel

logger = logging.getLogger(__name__)

ART = "musik_export"
Quelle = Literal["titel", "album", "liste"]
Format = Literal["original", "mp3"]

_UNERLAUBT = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_AUFTRAG = re.compile(r"^[0-9a-zA-Z_-]{1,64}$")


class ExportEingabe(BaseModel):
    quelle: Quelle
    id: str
    format: Format = "original"


class Vorschau(BaseModel):
    """Was ein Export umfasst, bevor er beginnt."""
    name: str
    titel: int
    ohne_datei: int
    verlustfrei: int
    groesse: int
    groesse_mp3: int
    kbit: int


class _Posten(BaseModel):
    titel: Titel
    fassung: Fassung


def dateiname(text: str, laenge: int = 150) -> str:
    """Ein Name, den jedes Dateisystem nimmt: ohne Pfad- und Steuerzeichen, ohne Punkt am Ende."""
    name = _UNERLAUBT.sub("_", text).strip().rstrip(".")
    return name[:laenge].strip() or "Musik"


def _sammeln(quelle: Quelle, kennung: str) -> tuple[str, list[Titel], Optional[str]]:
    """Name, Titel in ihrer Folge und das Album (für das Cover)."""
    if quelle == "titel":
        t = bestand.titel(kennung)
        return f"{t.kuenstler} - {t.titel}", [t], None
    if quelle == "album":
        a = bestand.album(kennung)
        return (f"{a.kuenstler} - {a.titel}" if a.kuenstler else a.titel), a.titel_liste, a.id
    li = bestand.liste(kennung)
    return li.name, li.titel_liste, None


def _posten(titel: list[Titel]) -> tuple[list[_Posten], int]:
    posten, ohne = [], 0
    for t in titel:
        beste = bestand.fassungen(t.id)
        if beste:
            posten.append(_Posten(titel=t, fassung=beste[0]))
        else:
            ohne += 1
    return posten, ohne


def _kbit() -> int:
    return int(einstellungen_stand().musik_export_kbit)


def vorschau(quelle: Quelle, kennung: str) -> Vorschau:
    name, titel, _ = _sammeln(quelle, kennung)
    posten, ohne = _posten(titel)
    mp3 = sum(int(p.fassung.dauer_s * _kbit() * 125) if p.fassung.verlustfrei else p.fassung.groesse for p in posten)
    return Vorschau(name=name, titel=len(posten), ohne_datei=ohne, verlustfrei=sum(p.fassung.verlustfrei for p in posten),
                    groesse=sum(p.fassung.groesse for p in posten), groesse_mp3=mp3, kbit=_kbit())


def export_ordner() -> Path:
    return daten_ordner() / "musik-export"


def datei(auftrag_id: str) -> Optional[Path]:
    """Die fertige Datei eines Exports; None, wenn es keine (mehr) gibt."""
    if not _AUFTRAG.match(auftrag_id):
        return None
    ordner = export_ordner() / auftrag_id
    fertig = [p for p in ordner.iterdir() if p.is_file() and not p.name.startswith(".")] if ordner.is_dir() else []
    return fertig[0] if len(fertig) == 1 else None


def _alte_wegraeumen() -> None:
    """Exporte, die älter als die eingestellte Zeit sind, sind abgeholt oder vergessen: weg damit."""
    grenze = time.time() - einstellungen_stand().musik_export_stunden * 3600
    for ordner in export_ordner().glob("*"):
        if ordner.is_dir() and ordner.stat().st_mtime < grenze:
            shutil.rmtree(ordner, ignore_errors=True)
            logger.info("Musikexport %s weggeräumt (älter als %d Stunden)", ordner.name, einstellungen_stand().musik_export_stunden)


async def _mp3(quelle: Path, ziel: Path, kbit: int) -> None:
    """Verlustfrei nach MP3; Angaben und Cover gehen mit. Ein Cover, das MP3 nicht tragen kann, bleibt weg."""
    grund = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(quelle), "-map_metadata", "0", "-id3v2_version", "3"]
    for weg in (["-map", "0:a", "-map", "0:v?", "-c:v", "copy", "-disposition:v", "attached_pic"], ["-map", "0:a"]):
        proc = await asyncio.create_subprocess_exec(*grund, *weg, "-c:a", "libmp3lame", "-b:a", f"{kbit}k", str(ziel),
                                                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, fehler = await proc.communicate()
        if proc.returncode == 0 and ziel.exists():
            return
        logger.info("MP3 aus %s: %s", quelle.name, fehler.decode(errors="replace").strip()[-300:])
    raise AuftragFehler(f"Umwandeln ging nicht: {quelle.name}")


def _wiedergabeliste(eintraege: list[tuple[str, Titel]]) -> str:
    zeilen = ["#EXTM3U"]
    for name, t in eintraege:
        zeilen += [f"#EXTINF:{round(t.dauer_s)},{t.kuenstler} - {t.titel}", name]
    return "\n".join(zeilen) + "\n"


async def _exportieren(k: Kontext) -> dict:
    e: ExportEingabe = k.eingabe
    try:
        name, titel, album_id = _sammeln(e.quelle, e.id)
    except bestand.MusikFehler as f:
        raise AuftragFehler(str(f)) from f
    posten, _ = _posten(titel)
    if not posten:
        raise AuftragFehler("Keine Titel mit Datei")
    _alte_wegraeumen()
    ziel_ordner = export_ordner() / k.auftrag_id
    arbeit = ziel_ordner / ".arbeit"
    shutil.rmtree(ziel_ordner, ignore_errors=True)
    arbeit.mkdir(parents=True)
    mp3, kbit, breite = e.format == "mp3", _kbit(), max(2, len(str(len(posten))))
    fertig: list[tuple[str, Path, Titel]] = []
    fehlend: list[str] = []
    try:
        for i, p in enumerate(posten, 1):
            await k.pruefen()
            stamm = dateiname(f"{p.titel.kuenstler} - {p.titel.titel}")
            if len(posten) > 1:
                stamm = f"{i:0{breite}d} {stamm}"
            endung = Path(p.fassung.pfad).suffix.lower()
            await k.fortschritt((i - 1) / len(posten), f"{i}/{len(posten)} {p.titel.titel}", phase="sammeln")
            try:
                roh = await ablage().herunterladen(p.fassung.pfad, arbeit / f"roh{i}{endung}")
            except AblageFehler as f:
                logger.info("Musikexport %s: %s fehlt (%s)", name, p.fassung.pfad, f)
                fehlend.append(f"{p.titel.kuenstler} - {p.titel.titel}")
                continue
            if mp3 and p.fassung.verlustfrei:
                await k.fortschritt((i - 1) / len(posten), f"{i}/{len(posten)} {p.titel.titel}", phase="umwandeln")
                fertig.append((f"{stamm}.mp3", await _umwandeln(roh, arbeit / f"titel{i}.mp3", kbit), p.titel))
            else:
                fertig.append((f"{stamm}{endung}", roh, p.titel))
        if not fertig:
            raise AuftragFehler(f"Keine Datei lesbar ({len(fehlend)} fehlen in der Ablage)")
        await k.fortschritt(None, "Packen", phase="packen")
        if len(fertig) == 1 and len(posten) == 1:
            ziel = ziel_ordner / fertig[0][0]
            fertig[0][1].replace(ziel)
        else:
            ziel = ziel_ordner / f"{dateiname(name)}{' (MP3)' if mp3 else ''}.zip"
            await asyncio.to_thread(_packen, ziel, fertig, name, album_id)
    except BaseException:
        shutil.rmtree(ziel_ordner, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    groesse = ziel.stat().st_size
    logger.info("Musikexport %s: %d Titel, %s, %d Bytes", name, len(fertig), e.format, groesse)
    return {"datei": ziel.name, "titel": len(fertig), "groesse": groesse, "fehlend": fehlend}


async def _umwandeln(roh: Path, ziel: Path, kbit: int) -> Path:
    await _mp3(roh, ziel, kbit)
    roh.unlink(missing_ok=True)
    return ziel


def _packen(ziel: Path, fertig: list[tuple[str, Path, Titel]], name: str, album_id: Optional[str]) -> None:
    """Ungepackt (Ton lässt sich nicht weiter verdichten), Wiedergabeliste und Cover dazu."""
    with zipfile.ZipFile(ziel.with_name(f".{ziel.name}.teil"), "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for datei_name, pfad, _ in fertig:
            zf.write(pfad, datei_name)
            pfad.unlink(missing_ok=True)
        zf.writestr(f"{dateiname(name)}.m3u8", _wiedergabeliste([(n, t) for n, _, t in fertig]))
        bild = bestand.albumbild(album_id) if album_id else None
        if bild:
            zf.writestr("cover.png" if "png" in bild[1] else "cover.jpg", bild[0])
    ziel.with_name(f".{ziel.name}.teil").replace(ziel)


def art() -> Art:
    return Art(name=ART, titel="Musik herunterladen", arbeit=_exportieren, eingabe=ExportEingabe, hoechstens=1,
               phasen=[Phase(schluessel="sammeln", titel="Dateien holen", symbol="cloud-arrow-down"),
                       Phase(schluessel="umwandeln", titel="In MP3 umwandeln", symbol="wand-magic-sparkles"),
                       Phase(schluessel="packen", titel="Packen", symbol="file-zipper")])
