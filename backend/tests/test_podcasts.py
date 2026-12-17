"""Podcast-Folgen: Download landet in der Ablage unter Podcasts/<Abo>/, Wiedergabe von dort, Löschen in den
Papierkorb."""

from __future__ import annotations

import uuid

import httpx

from app.config import get_arbeit_dir
from app.database import db_session
from app.services.podcast import podcast_service


def _folge(abo: str, titel: str) -> int:
    with db_session() as conn:
        c = conn.cursor()
        c.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, ?)",
                  (f"https://feed.test/{uuid.uuid4().hex}", abo))
        podcast_id = c.lastrowid
        c.execute("""INSERT INTO podcast_episodes (podcast_id, guid, title, audio_url, published_at)
                     VALUES (?, ?, ?, ?, ?)""",
                  (podcast_id, uuid.uuid4().hex, titel, "https://audio.test/folge.mp3?token=1", "2026-10-01 06:00:00"))
        return c.lastrowid


#: Kopf einer MP3-Datei; ohne ihn legt der Download nichts ab (RAD-194)
ID3 = b"ID3\x04\x00\x00\x00\x00\x00\x00"


def _quelle(inhalt: bytes):
    def antwort(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "audio.test"
        return httpx.Response(200, content=inhalt)
    podcast_service.client = httpx.AsyncClient(transport=httpx.MockTransport(antwort))


async def test_download_landet_in_der_ablage(client, speicher):
    inhalt = ID3 + bytes(range(256)) * 40
    _quelle(inhalt)
    episode_id = _folge("Zeitfragen: Wissen", "Folge 1: Anfang?")
    ergebnis = await podcast_service.download_episode(episode_id)
    assert ergebnis["success"], ergebnis
    pfad = "Podcasts/Zeitfragen Wissen/2026-10-01 Folge 1 Anfang.mp3"
    assert ergebnis["path"] == pfad and speicher.dateien[pfad] == inhalt
    assert not any(get_arbeit_dir("downloads").iterdir())
    episode = await podcast_service.get_episode(episode_id)
    assert episode["is_downloaded"] == 1 and episode["local_path"] == pfad and episode["file_size"] == len(inhalt)

    wieder = await podcast_service.download_episode(episode_id)
    assert wieder.get("already_downloaded") is True

    teil = client.get(f"/api/podcasts/episodes/{episode_id}/play", headers={"Range": "bytes=0-9"})
    assert teil.status_code == 206 and teil.content == inhalt[:10]

    assert client.delete(f"/api/podcasts/episodes/{episode_id}/download").status_code == 200
    assert pfad in speicher.papierkorb
    assert (await podcast_service.get_episode(episode_id))["is_downloaded"] == 0


async def test_gleicher_name_bekommt_einen_zaehler(speicher):
    _quelle(ID3 + b"a" * 100)
    erste = await podcast_service.download_episode(_folge("Doppelt", "Gleich"))
    zweite_id = _folge("Doppelt", "Gleich")
    zweite = await podcast_service.download_episode(zweite_id)
    assert erste["path"] == "Podcasts/Doppelt/2026-10-01 Gleich.mp3"
    assert zweite["path"] == "Podcasts/Doppelt/2026-10-01 Gleich (2).mp3"


async def test_gehoerte_downloads_loeschen(speicher):
    _quelle(ID3 + b"b" * 100)
    episode_id = _folge("Gehört", "Schon gehört")
    pfad = (await podcast_service.download_episode(episode_id))["path"]
    await podcast_service.mark_played(episode_id)
    with db_session() as conn:
        podcast_id = conn.execute("SELECT podcast_id FROM podcast_episodes WHERE id = ?", (episode_id,)).fetchone()[0]
    assert await podcast_service.delete_played_downloads(podcast_id) == 1
    assert pfad in speicher.papierkorb


async def test_gehoert_laesst_die_stelle_stehen(speicher):
    """RAD-162: gehört ist ein Merkzeichen; die Stelle bleibt, man hört dort weiter (einzeln und für ein ganzes Abo)."""
    episode_id = _folge("Stelle", "Halb gehört")
    await podcast_service.update_episode_position(episode_id, 1800)
    await podcast_service.mark_played(episode_id)
    with db_session() as conn:
        gehoert, stelle, podcast_id = conn.execute("SELECT is_played, resume_position, podcast_id FROM podcast_episodes WHERE id = ?",
                                                   (episode_id,)).fetchone()
    assert (gehoert, stelle) == (1, 1800)
    await podcast_service.mark_unplayed(episode_id)
    await podcast_service.mark_all_played(podcast_id)
    with db_session() as conn:
        assert conn.execute("SELECT resume_position FROM podcast_episodes WHERE id = ?", (episode_id,)).fetchone()[0] == 1800


async def test_erneutes_abonnieren_behaelt_folgen(monkeypatch):
    """RAD-2: erneutes Abonnieren frischt nur die Angaben des Feeds auf und behält Folgen mit Hörstand."""
    feed_url = "https://example.invalid/rad2-" + uuid.uuid4().hex + ".xml"
    feed = {"title": "Probe", "author": "A", "description": "", "image_url": "", "categories": [],
            "episodes": [{"guid": "f1", "title": "Folge 1", "description": "", "audio_url": "https://example.invalid/1.mp3"}]}

    async def lesen(url, bekannt=frozenset()):
        return feed

    monkeypatch.setattr(podcast_service, "_parse_feed", lesen)
    erst = await podcast_service.subscribe(feed_url)
    with db_session() as conn:
        conn.execute("UPDATE podcast_episodes SET resume_position = 123 WHERE podcast_id = ?", (erst["id"],))

    feed["title"] = "Probe neu"
    wieder = await podcast_service.subscribe(feed_url)
    try:
        assert wieder["id"] == erst["id"]
        with db_session() as conn:
            titel = conn.execute("SELECT title FROM podcast_subscriptions WHERE id = ?", (erst["id"],)).fetchone()[0]
            stand = conn.execute("SELECT resume_position FROM podcast_episodes WHERE podcast_id = ?",
                                 (erst["id"],)).fetchone()[0]
        assert titel == "Probe neu"
        assert stand == 123
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (erst["id"],))


def test_abonnieren_liefert_das_abo_mit_zahlen(client, monkeypatch):
    """RAD-107: nach dem Abonnieren nennt die Antwort die Folgen gleich (vorher stand dort 0 Folgen)."""
    feed_url = "https://example.invalid/rad107-" + uuid.uuid4().hex + ".xml"
    feed = {"title": "Zahlen", "author": "A", "description": "", "image_url": "", "categories": [],
            "episodes": [{"guid": f"f{n}", "title": f"Folge {n}", "description": "", "audio_url": f"https://example.invalid/{n}.mp3"}
                         for n in range(3)]}

    async def lesen(url, bekannt=frozenset()):
        return feed

    monkeypatch.setattr(podcast_service, "_parse_feed", lesen)
    abo = client.post("/api/podcasts/subscribe", json={"feed_url": feed_url}).json()["podcast"]
    try:
        assert (abo["title"], abo["feed_url"], abo["episode_count"], abo["unplayed_count"]) == ("Zahlen", feed_url, 3, 3)
        assert client.post(f"/api/podcasts/{abo['id']}/refresh").json()["new_episodes"] == 0
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (abo["id"],))


def test_abo_anheften_und_sortierung_merken(client):
    with db_session() as conn:
        ids = [conn.execute("INSERT INTO podcast_subscriptions (feed_url, title, sort_order) VALUES (?, ?, ?)",
                            (f"https://feed.test/{uuid.uuid4().hex}", titel, n)).lastrowid for n, titel in enumerate(["Erst", "Zweit", "Dritt"])]
    assert client.put(f"/api/podcasts/{ids[2]}/anheften", json={"an": True}).status_code == 200
    assert client.put(f"/api/podcasts/{ids[1]}/sortierung", json={"sortierung": "alt"}).status_code == 200
    assert client.put(f"/api/podcasts/{ids[1]}/sortierung", json={"sortierung": "boese"}).status_code == 422
    assert client.put("/api/podcasts/999999/anheften", json={"an": True}).status_code == 404
    abos = [a for a in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if a["id"] in ids]
    assert [a["title"] for a in abos] == ["Dritt", "Erst", "Zweit"]                       # angeheftet zuerst
    assert {a["title"]: (a["angeheftet"], a["sortierung"]) for a in abos} == {"Dritt": (1, ""), "Erst": (0, ""), "Zweit": (0, "alt")}


async def test_folge_als_datei_aufs_geraet(client, speicher, monkeypatch):
    inhalt = ID3 + b"c" * 300
    _quelle(inhalt)
    gespeichert = _folge("Datei", "Gespeichert?")
    await podcast_service.download_episode(gespeichert)
    antwort = client.get(f"/api/podcasts/episodes/{gespeichert}/datei")
    assert antwort.status_code == 200 and antwort.content == inhalt
    assert antwort.headers["content-disposition"] == "attachment; filename*=UTF-8''2026-10-01%20Gespeichert.mp3"

    from app.routers import podcasts as router_podcasts
    gesehen = {}

    async def durchleiten(adresse, bereich=None, zusatz=None):
        gesehen.update(adresse=adresse, zusatz=zusatz)
        from fastapi.responses import Response
        return Response(b"x", headers=zusatz)

    monkeypatch.setattr(router_podcasts.durchleiter, "durchleiten", durchleiten)
    nur_im_netz = _folge("Datei", "Nur im Netz")
    antwort = client.get(f"/api/podcasts/episodes/{nur_im_netz}/datei")
    assert antwort.status_code == 200 and gesehen["adresse"] == "https://audio.test/folge.mp3?token=1"
    assert gesehen["zusatz"]["Content-Disposition"] == "attachment; filename*=UTF-8''2026-10-01%20Nur%20im%20Netz.mp3"
    assert client.get("/api/podcasts/episodes/999999/datei").status_code == 404


def test_ordner_gruppieren_und_loesen(client):
    with db_session() as conn:
        abos = [conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, ?)",
                             (f"https://feed.test/{uuid.uuid4().hex}", t)).lastrowid for t in ("Eins", "Zwei")]
    a = client.post("/api/podcast-ordner", json={"name": " Nachrichten "}).json()
    b = client.post("/api/podcast-ordner", json={"name": "Wissen"}).json()
    assert a["name"] == "Nachrichten" and len(a["id"]) == 32 and b["reihenfolge"] == a["reihenfolge"] + 1
    assert client.post("/api/podcast-ordner", json={"name": ""}).status_code == 422
    assert a["art"] == "podcast"                                                    # RAD-181: Bereich des Ordners
    h = client.post("/api/podcast-ordner", json={"name": "Krimis", "art": "hoerspiel"}).json()
    assert h["art"] == "hoerspiel" and client.post("/api/podcast-ordner", json={"name": "x", "art": "musik"}).status_code == 422
    client.delete(f"/api/podcast-ordner/{h['id']}")
    assert client.put(f"/api/podcast-ordner/abo/{abos[0]}", json={"ordner_id": a["id"]}).status_code == 200
    assert client.put(f"/api/podcast-ordner/abo/{abos[1]}", json={"ordner_id": "gibtsnicht"}).status_code == 404
    assert client.put(f"/api/podcast-ordner/{a['id']}", json={"name": "Nachrichten am Morgen", "offen": False}).json()["offen"] is False
    client.put("/api/podcast-ordner/reihenfolge", json={"ids": [b["id"], a["id"]]})
    namen = [o["name"] for o in client.get("/api/podcast-ordner").json()["ordner"] if o["id"] in (a["id"], b["id"])]
    assert namen == ["Wissen", "Nachrichten am Morgen"]
    subs = {x["id"]: x for x in client.get("/api/podcasts/subscriptions").json()["subscriptions"]}
    assert subs[abos[0]]["ordner_id"] == a["id"] and subs[abos[1]]["ordner_id"] is None
    assert client.delete(f"/api/podcast-ordner/{a['id']}").json() == {"success": True, "geloest": 1}
    subs = {x["id"]: x for x in client.get("/api/podcasts/subscriptions").json()["subscriptions"]}
    assert subs[abos[0]]["ordner_id"] is None and subs[abos[0]]["title"] == "Eins"           # das Abo bleibt
    assert client.delete(f"/api/podcast-ordner/{a['id']}").status_code == 404
    client.delete(f"/api/podcast-ordner/{b['id']}")


def test_suche_mit_abo_wahl_und_filter(client):
    """RAD-44: die Suche gilt innerhalb der gewählten Abos und des Filters, wie die Liste ohne Suchtext."""
    spektrum = _folge("Spektrum", "Hugging-Face-Vorfall: Wie gefährlich ist KI?")
    bits = _folge("Bits und so", "Hugging Face in der Praxis")
    andere = _folge("Bits und so", "Neue Macs")
    with db_session() as conn:
        abo_bits = conn.execute("SELECT podcast_id FROM podcast_episodes WHERE id = ?", (bits,)).fetchone()[0]
        conn.execute("UPDATE podcast_episodes SET podcast_id = ? WHERE id = ?", (abo_bits, andere))
        conn.execute("UPDATE podcast_episodes SET is_downloaded = 1 WHERE id = ?", (bits,))
    ids = lambda **p: [e["id"] for e in client.get("/api/podcasts/episodes/all", params=p).json()["episodes"]]
    assert set(ids(q="hugging")) >= {spektrum, bits}
    assert ids(q="hugging", podcast_ids=str(abo_bits)) == [bits]
    assert ids(q="hugging", podcast_ids=str(abo_bits), filter_status="unplayed") == [bits]
    assert ids(q="macs", podcast_ids=str(abo_bits), filter_status="downloaded") == []
    assert client.get("/api/podcasts/episodes/all", params={"q": "h"}).status_code == 422


def test_abo_nennt_ob_ein_cover_da_ist(monkeypatch, tmp_path):
    """RAD-85: ohne Cover im Zwischenspeicher meldet das Abo hat_bild False, die Oberfläche fragt dann kein Bild an"""
    from pathlib import Path
    from app.services.podcast import podcast_service
    monkeypatch.setattr(podcast_service, "get_image_path", lambda pid, episode_id=None: Path(tmp_path / "cover.jpg") if pid == 1 else None)
    assert podcast_service._mit_bildangabe({"id": 1})["hat_bild"] is True
    assert podcast_service._mit_bildangabe({"id": 2})["hat_bild"] is False


async def test_neues_in_1_7_und_30_tagen(client):
    """RAD-136: ungehörte Folgen nach Erscheinen, an der Stunde genau (nicht am Kalendertag) und in Ortszeit."""
    from datetime import datetime, timedelta
    with db_session() as conn:
        abo = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, ?)", (f"https://feed.test/{uuid.uuid4().hex}", "Neues")).lastrowid
        for stunden, gehoert in ((2, 0), (23, 1), (25, 0), (24 * 6, 0), (24 * 8, 0), (24 * 29, 0), (24 * 31, 0)):
            conn.execute("INSERT INTO podcast_episodes (podcast_id, guid, title, audio_url, published_at, is_played) VALUES (?, ?, 'x', 'https://a.test/1.mp3', ?, ?)",
                         (abo, uuid.uuid4().hex, (datetime.now() - timedelta(hours=stunden)).strftime("%Y-%m-%dT%H:%M:%S"), gehoert))
    try:
        a = next(x for x in client.get("/api/podcasts/subscriptions").json()["subscriptions"] if x["id"] == abo)
        assert (a["today_unplayed"], a["week_unplayed"], a["month_unplayed"], a["unplayed_count"]) == (1, 3, 5, 6)
    finally:
        with db_session() as conn:
            conn.execute("DELETE FROM podcast_episodes WHERE podcast_id = ?", (abo,))
            conn.execute("DELETE FROM podcast_subscriptions WHERE id = ?", (abo,))


def test_erscheinungszeit_in_ortszeit():
    from datetime import datetime, timezone
    erwartet = datetime(2026, 11, 23, 19, 0, tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S")
    assert podcast_service._parse_pub_date("Mon, 23 Nov 2026 20:00:00 +0100") == erwartet == podcast_service._parse_pub_date("Mon, 23 Nov 2026 19:00:00 GMT")


def test_unterordner(client):
    """RAD-184: Ordner in Ordnern; kein Kreis; Auflösen hebt Inhalt und Unterordner eine Ebene höher"""
    with db_session() as conn:
        abo = conn.execute("INSERT INTO podcast_subscriptions (feed_url, title) VALUES (?, ?)",
                           (f"https://feed.test/{uuid.uuid4().hex}", "Sitzung")).lastrowid
    oben = client.post("/api/podcast-ordner", json={"name": "AudioRec", "art": "hoerspiel"}).json()
    mitte = client.post("/api/podcast-ordner", json={"name": "Zeitz", "eltern_id": oben["id"]}).json()
    unten = client.post("/api/podcast-ordner", json={"name": "Ausschüsse", "eltern_id": mitte["id"]}).json()
    assert mitte["eltern_id"] == oben["id"] and mitte["art"] == "hoerspiel"                 # Bereich vom Elternordner
    assert client.post("/api/podcast-ordner", json={"name": "x", "eltern_id": "gibtsnicht"}).status_code == 404
    assert client.put(f"/api/podcast-ordner/{oben['id']}", json={"eltern_id": unten["id"]}).status_code == 422
    assert client.put(f"/api/podcast-ordner/{oben['id']}", json={"eltern_id": oben["id"]}).status_code == 422
    assert client.put(f"/api/podcast-ordner/{unten['id']}", json={"name": "Gremien"}).json()["eltern_id"] == mitte["id"]
    client.put(f"/api/podcast-ordner/abo/{abo}", json={"ordner_id": mitte["id"]})
    client.delete(f"/api/podcast-ordner/{mitte['id']}")
    alle = {o["id"]: o for o in client.get("/api/podcast-ordner").json()["ordner"]}
    assert alle[unten["id"]]["eltern_id"] == oben["id"]
    subs = {x["id"]: x for x in client.get("/api/podcasts/subscriptions").json()["subscriptions"]}
    assert subs[abo]["ordner_id"] == oben["id"]
    assert client.put(f"/api/podcast-ordner/{unten['id']}", json={"eltern_id": None}).json()["eltern_id"] is None
    for o in (unten, oben):
        client.delete(f"/api/podcast-ordner/{o['id']}")
