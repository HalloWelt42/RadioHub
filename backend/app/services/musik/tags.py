"""Angaben einer Tondatei über ffprobe: Tags (Künstler, Album, Titel, Nummer) und Tonspur (Format, Auflösung, Rate)."""
from __future__ import annotations

import asyncio
import html
import json
import re
from pathlib import Path

from . import dateiname as dateinamen
from .kodierung import reparieren
from .schluessel import kein_kuenstler, kuenstler_zerlegen, ohne_kanalzusatz, ohne_spurnummer, titel_zerlegen
from .modell import Angaben

#: Formate ohne Verlust; alles andere zählt nach Datenrate
VERLUSTFREI = {"flac", "alac", "wavpack", "ape", "tta"} | {f"pcm_{a}" for a in ("s16le", "s24le", "s32le", "s16be", "s24be")}
_NAME = {"mp3": "MP3", "flac": "FLAC", "aac": "AAC", "alac": "ALAC", "vorbis": "OGG", "opus": "OPUS", "wmav2": "WMA",
         "wmav1": "WMA", "wmapro": "WMA"}
_FRIST_S = 60


class KeinTon(ValueError):
    """Die Datei hat keine lesbare Tonspur."""


def _zahl(wert: str | int | None) -> int:
    """Führende Zahl; ffprobe liefert manche Angaben als Zahl (bits_per_sample bei WAV), andere als Text."""
    treffer = re.match(r"\s*(\d+)", "" if wert is None else str(wert))
    return int(treffer.group(1)) if treffer else 0


def _ohne_nummer(titel: str, nummer: int) -> str:
    """Manche Sammlungen tragen die Spurnummer im Titel ("01 - Angel Dust"): weg damit, wenn sie zur Spur passt."""
    treffer = re.match(r"(\d{1,3})\s*[-.]\s+(.+)", titel)
    return treffer.group(2).strip() if treffer and nummer and int(treffer.group(1)) == nummer else titel


def deuten(probe: dict, dateiname: str = "", ordner: tuple[str, ...] = ()) -> Angaben:
    """Angaben aus der Ausgabe von ffprobe (format und streams als JSON); fehlt der Titel, gilt der Dateiname. `ordner`
    sind die Ordner über der Datei in einer geordneten Sammlung (<Künstler>/<Album>): sie gelten, wo Künstler oder Album
    fehlen. Ordner mit Unterstrich vorn (_Sampler, _Ohne Künstler) nennen keinen Künstler."""
    ton = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), None)
    if ton is None:
        raise KeinTon("Keine Tonspur in der Datei")
    form = probe.get("format", {})
    tags = {k.lower(): v for k, v in (form.get("tags") or {}).items()}
    tags |= {k.lower(): v for k, v in (ton.get("tags") or {}).items() if k.lower() not in tags}
    # falsch gelesene Zeichen (alte Kodierungen) in Angaben, Dateiname und Ordnern richten
    tags = {k: reparieren(v) if isinstance(v, str) else v for k, v in tags.items()}
    # HTML-Zeichencodes aus Webquellen ("&quot;Little&quot; Louie &amp; Marc Anthony")
    tags = {k: html.unescape(v) if isinstance(v, str) else v for k, v in tags.items()}
    dateiname, ordner = reparieren(dateiname), tuple(reparieren(o) for o in ordner)
    codec = ton.get("codec_name", "")
    verlustfrei = codec in VERLUSTFREI
    bits = _zahl(ton.get("bits_per_raw_sample")) or _zahl(ton.get("bits_per_sample")) or None
    rate = _zahl(ton.get("sample_rate")) or None
    kbit = round(_zahl(ton.get("bit_rate") or form.get("bit_rate")) / 1000) or None
    stamm = Path(dateiname).stem
    titel = dateinamen.ohne_anhaengsel(tags.get("title", ""))
    kuenstler = tags.get("artist", "").strip()
    nummer_datei = 0
    if not titel:   # ohne Angaben gilt der Dateiname (Regeln in dateiname.py)
        aus_name, titel, nummer_datei = dateinamen.deuten(stamm)
        kuenstler = kuenstler or aus_name
    elif dateinamen.nummer_als_kuenstler(kuenstler, titel) or kein_kuenstler(kuenstler):
        # "04" oder "<Unbekannt>" mit Titel "Alice Cooper - Poison": der Titel ist ein Dateiname
        aus_name, titel, nummer_datei = dateinamen.deuten(titel)
        kuenstler = aus_name or ("" if kein_kuenstler(kuenstler) else kuenstler)
    kuenstler_ordner = ordner[0] if ordner and not ordner[0].startswith("_") else ""
    # wie beim Künstler nennt ein Ordner mit Unterstrich vorn auch kein Album ("_Einzeltitel" war sonst ein Album, RAD-182)
    album_ordner = ordner[1] if len(ordner) == 2 and not ordner[1].startswith("_") else ""
    kuenstler = kuenstler or (tags.get("album_artist") or tags.get("albumartist") or "").strip() or kuenstler_ordner
    if not tags.get("album", "").strip() and album_ordner:
        tags["album"] = album_ordner
    # Spurnummer, die vor dem Künstler steht ("(01) And One"), gehört nicht zum Namen
    kuenstler, nummer_vorn = ohne_spurnummer(kuenstler)
    kuenstler = ohne_kanalzusatz(kuenstler)
    nummer = _zahl(tags.get("track")) or nummer_vorn or nummer_datei
    titel = _ohne_nummer(titel, nummer)
    # Zusätze (RAD-182): Gäste nur aus dem Titelfeld, Art der Fassung aus dem Titel; "feat. X" im Künstlerfeld fällt weg
    # (Nutzer 18.12.2026: "es gibt keine Gäste in Künstlernamen")
    titel, zusatz, gaeste = titel_zerlegen(titel)
    kuenstler = kuenstler_zerlegen(kuenstler)[0]
    jahr = _zahl(tags.get("date") or tags.get("year")) or None
    return Angaben(kuenstler=kuenstler, albumkuenstler=ohne_kanalzusatz(ohne_spurnummer(tags.get("album_artist") or tags.get("albumartist") or "")[0]),
                   album=tags.get("album", "").strip(), titel=titel, gaeste=gaeste, zusatz=zusatz, nummer=nummer,
                   scheibe=_zahl(tags.get("disc")) or 1, jahr=jahr if jahr and 1000 < jahr < 3000 else None,
                   genre=(tags.get("genre") or "").strip()[:100],
                   format=_NAME.get(codec, "WAV" if codec.startswith("pcm_") else codec.upper()), verlustfrei=verlustfrei,
                   bits=bits if verlustfrei else None, rate=rate, kbit=None if verlustfrei else kbit,
                   dauer_s=float(form.get("duration") or ton.get("duration") or 0))


async def lesen(datei: Path, dateiname: str = "", ordner: tuple[str, ...] = ()) -> Angaben:
    prozess = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(datei),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        aus, _ = await asyncio.wait_for(prozess.communicate(), _FRIST_S)
    except asyncio.TimeoutError:
        prozess.kill()
        raise KeinTon("Die Datei ließ sich nicht rechtzeitig lesen") from None
    try:
        probe = json.loads(aus or b"{}")
    except json.JSONDecodeError:
        raise KeinTon("Die Datei ist keine lesbare Tondatei") from None
    return deuten(probe, dateiname or datei.name, ordner)
