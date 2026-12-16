"""Hörspiele (RAD-181): Art je Abo, Kapitel je Folge, Filter angefangen, Covervorschläge aus dem Netz."""
import json
import uuid

import httpx

from app.database import db_session
from app.services import coversuche


def _sammlung(client) -> int:
    return client.post("/api/podcasts/sammlung", json={"titel": f"Serie {uuid.uuid4().hex[:6]}"}).json()["id"]


def _weg(abo: int) -> None:
    with db_session() as conn:
        conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (abo,))


def test_art_je_abo(client):
    abo = _sammlung(client)
    try:
        art = lambda: next(a["art"] for a in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if a["id"] == abo)
        assert art() == "podcast"
        assert client.put(f"/api/podcasts/{abo}/art", json={"art": "hoerspiel"}).status_code == 200
        assert art() == "hoerspiel"
        assert client.put(f"/api/podcasts/{abo}/art", json={"art": "musik"}).status_code == 422
        gattung = lambda: next(a["gattung"] for a in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if a["id"] == abo)
        assert gattung() == "hoerspiel"
        assert client.put(f"/api/podcasts/{abo}/art", json={"art": "hoerspiel", "gattung": "hoerbuch"}).status_code == 200
        assert (art(), gattung()) == ("hoerspiel", "hoerbuch")
        assert client.put(f"/api/podcasts/{abo}/art", json={"art": "hoerspiel", "gattung": "roman"}).status_code == 422
        client.put(f"/api/podcasts/{abo}/art", json={"art": "podcast", "gattung": "hoerbuch"})
        assert (art(), gattung()) == ("podcast", "hoerspiel")      # ein Podcast trägt keine Gattung
        client.put(f"/api/podcasts/{abo}/art", json={"art": "hoerspiel"})
        assert client.put(f"/api/podcasts/{abo + 100000}/art", json={"art": "podcast"}).status_code == 404
    finally:
        _weg(abo)


def test_kapitel_und_angefangen(client):
    abo = _sammlung(client)
    try:
        kapitel = [{"start": 0, "titel": "Kapitel 1"}, {"start": 91.7, "titel": "Kapitel 2"}]
        assert client.post(f"/api/podcasts/{abo}/folgen", json=[
            {"titel": "Folge 1", "erschienen": "2019-01-01T00:00:00", "kennung": "f1", "dauer_s": 200, "kapitel": kapitel},
            {"titel": "Folge 2", "erschienen": "2019-01-02T00:00:00", "kennung": "f2"}]).json() == {"neu": 2}
        folgen = client.get(f"/api/podcasts/{abo}/episodes?sort_order=asc").json()["episodes"]
        assert json.loads(folgen[0]["kapitel"]) == kapitel and folgen[1]["kapitel"] == ""
        assert "podcast_title" not in folgen[0]                      # Liste eines Abos wie bisher ohne Angaben des Abos
        client.put(f"/api/podcasts/episodes/{folgen[0]['id']}/position", json={"position_seconds": 120})
        angefangen = client.get(f"/api/podcasts/episodes/all?filter_status=started&podcast_ids={abo}").json()
        assert [f["title"] for f in angefangen["episodes"]] == ["Folge 1"] and angefangen["total"] == 1
        nach_art = lambda art: client.get(f"/api/podcasts/episodes/all?art={art}&podcast_ids={abo}").json()["total"]
        assert (nach_art("podcast"), nach_art("hoerspiel")) == (2, 0)
        client.put(f"/api/podcasts/{abo}/art", json={"art": "hoerspiel"})
        assert (nach_art("podcast"), nach_art("hoerspiel")) == (0, 2)
        client.put(f"/api/podcasts/episodes/{folgen[0]['id']}/played")
        assert client.get(f"/api/podcasts/{abo}/episodes?filter_status=started").json()["total"] == 0
    finally:
        _weg(abo)


async def test_covervorschlaege_aus_beiden_quellen():
    def antwort(request: httpx.Request) -> httpx.Response:
        if request.url.host == "itunes.apple.com":
            if request.url.params["entity"] == "album":
                return httpx.Response(200, json={"results": [
                    {"collectionName": "Jan Tenner 1", "artworkUrl100": "https://is1.mzstatic.com/a/100x100bb.jpg"}]})
            return httpx.Response(500)
        return httpx.Response(200, json={"query": {"pages": {"7": {"index": 1, "title": "Jan Tenner",
                                                                   "original": {"source": "https://upload.wikimedia.org/j.png"}}}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(antwort)) as client:
        funde = await coversuche.vorschlaege(client, "Jan Tenner")
    assert [(v.quelle, v.bild) for v in funde] == [("iTunes", "https://is1.mzstatic.com/a/600x600bb.jpg"),
                                                   ("Wikipedia", "https://upload.wikimedia.org/j.png")]


def test_cover_nur_von_den_bildservern(client):
    assert coversuche.erlaubt("https://is3-ssl.mzstatic.com/x.jpg") and coversuche.erlaubt("https://upload.wikimedia.org/x.png")
    assert not coversuche.erlaubt("http://upload.wikimedia.org/x.png") and not coversuche.erlaubt("https://evilmzstatic.com/x")
    assert not coversuche.erlaubt("https://radio.pi5.lan/x.png") and not coversuche.erlaubt("https://evilupload.wikimedia.org/x")
    abo = _sammlung(client)
    try:
        assert client.post(f"/api/podcasts/{abo}/bild-aus-netz", json={"adresse": "https://192.168.1.1/bild.png"}).status_code == 422
    finally:
        _weg(abo)


def test_cover_vorschau_ueber_die_app(client, monkeypatch):
    """Die Vorschau kommt über die eigene App; fremde Adressen lehnt sie ab, Nicht-Bilder auch."""
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    async def laden(client_, adresse, hoechstens):
        if not coversuche.erlaubt(adresse):
            raise ValueError("nein")
        return png if adresse.endswith(".png") else b"<html>"
    monkeypatch.setattr(coversuche, "laden", laden)
    r = client.get("/api/podcasts/cover-vorschau", params={"adresse": "https://upload.wikimedia.org/a.png"})
    assert r.status_code == 200 and r.content == png and r.headers["content-type"] == "image/png"
    assert client.get("/api/podcasts/cover-vorschau", params={"adresse": "https://upload.wikimedia.org/a.html"}).status_code == 415
    assert client.get("/api/podcasts/cover-vorschau", params={"adresse": "https://radio.pi5.lan/a.png"}).status_code == 422


def test_eigenes_bild_einer_folge(client):
    """Jede Hörspielfolge kann ihr eigenes Cover haben; es geht vor und wird in der Liste angezeigt (eigenes_bild)."""
    png = b"\x89PNG\r\n\x1a\n" + b"\x01" * 40
    abo = _sammlung(client)
    try:
        client.post(f"/api/podcasts/{abo}/folgen", json=[{"titel": "F", "erschienen": "2019-01-01T00:00:00", "kennung": "b1"}])
        folge = client.get(f"/api/podcasts/{abo}/episodes").json()["episodes"][0]
        assert not folge["eigenes_bild"]
        assert client.put(f"/api/podcasts/episodes/{folge['id']}/bild", content=b"nein").status_code == 415
        assert client.put(f"/api/podcasts/episodes/999999999/bild", content=png).status_code == 404
        assert client.put(f"/api/podcasts/episodes/{folge['id']}/bild", content=png).status_code == 200
        assert client.get(f"/api/podcasts/{abo}/episodes").json()["episodes"][0]["eigenes_bild"]
        bild = client.get(f"/api/podcasts/episodes/{folge['id']}/image")
        assert bild.status_code == 200 and bild.content == png
        assert client.delete(f"/api/podcasts/episodes/{folge['id']}/bild").status_code == 200
    finally:
        _weg(abo)


def test_zusatzmaterial(client):
    """Rückseite und Inhaltsangabe einer Folge, Booklet eines Abos; dasselbe Stück zweimal bleibt eines"""
    abo = _sammlung(client)
    try:
        client.post(f"/api/podcasts/{abo}/folgen", json=[{"titel": "F", "erschienen": "2019-01-01T00:00:00", "kennung": "m1"}])
        folge = client.get(f"/api/podcasts/{abo}/episodes").json()["episodes"][0]["id"]
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 64
        a = client.post(f"/api/podcasts/episodes/{folge}/material", content=png, headers={"X-Titel": "R%C3%BCckseite"})
        assert a.status_code == 200 and a.json()["titel"] == "Rückseite" and a.json()["typ"] == "image/png"
        assert client.post(f"/api/podcasts/episodes/{folge}/material", content=png, headers={"X-Titel": "nochmal"}).json()["id"] == a.json()["id"]
        t = client.post(f"/api/podcasts/episodes/{folge}/material", content="Jan landet.".encode(), headers={"X-Titel": "Inhalt"})
        assert t.json()["typ"].startswith("text/plain")
        assert [s["titel"] for s in client.get(f"/api/podcasts/episodes/{folge}/material").json()] == ["Rückseite", "Inhalt"]
        assert client.get(f"/api/podcasts/material/{a.json()['id']}").content == png
        assert client.post(f"/api/podcasts/{abo}/material", content=b"%PDF-1.4 x",
                           headers={"X-Titel": "Booklet", "X-Gruppe": "Folge%2016"}).json()["typ"] == "application/pdf"
        assert [(s["titel"], s["gruppe"]) for s in client.get(f"/api/podcasts/{abo}/material").json()] == [("Booklet", "Folge 16")]
        assert next(a for a in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if a["id"] == abo)["zusatzmaterial"] == 1
        assert client.post(f"/api/podcasts/episodes/{folge}/material", content=b"\xff\xfe\x00", headers={"X-Titel": "x"}).status_code == 415
        assert client.post(f"/api/podcasts/episodes/999999/material", content=png, headers={"X-Titel": "x"}).status_code == 404
        zahl = next(f for f in client.get(f"/api/podcasts/{abo}/episodes").json()["episodes"] if f["id"] == folge)["zusatzmaterial"]
        assert zahl == 2
        assert client.delete(f"/api/podcasts/material/{t.json()['id']}").status_code == 200
        assert client.get(f"/api/podcasts/material/{t.json()['id']}").status_code == 404
    finally:
        _weg(abo)
