"""Seitenquellen (RAD-176): CC2 aus Seite und Dateiverzeichnis, eingehängt ins Abonnieren."""
from __future__ import annotations

from pathlib import Path

import httpx

from app.database import db_session
from app.services import seitenquellen
from app.services.podcast import podcast_service

DATEN = Path(__file__).parent / "daten"
SEITE = (DATEN / "cc2_seite.html").read_text()
VERZEICHNIS = (DATEN / "cc2_verzeichnis.html").read_text()
FEED = b"""<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
<title>CC2tv-Audio mit Wolfgang Rudolph</title><description>CC2tv</description><itunes:author>Wolfgang Rudolph</itunes:author>
<itunes:image href="https://www.cc2.tv/cc2tv_audio.jpg"/></channel></rss>"""


def _nach_nummer() -> dict[str, seitenquellen.SeitenFolge]:
    return {f.nummer: f for f in seitenquellen.cc2_folgen(SEITE, VERZEICHNIS)}


def test_welche_folgen_es_gibt_sagt_das_verzeichnis():
    folgen = _nach_nummer()
    # 8 und 431 stehen nicht (eigen) auf der Seite, 695 ist dort falsch verlinkt; Teile (500a) und -low zählen nicht
    assert set(folgen) == {"0", "7", "8", "9", "416", "430", "431", "432", "550", "695", "711"}
    assert folgen["695"].ton.endswith("/CC-Zwei-695.mp3")
    assert folgen["550"].ton.endswith("/CC-Zwei-550.mp3")       # beide Namen vorhanden: CC-Zwei vor CC2


def test_datum_und_titel_von_der_seite():
    folgen = _nach_nummer()
    assert folgen["416"].datum == "2014-04-14T00:00:00"        # die Wiederholung im Januar 2026 zählt nicht
    assert folgen["711"].als_folge()["title"].startswith("Folge 711 - Wenn Maschinen Mathematik machen")
    assert folgen["0"].datum == "2006-07-24T00:00:00"
    # ohne Eintrag zwischen den Nachbarn, nicht am Tag des späteren Hochladens
    assert folgen["8"].datum == "2006-09-14T12:00:00" and folgen["8"].als_folge()["title"] == "Folge 8"
    assert folgen["431"].datum == "2014-07-28T00:00:00"


def test_nur_die_eigene_seite_passt():
    assert seitenquellen.quelle_fuer("https://cc2.tv/daten/20161213180453.php") is not None
    assert seitenquellen.quelle_fuer("http://cc2.tv/daten/20161213180453.php/") is not None
    assert seitenquellen.quelle_fuer("https://cc2.tv/feed.xml") is None


async def test_abonnieren_liest_die_seite(monkeypatch):
    def antwort(request: httpx.Request) -> httpx.Response:
        teile = {seitenquellen.CC2_SEITE: SEITE.encode(), seitenquellen.CC2_DATEIEN: VERZEICHNIS.encode(),
                 seitenquellen.CC2_FEED: FEED}
        inhalt = teile.get(str(request.url))
        return httpx.Response(200, content=inhalt) if inhalt is not None else httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(antwort))

    async def eigener_client():
        return client

    monkeypatch.setattr(podcast_service, "_get_client", eigener_client)
    monkeypatch.setattr(podcast_service, "download_image", lambda *a, **k: _nichts())
    ergebnis = await podcast_service.subscribe(seitenquellen.CC2_SEITE)
    try:
        assert ergebnis["title"] == "CC2tv-Audio mit Wolfgang Rudolph"
        with db_session() as conn:
            folgen = conn.execute("SELECT title, audio_url, published_at FROM podcast_episodes WHERE podcast_id = ?"
                                  " ORDER BY published_at", (ergebnis["id"],)).fetchall()
        assert len(folgen) == 11 and folgen[0]["title"].startswith("Folge 0 - Triple Play")
        assert folgen[-1]["audio_url"] == seitenquellen.CC2_DATEIEN + "CC-Zwei-711.mp3"
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (ergebnis["id"],))


async def _nichts():
    return None
