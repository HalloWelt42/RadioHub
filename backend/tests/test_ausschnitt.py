"""Ausschnitt einer Folge als Audiodatei (RAD-172): aus der gespeicherten Datei, vom Anbieter (hier ein Server auf dem
eigenen Rechner) und die Grenzen der Schnittstelle. Der Arbeitsordner ist danach leer."""

from __future__ import annotations

import functools
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.config import get_arbeit_dir
from app.database import db_session
from app.services.audio_utils import probe_duration

from conftest import ton


def _folge(audio_url: str, local_path: str | None = None) -> int:
    with db_session() as conn:
        c = conn.cursor()
        c.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, ?)",
                  (f"https://feed.test/{uuid.uuid4().hex}", "Probe"))
        podcast_id = c.lastrowid
        c.execute("""INSERT INTO podcast_episodes (podcast_id, guid, title, audio_url, published_at, is_downloaded, local_path)
                     VALUES (?, ?, ?, ?, ?, ?, ?)""",
                  (podcast_id, uuid.uuid4().hex, "Folge", audio_url, "2026-12-01 06:00:00", 1 if local_path else 0, local_path))
        return c.lastrowid


async def _dauer(inhalt: bytes, tmp_path: Path, endung: str = ".mp3") -> float:
    datei = tmp_path / f"ergebnis{endung}"
    datei.write_bytes(inhalt)
    return await probe_duration(datei)


@pytest.fixture
def anbieter(tmp_path):
    """Kleiner Server auf dem eigenen Rechner, der eine 20 Sekunden lange MP3 ausliefert"""
    ordner = tmp_path / "anbieter"
    ton(ordner / "folge.mp3", sekunden=20)
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=str(ordner)))
    faden = threading.Thread(target=server.serve_forever, daemon=True)
    faden.start()
    yield f"http://127.0.0.1:{server.server_port}/folge.mp3"
    server.shutdown()


async def test_aus_der_gespeicherten_datei(client, speicher, tmp_path):
    pfad = "Podcasts/Probe/2026-12-01 Folge.mp3"
    speicher.dateien[pfad] = ton(tmp_path / "gespeichert.mp3", sekunden=12).read_bytes()
    folge = _folge("https://audio.test/nie-abgerufen.mp3", pfad)
    antwort = client.get(f"/api/podcasts/episodes/{folge}/ausschnitt", params={"ab": 2, "bis": 7})
    assert antwort.status_code == 200, antwort.text
    assert antwort.headers["content-type"] == "audio/mpeg"
    assert int(antwort.headers["content-length"]) == len(antwort.content)
    assert await _dauer(antwort.content, tmp_path) == pytest.approx(5, abs=0.15)
    assert not any(get_arbeit_dir("ausschnitte").iterdir())


async def test_vom_anbieter(client, anbieter, tmp_path):
    folge = _folge(anbieter)
    antwort = client.get(f"/api/podcasts/episodes/{folge}/ausschnitt", params={"ab": 10, "bis": 13.5})
    assert antwort.status_code == 200, antwort.text
    assert await _dauer(antwort.content, tmp_path) == pytest.approx(3.5, abs=0.15)
    assert not any(get_arbeit_dir("ausschnitte").iterdir())


@pytest.mark.parametrize(("ab", "bis", "status"), [(5, 5, 422), (10, 2, 422), (0, 601, 422), (-1, 3, 422)])
def test_grenzen(client, ab, bis, status):
    folge = _folge("https://audio.test/f.mp3")
    assert client.get(f"/api/podcasts/episodes/{folge}/ausschnitt", params={"ab": ab, "bis": bis}).status_code == status


def test_unbekannte_folge_und_fassung(client):
    assert client.get("/api/podcasts/episodes/999999/ausschnitt", params={"ab": 0, "bis": 5}).status_code == 404
    folge = _folge("https://audio.test/f.mp3")
    assert client.get(f"/api/podcasts/episodes/{folge}/ausschnitt", params={"ab": 0, "bis": 5, "fassung": "en"}).status_code == 404


def test_nur_http_und_https(client):
    folge = _folge("file:///etc/passwd")
    antwort = client.get(f"/api/podcasts/episodes/{folge}/ausschnitt", params={"ab": 0, "bis": 5})
    assert antwort.status_code == 502
