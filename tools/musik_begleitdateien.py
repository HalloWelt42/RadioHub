#!/usr/bin/env python3
"""Begleitdateien einer übernommenen Sammlung in RadioHub nachtragen (RAD-182): Liedtexte und Cover.

Grundlage ist das Protokoll von musik_uebernahme.py (welche Tondatei welcher Titel wurde). Je Ordner der Quelle:
- Liedtext: eine .lrc mit dem Namen einer Tondatei geht an deren Titel (PUT /api/musik/titel/<id>/liedtext); ein Text aus
  der Tondatei selbst bleibt.
- Cover: das Bild des Ordners (cover, folder, front zuerst, sonst das größte, das nicht Rückseite oder CD zeigt; auch in
  Unterordnern wie Scans oder Artwork) geht an das Album, auf dem die Titel des Ordners stehen, nur wenn es noch keins
  hat (PUT /api/musik/alben/<id>/bild?nur_wenn_leer=true). Ordner, deren Titel auf verschiedenen Alben stehen, bleiben.
Die Quelle wird nur gelesen. Ein eigenes Protokoll hält fest, was erledigt ist; ein neuer Lauf macht dort weiter.

    tools/musik_begleitdateien.py /Volumes/Backup-Festplatte/Musik --uebernahme ~/.local/state/radiohub/musik-uebernahme.jsonl \\
        --protokoll ~/.local/state/radiohub/musik-begleitdateien.jsonl --sitzung-datei ~/.local/state/radiohub/sitzung
    ... --trocken         nur zeigen, was geschähe
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from musik_uebernahme import tls  # noqa: E402

BILDER = {".jpg", ".jpeg", ".png", ".webp"}
BILDORDNER = {"scans", "scan", "covers", "cover", "artwork", "art", "bilder", "images"}
VORNE = re.compile(r"(^|[^a-z])(cover|folder|front|vorne)([^a-z]|$)", re.IGNORECASE)
NICHT_VORNE = re.compile(r"back|rueck|rück|cd\d?|disc|inlay|inside|innen|booklet|tray|label|spine|cdart", re.IGNORECASE)
HOECHSTENS = 5_000_000


def zuordnung(uebernahme: Path) -> dict[str, str]:
    """Quelle (relativer Pfad) -> Titel, aus dem letzten Eintrag je Datei."""
    titel: dict[str, str] = {}
    for zeile in uebernahme.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(zeile)
        except json.JSONDecodeError:
            continue
        if e.get("titel_id") and e.get("art") in ("neu", "fassung", "schon_da"):
            titel[e["quelle"]] = e["titel_id"]
    return titel


def coverbild(ordner: Path) -> Path | None:
    kandidaten = [p for p in ordner.iterdir() if p.suffix.lower() in BILDER and not p.name.startswith(".")]
    for unter in ordner.iterdir():
        if unter.is_dir() and unter.name.casefold() in BILDORDNER:
            kandidaten += [p for p in unter.iterdir() if p.suffix.lower() in BILDER and not p.name.startswith(".")]
    kandidaten = [p for p in kandidaten if 0 < p.stat().st_size <= HOECHSTENS]
    vorne = [p for p in kandidaten if VORNE.search(p.stem) and not NICHT_VORNE.search(p.stem)]
    if vorne:
        return max(vorne, key=lambda p: p.stat().st_size)
    uebrig = [p for p in kandidaten if not NICHT_VORNE.search(p.stem)]
    return max(uebrig, key=lambda p: p.stat().st_size) if uebrig else None


def _name(text: str) -> str:
    return re.sub(r"[\W_]+", "", re.sub(r"[\(\[].*?[\)\]]", "", text)).casefold()


def album_des_ordners(c: httpx.Client, ordner: Path, dateien: list[tuple[Path, str]]) -> tuple[str | None, set[str]]:
    """Das Album, auf dem alle (bis zu acht geprüften) Titel des Ordners stehen; stehen sie gemeinsam auf mehreren
    (Best-of neben dem Studioalbum), das mit dem Namen des Ordners. Dazu die Alben ohne Cover."""
    gemeinsam: set[str] | None = None
    namen: dict[str, str] = {}
    ohne_bild: set[str] = set()
    for _, tid in dateien[:8]:
        r = c.get(f"/api/musik/titel/{tid}/alben")
        if r.status_code != 200:
            continue
        hier = set()
        for al in r.json():
            hier.add(al["id"])
            namen[al["id"]] = al["titel"]
            if not al["bild"]:
                ohne_bild.add(al["id"])
        gemeinsam = hier if gemeinsam is None else gemeinsam & hier
    if not gemeinsam:
        return None, ohne_bild
    if len(gemeinsam) == 1:
        return next(iter(gemeinsam)), ohne_bild
    passend = [a for a in gemeinsam if _name(namen[a]) and _name(namen[a]) in _name(ordner.name)]
    return (passend[0] if len(passend) == 1 else None), ohne_bild


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("quelle", type=Path)
    a.add_argument("--adresse", default="https://radio.pi5.lan")
    a.add_argument("--uebernahme", type=Path, required=True)
    a.add_argument("--protokoll", type=Path, required=True)
    a.add_argument("--sitzung-datei", type=Path)
    a.add_argument("--trocken", action="store_true")
    w = a.parse_args()
    quelle = w.quelle.resolve()
    titel = zuordnung(w.uebernahme)
    erledigt = set()
    if w.protokoll.exists():
        erledigt = {json.loads(z)["schluessel"] for z in w.protokoll.read_text(encoding="utf-8").splitlines() if z.strip()}

    je_ordner: dict[Path, list[tuple[Path, str]]] = defaultdict(list)
    for rel, tid in titel.items():
        d = quelle / rel
        je_ordner[d.parent].append((d, tid))
    print(f"{len(titel)} Titel in {len(je_ordner)} Ordnern", flush=True)

    token = os.environ.get("RADIOHUB_SITZUNG") or (w.sitzung_datei.read_text().strip() if w.sitzung_datei else "")
    if not token:
        print("Keine Sitzung: RADIOHUB_SITZUNG setzen oder --sitzung-datei angeben", file=sys.stderr)
        return 2
    zaehler: Counter[str] = Counter()
    w.protokoll.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(base_url=w.adresse, verify=tls(), timeout=60, headers={"X-Kellerwolke-Sitzung": token}) as c, \
            w.protokoll.open("a", encoding="utf-8") as log:
        def merken(schluessel: str, art: str, **mehr: str) -> None:
            zaehler[art] += 1
            if not w.trocken:
                log.write(json.dumps({"schluessel": schluessel, "art": art, **mehr}, ensure_ascii=False) + "\n")
                log.flush()

        for nr, (ordner, dateien) in enumerate(sorted(je_ordner.items()), 1):
            if not ordner.is_dir():
                continue
            for d, tid in dateien:
                lrc = d.with_suffix(".lrc")
                schluessel = f"lrc:{lrc}"
                if schluessel in erledigt or not lrc.is_file():
                    continue
                if w.trocken:
                    merken(schluessel, "liedtext")
                    continue
                r = c.put(f"/api/musik/titel/{tid}/liedtext", content=lrc.read_bytes())
                merken(schluessel, "liedtext" if r.status_code == 200 and r.json()["gesetzt"] else
                       ("liedtext_da" if r.status_code == 200 else "fehler"), meldung=str(r.status_code))
            schluessel = f"cover:{ordner}"
            if schluessel in erledigt or ordner.name.casefold().lstrip("_") == "einzeltitel":
                continue
            bild = coverbild(ordner)
            if bild is None:
                continue
            album_id, ohne_bild = album_des_ordners(c, ordner, dateien)
            if album_id is None:
                merken(schluessel, "cover_unklar")
                continue
            if album_id not in ohne_bild:
                merken(schluessel, "cover_da")
                continue
            if w.trocken:
                merken(schluessel, "cover", bild=str(bild.relative_to(quelle)))
                continue
            r = c.put(f"/api/musik/alben/{album_id}/bild", params={"nur_wenn_leer": "true"}, content=bild.read_bytes())
            merken(schluessel, "cover" if r.status_code == 200 else "fehler", meldung=str(r.status_code),
                   bild=str(bild.relative_to(quelle)))
            if nr % 100 == 0:
                print(f"{nr}/{len(je_ordner)} Ordner  {dict(zaehler)}", flush=True)
    print("Fertig:" if not w.trocken else "Trocken:", dict(zaehler), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
