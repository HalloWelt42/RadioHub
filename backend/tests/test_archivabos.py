"""Archiv-Abos (RAD-175): Podcasts, deren Server abgeschaltet ist, aus dem Webarchiv. Das Archiv ist immer nachgestellt
(`Archivattrappe` hinter httpx.MockTransport), nie das echte."""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from appkern.auftraege import AuftragFehler

from app.config import get_arbeit_dir
from app.database import db_session
from app.services import archiv, archivfolgen, tondatei
from app.services.archivsicherung import Archivsicherung, Eingabe, archivsicherung
from app.services.podcast import PodcastFehler, podcast_service

MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(range(256)) * 20
ANDERS = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x55" * 3000


class Archivattrappe:
    """Index (CDX) und Abruf (/web/<zeit>id_/<original>) wie bei der Wayback Machine. `stoerungen`: so viele Anfragen
    an den Index scheitern zuerst mit 503; `status_datei`: Antwort für jede Datei (None: die Datei mit Range)."""

    def __init__(self) -> None:
        self.rechner = f"alt-{uuid.uuid4().hex[:8]}.test"
        self.feed_url = f"https://{self.rechner}/rss/feed.xml"
        self.feeds: dict[str, tuple[str, int, bytes]] = {}           # Zeitstempel -> (Original, Länge, Inhalt)
        self.dateien: dict[str, tuple[str, int, bytes]] = {}         # Original -> (Zeitstempel, Länge, Inhalt)
        self.seite = 1000
        self.stoerungen = 0
        self.status_datei: int | None = None
        self.weitere: dict[str, list[tuple[str, int]]] = {}          # Original -> weitere Aufnahmen (Zeitstempel, Länge)
        self.liefert_nicht: set[str] = set()                         # Zeitstempel, deren Speicher gerade 404 liefert
        self.anfragen: list[httpx.Request] = []

    def datei(self, name: str, inhalt: bytes, zeit: str = "20200101000000", laenge: int | None = None,
              schema: str = "https") -> str:
        original = f"{schema}://{self.rechner}/deluge/{name}"
        self.dateien[original] = (zeit, laenge if laenge is not None else len(inhalt), inhalt)
        return original

    def adresse(self, name: str) -> str:
        return f"https://{self.rechner}/deluge/{name}"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anfragen.append(request)
        pfad = request.url.raw_path.decode()
        if request.url.path == "/cdx/search/cdx":
            if self.stoerungen:
                self.stoerungen -= 1
                return httpx.Response(503, text="<html>Temporarily Offline</html>")
            return self._index(request.url.params)
        treffer = re.match(r"/web/(\d+)id_/(.+)$", pfad)
        if not treffer:
            return httpx.Response(404)
        zeit, original = treffer.groups()
        if original == self.feed_url or original.endswith("/rss/feed.xml"):
            return httpx.Response(200, content=self.feeds[zeit][2], headers={"content-type": "text/xml"})
        if original.endswith(".jpg"):
            return httpx.Response(200, content=b"\xff\xd8bild", headers={"content-type": "image/jpeg"})
        if self.status_datei:
            return httpx.Response(self.status_datei)
        if zeit in self.liefert_nicht:
            return httpx.Response(404)
        inhalt = next((d[2] for o, d in self.dateien.items() if archiv.schluessel(o) == archiv.schluessel(original)), None)
        if inhalt is None:
            return httpx.Response(404)
        ab = int(re.match(r"bytes=(\d+)-", request.headers.get("range", "bytes=0-")).group(1))
        if ab >= len(inhalt):
            return httpx.Response(416, headers={"content-range": f"bytes */{len(inhalt)}"})
        return httpx.Response(206, content=inhalt[ab:],
                              headers={"content-range": f"bytes {ab}-{len(inhalt) - 1}/{len(inhalt)}"})

    def _index(self, werte: httpx.QueryParams) -> httpx.Response:
        felder = werte.get("fl", archiv.FELDER).split(",")
        if werte.get("matchType") == "prefix":
            zeilen = [{"original": o, "timestamp": z, "statuscode": "200", "mimetype": "audio/mpeg", "length": str(n)}
                      for o, (z, n, _) in self.dateien.items() if archiv.schluessel(o).startswith(werte["url"])]
        else:
            zeilen = [{"original": o, "timestamp": z, "statuscode": "200", "mimetype": "text/xml", "length": str(n)}
                      for z, (o, n, _) in self.feeds.items() if archiv.schluessel(o) == werte["url"]]
            zeilen += [{"original": o, "timestamp": z, "statuscode": "200", "mimetype": "audio/mpeg", "length": str(n)}
                       for o, (z, n, _) in self.dateien.items() if archiv.schluessel(o) == werte["url"]]
            zeilen += [{"original": o, "timestamp": z, "statuscode": "200", "mimetype": "audio/mpeg", "length": str(n)}
                       for o, liste in self.weitere.items() if archiv.schluessel(o) == werte["url"] for z, n in liste]
        ab = int(werte.get("resumeKey", "0"))
        seite = [[z[f] for f in felder] for z in zeilen[ab:ab + self.seite]]
        weiter = [[], [str(ab + self.seite)]] if ab + self.seite < len(zeilen) else []
        return httpx.Response(200, json=[felder, *seite, *weiter])


def _feed(folgen: list[tuple[str, str, str, int]], titel: str = "Braincast") -> bytes:
    """RSS mit Folgen (guid, Titel, Adresse, length)."""
    items = "".join(f'<item><title>{t}</title><guid>{g}</guid><pubDate>Mon, 0{i + 1} Jan 2018 10:00:00 +0100</pubDate>'
                    f'<enclosure url="{u}" length="{n}" type="audio/mpeg"/></item>' for i, (g, t, u, n) in enumerate(folgen))
    return (f'<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
            f'<title>{titel}</title><itunes:author>Arvid</itunes:author><description>Hirn</description>'
            f'<itunes:image href="https://bilder.test/cover.jpg"/>{items}</channel></rss>').encode()


class Kontext:
    def __init__(self, folge_id: int) -> None:
        self.eingabe = Eingabe(folge_id=folge_id)
        self.zwischenstand: dict = {}
        self.halt = False
        self.schritte: list = []

    async def pruefen(self):
        if self.halt:
            from appkern.auftraege import AuftragAbgebrochen
            raise AuftragAbgebrochen()

    async def fortschritt(self, anteil, schritt="", phase=None):
        self.schritte.append((anteil, schritt, phase))


@pytest.fixture
def attrappe(speicher):
    a = Archivattrappe()
    archiv.vorgeben(archiv.Wayback(transport=httpx.MockTransport(a), erste_pause_s=0))
    archivsicherung.transport = httpx.MockTransport(a)
    podcast_service.client = httpx.AsyncClient(transport=httpx.MockTransport(a), follow_redirects=True)
    yield a
    archiv.vorgeben(None)
    archivsicherung.transport = None
    podcast_service.client = None
    with db_session() as conn:
        conn.execute("DELETE FROM podcast_episodes WHERE podcast_id IN (SELECT id FROM podcast_subscriptions WHERE feed_url = ?)",
                     (a.feed_url,))
        conn.execute("DELETE FROM podcast_subscriptions WHERE feed_url = ?", (a.feed_url,))


def _braincast(a: Archivattrappe) -> dict[str, str]:
    """Drei Aufnahmen des Feeds (die mittlere ist die vollständigste), zwei Folgen im Archiv, eine nicht."""
    eins, zwei = a.datei("eins.mp3", MP3), a.datei("zwei.mp3", ANDERS, schema="http")
    folgen = [("g1", "Braincast 1 - Anfang", a.adresse("eins.mp3"), len(MP3)),
              ("g2", "Braincast 2 - Mitte", a.adresse("zwei.mp3"), len(ANDERS)),
              ("g3", "Braincast 3 - Verloren", a.adresse("drei.mp3"), 999)]
    a.feeds["20140101000000"] = (f"http://{a.rechner}:80/rss/feed.xml", 5000, _feed(folgen[:1]))
    a.feeds["20230711092306"] = (a.feed_url, 90000, _feed(folgen))
    a.feeds["20250101000000"] = (a.feed_url, 800, _feed([]))
    return {"eins": eins, "zwei": zwei}


def _folgen(feed_url: str) -> dict[str, dict]:
    with db_session() as conn:
        return {z["guid"]: dict(z) for z in conn.execute(
            """SELECT pe.*, af.adresse, af.stand, af.groesse, af.versuche, af.naechster_versuch, af.fehler FROM podcast_episodes pe
               JOIN podcast_subscriptions ps ON ps.id = pe.podcast_id LEFT JOIN archiv_folgen af ON af.folge_id = pe.id
               WHERE ps.feed_url = ?""", (feed_url,))}


# ----- Webarchiv -------------------------------------------------------------------------------------------------------

def test_schluessel_behandelt_http_und_https_gleich():
    assert archiv.schluessel("http://Arvid9.hipcast.com:80/deluge/a.mp3") == archiv.schluessel("https://arvid9.hipcast.com/deluge/a.mp3")
    assert archiv.verzeichnis("https://arvid9.hipcast.com/deluge/a.mp3?x=1") == "arvid9.hipcast.com/deluge/"


async def test_wahl_der_feed_aufnahme_nach_groesse_vor_datum():
    a = Archivattrappe()
    a.feeds = {"20140101000000": (a.feed_url, 5000, b""), "20230711092306": (a.feed_url, 90000, b""),
               "20250101000000": (a.feed_url, 800, b"")}
    a.seite, a.stoerungen = 2, 1                 # zwei Seiten und vorher ein 503
    wa = archiv.Wayback(transport=httpx.MockTransport(a), erste_pause_s=0)
    beste = await wa.feed_aufnahme(a.feed_url)
    assert beste.zeitstempel == "20230711092306"
    assert wa.abrufadresse(beste) == f"https://web.archive.org/web/20230711092306id_/{a.feed_url}"
    a.feeds["20240101000000"] = (a.feed_url, 90000, b"")          # gleich lang: die neuere
    assert (await wa.feed_aufnahme(a.feed_url)).zeitstempel == "20240101000000"


async def test_dateien_je_pfad_die_laengste_aufnahme():
    a = Archivattrappe()
    a.datei("a.mp3", b"x", zeit="20200101000000", laenge=10, schema="http")
    a.dateien[f"https://{a.rechner}:443/deluge/a.mp3"] = ("20210101000000", 500, b"y")
    a.datei("b.mp3", b"z")
    wa = archiv.Wayback(transport=httpx.MockTransport(a), erste_pause_s=0)
    gefunden = await wa.dateien([a.adresse("a.mp3"), a.adresse("fehlt.mp3")])
    assert list(gefunden) == [archiv.schluessel(a.adresse("a.mp3"))]
    assert gefunden[archiv.schluessel(a.adresse("a.mp3"))].zeitstempel == "20210101000000"


async def test_archiv_gibt_nach_den_versuchen_auf():
    a = Archivattrappe()
    a.stoerungen = 10
    wa = archiv.Wayback(transport=httpx.MockTransport(a), erste_pause_s=0, versuche=3)
    with pytest.raises(archiv.ArchivFehler) as f:
        await wa.feed_aufnahme(a.feed_url)
    assert f.value.voruebergehend and f.value.status == 503 and len(a.anfragen) == 3


# ----- Anlegen, Umwandeln, Tonquelle -----------------------------------------------------------------------------------

async def test_bestehendes_abo_wird_archiv_abo_und_behaelt_den_hoerstand(attrappe, monkeypatch):
    a = attrappe
    dateien = _braincast(a)
    original = _feed([("g1", "Braincast 1 - Anfang", a.adresse("eins.mp3"), len(MP3))])

    async def lesen(url):
        return podcast_service._feed_zerlegen(original)

    monkeypatch.setattr(podcast_service, "_parse_feed", lesen)
    abo = await podcast_service.subscribe(a.feed_url)
    with db_session() as conn:
        conn.execute("UPDATE podcast_episodes SET resume_position = 777 WHERE podcast_id = ?", (abo["id"],))

    podcast_id, umgewandelt = await podcast_service.archiv_anlegen(a.feed_url)
    assert (podcast_id, umgewandelt) == (abo["id"], True)
    sub = await podcast_service.get_subscription(podcast_id)
    assert sub["archiv"] is True and sub["archiv_sichern"] is False and sub["feed_url"] == a.feed_url
    assert sub["archiv_feed"] == f"https://web.archive.org/web/20230711092306id_/{a.feed_url}"
    folgen = _folgen(a.feed_url)
    assert folgen["g1"]["resume_position"] == 777 and len(folgen) == 3
    assert folgen["g1"]["adresse"] == f"https://web.archive.org/web/20200101000000id_/{dateien['eins']}"
    assert folgen["g2"]["adresse"].endswith(f"id_/{dateien['zwei']}")          # http im Archiv, https im Feed
    assert (folgen["g3"]["adresse"], folgen["g3"]["stand"]) == ("", "verloren")
    assert (folgen["g1"]["stand"], folgen["g1"]["groesse"]) == ("offen", len(MP3))
    assert folgen["g2"]["title"] == "Braincast 2 - Mitte"
    # das Cover kommt aus dem Archiv, zur Zeit der Aufnahme des Feeds
    assert any(r.url.raw_path.decode() == "/web/20230711092306id_/https://bilder.test/cover.jpg" for r in a.anfragen)
    assert podcast_service.get_image_path(podcast_id) is not None


async def test_tonquelle_eine_wahrheit(attrappe, client):
    a = attrappe
    _braincast(a)
    antwort = client.post("/api/podcasts/archiv", json={"feed_url": a.feed_url})
    assert antwort.status_code == 200, antwort.text
    daten = antwort.json()
    assert daten["umgewandelt"] is False and daten["podcast"]["archiv"] is True
    assert {k: daten["archiv"][k] for k in ("gesamt", "im_archiv", "gesichert", "offen", "verloren")} == \
        {"gesamt": 3, "im_archiv": 2, "gesichert": 0, "offen": 2, "verloren": 1}
    folgen = _folgen(a.feed_url)
    eins = await podcast_service.get_episode(folgen["g1"]["id"])
    assert podcast_service.tonquelle(eins) == folgen["g1"]["adresse"]
    with pytest.raises(PodcastFehler) as f:
        podcast_service.tonquelle(await podcast_service.get_episode(folgen["g3"]["id"]))
    assert f.value.status == 404
    weg = client.get(f"/api/podcasts/episodes/{folgen['g3']['id']}/stream")
    assert weg.status_code == 404 and weg.json()["detail"] == "Folge ist nicht im Archiv"
    assert client.get(f"/api/podcasts/episodes/{folgen['g3']['id']}/datei").status_code == 404
    # gewöhnliche Folge: ihre Adresse im Feed
    assert podcast_service.tonquelle({"audio_url": "https://feed.test/a.mp3", "archiv_feed": ""}) == "https://feed.test/a.mp3"


async def test_aktualisieren_fragt_nie_das_original(attrappe, monkeypatch):
    a = attrappe
    _braincast(a)
    podcast_id, _ = await podcast_service.archiv_anlegen(a.feed_url)
    gelesen = []

    async def lesen(url):
        gelesen.append(url)
        return None

    monkeypatch.setattr(podcast_service, "_parse_feed", lesen)
    with db_session() as conn:
        anderes = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'Lebt')",
                               (f"https://lebt.test/{uuid.uuid4().hex}.xml",)).lastrowid
    try:
        ergebnis = await podcast_service.refresh_all()
        assert a.feed_url not in gelesen and ergebnis["archiv"] >= 1
        vorher = len(a.anfragen)
        assert (await podcast_service.refresh_podcast(podcast_id)) == {"success": True, "new_episodes": 0}
        assert a.feed_url not in gelesen
        assert any("/web/20230711092306id_/" in r.url.raw_path.decode() for r in a.anfragen[vorher:])
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (anderes,))


# ----- Sichern ---------------------------------------------------------------------------------------------------------

async def test_sichern_setzt_per_range_fort(attrappe, speicher):
    a = attrappe
    _braincast(a)
    await podcast_service.archiv_anlegen(a.feed_url)
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    teil = get_arbeit_dir("archiv") / f"{folge_id}.mp3.part"
    teil.write_bytes(MP3[:1000])
    sicherung = Archivsicherung()
    sicherung.transport = httpx.MockTransport(a)

    ergebnis = await sicherung._sichern(Kontext(folge_id))

    assert a.anfragen[-1].headers["range"] == "bytes=1000-"
    assert speicher.dateien[ergebnis.pfad] == MP3 and ergebnis.pfad == "Podcasts/Braincast/2018-01-01 Braincast 1 - Anfang.mp3"
    assert not teil.exists()
    g1 = _folgen(a.feed_url)["g1"]
    assert (g1["is_downloaded"], g1["stand"], g1["file_size"]) == (1, "gesichert", len(MP3))


async def test_fehler_heisst_spaeter_mit_wachsender_wartezeit(attrappe):
    a = attrappe
    _braincast(a)
    await podcast_service.archiv_anlegen(a.feed_url)
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    teil = get_arbeit_dir("archiv") / f"{folge_id}.mp3.part"
    teil.write_bytes(MP3[:500])
    a.status_datei = 503
    sicherung = Archivsicherung()
    sicherung.transport = httpx.MockTransport(a)

    abstaende = []
    for _ in range(2):
        vorher = archivfolgen.jetzt()
        with pytest.raises(AuftragFehler, match="nächster Versuch"):
            await sicherung._sichern(Kontext(folge_id))
        g1 = _folgen(a.feed_url)["g1"]
        abstaende.append(round((datetime.fromisoformat(g1["naechster_versuch"]) - vorher).total_seconds()))
    assert g1["stand"] == "spaeter" and g1["versuche"] == 2 and "503" in g1["fehler"]
    # Vorgabe: erste Wartezeit 120 s, dann doppelt (gespeichert auf die Sekunde)
    assert abs(abstaende[0] - 120) <= 1 and abs(abstaende[1] - 240) <= 1
    assert teil.read_bytes() == MP3[:500]                  # das Geladene bleibt für den nächsten Versuch
    teil.unlink()
    # nie länger als die längste Wartezeit
    termin = archivfolgen.spaeter(folge_id, "x", 120, 600)
    assert termin - archivfolgen.jetzt() <= timedelta(seconds=600)


async def test_404_einer_verzeichneten_datei_heisst_spaeter(attrappe):
    """Das Verzeichnis führt die Datei, der Speicher liefert sie gerade nicht (gemessen bei Braincast 16 und 21): später
    wieder, nie verloren."""
    a = attrappe
    _braincast(a)
    await podcast_service.archiv_anlegen(a.feed_url)
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    a.status_datei = 404
    sicherung = Archivsicherung()
    sicherung.transport = httpx.MockTransport(a)
    with pytest.raises(AuftragFehler, match="nächster Versuch"):
        await sicherung._sichern(Kontext(folge_id))
    g1 = _folgen(a.feed_url)["g1"]
    assert g1["stand"] == "spaeter" and "404" in g1["fehler"]


async def test_404_versucht_die_naechste_aufnahme(attrappe):
    """Liefert der Speicher der besten Aufnahme nicht, kommt die Folge gleich mit der nächsten Aufnahme derselben Datei
    wieder dran; sind alle einmal versucht, wartet sie wie sonst."""
    a = attrappe
    _braincast(a)
    original = a.adresse("eins.mp3")
    a.weitere[original] = [("20180101000000", len(MP3))]
    a.liefert_nicht.add("20200101000000")                    # die beste Aufnahme liefert gerade nicht
    await podcast_service.archiv_anlegen(a.feed_url)
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    sicherung = Archivsicherung()
    sicherung.transport = httpx.MockTransport(a)
    with pytest.raises(AuftragFehler, match="anderen Aufnahme"):
        await sicherung._sichern(Kontext(folge_id))
    g1 = _folgen(a.feed_url)["g1"]
    assert g1["stand"] == "offen" and "20180101000000" in g1["adresse"]
    assert not sicherung._stoerung                           # eine fehlende Datei ist keine Störung des Archivs
    ergebnis = await sicherung._sichern(Kontext(folge_id))  # die andere Aufnahme liefert
    assert ergebnis.groesse == len(MP3)


async def test_stoerung_aussitzen_fragt_bis_das_archiv_antwortet(attrappe, monkeypatch):
    a = attrappe
    a.stoerungen = 2
    schlaefe = []

    async def schlafen(s):
        schlaefe.append(s)

    monkeypatch.setattr("app.services.archivsicherung.asyncio.sleep", schlafen)
    gemeldet = []

    async def melden(ereignis, text):
        gemeldet.append(text)

    await Archivsicherung()._stoerung_aussitzen(melden)
    assert schlaefe == [600.0, 1200.0, 2400.0]             # wachsende Abstände bis zur Antwort
    assert len(gemeldet) == 1 and "wieder" in gemeldet[0]


async def test_falsche_groesse_erst_nach_den_versuchen_verloren(attrappe):
    """Was schiefgeht, kommt wieder dran; verloren erst nach archiv_versuche_bis_verloren (Vorgabe 5) Versuchen (RAD-194)."""
    a = attrappe
    _braincast(a)
    a.dateien[a.adresse("eins.mp3")] = ("20200101000000", 10, MP3[:100])     # das Archiv hat nur ein Stück
    await podcast_service.archiv_anlegen(a.feed_url)
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    sicherung = Archivsicherung()
    sicherung.transport = httpx.MockTransport(a)
    with pytest.raises(AuftragFehler, match="nächster Versuch"):
        await sicherung._sichern(Kontext(folge_id))
    assert _folgen(a.feed_url)["g1"]["stand"] == "spaeter"
    with db_session() as conn:
        conn.execute("UPDATE archiv_folgen SET versuche = 4, naechster_versuch = NULL WHERE folge_id = ?", (folge_id,))
    with pytest.raises(AuftragFehler, match="verloren"):
        await sicherung._sichern(Kontext(folge_id))
    g1 = _folgen(a.feed_url)["g1"]
    assert g1["stand"] == "verloren" and "Bytes" in g1["fehler"]
    assert archivfolgen.faellig() is None or archivfolgen.faellig().folge_id != folge_id


class Auftraege:
    """Warteschlange zum Schein: merkt sich, was eingereiht wird; Zustände setzt der Test."""

    def __init__(self) -> None:
        self.gestartet = asyncio.Event()
        self.gestartet.set()
        self.alle: dict[str, SimpleNamespace] = {}
        self.eingereiht: list[int] = []

    async def einreihen(self, art, eingabe, *, titel="", von=""):
        a = SimpleNamespace(id=uuid.uuid4().hex, zustand="wartet", eingabe=eingabe.model_dump(), fortschritt=None, schritt="")
        self.alle[a.id] = a
        self.eingereiht.append(eingabe.folge_id)
        return a

    async def liste(self, *, art=None, zustand=(), grenze=50):
        return SimpleNamespace(eintraege=[a for a in self.alle.values() if a.zustand in zustand])

    async def holen(self, auftrag_id):
        return self.alle[auftrag_id]


async def test_taktgeber_reiht_nur_eine_folge_ein(attrappe):
    a = attrappe
    _braincast(a)
    podcast_id, _ = await podcast_service.archiv_anlegen(a.feed_url)
    assert await podcast_service.archiv_sichern(podcast_id, True)
    folgen = _folgen(a.feed_url)
    takt, warteschlange = Archivsicherung(), Auftraege()
    takt.blick_s = 0.01
    gemeldet = []

    async def melden(ereignis, text):
        gemeldet.append(text)

    durchgang = asyncio.create_task(takt.durchgang(warteschlange, melden))
    await asyncio.sleep(0.05)
    assert warteschlange.eingereiht == [folgen["g1"]["id"]]          # die älteste zuerst, nur eine
    assert not durchgang.done()                                       # er wartet ihr Ende ab
    assert (await takt.laufend(warteschlange, podcast_id)).folge_id == folgen["g1"]["id"]
    next(iter(warteschlange.alle.values())).zustand = "fertig"
    assert await durchgang == 15.0                                   # danach die Pause zwischen Folgen

    # ein offener Auftrag (etwa nach einem Neustart fortgesetzt) wird erst abgewartet, nichts Neues eingereiht
    with db_session() as conn:
        archivfolgen.gesichert(conn, folgen["g1"]["id"])
        conn.execute("UPDATE podcast_episodes SET is_downloaded = 1, local_path = 'x' WHERE id = ?", (folgen["g1"]["id"],))
    offen = await warteschlange.einreihen("archiv_folge_sichern", Eingabe(folge_id=folgen["g2"]["id"]))
    warteschlange.eingereiht.clear()
    durchgang = asyncio.create_task(takt.durchgang(warteschlange, melden))
    await asyncio.sleep(0.05)
    assert warteschlange.eingereiht == []
    offen.zustand = "fehler"
    assert await durchgang == 15.0

    # nach zu vielen Fehlschlägen hintereinander (Vorgabe vier) die lange Pause
    async def scheitern():
        laufend = asyncio.create_task(takt.durchgang(warteschlange, melden))
        await asyncio.sleep(0.05)
        takt._stoerung = stoerung                                     # so endete der Auftrag
        for x in warteschlange.alle.values():
            x.zustand = "fehler" if x.zustand == "wartet" else x.zustand
        return await laufend

    ausgesessen = []

    async def aussitzen(melden):
        ausgesessen.append(True)

    takt._stoerung_aussitzen = aussitzen
    # fehlt nur eine einzelne Datei, zählt das nicht als Störung des Archivs
    stoerung = False
    assert [await scheitern() for _ in range(5)] == [15.0] * 5 and not ausgesessen
    # nach zu vielen Störungen hintereinander (Vorgabe vier) ruht er, bis das Archiv antwortet
    stoerung = True
    assert [await scheitern() for _ in range(4)] == [15.0] * 4
    assert ausgesessen == [True] and len(gemeldet) == 1 and "Störung" in gemeldet[0]

    # ausgeschaltet: nichts mehr fällig
    await podcast_service.archiv_sichern(podcast_id, False)
    assert await takt.durchgang(warteschlange, melden) is None


# ----- Vorhandene Datei übernehmen -------------------------------------------------------------------------------------

async def test_datei_uebernehmen(attrappe, client, speicher):
    a = attrappe
    _braincast(a)
    client.post("/api/podcasts/archiv", json={"feed_url": a.feed_url})
    folge_id = _folgen(a.feed_url)["g1"]["id"]
    weg = f"/api/podcasts/episodes/{folge_id}/datei-uebernehmen"

    assert client.post(weg, content=b"<html>Fehler</html>" + b" " * (len(MP3) - 19),
                       headers={"X-Dateiname": "Braincast%201.mp3"}).status_code == 422          # Kopf passt nicht
    assert client.post(weg, content=MP3[:-1], headers={"X-Dateiname": "a.mp3"}).status_code == 422   # Größe passt nicht
    antwort = client.post(weg, content=MP3, headers={"X-Dateiname": "Braincast%201.mp3"})
    assert antwort.status_code == 200, antwort.text
    pfad = antwort.json()["pfad"]
    assert speicher.dateien[pfad] == MP3 and antwort.json()["groesse"] == len(MP3)
    g1 = _folgen(a.feed_url)["g1"]
    assert (g1["is_downloaded"], g1["local_path"], g1["stand"]) == (1, pfad, "gesichert")
    assert client.post(weg, content=MP3, headers={"X-Dateiname": "a.mp3"}).status_code == 409
    assert client.post("/api/podcasts/episodes/999999/datei-uebernehmen", content=MP3).status_code == 404

    # gelöscht ist sie wieder offen (das Sichern holt sie wieder, solange es an ist)
    assert client.delete(f"/api/podcasts/episodes/{folge_id}/download").status_code == 200
    assert _folgen(a.feed_url)["g1"]["stand"] == "offen"


def test_sichern_schalten_und_stand(attrappe, client, monkeypatch):
    a = attrappe
    _braincast(a)
    geweckt = []
    monkeypatch.setattr(archivsicherung, "wecken", lambda: geweckt.append(True))
    podcast_id = client.post("/api/podcasts/archiv", json={"feed_url": a.feed_url}).json()["podcast"]["id"]
    try:
        stand = client.put(f"/api/podcasts/{podcast_id}/archiv-sichern", json={"an": True}).json()
        assert stand["sichern"] is True and geweckt == [True] and stand["laufend"] is None
        abo = next(s for s in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if s["id"] == podcast_id)
        assert abo["archiv"] is True and abo["archiv_sichern"] is True
        assert client.get(f"/api/podcasts/{podcast_id}/archiv").json()["offen"] == 2
    finally:
        assert client.put(f"/api/podcasts/{podcast_id}/archiv-sichern", json={"an": False}).json()["sichern"] is False
    with db_session() as conn:
        gewoehnlich = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'x')",
                                   (f"https://feed.test/{uuid.uuid4().hex}",)).lastrowid
    sammlung = podcast_service.sammlung_anlegen("Eigene")
    try:
        # ein gewöhnliches Abo lässt sich seit RAD-194 auch sichern, mit eigener Pause; eine eigene Sammlung nicht
        stand = client.put(f"/api/podcasts/{gewoehnlich}/archiv-sichern", json={"an": True, "pause_s": 240}).json()
        assert stand["sichern"] is True and stand["sichern_pause_s"] == 240 and stand["archiv_feed"] == ""
        stand = client.put(f"/api/podcasts/{gewoehnlich}/archiv-sichern", json={"an": False}).json()
        assert stand["sichern"] is False and stand["sichern_pause_s"] == 240              # die Pause bleibt
        assert client.get(f"/api/podcasts/{gewoehnlich}/archiv").status_code == 200
        assert client.put(f"/api/podcasts/{sammlung}/archiv-sichern", json={"an": True}).status_code == 404
        assert client.put("/api/podcasts/999999/archiv-sichern", json={"an": True}).status_code == 404
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id IN (?, ?)", (gewoehnlich, sammlung))


def test_eigenes_cover_geht_vor_und_laesst_sich_entfernen(client):
    """RAD-175: das eigene Cover gilt statt dem aus dem Feed, ändert sich unter derselben Adresse (ETag) und bleibt beim
    Entfernen nur das aus dem Feed."""
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    with db_session() as conn:
        abo = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'x')",
                           (f"https://feed.test/{uuid.uuid4().hex}",)).lastrowid
    try:
        assert client.put(f"/api/podcasts/{abo}/bild", content=b"kein bild").status_code == 415
        assert client.put(f"/api/podcasts/{abo + 100000}/bild", content=png).status_code == 404
        assert client.put(f"/api/podcasts/{abo}/bild", content=png).json() == {"typ": "image/png", "groesse": len(png)}
        bild = client.get(f"/api/podcasts/{abo}/image")
        assert bild.status_code == 200 and bild.content == png and bild.headers["content-type"] == "image/png"
        assert client.get(f"/api/podcasts/{abo}/image", headers={"If-None-Match": bild.headers["etag"]}).status_code == 304
        assert podcast_service._mit_bildangabe({"id": abo})["hat_bild"] is True
        assert client.delete(f"/api/podcasts/{abo}/bild").status_code == 200
        assert client.get(f"/api/podcasts/{abo}/image").status_code == 404     # kein Feed-Cover: wieder keins
        assert client.delete(f"/api/podcasts/{abo}/bild").status_code == 404
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (abo,))


def test_folgen_nachtragen_die_der_feed_nicht_mehr_fuehrt(client):
    """RAD-176: Folgen aus einer anderen Quelle nachtragen; doppelte (gleiche Kennung) bleiben, Archiv-Abos nie."""
    with db_session() as conn:
        abo = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'x')",
                           (f"https://feed.test/{uuid.uuid4().hex}",)).lastrowid
        archivabo = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title, archiv_feed) VALUES (?, 'y', ?)",
                                 (f"https://feed.test/{uuid.uuid4().hex}", "https://web.archive.org/x")).lastrowid
    folge = {"titel": "Folge 1 - Beruf Physiker", "erschienen": "2008-09-03T00:00:00", "ton": "https://cdn.test/1.mp3",
             "beschreibung": "Nachrichten"}
    try:
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[folge]).json() == {"neu": 1}
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[folge]).json() == {"neu": 0}
        with db_session() as conn:
            z = conn.execute("SELECT guid, title, published_at FROM podcast_episodes WHERE podcast_id = ?", (abo,)).fetchone()
        assert dict(z) == {"guid": "https://cdn.test/1.mp3", "title": folge["titel"], "published_at": "2008-09-03T00:00:00"}
        assert client.post(f"/api/podcasts/{archivabo}/folgen", json=[folge]).status_code == 409
        assert client.post(f"/api/podcasts/{abo + 100000}/folgen", json=[folge]).status_code == 404
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[{**folge, "ton": "datei.mp3"}]).status_code == 422
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_episodes WHERE podcast_id IN (?, ?)", (abo, archivabo))
            conn.execute("DELETE FROM podcast_subscriptions WHERE id IN (?, ?)", (abo, archivabo))


def test_eigene_sammlung_ohne_feed(client):
    """RAD-176: eine eigene Sammlung hat keinen Feed, das Aktualisieren ruft nichts ab; Folgen ohne Tonadresse brauchen
    eine Kennung (auch in gewöhnlichen Abos, etwa eine lange Fassung, die es nur als eigene Datei gibt)."""
    abo = client.post("/api/podcasts/sammlung", json={"titel": "Mitschnitte", "autor": "Sender"}).json()["id"]
    try:
        folge = {"titel": "Sendung vom 17.08.2009", "erschienen": "2009-08-17T22:00:00", "kennung": "bm_090817"}
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[folge]).json() == {"neu": 1}
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[{**folge, "kennung": ""}]).status_code == 422
        assert client.post(f"/api/podcasts/{abo}/refresh").json()["new_episodes"] == 0
        with db_session() as conn:
            anderes = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'x')",
                                   (f"https://feed.test/{uuid.uuid4().hex}",)).lastrowid
        assert client.post(f"/api/podcasts/{anderes}/folgen", json=[folge]).json() == {"neu": 1}   # etwa eine lange Fassung
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_episodes WHERE podcast_id IN (SELECT id FROM podcast_subscriptions "
                         "WHERE id = ? OR title = 'x')", (abo,))
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ? OR title = 'x'", (abo,))


async def test_kennung_mit_http_statt_https_ist_dieselbe_folge(attrappe, monkeypatch):
    """Ältere Aufnahmen im Archiv führen die Kennungen oft mit http, das Abo mit https: keine doppelten Folgen."""
    a = attrappe
    _braincast(a)
    neu = _feed([("https://beispiel.test/g1", "Braincast 1 - Anfang", a.adresse("eins.mp3"), len(MP3))])

    async def lesen(url, bekannt=frozenset()):
        return podcast_service._feed_zerlegen(neu)

    monkeypatch.setattr(podcast_service, "_parse_feed", lesen)
    abo = await podcast_service.subscribe(a.feed_url)
    with db_session() as conn:
        conn.execute("UPDATE podcast_episodes SET guid = 'http://beispiel.test/g1' WHERE podcast_id = ? AND guid = ?",
                     (abo["id"], "https://beispiel.test/g1"))
    with db_session() as conn:
        c = conn.cursor()
        eintrag = {"guid": "https://beispiel.test/g1", "title": "x", "description": "", "audio_url": "", "duration": 0,
                   "published_at": None}
        assert podcast_service._folge_einfuegen(c, abo["id"], eintrag) is False
        assert podcast_service._folge_einfuegen(c, abo["id"], {**eintrag, "guid": "https://beispiel.test/g9"}) is True
        assert c.execute("SELECT COUNT(*) FROM podcast_episodes WHERE podcast_id = ?", (abo["id"],)).fetchone()[0] == 2


# ----- Gewöhnliche Abos schonend sichern (RAD-194) --------------------------------------------------------------------

def _ffmpeg_mp3(ordner) -> bytes:
    """Eine Sekunde echter MP3-Ton (braucht ffmpeg)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg fehlt")
    ziel = ordner / "ton.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a",
                    "libmp3lame", "-b:a", "64k", str(ziel)], check=True)
    return ziel.read_bytes()


def test_aufbereiten_holt_den_ton_statt_zu_verwerfen(tmp_path):
    mp3 = _ffmpeg_mp3(tmp_path)
    # passt: bleibt, wie sie ist
    gut = tmp_path / "gut.part"
    gut.write_bytes(mp3)
    assert tondatei.aufbereiten(gut, ".mp3") == (gut, ".mp3")
    # Ogg unter .mp3: die Art am Kopf gilt
    ogg = tmp_path / "ogg.part"
    ogg.write_bytes(b"OggS" + b"\x00" * 400)
    assert tondatei.aufbereiten(ogg, ".mp3") == (ogg, ".ogg")
    # Füllbytes vor dem MP3-Ton: ohne Neukodierung herausgeholt
    fuell = tmp_path / "fuell.part"
    fuell.write_bytes(b"\x00" * 3000 + mp3)
    ton = tondatei.aufbereiten(fuell, ".mp3")
    assert ton.endung == ".mp3" and ton.datei != fuell and tondatei.art(ton.datei.read_bytes()[:16]) == "mpeg"
    # MP3 in einer WAV-Hülle
    huelle = tmp_path / "huelle.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(gut), "-c", "copy", "-f", "wav", str(huelle)], check=True)
    ton = tondatei.aufbereiten(huelle, ".mp3")
    assert ton.endung == ".mp3" and ton.datei != huelle and tondatei.art(ton.datei.read_bytes()[:16]) == "mpeg"
    # kein Ton: untauglich
    seite = tmp_path / "seite.part"
    seite.write_bytes(b"<html>Nicht gefunden</html>" * 20)
    with pytest.raises(tondatei.Untauglich):
        tondatei.aufbereiten(seite, ".mp3")
    with pytest.raises(tondatei.Untauglich, match="Größe"):
        tondatei.aufbereiten(gut, ".mp3", erwartet=len(mp3) + 1)


@pytest.fixture
def portal(speicher, tmp_path):
    """Ein gewöhnliches Abo eines Portals mit drei Folgen: echtes MP3, Ogg unter .mp3, eine Fehlerseite."""
    rechner = f"portal-{uuid.uuid4().hex[:8]}.test"
    mp3 = _ffmpeg_mp3(tmp_path)
    inhalte = {"/a.mp3": mp3, "/b.mp3": b"OggS" + b"\x01" * 500, "/c.mp3": b"<html>Wartung</html>" * 10}

    def antworten(request: httpx.Request) -> httpx.Response:
        inhalt = inhalte.get(request.url.path)
        return httpx.Response(200, content=inhalt) if inhalt is not None else httpx.Response(404)

    with db_session() as conn:
        pid = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, 'Portal')",
                           (f"https://{rechner}/archiv.php",)).lastrowid
        ids = {}
        for tag, name in ((1, "a"), (2, "b"), (3, "c")):
            ids[name] = conn.execute("""INSERT INTO podcast_episodes (podcast_id, guid, title, audio_url, published_at)
                VALUES (?, ?, ?, ?, ?)""", (pid, f"https://{rechner}/{name}", f"Beitrag {name}",
                                            f"https://{rechner}/{name}.mp3", f"2005-01-0{tag}T10:00:00")).lastrowid
    yield SimpleNamespace(id=pid, folgen=ids, transport=httpx.MockTransport(antworten), mp3=mp3)
    with db_session() as conn:
        conn.execute("DELETE FROM podcast_episodes WHERE podcast_id = ?", (pid,))
        conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (pid,))


def _stand(folge_id: int) -> dict:
    with db_session() as conn:
        return dict(conn.execute("SELECT * FROM archiv_folgen WHERE folge_id = ?", (folge_id,)).fetchone())


async def test_gewoehnliches_abo_schonend_sichern(portal, speicher):
    assert await podcast_service.archiv_sichern(portal.id, True, 240)
    assert {_stand(f)["stand"] for f in portal.folgen.values()} == {"offen"}
    assert archivfolgen.pause_nach(portal.folgen["a"]) == 240
    sicherung = Archivsicherung()
    sicherung.transport = portal.transport

    eins = await sicherung._sichern(Kontext(portal.folgen["a"]))
    assert speicher.dateien[eins.pfad] == portal.mp3 and _stand(portal.folgen["a"])["stand"] == "gesichert"
    zwei = await sicherung._sichern(Kontext(portal.folgen["b"]))
    assert zwei.pfad.endswith(".ogg")                                        # die Art am Kopf gilt
    # eine Fehlerseite statt Ton: wieder dran, nicht gleich verloren
    with pytest.raises(AuftragFehler, match="nächster Versuch"):
        await sicherung._sichern(Kontext(portal.folgen["c"]))
    assert _stand(portal.folgen["c"])["stand"] == "spaeter"

    # der Taktgeber pausiert nach jeder Folge so lange, wie das Abo es will
    with db_session() as conn:
        conn.execute("UPDATE archiv_folgen SET stand = 'offen', naechster_versuch = NULL WHERE folge_id = ?",
                     (portal.folgen["c"],))
    takt, warteschlange = Archivsicherung(), Auftraege()
    takt.blick_s = 0.01

    async def melden(ereignis, text):
        pass

    durchgang = asyncio.create_task(takt.durchgang(warteschlange, melden))
    await asyncio.sleep(0.05)
    assert warteschlange.eingereiht == [portal.folgen["c"]]
    next(iter(warteschlange.alle.values())).zustand = "fertig"
    assert await durchgang == 240.0
    await podcast_service.archiv_sichern(portal.id, False)


async def test_neue_folgen_kommen_dazu_und_nur_sie_werden_gespeichert(portal, monkeypatch):
    """Neue speichern lädt nur, was der Abruf neu brachte, nie den ganzen Bestand (RAD-194)."""
    await podcast_service.archiv_sichern(portal.id, True)
    with db_session() as conn:
        bis = conn.execute("SELECT MAX(id) FROM podcast_episodes").fetchone()[0]
        neu = conn.execute("""INSERT INTO podcast_episodes (podcast_id, guid, title, audio_url, published_at)
            VALUES (?, 'neu', 'Neu', 'https://x.test/neu.mp3', '2026-12-17T10:00:00')""", (portal.id,)).lastrowid
        assert archivfolgen.feedfolgen_eintragen(conn, portal.id) == 1      # nur die neue bekommt eine Zeile
    geladen = []

    async def laden(ids):
        geladen.extend(ids)

    monkeypatch.setattr(podcast_service, "download_episodes_batch", laden)
    await podcast_service._auto_download_new(portal.id, bis)
    assert geladen == [neu]
    await podcast_service.archiv_sichern(portal.id, False)
