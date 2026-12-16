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


# ----- freie-radios.net (RAD-177)

def _karte(kennung: int, titel: str, datum: str = "01.02.2005", klasse: str = "btitel") -> str:
    return (f'<div class="card mx-2 my-2">\n  <div class="card-body">\n  <span class="date">{datum}</span>\n'
            f'  <h5 class="card-title {klasse}"><a href=\'/{kennung}\' class=\'stretched-link\'>{titel}</a></h5>\n'
            f'    <p class="card-text">\n    <img src=\'/logo.png\' class=\'logo\' alt=\'Radio Dreyeckland\'>\n'
            f'    Kurztext zu {titel}\n    </p>\n  </div>\n    <div class="card-footer">\n      <span class="left">\n'
            f'      <b>\n\t   RDL</b><br />\n\t   Anna Autor   \n\t   </span>\n      <span class="right">\n'
            f'      <b>56:11&nbsp;min</b><br />\n      \n      </span>\n    </div>\n</div>\n')


def _liste(kennungen: range) -> str:
    return "<html>" + "".join(_karte(k, f"Beitrag {k}") for k in kennungen) + "</html>"


def test_portal_beitraege_zerlegen():
    seite = _karte(9, "Ohne Datum", "00.00.0000") + _karte(8, "Intern &amp; mehr", klasse="btitel_restricted") + \
        _karte(7, "Ohne Ton", "01.01.1977", "btitel_unknown") + _karte(6, "Offen", "23.05.2001")
    b = seitenquellen.frn_beitraege(seite)
    assert [x.kennung for x in b] == [9, 8, 7, 6]
    assert [x.ton for x in b] == ["offen", "intern", "fehlt", "offen"]
    assert b[1].titel == "Intern & mehr" and b[0].radio == "Radio Dreyeckland" and b[0].autor == "RDL, Anna Autor"
    assert b[0].dauer_s == 56 * 60 + 11 and b[0].text == "Kurztext zu Ohne Datum"
    f = seitenquellen.frn_folgen(b)
    assert f[0]["published_at"] == "2005-02-01T00:00:00"          # Datum des nächsten älteren Nachbarn mit Datum
    assert f[2]["published_at"] == "2001-05-23T00:00:00"          # 01.01.1977 ist ein Platzhalter
    assert f[0]["guid"] == "https://www.freie-radios.net/9"
    assert f[0]["audio_url"] == "https://www.freie-radios.net/portal/download.php?id=9"
    assert f[1]["audio_url"] == "" and "Nur für Radios" in f[1]["description"]
    assert f[2]["audio_url"] == "" and "keine Tondatei" in f[2]["description"]
    assert seitenquellen.quelle_fuer("https://www.freie-radios.net/portal/archiv.php") is not None


async def test_portal_liest_schrittweise():
    """Je Abruf höchstens `seiten` Seiten: erst Neues, dann ab dem Ende des Bestands weiter."""
    gesamt = 1000
    abrufe = []

    def antwort(request: httpx.Request) -> httpx.Response:
        ab = int(request.url.params["dl"])
        abrufe.append(ab)
        oben = gesamt - ab
        return httpx.Response(200, text=_liste(range(oben, max(0, oben - 100), -1)))

    client = httpx.AsyncClient(transport=httpx.MockTransport(antwort))
    quelle = seitenquellen.FreieRadiosPortal()
    erst = await quelle.lesen(client, seitenquellen.FRN_ARCHIV, lambda _: None, frozenset(), 5)
    assert abrufe == [0] and len(erst["episodes"]) == 100        # beim Abonnieren nur eine Seite
    bekannt = frozenset(f["guid"] for f in erst["episodes"])
    abrufe.clear()
    zweit = await quelle.lesen(client, seitenquellen.FRN_ARCHIV, lambda _: None, bekannt, 3)
    assert abrufe == [0, 100, 200]                                 # oben nichts Neues, dann weiter unten
    bekannt |= {f["guid"] for f in zweit["episodes"]}
    assert len(bekannt) == 300
    abrufe.clear()
    gesamt = 1050                                                   # 50 neue Beiträge oben
    weiter = await quelle.lesen(client, seitenquellen.FRN_ARCHIV, lambda _: None, bekannt, 3)
    assert abrufe == [0, 100, 330]                                 # 300 bekannt + 50 neu - 20 Überlappung
    neu = {f["guid"] for f in weiter["episodes"]} - bekannt
    # das Neue oben (1001 bis 1050) und unten weiter, wo der Bestand endet (700 bis 621)
    assert neu == {f"https://www.freie-radios.net/{k}" for k in [*range(1001, 1051), *range(621, 701)]}


async def test_portal_behaelt_gelesenes_wenn_eine_seite_scheitert():
    def antwort(request: httpx.Request) -> httpx.Response:
        ab = int(request.url.params["dl"])
        if ab >= 100:
            raise httpx.ReadTimeout("zu langsam")
        return httpx.Response(200, text=_liste(range(1000 - ab, 900 - ab, -1)))

    client = httpx.AsyncClient(transport=httpx.MockTransport(antwort))
    bekannt = frozenset({"https://www.freie-radios.net/1"})
    teil = await seitenquellen.FreieRadiosPortal().lesen(client, seitenquellen.FRN_ARCHIV, lambda _: None, bekannt, 5)
    assert len(teil["episodes"]) == 100
