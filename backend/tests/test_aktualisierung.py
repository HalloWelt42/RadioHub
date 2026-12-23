"""Neue Versionen (RAD-199): Lage von GitHub, Auftrag an den Helfer, und das Skript selbst gegen ein nachgestelltes Docker."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import httpx
import pytest

from app.services import aktualisierung as modul
from app.services.aktualisierung import Aktualisierung, NichtMoeglich, zahlen

SKRIPT = Path(__file__).resolve().parents[2] / "tools" / "aktualisieren.sh"


@pytest.fixture
def bauen(tmp_path, monkeypatch):
    schalter = SimpleNamespace(updates_suchen=True, updates_automatisch=True, ausgerollt=False)
    monkeypatch.setattr(modul.einstellungen, "stand", lambda: schalter)
    fragen: list[str] = []

    def machen(version="1.0.0", neueste="1.1.0", geht=True, helfer: str | None = "bereit"):
        def antwort(r: httpx.Request) -> httpx.Response:
            fragen.append(str(r.url))
            if not geht:
                return httpx.Response(503)
            return httpx.Response(200, json={"version": neueste} if "version.json" in str(r.url) else {"stargazers_count": 7})
        if helfer:
            (tmp_path / "helfer.json").write_text(json.dumps({"zustand": helfer, "meldung": "", "zeit": 1}))
        a = Aktualisierung(tmp_path, version, httpx.MockTransport(antwort))
        return a
    return SimpleNamespace(machen=machen, schalter=schalter, fragen=fragen, ordner=tmp_path)


def test_versionen_vergleichen():
    assert zahlen("0.60.0") > zahlen("0.59.98") and zahlen("1.0") < zahlen("1.0.1") and zahlen("murks") == () and zahlen("") == ()


async def test_lage_nennt_neue_version_und_sterne_und_fragt_nur_einmal(bauen):
    a = bauen.machen()
    lage = await a.lage()
    assert (lage.neu, lage.neueste, lage.sterne, lage.helfer) == (True, "1.1.0", 7, True)
    await a.lage()
    assert len(bauen.fragen) == 2


async def test_ohne_netz_und_abgeschaltet(bauen):
    assert (await bauen.machen(geht=False, helfer=None).lage()).model_dump(include={"neu", "sterne", "helfer"}) == {"neu": False, "sterne": None, "helfer": False}
    bauen.fragen.clear()
    bauen.schalter.updates_suchen = False
    assert not (await bauen.machen().lage()).neu and bauen.fragen == []


async def test_wo_ein_ausrollen_zustaendig_ist_gibt_es_nur_die_sterne(bauen):
    bauen.schalter.ausgerollt = True
    lage = await bauen.machen().lage()
    assert (lage.neu, lage.helfer, lage.ausgerollt, lage.sterne) == (False, False, True, 7)


async def test_auftrag_nur_mit_helfer_und_ohne_aufnahme(bauen):
    with pytest.raises(NichtMoeglich):
        await bauen.machen(helfer=None).beauftragen(aufnahme=False)
    a = bauen.machen()
    with pytest.raises(NichtMoeglich):
        await a.beauftragen(aufnahme=True)
    assert (await a.beauftragen(aufnahme=False)).zustand == "laeuft" and (bauen.ordner / "auftrag").exists()
    os.utime(bauen.ordner / "auftrag", (1, 1))
    assert (await a.lage()).zustand == "fehler"


async def test_nachts_von_selbst(bauen):
    a = bauen.machen()
    assert not await a.nachts(14, False) and not await a.nachts(3, True)
    bauen.schalter.updates_automatisch = False
    assert not await a.nachts(3, False)
    bauen.schalter.updates_automatisch = True
    assert await a.nachts(3, False) and (bauen.ordner / "auftrag").exists()
    (bauen.ordner / "auftrag").unlink()
    assert not await bauen.machen(helfer="fehler").nachts(3, False)
    assert not await bauen.machen(version="1.1.0").nachts(3, False)


def test_schnittstelle(client, monkeypatch):
    monkeypatch.setattr(modul.aktualisierung, "_bis", float("inf"))      # nicht ins Netz
    lage = client.get("/api/aktualisierung")
    assert lage.status_code == 200 and lage.json()["helfer"] is False
    assert client.post("/api/aktualisierung").status_code == 409


# --- das Skript, gegen ein echtes Git und ein nachgestelltes Docker ---

DOCKER = r"""#!/bin/bash
echo "$*" >> "$PROTOKOLL"
v="$(sed -n 's/.*"version": *"\([0-9.]*\)".*/\1/p' version.json)"
case "$*" in
  *config_files*) echo "$COMPOSE" ;;
  "compose build"*) [ "$KAPUTT" != bau ] || [ "$v" = 1.0.0 ] ;;
  *"import sqlite3"*) [ "$KAPUTT" != sicherung ] && cp data/radiohub.db ".${@: -1}" ;;
  "compose up"*) [ "$v" = 1.0.0 ] || echo umgebaut > data/radiohub.db ;;
  *"/health"*) [ "$KAPUTT" != start ] || [ "$v" = 1.0.0 ] ;;
esac
"""


def _git(ordner: Path, *was: str) -> str:
    return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org", *was], cwd=ordner, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def anlage(tmp_path):
    quelle, ordner = tmp_path / "quelle", tmp_path / "anlage"
    (quelle / "tools").mkdir(parents=True)
    shutil.copy(SKRIPT, quelle / "tools")
    (quelle / "version.json").write_text('{"version": "1.0.0"}')
    (quelle / ".gitignore").write_text("data/\nsicherungen/\n")
    _git(quelle, "init", "-q", "-b", "main"); _git(quelle, "add", "."); _git(quelle, "commit", "-qm", "alt")
    _git(tmp_path, "clone", "-q", str(quelle), str(ordner))
    _git(ordner, "config", "remote.origin.url", "https://github.com/HalloWelt42/RadioHub.git")
    _git(ordner, "config", f"url.{quelle}.insteadOf", "https://github.com/HalloWelt42/RadioHub.git")
    (ordner / "data").mkdir(); (ordner / "data" / "radiohub.db").write_text("meine Daten")
    (tmp_path / "bin").mkdir(); (tmp_path / "bin" / "docker").write_text(DOCKER); (tmp_path / "bin" / "docker").chmod(0o755)

    def neu():
        (quelle / "version.json").write_text('{"version": "1.1.0"}'); _git(quelle, "commit", "-qam", "neu")

    def lauf(*was: str, kaputt: str = "", compose: str = "/x/docker-compose.yml"):
        umgebung = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "PROTOKOLL": str(tmp_path / "protokoll"), "KAPUTT": kaputt, "COMPOSE": compose, "RADIOHUB_WARTEN_S": "1"}
        r = subprocess.run(["bash", str(ordner / "tools" / "aktualisieren.sh"), *was], env=umgebung, capture_output=True, text=True, timeout=60)
        helfer = ordner / "data" / "aktualisierung" / "helfer.json"
        return SimpleNamespace(code=r.returncode, aus=r.stdout + r.stderr, lage=json.loads(helfer.read_text()) if helfer.exists() else None,
                               version=json.loads((ordner / "version.json").read_text())["version"], daten=(ordner / "data" / "radiohub.db").read_text().strip())
    return SimpleNamespace(neu=neu, lauf=lauf, ordner=ordner)


def test_skript_aktualisiert_und_sichert(anlage):
    assert anlage.lauf().lage["zustand"] == "bereit"
    anlage.neu()
    r = anlage.lauf()
    assert (r.code, r.version, r.lage["zustand"], r.lage["version"]) == (0, "1.1.0", "bereit", "1.1.0"), r.aus
    kopien = list((anlage.ordner / "sicherungen" / "vor-aktualisierung").glob("*.db"))
    assert len(kopien) == 1 and kopien[0].read_text() == "meine Daten"


@pytest.mark.parametrize("kaputt", ["bau", "sicherung", "start"])
def test_skript_kehrt_bei_fehlern_zurueck(anlage, kaputt):
    anlage.neu()
    r = anlage.lauf(kaputt=kaputt)
    assert (r.code, r.version, r.daten, r.lage["zustand"]) == (1, "1.0.0", "meine Daten", "fehler"), r.aus


def test_skript_laesst_eigene_aenderungen_in_ruhe(anlage):
    anlage.neu()
    (anlage.ordner / ".gitignore").write_text("meins\n")
    r = anlage.lauf()
    assert r.code == 1 and r.version == "1.0.0" and (anlage.ordner / ".gitignore").read_text() == "meins\n"


def test_skript_ruehrt_eine_andere_compose_datei_nicht_an(anlage):
    anlage.neu()
    r = anlage.lauf(compose="/x/compose.pi.yml")
    assert (r.code, r.version, r.lage) == (1, "1.0.0", None), r.aus
    assert anlage.lauf("--einrichten", compose="/x/compose.pi.yml").code == 1


def test_skript_prueft_schreibrechte_vorab(anlage):
    anlage.neu()
    (anlage.ordner / "data" / "radiohub.db").chmod(0o444)
    r = anlage.lauf()
    assert (r.code, r.version) == (1, "1.0.0") and "Schreibrechte" in r.aus


def test_skript_nimmt_auftrag_nur_wenn_er_da_ist(anlage):
    anlage.neu()
    assert anlage.lauf("--auftrag").version == "1.0.0"
    (anlage.ordner / "data" / "aktualisierung").mkdir()
    (anlage.ordner / "data" / "aktualisierung" / "auftrag").touch()
    assert anlage.lauf("--auftrag").version == "1.1.0" and not (anlage.ordner / "data" / "aktualisierung" / "auftrag").exists()
