#!/usr/bin/env python3
"""Musik aus einer geordneten Sammlung (<Künstler>/<Album>/<Datei>) in RadioHub übernehmen (RAD-182, Stufe 4).

Jede Tondatei geht per POST /api/musik/dateien an die App, die Ordner darüber als Kopf X-Ordner (sie gelten, wo der Datei
Künstler oder Album fehlen). Verlustfreie Formate zuerst, damit die beste Fassung eines Titels früh da ist. Ein Protokoll
(JSON-Zeilen) hält jede Datei mit Größe, Änderungszeit und Ergebnis fest; ein neuer Lauf überspringt, was dort schon steht,
und macht nach einem Abbruch weiter. Die Quelle wird nur gelesen; Originale räumt der Lauf nie weg.

Anmelden: einmal mit einem Kopplungscode aus der Kellerwolke (Einstellungen, Geräte) koppeln (--koppeln CODE); das Werkzeug
ist dann ein eigenes Gerät (in der Kellerwolke wieder zu trennen) und legt seinen Token mit Rechten 600 in --sitzung-datei
ab. Spätere Läufe lesen ihn dort (oder aus RADIOHUB_SITZUNG). Der Token wird nie ausgegeben.

    tools/musik_uebernahme.py /Volumes/Backup-Festplatte/Musik --adresse https://radio.pi5.lan \\
        --protokoll ~/.local/state/radiohub/musik-uebernahme.jsonl --sitzung-datei <datei>
    ... --probe 20        nur die ersten 20 offenen Dateien
    ... --stand           nur zählen, was das Protokoll schon hat
    ... --koppeln CODE    vorher als eigenes Gerät koppeln
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import signal
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import TextIO
from urllib.parse import quote

import httpx

# Reihenfolge der Übernahme: verlustfrei zuerst, dann nach üblicher Güte
FORMATE = ["flac", "wav", "aiff", "aif", "ape", "wv", "alac", "m4a", "opus", "ogg", "mp3", "aac", "wma", "mp2"]
OHNE = ["_MIDI", "_CD-Abbilder", "_Musikvideos"]
FRIST_S = 300


def dateien(quelle: Path, ohne: list[str]) -> list[Path]:
    rang = {f: i for i, f in enumerate(FORMATE)}
    gefunden = []
    for wurzel, ordner, namen in os.walk(quelle):
        ordner[:] = sorted(o for o in ordner if not o.startswith(".") and not (Path(wurzel) == quelle and o in ohne))
        for n in namen:
            endung = n.rsplit(".", 1)[-1].lower() if "." in n else ""
            if endung in rang and not n.startswith("._"):
                gefunden.append(Path(wurzel) / n)
    return sorted(gefunden, key=lambda d: (rang[d.suffix[1:].lower()], str(d).casefold()))


def schluessel(d: Path) -> str:
    s = d.stat()
    return f"{d}\x1f{s.st_size}\x1f{int(s.st_mtime)}"


def erledigt(protokoll: Path) -> set[str]:
    """Was schon durch ist (Fehler werden wiederholt)."""
    if not protokoll.exists():
        return set()
    fertig = set()
    for zeile in protokoll.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(zeile)
        except json.JSONDecodeError:
            continue
        if e.get("art") in ("neu", "fassung", "schon_da", "abgelehnt", "kein_ton"):
            fertig.add(e["schluessel"])
    return fertig


def tls() -> ssl.SSLContext | bool:
    """Hauszertifikat (mkcert) zusätzlich zu den Stellen des Systems."""
    kontext = ssl.create_default_context()
    try:
        wurzel = subprocess.run(["mkcert", "-CAROOT"], capture_output=True, text=True, timeout=10).stdout.strip()
        if wurzel and (Path(wurzel) / "rootCA.pem").exists():
            kontext.load_verify_locations(str(Path(wurzel) / "rootCA.pem"))
    except (OSError, subprocess.SubprocessError):
        pass
    return kontext


def senden(client: httpx.Client, adresse: str, quelle: Path, d: Path) -> dict:
    ordner = "/".join(d.relative_to(quelle).parent.parts)
    kopf = {"X-Dateiname": quote(d.name), "X-Ordner": quote(ordner), "Content-Length": str(d.stat().st_size)}
    with d.open("rb") as f:
        r = client.post(f"{adresse}/api/musik/dateien", content=f, headers=kopf)
    if r.status_code == 415:
        return {"art": "kein_ton", "meldung": r.json().get("detail", "")}
    r.raise_for_status()
    return r.json()


def _beenden(*_: object) -> None:
    """SIGTERM wie Strg+C: sofort aufhören."""
    raise KeyboardInterrupt


def koppeln(adresse: str, code: str, ziel: Path) -> None:
    """Als Gerät "Musikübernahme" koppeln und den Token geschützt ablegen."""
    r = httpx.post(f"{adresse}/api/v1/anmeldung/koppeln", json={"code": code.strip(), "name": "Musikübernahme", "art": "browser"},
                   verify=tls(), timeout=30)
    if r.status_code != 201:
        raise SystemExit(f"Koppeln abgewiesen ({r.status_code}): {r.text[:200]}")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, r.json()["token"].encode())
    os.close(fd)
    print(f"Gekoppelt als Gerät Musikübernahme, Token liegt in {ziel}", flush=True)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("quelle", type=Path)
    a.add_argument("--adresse", default="https://radio.pi5.lan")
    a.add_argument("--protokoll", type=Path, required=True)
    a.add_argument("--sitzung-datei", type=Path)
    a.add_argument("--ohne", nargs="*", default=OHNE, help="Ordner der obersten Ebene, die nicht zur Musik gehören")
    a.add_argument("--parallel", type=int, default=3)
    a.add_argument("--probe", type=int, default=0)
    a.add_argument("--stand", action="store_true")
    a.add_argument("--koppeln", metavar="CODE")
    w = a.parse_args()
    if w.koppeln:
        if not w.sitzung_datei:
            a.error("--koppeln braucht --sitzung-datei")
        koppeln(w.adresse, w.koppeln, w.sitzung_datei)

    quelle = w.quelle.resolve()
    alle = dateien(quelle, w.ohne)
    fertig = erledigt(w.protokoll)
    offen = [d for d in alle if schluessel(d) not in fertig]
    print(f"{len(alle)} Tondateien, {len(alle) - len(offen)} schon übernommen, {len(offen)} offen", flush=True)
    if w.stand:
        return 0
    if w.probe:
        offen = offen[: w.probe]

    token = os.environ.get("RADIOHUB_SITZUNG") or (w.sitzung_datei.read_text().strip() if w.sitzung_datei else "")
    if not token:
        print("Keine Sitzung: RADIOHUB_SITZUNG setzen oder --sitzung-datei angeben", file=sys.stderr)
        return 2

    w.protokoll.parent.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, _beenden)
    with httpx.Client(verify=tls(), timeout=httpx.Timeout(FRIST_S, connect=20),
                      headers={"X-Kellerwolke-Sitzung": token}) as client, \
            w.protokoll.open("a", encoding="utf-8") as log:
        pool = ThreadPoolExecutor(w.parallel)
        try:
            return _abarbeiten(pool, client, w, quelle, offen, log)
        except KeyboardInterrupt:
            # sofort aufhören: wartende Dateien nicht mehr schicken, laufende zu Ende (sonst bliebe eine halbe Ablage)
            print("Abgebrochen, laufende Übernahmen enden noch", file=sys.stderr, flush=True)
            return 130
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

def _abarbeiten(pool: ThreadPoolExecutor, client: httpx.Client, w: argparse.Namespace, quelle: Path, offen: list[Path],
                log: TextIO) -> int:
    """Alle offenen Dateien senden und jedes Ergebnis sofort ins Protokoll schreiben (nur dieser Faden schreibt)."""
    zaehler: Counter[str] = Counter()
    beginn = time.monotonic()
    bytes_fertig = 0
    auftraege = {pool.submit(senden, client, w.adresse, quelle, d): d for d in offen}
    for nr, fertig_auftrag in enumerate(as_completed(auftraege), 1):
        d = auftraege[fertig_auftrag]
        eintrag = {"schluessel": schluessel(d), "quelle": str(d.relative_to(quelle))}
        try:
            eintrag |= {"ziel" if k == "pfad" else k: v for k, v in fertig_auftrag.result().items()}
        except httpx.HTTPStatusError as f:
            if f.response.status_code == 401:
                print("Sitzung abgewiesen, Lauf endet", file=sys.stderr)
                return 3
            eintrag |= {"art": "fehler", "meldung": f"{f.response.status_code} {f.response.text[:200]}"}
        except Exception as f:  # noqa: BLE001 - jeder andere Fehler gilt nur dieser Datei
            eintrag |= {"art": "fehler", "meldung": f"{type(f).__name__}: {f}"[:300]}
        log.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
        log.flush()
        zaehler[eintrag["art"]] += 1
        bytes_fertig += d.stat().st_size
        if nr % 50 == 0 or nr == len(offen):
            dauer = time.monotonic() - beginn
            print(f"{nr}/{len(offen)}  {dict(zaehler)}  {bytes_fertig / 1e9:.1f} GB in {dauer / 60:.0f} min "
                  f"({bytes_fertig / 1e6 / max(dauer, 1):.1f} MB/s)", flush=True)
    print("Fertig:", dict(zaehler), flush=True)
    return 0 if not zaehler["fehler"] else 1


if __name__ == "__main__":
    sys.exit(main())
