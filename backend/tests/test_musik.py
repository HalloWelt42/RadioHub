"""Musik (RAD-182): übernehmen, Fassungen, Alben, Abspielen, Zuordnen, Löschen und Sperren, Listen."""
from __future__ import annotations

import io
import subprocess
import time
import zipfile
from pathlib import Path
from urllib.parse import quote

import pytest

from app.database import db_session
from app.services.musik import export
from app.services.musik.tags import deuten


@pytest.fixture(autouse=True)
def leere_sammlung(request):
    """Die Testdatenbank teilen alle Tests: jeder Musiktest beginnt mit leerer Sammlung."""
    if "client" in request.fixturenames:
        request.getfixturevalue("client")
        with db_session() as conn:
            for tabelle in ("musik_vorschlag", "musik_abgleich", "musik_kuenstlerbild", "musik_liedtext", "musik_kuenstlerfolge", "musik_zufall", "musik_listenplatz", "musik_liste", "musik_sperrsumme", "musik_sperre", "musik_fassung",
                            "musik_albumplatz", "musik_titel", "musik_album", "musik_schreibweise", "musik_kuenstler"):
                conn.execute(f"DELETE FROM {tabelle}")


def _ton(ziel: Path, *, kuenstler: str, titel: str, album: str = "", nummer: int = 0, sekunden: float = 3.0,
         flac: bool = False, frequenz: int = 440, albumkuenstler: str = "") -> Path:
    meta = ["-metadata", f"artist={kuenstler}", "-metadata", f"title={titel}"]
    if album:
        meta += ["-metadata", f"album={album}", "-metadata", f"track={nummer}"]
    if albumkuenstler:
        meta += ["-metadata", f"album_artist={albumkuenstler}"]
    codec = ["-c:a", "flac"] if flac else ["-c:a", "libmp3lame", "-b:a", "128k"]
    ziel.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "quiet", "-f", "lavfi", "-i", f"sine=frequency={frequenz}:duration={sekunden}",
                    *meta, *codec, str(ziel)], check=True)
    return ziel


def _hoch(client, datei: Path) -> dict:
    r = client.post("/api/musik/dateien", content=datei.read_bytes(), headers={"X-Dateiname": quote(datei.name)})
    assert r.status_code == 200, r.text
    return r.json()


def test_deuten_nimmt_dateinamen_ohne_tags():
    probe = {"format": {"duration": "200.5", "tags": {}},
             "streams": [{"codec_type": "audio", "codec_name": "flac", "sample_rate": "44100", "bits_per_raw_sample": "16"}]}
    a = deuten(probe, "03 Depeche Mode - Enjoy the Silence.flac")
    assert (a.kuenstler, a.titel, a.format, a.verlustfrei, a.bits, a.rate) == ("Depeche Mode", "Enjoy the Silence", "FLAC", True, 16, 44100)


def test_uebernehmen_fassungen_album_und_abspielen(client, speicher, tmp_path):
    mp3 = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Enjoy the Silence", album="Violator", nummer=6))
    assert mp3["art"] == "neu" and mp3["pfad"] == "Musik/Depeche Mode/Violator/06 Enjoy the Silence.mp3"
    flac = _hoch(client, _ton(tmp_path / "b.flac", kuenstler="depeche  mode", titel="Enjoy The Silence", album="Violator",
                              nummer=6, flac=True, frequenz=441))
    assert flac["art"] == "fassung" and flac["titel_id"] == mp3["titel_id"]
    assert _hoch(client, tmp_path / "a.mp3")["art"] == "schon_da"

    fass = client.get(f"/api/musik/titel/{mp3['titel_id']}/fassungen").json()
    assert [f["format"] for f in fass] == ["FLAC", "MP3"]                       # beste zuerst
    stand = client.get("/api/musik/stand").json()
    assert (stand["kuenstler"], stand["alben"], stand["titel"], stand["fassungen"]) == (1, 1, 1, 2)

    kuenstler = client.get("/api/musik/kuenstler", params={"suche": "depeche"}).json()
    seite = client.get(f"/api/musik/kuenstler/{kuenstler[0]['id']}").json()
    assert seite["top"][0]["beste"] == "FLAC 16/44" and seite["alben"][0]["titel"] == "Violator"
    album = client.get(f"/api/musik/alben/{seite['alben'][0]['id']}").json()
    assert album["titel_liste"][0]["nummer"] == 6

    ton = client.get(f"/api/musik/titel/{mp3['titel_id']}/ton", headers={"Range": "bytes=0-3"})
    assert ton.status_code == 206 and ton.content == b"fLaC"
    assert client.post(f"/api/musik/titel/{mp3['titel_id']}/gespielt").status_code == 200


def test_best_of_verweist_auf_denselben_titel(client, tmp_path):
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Personal Jesus", album="Violator", nummer=2))
    b = _hoch(client, _ton(tmp_path / "b.flac", kuenstler="Depeche Mode", titel="Personal Jesus",
                           album="The Best of Depeche Mode, Vol. 1", nummer=4, flac=True))
    assert b["titel_id"] == a["titel_id"]
    kid = client.get("/api/musik/kuenstler").json()[0]["id"]
    assert [x["titelzahl"] for x in client.get(f"/api/musik/kuenstler/{kid}").json()["alben"]] == [1, 1]


def test_sampler_gehoert_keinem_kuenstler(client, tmp_path):
    _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Yazoo", titel="Only You", album="Bravo Hits 1", nummer=1,
                       albumkuenstler="Various Artists"))
    yazoo = client.get("/api/musik/kuenstler").json()
    assert [k["name"] for k in yazoo] == ["Yazoo"] and yazoo[0]["albenzahl"] == 0


def test_zuordnen_nimmt_titel_mit_und_gilt_kuenftig(client, tmp_path):
    _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Precious", album="Playing The Angel", nummer=1))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Depeche Mode - Topic", titel="Wrong", album="Sounds of the Universe",
                       nummer=2, frequenz=500))
    dm = next(k for k in client.get("/api/musik/kuenstler").json() if k["name"] == "Depeche Mode")
    seite = client.post("/api/musik/zuordnungen", json={"text": "Depeche Mode - Topic", "kuenstler_id": dm["id"]}).json()
    assert seite["titelzahl"] == 2 and seite["albenzahl"] == 2
    assert {(s["text"], s["herkunft"]) for s in seite["schreibweisen"]} == {("Depeche Mode", "auto"), ("Depeche Mode - Topic", "hand")}
    assert [k["name"] for k in client.get("/api/musik/kuenstler").json()] == ["Depeche Mode"]
    neu = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Depeche Mode - Topic", titel="Heaven", frequenz=600))
    assert client.get(f"/api/musik/kuenstler/{dm['id']}").json()["titelzahl"] == 3 and neu["pfad"].startswith("Musik/Depeche Mode/Einzeltitel/")


def test_loeschen_legt_in_den_papierkorb_ohne_sperre(client, speicher, tmp_path):
    datei = _ton(tmp_path / "a.mp3", kuenstler="Hamidshax", titel="About You")
    t = _hoch(client, datei)
    pfade = client.delete(f"/api/musik/titel/{t['titel_id']}").json()["pfade"]
    assert pfade == [t["pfad"]]
    assert client.get("/api/musik/stand").json()["titel"] == 0
    assert client.get("/api/musik/sperren").json() == []
    assert _hoch(client, datei)["art"] == "neu"                                  # kommt wieder, wenn man ihn neu übernimmt


def test_alles_eines_kuenstlers_loeschen_mit_vorschau(client, speicher, tmp_path):
    """RAD-197: Vorschau nennt Titel, Pfade, Alben und Listen; erst die Bestätigung mit genau diesen Titeln löscht."""
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Testband Eins", titel="Erstes", album="Probealbum", nummer=1))
    b = _hoch(client, _ton(tmp_path / "b.flac", kuenstler="Testband Eins", titel="Zweites", album="Probealbum", nummer=2,
                           flac=True, frequenz=441))
    c = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Testband Eins", titel="Drittes", album="Gemischt", nummer=1,
                           albumkuenstler="Diverse", frequenz=442))
    d = _hoch(client, _ton(tmp_path / "d.mp3", kuenstler="Andere Band", titel="Bleibt", album="Gemischt", nummer=2,
                           albumkuenstler="Diverse", frequenz=443))
    liste = client.post("/api/musik/listen", json={"name": "Abends"}).json()
    client.post(f"/api/musik/listen/{liste['id']}/titel", json={"titel_ids": [a["titel_id"], d["titel_id"]]})
    kid = client.get("/api/musik/kuenstler", params={"suche": "Testband"}).json()[0]["id"]

    v = client.get(f"/api/musik/kuenstler/{kid}/loeschen").json()
    assert v["name"] == "Testband Eins"
    assert sorted(x["titel"] for x in v["titel"]) == ["Drittes", "Erstes", "Zweites"]
    assert sorted(p["pfad"] for x in v["titel"] for p in x["dateien"]) == sorted([a["pfad"], b["pfad"], c["pfad"]])
    assert v["dateizahl"] == 3 and v["groesse"] > 0
    assert v["alben_weg"] == ["Probealbum"] and v["alben_kuerzer"] == ["Gemischt"] and v["listen"] == ["Abends"]

    # die Vorschau ist veraltet, sobald ein Titel dazukommt: dann geschieht nichts
    e = _hoch(client, _ton(tmp_path / "e.mp3", kuenstler="Testband Eins", titel="Spaeter", frequenz=444))
    ids = [x["id"] for x in v["titel"]]
    r = client.post(f"/api/musik/kuenstler/{kid}/loeschen", json={"titel_ids": ids})
    assert r.status_code == 409
    assert client.get("/api/musik/stand").json()["titel"] == 5 and speicher.papierkorb == []

    r = client.post(f"/api/musik/kuenstler/{kid}/loeschen", json={"titel_ids": ids + [e["titel_id"]]})
    assert r.status_code == 200, r.text
    erg = r.json()
    assert erg["titelzahl"] == 4 and erg["fehlgeschlagen"] == []
    assert sorted(erg["pfade"]) == sorted([a["pfad"], b["pfad"], c["pfad"], e["pfad"]]) == sorted(speicher.papierkorb)
    assert client.get(f"/api/musik/kuenstler/{kid}").status_code == 404
    assert [k["name"] for k in client.get("/api/musik/kuenstler").json()] == ["Andere Band"]
    assert client.get("/api/musik/stand").json()["titel"] == 1
    assert client.get("/api/musik/sperren").json() == []
    voll = client.get(f"/api/musik/listen/{liste['id']}").json()
    assert [x["titel"] for x in voll["titel_liste"]] == ["Bleibt"]
    assert client.get(f"/api/musik/kuenstler/{kid}/loeschen").status_code == 404


def test_listen(client, tmp_path):
    t = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="VNV Nation", titel="Illusion"))
    liste = client.post("/api/musik/listen", json={"name": "Abends"}).json()
    voll = client.post(f"/api/musik/listen/{liste['id']}/titel", json={"titel_ids": [t["titel_id"]]}).json()
    assert [x["titel"] for x in voll["titel_liste"]] == ["Illusion"]
    assert client.delete(f"/api/musik/listen/{liste['id']}").status_code == 200
    assert client.get("/api/musik/stand").json()["titel"] == 1


def test_keine_tondatei(client):
    r = client.post("/api/musik/dateien", content=b"kein Ton", headers={"X-Dateiname": "notiz.txt"})
    assert r.status_code == 415


def _mit_cover(ziel: Path, **angaben) -> Path:
    roh = _ton(ziel.with_name("roh_" + ziel.name), **angaben)
    bild = ziel.with_name("cover.png")
    subprocess.run(["ffmpeg", "-y", "-v", "quiet", "-f", "lavfi", "-i", "color=c=red:s=32x32", "-frames:v", "1", str(bild)], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "quiet", "-i", str(roh), "-i", str(bild), "-map", "0", "-map", "1", "-c", "copy",
                    "-id3v2_version", "3", "-disposition:v", "attached_pic", str(ziel)], check=True)
    return ziel


def test_cover_auch_in_suche_und_zuletzt(client, tmp_path):
    a = _hoch(client, _mit_cover(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Policy of Truth", album="Violator", nummer=7))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Depeche Mode", titel="Policy of Truth", album="The Singles 86-98", nummer=3))
    kid = client.get("/api/musik/kuenstler").json()[0]
    assert kid["bild_album_id"]
    bild = client.get(f"/api/musik/alben/{kid['bild_album_id']}/bild")
    assert bild.status_code == 200 and bild.headers["content-type"] == "image/png"
    seite = client.get(f"/api/musik/kuenstler/{kid['id']}").json()
    violator = next(x for x in seite["alben"] if x["titel"] == "Violator")
    assert violator["bild"] and client.get(f"/api/musik/alben/{violator['id']}").json()["titel_liste"][0]["auch_in"][0]["titel"] == "The Singles 86-98"
    assert [x["titel"] for x in client.get("/api/musik/titel", params={"suche": "singles"}).json()] == ["Policy of Truth"]
    client.post(f"/api/musik/titel/{a['titel_id']}/gespielt")
    assert client.get("/api/musik/listen/magisch-zuletzt").json()["titel_liste"][0]["id"] == a["titel_id"]


def test_offene_zuordnung_und_doppel(client, tmp_path):
    _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Precious"))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="DJ Antonio vs Depeche Mode", titel="Enjoy the Silence", frequenz=500))
    offen = client.get("/api/musik/zuordnungen/offen").json()
    assert [(o["text"], o["vorschlag"]) for o in offen] == [("DJ Antonio vs Depeche Mode", "Depeche Mode")]
    client.post("/api/musik/zuordnungen", json={"text": offen[0]["text"], "kuenstler_id": offen[0]["kuenstler_id"]})
    assert client.get("/api/musik/zuordnungen/offen").json() == []              # eigen gelassen: erledigt

    flac = _hoch(client, _ton(tmp_path / "c.flac", kuenstler="Depeche Mode", titel="Precious", flac=True))
    doppel = client.get("/api/musik/doppel").json()
    assert len(doppel) == 1 and [f["format"] for f in doppel[0]["fassungen"]] == ["FLAC", "MP3"]
    schwach = doppel[0]["fassungen"][1]["id"]
    assert client.delete(f"/api/musik/fassungen/{schwach}").status_code == 200
    assert client.delete(f"/api/musik/fassungen/{doppel[0]['fassungen'][0]['id']}").status_code == 409
    assert client.get(f"/api/musik/titel/{flac['titel_id']}/fassungen").json()[0]["format"] == "FLAC"


def test_satzzeichen_trennen_titel_nicht(client, tmp_path):
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="A Pain That I'm Used To"))
    b = _hoch(client, _ton(tmp_path / "b.flac", kuenstler="Depeche Mode", titel="A Pain That I M Used To", flac=True))
    assert b["art"] == "fassung" and b["titel_id"] == a["titel_id"]
    assert [x["titel"] for x in client.get("/api/musik/titel", params={"suche": "pain that"}).json()] == ["A Pain That I'm Used To"]


def test_spurnummer_im_titel_faellt_weg():
    from app.services.musik.tags import deuten
    probe = {"streams": [{"codec_type": "audio", "codec_name": "mp3", "sample_rate": "44100", "bit_rate": "320000"}],
             "format": {"duration": "200", "tags": {"title": "01 - Angel Dust I", "artist": "BlutEngel", "track": "1/12"}}}
    assert deuten(probe, "x.mp3").titel == "Angel Dust I"
    probe["format"]["tags"]["title"] = "1999 - Mein Jahr"
    assert deuten(probe, "x.mp3").titel == "1999 - Mein Jahr"


def test_ordner_ersetzen_fehlende_angaben():
    from app.services.musik.tags import deuten
    probe = {"streams": [{"codec_type": "audio", "codec_name": "flac", "sample_rate": "44100", "bits_per_raw_sample": "16"}],
             "format": {"duration": "200", "tags": {"title": "Halo"}}}
    a = deuten(probe, "04 Halo.flac", ("Depeche Mode", "Violator"))
    assert (a.kuenstler, a.album, a.titel) == ("Depeche Mode", "Violator", "Halo")
    a = deuten(probe, "x.flac", ("_Sampler", "Bravo Hits 12"))
    assert (a.kuenstler, a.album) == ("", "Bravo Hits 12")
    a = deuten(probe, "x.flac", ("_Ohne Künstler", "Cloud", "80s"))
    assert (a.kuenstler, a.album) == ("", "")
    # Unterstrich vorn nennt auch kein Album ("_Einzeltitel" wurde sonst ein Album)
    a = deuten(probe, "x.flac", ("Indila", "_Einzeltitel"))
    assert (a.kuenstler, a.album) == ("Indila", "")
    # Kanalzusatz aus Videoquellen gehört nicht zum Namen
    a = deuten(probe | {"format": {"duration": "200", "tags": {"title": "Ego", "artist": "Indila - Topic"}}}, "x.flac")
    assert a.kuenstler == "Indila"
    probe["format"]["tags"] |= {"artist": "Yazoo", "album": "Upstairs at Eric's"}
    a = deuten(probe, "x.flac", ("Depeche Mode", "Violator"))
    assert (a.kuenstler, a.album) == ("Yazoo", "Upstairs at Eric's")


def test_ordner_im_kopf(client, tmp_path):
    from urllib.parse import quote
    d = _ton(tmp_path / "t.flac", kuenstler="", titel="Stück", flac=True)
    r = client.post("/api/musik/dateien", content=d.read_bytes(),
                    headers={"X-Dateiname": "t.flac", "X-Ordner": quote("Künstler Ä/Album Ö")}).json()
    assert r["pfad"] == "Musik/Künstler Ä/Album Ö/Stück.flac"
    album = client.get("/api/musik/alben", params={"suche": "Album Ö"}).json()[0]
    assert (album["kuenstler"], album["titel"]) == ("Künstler Ä", "Album Ö")


def test_gleichzeitig_derselbe_titel_wird_ein_titel(speicher, tmp_path):
    import asyncio
    from app.services.musik import uebernahme
    a = _ton(tmp_path / "a.flac", kuenstler="Gleich", titel="Zeit", album="Uhr", nummer=1, flac=True)
    b = _ton(tmp_path / "b.flac", kuenstler="Gleich", titel="Zeit", album="Uhr", nummer=1, flac=True, frequenz=660)

    async def beide():
        return await asyncio.gather(uebernahme.uebernehmen(a, "01 Zeit.flac"), uebernahme.uebernehmen(b, "01 Zeit.flac"))

    x, y = asyncio.run(beide())
    assert {x.art, y.art} == {"neu", "fassung"} and x.titel_id == y.titel_id
    assert x.pfad != y.pfad


def test_falsch_gelesene_zeichen_werden_gerichtet(client, tmp_path):
    from app.services.musik import bestand
    from app.services.musik.kodierung import reparieren
    assert reparieren("ÎÚ¶à.ÁÖµÇ±´¸ñ(Udo Lindenberg)") == "乌多.林登贝格(Udo Lindenberg)"
    assert reparieren("Ëþäè Èíâàëèäû") == "Люди Инвалиды" and reparieren("Die LÃ¶cher") == "Die Löcher"
    for echt in ("Größenwahn", "Chaos Total²³", "Böörti Böörti", "Motörhead", "Sigur Rós", "Daß Öl"):
        assert reparieren(echt) == echt
    neu = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Ëþäè", titel="Die LÃ¶cher"))       # beim Übernehmen
    assert neu["pfad"] == "Musik/Люди/Einzeltitel/Die Löcher.mp3"
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Ultra", titel="Eins", frequenz=500))
    with db_session() as conn:                                                                # schon Übernommenes
        conn.execute("UPDATE musik_kuenstler SET name = 'Ultraçâóê' WHERE name = 'Ultra'")
        conn.execute("UPDATE musik_titel SET titel = 'SÃ¼ndige' WHERE titel = 'Eins'")
    assert bestand.namen_reparieren() == 2 and bestand.namen_reparieren() == 0
    namen = {k["name"] for k in client.get("/api/musik/kuenstler").json()}
    assert namen == {"Люди", "Ultraзвук"}
    assert [t["titel"] for t in client.get("/api/musik/titel", params={"suche": "sündige"}).json()] == ["Sündige"]


def test_magische_listen(client, tmp_path):
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="ABBA", titel="Chiquitita"))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="ABBA", titel="Fernando", frequenz=500))
    _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="ABBA", titel="Waterloo", frequenz=600))
    client.post("/api/musik/listen", json={"name": "Abends"})
    for _ in range(2):
        client.post(f"/api/musik/titel/{b['titel_id']}/gespielt")
    client.post(f"/api/musik/titel/{a['titel_id']}/gespielt")
    client.put(f"/api/musik/titel/{a['titel_id']}/favorit", json={"an": True})
    listen = client.get("/api/musik/listen").json()
    assert [(l["magisch"], l["titelzahl"]) for l in listen] == [("zuletzt", 2), ("meist", 2), ("favoriten", 1), ("zufall", 0), ("nie", 1), (None, 0)]
    titel = lambda art: [t["titel"] for t in client.get(f"/api/musik/listen/magisch-{art}").json()["titel_liste"]]  # noqa: E731
    assert titel("zuletzt") == ["Chiquitita", "Fernando"] or titel("zuletzt") == ["Fernando", "Chiquitita"]
    assert titel("meist") == ["Fernando", "Chiquitita"] and titel("favoriten") == ["Chiquitita"]
    assert titel("nie") == ["Waterloo"]
    gewuerfelt = client.post("/api/musik/listen/magisch-zufall/wuerfeln").json()
    assert sorted(t["titel"] for t in gewuerfelt["titel_liste"]) == ["Chiquitita", "Fernando", "Waterloo"]
    assert client.post("/api/musik/listen/magisch-meist/titel", json={"titel_ids": [a["titel_id"]]}).status_code == 409
    assert client.delete("/api/musik/listen/magisch-zufall").status_code == 409
    assert client.get("/api/musik/listen/magisch-gibtsnicht").status_code == 404


def test_folgen_der_kuenstlerseite(client, tmp_path):
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="ABBA", titel="Waterloo", album="Waterloo", nummer=1))
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="ABBA", titel="Chiquitita", album="Voulez-Vous", nummer=2, frequenz=500))
    c = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="ABBA", titel="Fernando", frequenz=600))
    client.post(f"/api/musik/titel/{c['titel_id']}/gespielt")
    kid = client.get("/api/musik/kuenstler").json()[0]["id"]
    namen = lambda folge: [t["titel"] for t in client.get(f"/api/musik/kuenstler/{kid}", params={"folge": folge}).json()["top"]]  # noqa: E731
    assert namen("gehoert")[0] == "Fernando"
    assert namen("name") == ["Chiquitita", "Fernando", "Waterloo"]
    assert namen("original")[-1] == "Fernando"                       # ohne Album ans Ende
    assert client.put(f"/api/musik/kuenstler/{kid}/folge", json={"titel_ids": [b["titel_id"], c["titel_id"], a["titel_id"]]}).status_code == 200
    assert namen("eigene") == ["Waterloo", "Fernando", "Chiquitita"]
    assert client.put(f"/api/musik/kuenstler/{kid}/folge", json={"titel_ids": ["fremd"]}).status_code == 422
    assert client.get(f"/api/musik/kuenstler/{kid}", params={"folge": "quer"}).status_code == 422


def test_aus_liste_nehmen_laesst_den_titel_in_der_sammlung(client, tmp_path):
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nena", titel="Irgendwie", frequenz=500))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Nena", titel="Leuchtturm", frequenz=600))
    lid = client.post("/api/musik/listen", json={"name": "Abends"}).json()["id"]
    client.post(f"/api/musik/listen/{lid}/titel", json={"titel_ids": [a["titel_id"], b["titel_id"], a["titel_id"]]})
    r = client.delete(f"/api/musik/listen/{lid}/titel/2")
    assert r.status_code == 200 and [t["titel"] for t in r.json()["titel_liste"]] == ["Irgendwie", "Leuchtturm"]
    assert client.delete(f"/api/musik/listen/{lid}/titel/9").status_code == 404
    assert client.delete("/api/musik/listen/magisch-zuletzt/titel/0").status_code == 409
    assert len(client.get("/api/musik/titel").json()) == 2                     # beide noch in der Sammlung


def test_liedtext_zerlegen():
    from app.services.musik.liedtext import zerlegen
    z = zerlegen("[ar:Nena]\n[00:12.50]Hast du etwas Zeit\n[00:15.00][01:20.00]Für mich\n")
    assert [(x.ab, x.text) for x in z] == [(12.5, "Hast du etwas Zeit"), (15.0, "Für mich"), (80.0, "Für mich")]
    assert [x.ab for x in zerlegen("Zeile eins\nZeile zwei")] == [None, None]


def test_liedtext_aus_datei_dann_dienst_und_gemerkt(client, tmp_path, monkeypatch):
    from app.services.musik import liedtext
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nena", titel="Irgendwie", frequenz=500))
    gefragt: list[str] = []

    class Probe:
        async def suchen(self, kuenstler, titel, album, dauer_s):
            gefragt.append(f"{kuenstler}/{titel}")
            return "[00:01.00]Erste\n[00:03.00]Zweite"

    monkeypatch.setattr(liedtext, "dienst_von", lambda: Probe())
    r = client.get(f"/api/musik/titel/{a['titel_id']}/liedtext").json()
    assert r["herkunft"] == "dienst" and r["zeitlich"] and [z["text"] for z in r["zeilen"]] == ["Erste", "Zweite"]
    client.get(f"/api/musik/titel/{a['titel_id']}/liedtext")
    assert gefragt == ["Nena/Irgendwie"]                                   # gemerkt, nicht erneut gefragt
    monkeypatch.setattr(liedtext, "dienst_von", lambda: None)
    assert client.get(f"/api/musik/titel/{a['titel_id']}/liedtext", params={"neu": True}).json()["herkunft"] == "keiner"
    assert client.get("/api/musik/titel/fremd/liedtext").status_code == 404


def test_liedtext_aus_den_angaben_der_datei():
    from app.services.musik.liedtext import aus_probe
    assert aus_probe({"format": {"tags": {"lyrics-eng": "Zeile"}}}) == "Zeile"
    assert aus_probe({"streams": [{"tags": {"LYRICS": "[00:01.00]A"}}]}) == "[00:01.00]A"
    assert aus_probe({"format": {"tags": {"title": "X"}}}) == ""


def test_zusaetze_beim_uebernehmen(client, tmp_path):
    """feat. im Titel wandert in die Gäste, im Künstlernamen fällt es weg (Nutzer 18.12.2026: "es gibt keine Gäste in
    Künstlernamen"); Remastered und Radio Edit sind Fassungen desselben Titels (auch kürzer)."""
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Eminem feat. Dr. Dre", titel="Love the Way You Lie (feat. Rihanna)", sekunden=6))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Eminem", titel="Love the Way You Lie (Radio Edit)", sekunden=3, frequenz=500))
    assert b["art"] == "fassung" and b["titel_id"] == a["titel_id"] and "(Radio Edit)" in b["pfad"]
    t = client.get("/api/musik/titel", params={"suche": "Love"}).json()
    eintrag = (t["eintraege"] if isinstance(t, dict) else t)[0]
    assert (eintrag["titel"], eintrag["kuenstler"], eintrag["gaeste"]) == ("Love the Way You Lie", "Eminem", "Rihanna")
    zusaetze = sorted(f["zusatz"] for f in client.get(f"/api/musik/titel/{a['titel_id']}/fassungen").json())
    assert zusaetze == ["", "Radio Edit"]


def test_bestand_pruefen_schlaegt_vor_und_aendert_erst_beim_annehmen(client, tmp_path):
    from app.services.musik import bestand, pruefung, vorschlaege
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nena", titel="Leuchtturm", sekunden=4))
    with db_session() as conn:   # so stand es vor den neuen Regeln in der Sammlung
        kid, sch = bestand.kuenstler_fuer(conn, "Nena feat. Udo")
        alt, _ = bestand.titel_fuer(conn, kid, sch, "Leuchtturm", 4)
        conn.execute("UPDATE musik_titel SET titel = 'Leuchtturm (Remastered 2009)', schluessel = 'x', gespielt = 3 WHERE id = ?", (alt,))
        conn.execute("""INSERT INTO musik_fassung (id, titel_id, pfad, pruefsumme, format, groesse) VALUES ('f2', ?, 'Musik/x.mp3', 's2', 'MP3', 1)""", (alt,))
        uid, usch = bestand.kuenstler_fuer(conn, "Unbekannt")
        bestand.titel_fuer(conn, uid, usch, "Alison Wonderland \u2013 Run (Official Video) (192 kbit_s)", 100)
        hid, hsch = bestand.kuenstler_fuer(conn, "Louie &amp; Marc")
        bestand.titel_fuer(conn, hid, hsch, "Ride", 100)
        nid, nsch = bestand.kuenstler_fuer(conn, "04")                 # Spurnummer als Künstler, der Titel ist ein Dateiname
        bestand.titel_fuer(conn, nid, nsch, "04 - Nirvana - The Man Who Sold The World", 100)
        bid, bsch = bestand.kuenstler_fuer(conn, "883")                # eine Band aus Ziffern bleibt
        bestand.titel_fuer(conn, bid, bsch, "Nord Sud Ovest Est", 100)
    assert pruefung.bestand_pruefen() == 7          # Künstler, Titel; Künstler und Titel des Unbekannten; &amp;; Nirvana (kein Gast)
    assert pruefung.bestand_pruefen() == 0          # nichts doppelt
    with db_session() as conn:                     # noch nichts geändert
        assert conn.execute("SELECT COUNT(*) FROM musik_titel").fetchone()[0] == 6
    gruppen = client.get("/api/musik/vorschlaege").json()
    ids = [x["id"] for g in gruppen for x in g["aenderungen"]]
    assert {x["neu"] for g in gruppen for x in g["aenderungen"]} == {"Nena", "Leuchtturm", "Alison Wonderland", "Run", "Louie & Marc", "Nirvana", "The Man Who Sold The World"}
    assert client.post("/api/musik/vorschlaege/annehmen", json={"ids": ids}).status_code == 200
    with db_session() as conn:
        zeilen = conn.execute("SELECT t.id, t.titel, t.gaeste, t.gespielt, k.name FROM musik_titel t JOIN musik_kuenstler k ON k.id = t.kuenstler_id ORDER BY k.name").fetchall()
        assert [(z["titel"], z["name"]) for z in zeilen] == [("Nord Sud Ovest Est", "883"), ("Run", "Alison Wonderland"), ("Ride", "Louie & Marc"),
                                                            ("Leuchtturm", "Nena"), ("The Man Who Sold The World", "Nirvana")]
        assert zeilen[3]["id"] == a["titel_id"] and zeilen[3]["gespielt"] == 3 and zeilen[3]["gaeste"] == ""
        assert conn.execute("SELECT zusatz FROM musik_fassung WHERE id = 'f2'").fetchone()[0] == "Remastered 2009"
        assert sorted(z[0] for z in conn.execute("SELECT name FROM musik_kuenstler")) == ["883", "Alison Wonderland", "Louie & Marc", "Nena", "Nirvana"]
    assert vorschlaege.offen() == 0


def test_bilder_aus_dem_netz(client, tmp_path, monkeypatch):
    import httpx
    from app.services.musik import netzbilder
    png = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

    def antwort(anfrage: httpx.Request) -> httpx.Response:
        weg = anfrage.url.path
        if anfrage.url.host == "api.deezer.com" and weg == "/search/album":
            return httpx.Response(200, json={"data": [
                {"id": 7, "title": "Violator (Deluxe)", "artist": {"name": "Depeche Mode"}, "cover_xl": "https://cdn-images.dzcdn.net/v.jpg"},
                {"id": 8, "title": "Andere", "artist": {"name": "Wer anders"}, "cover_xl": "https://cdn-images.dzcdn.net/w.jpg"}]})
        if anfrage.url.host == "api.deezer.com" and weg == "/search/artist":
            return httpx.Response(200, json={"data": [{"id": 3, "name": "Depeche Mode", "picture_xl": "https://cdn-images.dzcdn.net/k.jpg"}]})
        if anfrage.url.host.endswith("dzcdn.net"):
            return httpx.Response(200, content=png, headers={"content-type": "image/png"})
        return httpx.Response(200, json={"results": [], "query": {"search": []}})

    c = httpx.AsyncClient(transport=httpx.MockTransport(antwort))

    async def netz():
        return c
    monkeypatch.setattr(netzbilder, "netz", netz)
    t = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Halo", album="Violator", nummer=2))
    with db_session() as conn:
        album_id = conn.execute("SELECT id FROM musik_album").fetchone()[0]
        kuenstler_id = conn.execute("SELECT id FROM musik_kuenstler").fetchone()[0]
    v = client.get(f"/api/musik/alben/{album_id}/bild-vorschlaege").json()
    assert v[0]["passt"] and v[0]["bild"].endswith("v.jpg") and not v[1]["passt"]
    assert client.post(f"/api/musik/alben/{album_id}/bild-aus-netz", json={"adresse": "https://boese.example/x.jpg"}).status_code == 422
    assert client.post(f"/api/musik/alben/{album_id}/bild-aus-netz", json={"adresse": v[0]["bild"]}).status_code == 200
    assert client.get(f"/api/musik/kuenstler/{kuenstler_id}/bild").status_code == 404
    k = client.get(f"/api/musik/kuenstler/{kuenstler_id}/bild-vorschlaege").json()
    assert k[0]["passt"]
    assert client.post(f"/api/musik/kuenstler/{kuenstler_id}/bild-aus-netz", json={"adresse": k[0]["bild"]}).status_code == 200
    assert client.get(f"/api/musik/kuenstler/{kuenstler_id}/bild").content == png
    assert client.get("/api/musik/bereinigung").json()["kuenstler_ohne_bild"] == 0


def test_abgleich_als_vorschlag(client, tmp_path):
    from app.services.musik import abgleich
    t = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="enjoy the silence", album="Violator", nummer=3))
    with db_session() as conn:
        album_id = conn.execute("SELECT id FROM musik_album").fetchone()[0]
    spuren = [{"title": "Enjoy the Silence", "track_position": 6, "disk_number": 1}, {"title": "Halo", "track_position": 2}]
    assert abgleich.vergleichen(album_id, 1990, spuren, genau=False) == 2   # Deluxe-Ausgabe: keine Spurnummern
    with db_session() as conn:
        conn.execute("DELETE FROM musik_vorschlag")
    assert abgleich.vergleichen(album_id, 1990, spuren) == 3          # Jahr, Spur, Schreibweise
    assert abgleich.vergleichen(album_id, 1990, spuren) == 0          # gleiche Vorschläge kommen nicht doppelt
    v = client.get("/api/musik/vorschlaege").json()
    felder = {a["feld"]: a for a in v[0]["aenderungen"]}
    assert set(felder) == {"jahr", "nummer", "titel"} and felder["nummer"]["alt"] == "3" and felder["nummer"]["neu"] == "6"
    client.post("/api/musik/vorschlaege/verwerfen", json={"ids": [felder["titel"]["id"]]})
    client.post("/api/musik/vorschlaege/annehmen", json={"ids": [felder["jahr"]["id"], felder["nummer"]["id"]]})
    assert client.get("/api/musik/vorschlaege").json() == []
    assert abgleich.vergleichen(album_id, 1990, spuren) == 0          # verworfen bleibt verworfen
    assert abgleich.vergleichen(album_id, 2016, spuren) == 0          # Neuauflage: späteres Jahr ist kein Vorschlag
    album = client.get(f"/api/musik/alben/{album_id}").json()
    assert album["jahr"] == 1990 and album["titel_liste"][0]["nummer"] == 6 and album["titel_liste"][0]["titel"] == "enjoy the silence"


def test_bessere_schreibweise():
    from app.services.musik.abgleich import bessere_schreibweise
    assert bessere_schreibweise("Nothing S Impossible", "Nothing's Impossible")
    assert bessere_schreibweise("John The Revelator", "John the Revelator")
    assert not bessere_schreibweise("Mirror I: Birth", "Mirror I Birth")          # verlöre den Doppelpunkt
    assert not bessere_schreibweise("Theremin [Club Edit]", "Theremin (Club Edit)")
    assert not bessere_schreibweise("Halo", "Policy of Truth")                     # anderer Titel


def test_spurnummer_vor_dem_kuenstler(client, tmp_path):
    """ "(01) And One" und "004 Elton John" sind Spurnummern vor dem Namen; "2 Unlimited" bleibt."""
    from app.services.musik import bestand
    from app.services.musik.schluessel import ohne_spurnummer
    assert ohne_spurnummer("(01) And One") == ("And One", 1)
    assert ohne_spurnummer("004 Elton John") == ("Elton John", 4)
    assert ohne_spurnummer("2 Unlimited") == ("2 Unlimited", 0) and ohne_spurnummer("00tz 00tz") == ("00tz 00tz", 0)
    neu = _hoch(client, _ton(tmp_path / "n.mp3", kuenstler="(07) And One", titel="Military Fashion Show", album="Bodypop"))
    with db_session() as conn:
        assert [z[0] for z in conn.execute("SELECT name FROM musik_kuenstler")] == ["And One"]
        assert conn.execute("SELECT nummer FROM musik_albumplatz WHERE titel_id = ?", (neu["titel_id"],)).fetchone()[0] == 7
        # so stand es vor der Trennung: jede Nummer ein eigener Künstler mit eigenem gleichnamigem Album
        for n, titel in ((3, "Song A"), (4, "Song B")):
            kid, sch = bestand.kuenstler_fuer(conn, f"00{n} Elton John")
            tid, _ = bestand.titel_fuer(conn, kid, sch, titel, 100)
            aid = bestand.album_fuer(conn, "The Captain And The Kid", kid, sch, 2006)
            bestand.platz_setzen(conn, aid, tid, 1, 0)
    from app.services.musik import pruefung, vorschlaege
    assert pruefung.bestand_pruefen() >= 2
    vorschlaege.annehmen([x.id for g in vorschlaege.liste() for x in g.aenderungen])
    with db_session() as conn:
        assert sorted(z[0] for z in conn.execute("SELECT name FROM musik_kuenstler")) == ["And One", "Elton John"]
        alben = conn.execute("SELECT id FROM musik_album WHERE titel = 'The Captain And The Kid'").fetchall()
        assert len(alben) == 1
        assert sorted(z[0] for z in conn.execute("SELECT nummer FROM musik_albumplatz WHERE album_id = ?", (alben[0][0],))) == [3, 4]


@pytest.mark.parametrize("stamm, erwartet", [
    ("Alison Wonderland \u2013 Run (Official Video) (192 kbit_s)", ("Alison Wonderland", "Run", 0)),
    ("and one- no song for you (256 kbit_s)", ("and one", "no song for you", 0)),
    ("Adel Tawil _Unsere Lieder_ (Lyric Video) (192 kbit_s)", ("Adel Tawil", "Unsere Lieder", 0)),
    ("ANNA LOOS \u2013 Das alles geht hier (Offizielles Video) (192 kbit", ("ANNA LOOS", "Das alles geht hier", 0)),
    ("5 Seconds Of Summer - Hey Everybody! (192 kbit_s)", ("5 Seconds Of Summer", "Hey Everybody!", 0)),
    ("50 Cent - Candy Shop", ("50 Cent", "Candy Shop", 0)),
    ("07 - Depeche Mode - Halo", ("Depeche Mode", "Halo", 7)),
    ("03 Depeche Mode - Enjoy the Silence", ("Depeche Mode", "Enjoy the Silence", 3)),
    ("12 Halo", ("", "Halo", 12)),
    ("Jay-Z", ("", "Jay-Z", 0)),
])
def test_dateiname_deuten(stamm, erwartet):
    from app.services.musik.dateiname import deuten as aus_dateiname
    assert aus_dateiname(stamm) == erwartet


def test_deuten_mit_zahl_statt_text():
    """WAV: ffprobe nennt bits_per_sample als Zahl."""
    probe = {"format": {"duration": "3", "tags": {}},
             "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le", "sample_rate": "44100", "bits_per_sample": 16}]}
    a = deuten(probe, "record.wav")
    assert (a.titel, a.format, a.bits) == ("record", "WAV", 16)


def test_begleitdateien_liedtext_und_cover(client, tmp_path):
    t = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nena", titel="Irgendwie", album="Feuer und Flamme", nummer=1))
    alben = client.get(f"/api/musik/titel/{t['titel_id']}/alben").json()
    assert [a["titel"] for a in alben] == ["Feuer und Flamme"] and not alben[0]["bild"]
    lrc = "[00:01.00]Erste\n[00:03.00]Zweite".encode("cp1252")
    assert client.put(f"/api/musik/titel/{t['titel_id']}/liedtext", content=lrc).json() == {"gesetzt": True}
    r = client.get(f"/api/musik/titel/{t['titel_id']}/liedtext").json()
    assert r["herkunft"] == "datei" and [z["text"] for z in r["zeilen"]] == ["Erste", "Zweite"]
    assert client.put(f"/api/musik/titel/{t['titel_id']}/liedtext", content=b"[00:01.00]Anders").json() == {"gesetzt": False}
    assert client.put(f"/api/musik/titel/{t['titel_id']}/liedtext", content=b"   ").json() == {"gesetzt": False}
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    gif = b"GIF89a" + b"\x00" * 64
    aid = alben[0]["id"]
    assert client.put(f"/api/musik/alben/{aid}/bild", params={"nur_wenn_leer": True}, content=png).status_code == 200
    assert client.put(f"/api/musik/alben/{aid}/bild", params={"nur_wenn_leer": True}, content=gif).status_code == 200
    assert client.get(f"/api/musik/alben/{aid}/bild").content == png          # das erste bleibt
    assert client.get("/api/musik/titel/fremd/alben").status_code == 404


def test_kuenstler_ohne_titel_tragen_keine_alben(client, tmp_path):
    from app.database import db_session
    from app.services.musik import bestand
    for i in range(2):
        _hoch(client, _ton(tmp_path / f"e{i}.mp3", kuenstler="Elton John", titel=f"Lied {i}", album="The Captain And The Kid", nummer=i + 1))
    _hoch(client, _ton(tmp_path / "s1.mp3", kuenstler="Argy", titel="Eins", album="Editopia", albumkuenstler="Argy, TMB", nummer=1))
    _hoch(client, _ton(tmp_path / "s2.mp3", kuenstler="Quell", titel="Zwei", album="Editopia", albumkuenstler="Argy, TMB", nummer=2))
    with db_session() as conn:                       # Stand einer älteren Übernahme: je Ordner ein Albumkünstler mit Nummer
        alt = conn.execute("SELECT album_id, titel_id FROM musik_albumplatz p JOIN musik_album a ON a.id = p.album_id "
                           "WHERE a.titel = 'The Captain And The Kid' ORDER BY p.nummer").fetchall()
        for nr, (album_id, titel_id) in zip(("005", "006"), alt):
            kid, sch = bestand.kuenstler_fuer(conn, f"{nr} Elton John")
            neu = bestand.album_fuer(conn, "The Captain And The Kid", kid, sch, None)
            conn.execute("UPDATE musik_albumplatz SET album_id = ? WHERE titel_id = ?", (neu, titel_id))
        conn.execute("DELETE FROM musik_album WHERE id NOT IN (SELECT album_id FROM musik_albumplatz)")
    assert len(client.get("/api/musik/alben").json()) == 3
    assert bestand.alben_richten() == 3
    namen = {k["name"] for k in client.get("/api/musik/kuenstler").json()}
    assert not {"005 Elton John", "006 Elton John", "Argy, TMB"} & namen
    alben = {a["titel"]: a for a in client.get("/api/musik/alben").json()}
    assert alben["The Captain And The Kid"]["kuenstler"] == "Elton John" and alben["The Captain And The Kid"]["titelzahl"] == 2
    assert alben["Editopia"]["kuenstler_id"] is None                     # mehrere Künstler: Sampler
    assert bestand.alben_richten() == 0


def test_titel_bearbeiten_deuten_datei_speichern_vereinen(client, tmp_path):
    """RAD-182 (18.12.2026): Angaben je Titel bearbeiten, Vorschläge aus Datei und Deutung, Vereinigung mit gleichem Titel."""
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="1M1", titel="Junkie XL - I See Church (Japan Exclusive)"))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Junkie XL", titel="Alita", album="Alita: Battle Angel", nummer=1, frequenz=500))
    bearb = client.get(f"/api/musik/titel/{a['titel_id']}/bearbeitung").json()
    assert bearb["jetzt"]["kuenstler"] == "1M1" and bearb["album_id"] is None and bearb["pfad"] == a["pfad"]
    assert (bearb["gedeutet"]["kuenstler"], bearb["gedeutet"]["titel"], bearb["gedeutet"]["zusatz"]) == ("Junkie XL", "I See Church", "Japan Exclusive")
    datei = client.get(f"/api/musik/titel/{a['titel_id']}/angaben-der-datei").json()
    assert datei["kuenstler"] == "1M1"

    angaben = {"titel": "I See Church", "zusatz": "Japan Exclusive", "kuenstler": "Junkie XL", "album": "Alita: Battle Angel",
               "nummer": 17, "jahr": 2019, "genre": "Filmmusik"}
    r = client.put(f"/api/musik/titel/{a['titel_id']}", json={"angaben": angaben, "fassung_id": bearb["fassung_id"]})
    assert r.status_code == 200, r.text
    t = r.json()
    assert (t["titel"], t["kuenstler"], t["nummer"]) == ("I See Church", "Junkie XL", None)
    namen = [k["name"] for k in client.get("/api/musik/kuenstler").json()]
    assert namen == ["Junkie XL"]                                     # 1M1 hat keine Titel mehr und verschwindet
    album = client.get(f"/api/musik/alben/{t['album_id']}").json()
    assert [x["titel"] for x in album["titel_liste"]] == ["Alita", "I See Church"] and album["jahr"] == 2019
    fass = client.get(f"/api/musik/titel/{t['id']}/fassungen").json()
    assert fass[0]["pfad"] == "Musik/Junkie XL/Alita Battle Angel/17 I See Church (Japan Exclusive).mp3" and fass[0]["zusatz"] == "Japan Exclusive"
    assert client.get(f"/api/musik/titel/{t['id']}/bearbeitung").json()["jetzt"]["genre"] == "Filmmusik"

    # heißt ein Titel danach wie ein anderer desselben Künstlers, werden beide eins
    c = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="JXL", titel="I see church", frequenz=600))
    client.post(f"/api/musik/titel/{c['titel_id']}/gespielt")
    bc = client.get(f"/api/musik/titel/{c['titel_id']}/bearbeitung").json()
    r = client.put(f"/api/musik/titel/{c['titel_id']}", json={"angaben": {**bc["jetzt"], "kuenstler": "Junkie XL"}})
    assert r.status_code == 200 and r.json()["id"] == t["id"]
    nach = client.get(f"/api/musik/titel/{t['id']}/fassungen").json()
    assert len(nach) == 2 and client.get(f"/api/musik/titel/{c['titel_id']}/bearbeitung").status_code == 404
    assert client.get("/api/musik/listen/magisch-zuletzt").json()["titel_liste"][0]["id"] == t["id"]


def test_musikdienst_suche_passende_laenge_und_album(client, monkeypatch):
    from app.services.musik import bearbeiten, netzbilder

    async def holen(_c, weg, **_p):
        if weg == "/search/track":
            return {"data": [{"title": "Other", "duration": 100, "artist": {"name": "X"}, "album": {"id": 9, "title": "Y"}},
                             {"title": "I See Church", "duration": 349, "artist": {"name": "Junkie XL"},
                              "album": {"id": 7, "title": "Alita: Battle Angel (Original Motion Picture Soundtrack)"}}]}
        if weg == "/search/album":
            return {"data": [{"id": 7, "title": "Alita: Battle Angel (Original Motion Picture Soundtrack)", "artist": {"name": "Junkie XL"},
                              "nb_tracks": 3}]}
        if weg == "/album/7":
            return {"title": "Alita: Battle Angel (Original Motion Picture Soundtrack)", "artist": {"name": "Junkie XL"},
                    "release_date": "2019-02-15", "genres": {"data": [{"name": "Filme/Videospiele"}, {"name": "Filmmusik"}]},
                    "tracks": {"data": [{"title": "A Discovery", "artist": {"name": "Junkie XL"}},
                                        {"title": "I See Church", "artist": {"name": "Junkie XL"}}]}}
        return {}

    async def netz():
        return None

    monkeypatch.setattr(netzbilder, "dienst_holen", holen)
    monkeypatch.setattr(netzbilder, "netz", netz)
    treffer = client.get("/api/musik/musikdienst/suche", params={"q": "Junkie XL I See Church", "dauer_s": 349.0, "titel": "I See Church"}).json()
    erster = treffer[0]
    assert erster["art"] == "titel" and erster["passt"] and erster["angaben"]["nummer"] == 2
    assert (erster["angaben"]["jahr"], erster["angaben"]["genre"], erster["angaben"]["albumkuenstler"]) == (2019, "Filmmusik", "Junkie XL")
    album = next(t for t in treffer if t["art"] == "album")
    assert album["passt"] and album["angaben"]["nummer"] == 2 and album["angaben"]["album"].startswith("Alita")
    assert treffer[-1]["name"] == "Other"
    assert bearbeiten.DIENST_SPIEL_S >= 1


def test_kuenstlernamen_in_schichten_deuten(client, tmp_path):
    """RAD-182 (18.12.2026: "macht aus einem künstler duzende", "mehrschichtig und ausschlüsse, bekannte künstler ist gutes
    matching", "es gibt keine Gäste in Künstlernamen", "100% sichere nicht einbeziehen"): jede Schicht mit einem Fall aus
    dem Bestand; der Rest des Namens fällt weg, vom Archiv Bestätigtes und echte Namen bleiben."""
    from app.database import db_session
    from app.services.musik import bestand

    def eintragen(conn, name: str, titel: str, album: str = "") -> str:
        kid, sch = bestand.kuenstler_fuer(conn, name)
        tid, _ = bestand.titel_fuer(conn, kid, sch, titel, 200)
        if album:
            bestand.platz_setzen(conn, bestand.album_fuer(conn, album, kid, sch, None), tid, 1, 1)
        return kid

    with db_session() as conn:
        # Anker: bekannte Künstler mit eigenem Album
        for name, titel, album in (("50 Cent", "In da Club", "Get Rich"), ("Robert Miles", "Children", "Dreamland"),
                                   ("Nik Kershaw", "Wouldn't It Be Good", "Human Racing"), ("Eminem", "Not Afraid", "Recovery"),
                                   ("Lady Gaga", "Just Dance", "The Fame"), ("Ich und Ich", "Stark", "Vom selben Stern"),
                                   ("JoJo", "Leave (Get Out)", "Into the Now"), ("Chicane", "Saltwater", "Behind the Sun"),
                                   ("16Volt", "Motorskill", "Wisdom")):
            eintragen(conn, name, titel, album)
        # vom Archiv bestätigt: bleibt, obwohl Robert Miles darin steckt
        kid = eintragen(conn, "Robert Miles, Trilok Gurtu", "Golden Rust", "Miles Gurtu")
        conn.execute("INSERT INTO musik_abgleich (album_id, gefunden) SELECT id, 1 FROM musik_album WHERE kuenstler_id = ?", (kid,))
        # Altbestand vor den Regeln
        for name, titel in (("50 Cent, Akon", "I'll Still Kill"), ("Argy, Mama", "Aria"), ("Argy, TMB", "Pantera"),
                            ("Simon & Garfunkel", "Boxer"), ("Fedez, Robert Miles", "Bimbi per strada (Children)"),
                            ("Eminem Whoo Kid", "Mixtape Intro"), ("Nik Kershaw Band", "Dancing Girls"),
                            ("Nik Kershaw - I Won't", "Let The Sun Go Down On Me"), ("Rosenstein - Wagener", "Clouds"),
                            ("Butch U - Topic", "Get Low"), ("LadyGagaVEVO", "Poker Face"),
                            ("Nik Kershaw (feat. Elton John)", "Old Friends"), ("Nik Kershaw The Riddle (get tune.net)", "Unknown"),
                            ("Du erinnerst mich an Liebe Ich und Ich", "Du erinnerst mich an Liebe"),
                            ("K-Ci & JoJo", "All My Life"), ("Chicane with Máire Brennan", "Saltwater"), ("16 Volt", "Breathe")):
            eintragen(conn, name, titel)
        eintragen(conn, "C & C Music Factory", "Gonna Make You Sweat", "Gonna Make You Sweat")   # Album nennt ihn selbst: bleibt
    vorschau = {z["name"]: (z["ziel"], z["grund"]) for z in client.get("/api/musik/zusammenfuehrungen").json()}
    assert vorschau == {
        "50 Cent, Akon": ("50 Cent", "anker"), "Argy, Mama": ("Argy", "haeufig"), "Argy, TMB": ("Argy", "haeufig"),
        "Fedez, Robert Miles": ("Robert Miles", "anker"), "Eminem Whoo Kid": ("Eminem", "fremd"),
        "Nik Kershaw - I Won't": ("Nik Kershaw", "anker"), "Butch U - Topic": ("Butch U", "kanal"),
        "LadyGagaVEVO": ("Lady Gaga", "kanal"), "Nik Kershaw (feat. Elton John)": ("Nik Kershaw", "klammer"),
        "Nik Kershaw The Riddle (get tune.net)": ("Nik Kershaw", "platzhalter"),
        "Du erinnerst mich an Liebe Ich und Ich": ("Ich und Ich", "titel_vorn"),
        "Chicane with Máire Brennan": ("Chicane", "anker"), "16 Volt": ("16Volt", "schreibweise")}   # "K-Ci & JoJo" ist ein Duo, nicht JoJo
    ids = [z["kuenstler_id"] for z in client.get("/api/musik/zusammenfuehrungen").json()]
    assert client.post("/api/musik/zusammenfuehrungen", json={"kuenstler_ids": ids}).json()["zahl"] == 13
    assert client.get("/api/musik/zusammenfuehrungen").json() == []
    namen = sorted(k["name"] for k in client.get("/api/musik/kuenstler").json())
    assert namen == ["16Volt", "50 Cent", "Argy", "Butch U", "C & C Music Factory", "Chicane", "Eminem", "Ich und Ich", "JoJo", "K-Ci & JoJo", "Lady Gaga",
                     "Nik Kershaw", "Nik Kershaw Band",
                     "Robert Miles", "Robert Miles, Trilok Gurtu", "Rosenstein - Wagener", "Simon & Garfunkel"]
    titel = {t["titel"]: (t["kuenstler"], t["gaeste"]) for t in client.get("/api/musik/titel", params={"grenze": 100}).json()}
    assert titel["The Riddle"] == ("Nik Kershaw", "") and "Unknown" not in titel        # der Titel stand im Namen
    assert titel["Bimbi per strada (Children)"] == ("Robert Miles", "")                 # der Rest wird kein Gast
    # neue Übernahmen folgen denselben Schichten
    for datei, kuenstler, ttl, albumkuenstler, album, erwartet in (
            ("b.mp3", "50 Cent, Snoop Dogg", "P.I.M.P.", "", "", "50 Cent"),
            ("c.mp3", "Secret Garden, Cathrine Iversen", "Sigma", "Secret Garden", "Winter Poem", "Secret Garden"),
            ("d.mp3", "Nik Kershaw - The Riddle", "Wide Boy", "", "", "Nik Kershaw")):
        neu = _hoch(client, _ton(tmp_path / datei, kuenstler=kuenstler, titel=ttl, album=album, nummer=1 if album else 0,
                                 albumkuenstler=albumkuenstler, frequenz=300 + len(datei) * 50 + ord(datei[0])))
        t = next(x for x in client.get("/api/musik/titel", params={"grenze": 100}).json() if x["id"] == neu["titel_id"])
        assert (t["kuenstler"], t["gaeste"]) == (erwartet, "")


def test_falscher_liedtext_waehlen_bearbeiten_verwerfen(client, tmp_path, monkeypatch):
    """RAD-182 (18.12.2026): andere Treffer zur Wahl, von Hand gilt fest (keine Begleitdatei ersetzt ihn), verwerfen."""
    from app.services.musik import liedtext
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nena", titel="Irgendwie", sekunden=3))
    tid = a["titel_id"]

    class Probe:
        async def suchen(self, kuenstler, titel, album, dauer_s):
            return "Falsch"

        async def kandidaten(self, suche):
            return [liedtext.Kandidat(kuenstler="Nena", titel="Irgendwie (Live)", dauer_s=300, zeitlich=False, text="Live"),
                    liedtext.Kandidat(kuenstler="Nena", titel="Irgendwie", dauer_s=3, zeitlich=True, text="[00:01.00]Richtig")]

    monkeypatch.setattr(liedtext, "dienst_von", lambda: Probe())
    assert client.get(f"/api/musik/titel/{tid}/liedtext").json()["zeilen"][0]["text"] == "Falsch"
    kand = client.get(f"/api/musik/titel/{tid}/liedtext/kandidaten").json()
    assert kand[0]["titel"] == "Irgendwie" and kand[0]["zeitlich"]                    # passende Länge zuerst
    r = client.put(f"/api/musik/titel/{tid}/liedtext/hand", json={"text": kand[0]["text"]}).json()
    assert r["herkunft"] == "hand" and r["zeitlich"]
    assert client.put(f"/api/musik/titel/{tid}/liedtext", content="Aus Begleitdatei".encode()).json()["gesetzt"] is False
    assert client.get(f"/api/musik/titel/{tid}/liedtext").json()["zeilen"][0]["text"] == "Richtig"
    assert client.delete(f"/api/musik/titel/{tid}/liedtext").json()["herkunft"] == "keiner"
    assert client.get(f"/api/musik/titel/{tid}/liedtext").json()["zeilen"] == []
    assert client.put(f"/api/musik/titel/{tid}/liedtext/hand", json={"text": " "}).status_code == 422


def test_leiste_ordnungen(client, tmp_path):
    """Linke Leiste (18.12.2026): jede Ordnung antwortet für Künstler und Alben, Titelzahl ordnet absteigend."""
    _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Abba", titel="Eins", frequenz=500))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Zappa", titel="Zwei", frequenz=600))
    _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Zappa", titel="Drei", frequenz=700))
    for o in ("name", "titel", "neu", "gehoert", "zuletzt", "jahr", "zufall"):
        for art in ("kuenstler", "alben"):
            assert client.get(f"/api/musik/{art}", params={"ordnung": o}).status_code == 200, (art, o)
    assert [k["name"] for k in client.get("/api/musik/kuenstler", params={"ordnung": "titel"}).json()][0] == "Zappa"
    assert client.get("/api/musik/kuenstler", params={"ordnung": "quatsch"}).status_code == 422


def test_aehnliches_konventionell_und_ki(client, tmp_path, monkeypatch):
    """RAD-182 (18.12.2026): ohne Leitstelle greift der konventionelle Weg und sagt warum; mit Einbettungen die KI."""
    import asyncio
    from app.database import db_session
    from app.services.musik import aehnlich
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Enjoy", frequenz=500))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Covenant", titel="Bullet", frequenz=600))
    c = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Heino", titel="Blau", frequenz=700))
    with db_session() as conn:
        conn.execute("UPDATE musik_titel SET genre = 'Synthpop' WHERE id IN (?, ?)", (a["titel_id"], b["titel_id"]))
        conn.execute("UPDATE musik_titel SET genre = 'Schlager' WHERE id = ?", (c["titel_id"],))
    monkeypatch.setattr(aehnlich, "leitstelle", lambda: None)
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"]}).json()
    assert r["weg"] == "konventionell" and r["grund"] == "ohne_leitstelle"
    assert [t["titel"] for t in r["titel"]] == ["Bullet"]                       # gleiches Genre, Heino passt nicht

    class Einb:
        def __init__(self, v): self.vektoren = v

    class Probe:
        async def einbetten(self, texte, modell=None, titel=""):
            return Einb([[1.0, 0.1] if "Synthpop" in x else [0.0, 1.0] for x in texte])

    monkeypatch.setattr(aehnlich, "leitstelle", lambda: Probe())
    monkeypatch.setattr(aehnlich, "modell", lambda: "probe-modell")
    monkeypatch.setattr(aehnlich.Raum, "anstossen", lambda self, name, fehlt, schleife: None)
    aehnlich.MERKMALE.matrix.clear()
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"]}).json()
    assert r["weg"] == "konventionell" and r["grund"] == "lernt" and r["merkmale"]["gelernt"] == 0 and r["merkmale"]["gesamt"] == 3
    asyncio.run(aehnlich.MERKMALE.nachholen("probe-modell"))
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"]}).json()
    assert r["weg"] == "ki" and r["merkmale"]["gelernt"] == 3 and [t["titel"] for t in r["titel"]][0] == "Bullet"
    monkeypatch.setattr(aehnlich, "ki_an", lambda: False)
    assert client.get("/api/musik/aehnliches", params={"kuenstler_id": r["titel"][0]["kuenstler_id"]}).json()["grund"] == "abgeschaltet"
    assert client.get("/api/musik/aehnliches").status_code == 422


def test_liedtext_originalsprache_vor_uebersetzung():
    """18.12.2026: Rammstein kam auf Englisch; der Text, der seinen Titel enthält, gewinnt vor der Übersetzung."""
    from app.services.musik.liedtext import rang
    titel = "Wollt ihr das Bett in Flammen sehen"
    englisch = "Do you want to see the bed in flames"
    deutsch = "Wollt ihr das Bett in Flammen sehen\\nWollt ihr in Haut und Haaren untergehen"
    kandidaten = [(englisch, 200, True), (deutsch, 200, False)]
    kandidaten.sort(key=lambda k: rang(titel, k[0], k[1], k[2], 200))
    assert kandidaten[0][0] == deutsch


def test_liedtext_gehoert_wird_zu_zeilen():
    """RAD-182: Gehörte Abschnitte werden Zeilen mit Zeitmarken; zu lange teilen sich an der größten Pause."""
    from appkern.leitstelle import GehoertesSegment, GehoertesWort
    from app.services.musik import gehoert
    w = lambda t, a: GehoertesWort(wort=t, start=a, ende=a + 0.3)  # noqa: E731
    kurz = GehoertesSegment(start=1.0, ende=3.0, text="Mein Weg geht weiter", woerter=[w("Mein", 1.2), w("Weg", 1.6), w("geht", 2.0), w("weiter", 2.4)])
    worte = "eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf".split()
    lang = GehoertesSegment(start=10.0, ende=20.0, text=" ".join(worte) + " und noch viel mehr Text dahinter",
                            woerter=[w(x, 10 + i * 0.5 + (2.0 if i >= 6 else 0)) for i, x in enumerate(worte)])
    ohne = GehoertesSegment(start=30.0, ende=31.0, text="  la la  ")
    zeilen = gehoert.zeilen_aus([kurz, lang, ohne])
    assert zeilen[0] == (1.2, "Mein Weg geht weiter")
    assert zeilen[1] == (10.0, "eins zwei drei vier fünf sechs") and zeilen[2] == (15.0, "sieben acht neun zehn elf zwölf")
    assert zeilen[3] == (30.0, "la la")
    assert gehoert.als_lrc(zeilen[:1]) == "[00:01.20]Mein Weg geht weiter"


def test_liedtext_gehoert_trennt_an_satzenden_und_laesst_erfundenes_weg():
    """RAD-182 (gemessen an "!Distain - Mein Weg"): "...verlässt mich nicht. Du" wird zwei Zeilen; "Vielen Dank." fällt weg."""
    from appkern.leitstelle import GehoertesSegment, GehoertesWort
    from app.services.musik import gehoert
    worte = [("Doch", 53.0), ("das,", 53.4), ("was", 53.8), ("war,", 54.1), ("verlässt", 54.6), ("mich", 55.2), ("nicht.", 55.6), ("Du", 57.9)]
    s = GehoertesSegment(start=53.0, ende=58.2, text=" ".join(w for w, _ in worte),
                         woerter=[GehoertesWort(wort=w, start=a, ende=a + 0.3) for w, a in worte])
    dank = GehoertesSegment(start=244.0, ende=245.0, text="Vielen Dank.")
    assert gehoert.zeilen_aus([s, dank]) == [(53.0, "Doch das, was war, verlässt mich nicht."), (57.9, "Du")]


def test_liedzeilen_des_modells_gelten_nur_mit_denselben_woertern():
    """RAD-182: das Textmodell setzt nur Umbrüche; Zeiten und Text kommen aus dem Gehörten, ein geändertes Wort verwirft alles."""
    from app.services.musik import gehoert
    w = [(57.0, 57.4, "Mein"), (57.5, 57.9, "Weg"), (58.0, 58.3, "schlägt"), (58.4, 59.0, "Wurzeln"), (59.1, 60.0, "überall"),
         (62.0, 62.5, "Mein"), (62.6, 63.0, "Handeln"), (63.1, 63.5, "reißt"), (63.6, 63.8, "der"), (64.0, 64.6, "Zukunft"),
         (64.7, 65.3, "entgegen"), (65.4, 65.8, "Kann"), (65.9, 66.1, "ich"), (66.2, 66.5, "je"), (66.6, 67.3, "beenden,")]
    gesetzt = ["Mein Weg schlägt Wurzeln überall", "Mein Handeln reißt der Zukunft entgegen.", "Kann ich je beenden"]
    assert gehoert.zeilen_nach(w, gesetzt) == [(57.0, "Mein Weg schlägt Wurzeln überall"),
                                               (62.0, "Mein Handeln reißt der Zukunft entgegen"), (65.4, "Kann ich je beenden,")]
    assert gehoert.zeilen_nach(w, ["Mein Weg schlägt Wurzeln überall", "Mein Handeln reißt die Zukunft entgegen Kann ich je beenden"]) is None
    assert gehoert.zeilen_nach(w, ["Mein Weg schlägt Wurzeln überall"]) is None


def test_zu_lange_liedzeile_teilt_sich_am_komma():
    from app.services.musik import gehoert
    satz = "Einen Ort der Ruhe kenn ich nicht, bei Tag und Nacht stets unterwegs.".split()
    w = [(75.0 + i * 0.5, 75.4 + i * 0.5, x) for i, x in enumerate(satz)]
    assert gehoert.zeilen_nach(w, [" ".join(satz)]) == [(75.0, "Einen Ort der Ruhe kenn ich nicht,"), (78.5, "bei Tag und Nacht stets unterwegs.")]


def test_aehnliches_nach_verlauf_und_liedtext(client, tmp_path, monkeypatch):
    """RAD-182 (18.12.2026): Methode wählbar; Verlauf zählt Nähe beim Hören, Liedtext eigene Einbettungen; greift die
    gewählte nicht, springen die Merkmale ein und die Antwort sagt warum."""
    import asyncio
    from app.database import db_session
    from app.services.musik import aehnlich
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Depeche Mode", titel="Enjoy", frequenz=500))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Covenant", titel="Bullet", frequenz=600))
    c = _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Heino", titel="Blau", frequenz=700))
    monkeypatch.setattr(aehnlich, "leitstelle", lambda: None)
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "verlauf"}).json()
    assert r["methode"] == "verlauf" and r["ausweich"] == "wenig_verlauf" and r["weg"] == "konventionell"
    with db_session() as conn:
        for i, (t, zeit) in enumerate([(a, "2026-12-18 10:00:00"), (c, "2026-12-18 10:04:00"), (b, "2026-12-18 10:30:00"),
                                       (b, "2026-12-18 13:00:00")]):
            conn.execute("INSERT INTO musik_abspiel (id, titel_id, zeit) VALUES (?, ?, ?)", (f"p{i}", t["titel_id"], zeit))
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "verlauf"}).json()
    assert r["weg"] == "verlauf" and r["ausweich"] == "" and [t["titel"] for t in r["titel"]] == ["Blau", "Bullet"]
    client.post(f"/api/musik/titel/{c['titel_id']}/gespielt")
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM musik_abspiel WHERE titel_id = ?", (c["titel_id"],)).fetchone()[0] == 2

    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "liedtext"}).json()
    assert r["ausweich"] == "ohne_leitstelle" and r["grund"] == "ohne_leitstelle"
    with db_session() as conn:
        conn.executemany("INSERT INTO musik_liedtext (titel_id, herkunft, text) VALUES (?, 'hand', ?)",
                         [(a["titel_id"], "[00:01.00]Nacht und Stadt\n[00:04.00]Licht"), (b["titel_id"], "Nacht und Stadt")])

    class Einb:
        def __init__(self, v): self.vektoren = v

    class Probe:
        async def einbetten(self, texte, modell=None, titel=""):
            return Einb([[1.0, 0.0] if "Nacht" in x else [0.0, 1.0] for x in texte])

    monkeypatch.setattr(aehnlich, "leitstelle", lambda: Probe())
    monkeypatch.setattr(aehnlich, "modell", lambda: "probe-modell")
    monkeypatch.setattr(aehnlich.Raum, "anstossen", lambda self, name, fehlt, schleife: None)
    aehnlich.LIEDTEXT.matrix.clear()
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "liedtext"}).json()
    assert r["ausweich"] == "liedtext_lernt" and r["liedtext"] == {"gelernt": 0, "gesamt": 2, "meldung": ""}
    asyncio.run(aehnlich.LIEDTEXT.nachholen("probe-modell"))
    with db_session() as conn:
        assert conn.execute("SELECT merkmal FROM musik_einbettung WHERE titel_id = ? AND modell = 'liedtext:probe-modell'",
                            (a["titel_id"],)).fetchone()[0] == "Nacht und Stadt / Licht"
    r = client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "liedtext"}).json()
    assert r["weg"] == "liedtext" and [t["titel"] for t in r["titel"]] == ["Bullet"]
    r = client.get("/api/musik/aehnliches", params={"titel_id": c["titel_id"], "methode": "liedtext"}).json()
    assert r["ausweich"] == "ohne_liedtext"
    with db_session() as conn:                       # Liedtext verworfen: der nächste Lauf räumt die Einbettung weg
        conn.execute("UPDATE musik_liedtext SET herkunft = 'keiner', text = '' WHERE titel_id = ?", (b["titel_id"],))
    asyncio.run(aehnlich.LIEDTEXT.nachholen("probe-modell"))
    assert aehnlich.LIEDTEXT.zaehlen("probe-modell") == (1, 1)
    assert client.get("/api/musik/aehnliches", params={"titel_id": a["titel_id"], "methode": "quatsch"}).status_code == 422


def _export(client, quelle: str, kennung: str, format: str) -> dict:
    auftrag = client.post("/api/musik/export", json={"quelle": quelle, "id": kennung, "format": format})
    assert auftrag.status_code == 202, auftrag.text
    for _ in range(400):
        stand = client.get(f"/api/v1/auftraege/{auftrag.json()['id']}").json()
        if stand["zustand"] not in ("wartet", "laeuft"):
            assert stand["zustand"] == "fertig", stand
            return stand
        time.sleep(0.05)
    raise AssertionError("Export endet nicht")


def test_export_album_als_mp3_mit_wiedergabeliste_und_titel_im_original(client, tmp_path):
    flac = _hoch(client, _ton(tmp_path / "a.flac", kuenstler="Yazoo", titel="Only You", album="Upstairs", nummer=1, flac=True))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Yazoo", titel="Don't Go", album="Upstairs", nummer=2, frequenz=500))
    album_id = client.get(f"/api/musik/titel/{flac['titel_id']}/alben").json()[0]["id"]

    vorschau = client.get("/api/musik/export/vorschau", params={"quelle": "album", "id": album_id}).json()
    assert (vorschau["titel"], vorschau["verlustfrei"], vorschau["ohne_datei"]) == (2, 1, 0)
    mp3_datei = (tmp_path / "b.mp3").stat().st_size        # verlustbehaftet geht unverändert mit, FLAC: 3 s zu 256 kbit/s
    assert vorschau["groesse_mp3"] == mp3_datei + 3 * 256 * 125

    stand = _export(client, "album", album_id, "mp3")
    assert stand["ergebnis"]["titel"] == 2 and stand["ergebnis"]["datei"] == "Yazoo - Upstairs (MP3).zip"
    paket = client.get(f"/api/musik/export/{stand['id']}/datei")
    assert paket.status_code == 200
    with zipfile.ZipFile(io.BytesIO(paket.content)) as zf:
        namen = zf.namelist()
        assert namen[:2] == ["01 Yazoo - Only You.mp3", "02 Yazoo - Don't Go.mp3"]
        assert zf.read("Yazoo - Upstairs.m3u8").decode().splitlines()[1:3] == ["#EXTINF:3,Yazoo - Only You", "01 Yazoo - Only You.mp3"]

    einzeln = client.get(f"/api/musik/titel/{flac['titel_id']}/datei")
    assert einzeln.status_code == 200 and einzeln.content[:4] == b"fLaC"
    assert quote("Yazoo - Only You.flac") in einzeln.headers["content-disposition"]
    assert client.get("/api/musik/export/..%2Fx/datei").status_code == 404

    with db_session() as conn:                      # eine Datei fehlt in der Ablage: nur dieser Titel bleibt weg
        conn.execute("UPDATE musik_fassung SET pfad = 'Musik/fehlt.flac' WHERE titel_id = ?", (flac["titel_id"],))
    stand = _export(client, "album", album_id, "original")
    assert stand["ergebnis"]["titel"] == 1 and stand["ergebnis"]["fehlend"] == ["Yazoo - Only You"]


def test_export_dateiname_ohne_pfadzeichen():
    assert export.dateiname('AC/DC: "Back" in Black?.') == "AC_DC_ _Back_ in Black_"
    assert export.dateiname("...") == "Musik"


def test_sammelalbum_fuer_kuenstler_ohne_album(client, tmp_path):
    """RAD-182 (18.12.2026: "künstler die garkein album haben kommen zudem in eine sammelalbum mixed"): ein gemeinsames
    Sammelalbum; bekommt der Künstler ein Album, verlässt er es; Scheinalben "_Einzeltitel" lösen sich auf."""
    from app.database import db_session
    from app.services.musik import bestand
    _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Rockwell", titel="Somebody's Watching Me"))
    _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="Indila", titel="Tourner dans le vide", album="Mini World"))
    alben = {a["titel"]: a for a in client.get("/api/musik/alben").json()}
    assert alben["Mixed"]["sammel"] and alben["Mixed"]["kuenstler"] is None and alben["Mixed"]["titelzahl"] == 1
    # ein Scheinalbum aus der Zeit vor der Regel löst sich auf, sein Titel landet im Sammelalbum
    with db_session() as conn:
        kid, sch = bestand.kuenstler_fuer(conn, "Genesis")
        tid, _ = bestand.titel_fuer(conn, kid, sch, "Mama", 300)
        bestand.platz_setzen(conn, bestand.album_fuer(conn, "_Einzeltitel", kid, sch, None), tid, 1, 1)
        assert bestand.scheinalben_aufloesen(conn) == 1
    alben = {a["titel"]: a for a in client.get("/api/musik/alben").json()}
    assert "_Einzeltitel" not in alben and alben["Mixed"]["titelzahl"] == 2
    # bekommt Rockwell ein Album, verlässt er das Sammelalbum
    _hoch(client, _ton(tmp_path / "c.mp3", kuenstler="Rockwell", titel="Obscene Phone Caller", album="Captured"))
    alben = {a["titel"]: a for a in client.get("/api/musik/alben").json()}
    assert alben["Mixed"]["titelzahl"] == 1


def test_leiste_seitenweise_mit_zahl_und_albumsuche(client, tmp_path):
    """RAD-182 (18.12.2026: "woher kommt diese zahl", "dynamisch nachladen", "suchbegriff findet album nicht"): Seiten
    setzen sich lückenlos fort, auch gemischt; die Zahl zählt alles; die Künstlersuche findet über den Albumnamen."""
    from app.database import db_session
    from app.services.musik import bestand
    with db_session() as conn:
        for i in range(25):
            kid, sch = bestand.kuenstler_fuer(conn, f"Künstler {i:02d}")
            tid, _ = bestand.titel_fuer(conn, kid, sch, f"Titel {i}", 200)
            bestand.platz_setzen(conn, bestand.album_fuer(conn, "Minor Earth, Major Sky" if i == 7 else f"Album {i}", kid, sch, None), tid, 1, 1)
    for ordnung in ("name", "zufall"):
        seiten = [client.get("/api/musik/kuenstler", params={"grenze": 10, "ab": ab, "ordnung": ordnung, "saat": 42}).json()
                  for ab in (0, 10, 20)]
        ids = [k["id"] for s in seiten for k in s]
        assert len(ids) == 25 and len(set(ids)) == 25
    assert client.get("/api/musik/kuenstler-zahl").json() == {"zahl": 25}
    assert [k["name"] for k in client.get("/api/musik/kuenstler", params={"suche": "minor"}).json()] == ["Künstler 07"]
    assert client.get("/api/musik/kuenstler-zahl", params={"suche": "minor"}).json() == {"zahl": 1}
    assert client.get("/api/musik/alben-zahl", params={"suche": "minor"}).json() == {"zahl": 1}


def test_kuenstler_umbenennen_und_zusammenfuehren(client, tmp_path):
    """RAD-182 (18.12.2026: "baue bitte bearbeitung ein, es gibt künstler 04 nicht"): Vorschau zeigt die Folge, ein Name
    eines anderen Künstlers führt beide zusammen, ein neuer Name gilt von Hand und wird nicht mehr umgedeutet."""
    a = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="Nirvana", titel="Lithium"))
    b = _hoch(client, _ton(tmp_path / "b.mp3", kuenstler="04", titel="Polly", frequenz=500))
    ids = {k["name"]: k["id"] for k in client.get("/api/musik/kuenstler").json()}
    v = client.get(f"/api/musik/kuenstler/{ids['04']}/umbenennen", params={"name": "nirvana"}).json()
    assert (v["neu"], v["ziel_id"], v["titelzahl"], v["ziel_titel"]) == ("Nirvana", ids["Nirvana"], 1, 1)
    assert client.put(f"/api/musik/kuenstler/{ids['04']}/name", json={"name": "nirvana"}).json()["ziel_id"] == ids["Nirvana"]
    titel = {t["id"]: t["kuenstler"] for t in client.get("/api/musik/titel").json()}
    assert titel[a["titel_id"]] == titel[b["titel_id"]] == "Nirvana"
    v = client.put(f"/api/musik/kuenstler/{ids['Nirvana']}/name", json={"name": "Nirvana (Band)"}).json()
    assert v["ziel_id"] is None
    assert [k["name"] for k in client.get("/api/musik/kuenstler").json()] == ["Nirvana (Band)"]
    assert client.get("/api/musik/zusammenfuehrungen").json() == []     # von Hand gesetzt: keine Umdeutung


def test_platzhalter_als_kuenstler_sammel_cd(client, tmp_path):
    """RAD-182 (18.12.2026: "sammel-CDs haben keine künstler, sie stecken ja in den teilen"): "<Unbekannt>" als Albumkünstler
    macht das Album zum Sampler; als Titelkünstler liest die Prüfung den echten aus dem Titel, auch ohne Trenner."""
    from app.database import db_session
    from app.services.musik import bestand, pruefung
    with db_session() as conn:
        kid, sch = bestand.kuenstler_fuer(conn, "<Unbekannt>")
        aid = bestand.album_fuer(conn, "The Best of Discopop Vol. 2", kid, sch, None)
        tid, _ = bestand.titel_fuer(conn, kid, sch, "Alice Cooper - Poison", 200)
        bestand.platz_setzen(conn, aid, tid, 1, 1)
        akid, asch = bestand.kuenstler_fuer(conn, "Acylum")
        bestand.platz_setzen(conn, bestand.album_fuer(conn, "Schwarzdekadent", akid, asch, None),
                             bestand.titel_fuer(conn, akid, asch, "Mental Disorder", 200)[0], 1, 1)
        ukid, usch = bestand.kuenstler_fuer(conn, "Unbekannt")
        bestand.titel_fuer(conn, ukid, usch, "Acylum Alone", 200)
        assert bestand.albumkuenstler_richten(conn) == 1
    album = next(a for a in client.get("/api/musik/alben").json() if a["titel"].startswith("The Best"))
    assert album["kuenstler_id"] is None                                   # Sampler
    pruefung.bestand_pruefen()
    neu = {(x["feld"], x["neu"]) for g in client.get("/api/musik/vorschlaege").json() for x in g["aenderungen"]}
    assert {("kuenstler", "Alice Cooper"), ("titel", "Poison"), ("kuenstler", "Acylum"), ("titel", "Alone")} <= neu


def test_albumname_ueber_titelliste(client):
    """RAD-182 (18.12.2026: "sammel-CDs haben keine künstler ... was fehlt ist der albentitel"): Platzhalter erkannt, das
    Album mit den meisten Titeln gewählt (nie ein einzelner Treffer), der Name als Vorschlag angenommen."""
    from app.database import db_session
    from app.services.musik import abgleich, bestand, vorschlaege
    from app.services.musik.schluessel import kein_albumname
    assert kein_albumname("<Unbekannt>") and kein_albumname("Unbekanntes Album (27.08.2018 00:52:14)")
    assert not kein_albumname("Unknown Pleasures") and not kein_albumname("Bodypop")
    disco, hits = ("1", "The Best of Discopop Vol. 2"), ("2", "Hits der 80er")
    assert abgleich.album_waehlen([[disco, hits], [disco], [disco], [hits]]) == disco
    assert abgleich.album_waehlen([[disco], [], [], []]) is None                  # ein Treffer reicht nie
    assert abgleich.album_waehlen([[disco, hits], [hits], [], [], [], []]) is None  # weniger als die Hälfte
    with db_session() as conn:
        kid, sch = bestand.kuenstler_fuer(conn, "<Unbekannt>")
        aid = bestand.album_fuer(conn, "<Unbekannt>", None, "", None)
        for n, titel in enumerate(("Alice Cooper - Poison", "Falco - Rock Me Amadeus"), 1):
            bestand.platz_setzen(conn, aid, bestand.titel_fuer(conn, kid, sch, titel, 200)[0], 1, n)
    (album_id, platzhalter, spuren), = abgleich.ohne_namen(False)
    assert (album_id, spuren) == (aid, [("Alice Cooper", "Poison"), ("Falco", "Rock Me Amadeus")])
    assert abgleich._namen_vorschlagen(aid, platzhalter, disco[1]) == 1
    v, = [x for g in client.get("/api/musik/vorschlaege").json() for x in g["aenderungen"] if x["feld"] == "album"]
    assert vorschlaege.annehmen([v["id"]]) == 1
    assert any(a["titel"] == disco[1] for a in client.get("/api/musik/alben").json())


def test_kuenstler_bearbeitung_vorschlaege(client):
    """RAD-182 (18.12.2026): das Fenster bietet den in den Titeln genannten Künstler an ("1M1" mit "Tom Holkenborg - ...")."""
    from app.database import db_session
    from app.services.musik import bestand
    with db_session() as conn:
        kid, sch = bestand.kuenstler_fuer(conn, "1M1")
        for titel in ("Tom Holkenborg - Interlude", "Tom Holkenborg - Run"):
            bestand.titel_fuer(conn, kid, sch, titel, 200)
    b = client.get(f"/api/musik/kuenstler/{kid}/bearbeitung").json()
    assert (b["name"], b["titelzahl"], b["aus_titeln"]) == ("1M1", 2, "Tom Holkenborg")


def test_albumname_band_schreibweisen():
    """RAD-182 (18.12.2026, Sampler im Musikarchiv): "Aderlass Vol.8" ist "Aderlass, Volume 8"."""
    from app.services.musik.musikarchiv import gleicher_albumname
    assert gleicher_albumname("Aderlass Vol.8", "Aderlass, Volume 8")
    assert gleicher_albumname("Bodypop (Special Edition)", "Bodypop")
    assert not gleicher_albumname("Aderlass Vol.8", "Aderlass, Volume 7")


def test_album_bearbeiten(client):
    """RAD-182 (18.12.2026: "albumname muss auch wie bei künstler bearbeitbar"): Vorschlag ohne Klammerzusatz, Folge zeigt
    das gleichnamige Album, Speichern vereint beide; Various Artists macht einen Sampler."""
    from app.database import db_session
    from app.services.musik import bestand
    with db_session() as conn:
        kid, sch = bestand.kuenstler_fuer(conn, "Depeche Mode")
        live = bestand.album_fuer(conn, "101 [live]", kid, sch, 1989)
        echt = bestand.album_fuer(conn, "101", kid, sch, 1989)
        bestand.platz_setzen(conn, live, bestand.titel_fuer(conn, kid, sch, "Pimpf", 200)[0], 1, 1)
        bestand.platz_setzen(conn, echt, bestand.titel_fuer(conn, kid, sch, "Behind the Wheel", 300)[0], 1, 2)
    b = client.get(f"/api/musik/alben/{live}/bearbeitung").json()
    assert (b["gedeutet"], b["kuenstler"], b["titelzahl"]) == ("101", "Depeche Mode", 1)
    f = client.get(f"/api/musik/alben/{live}/folge", params={"titel": "101", "kuenstler": "Depeche Mode"}).json()
    assert (f["ziel_id"], f["ziel_titel"], f["titelzahl"]) == (echt, 1, 1)
    neu = client.put(f"/api/musik/alben/{live}/angaben", json={"titel": "101", "jahr": 1989, "kuenstler": "Depeche Mode"}).json()
    assert len(neu["titel_liste"]) == 2
    s = client.put(f"/api/musik/alben/{neu['id']}/angaben", json={"titel": "101", "jahr": 1989, "kuenstler": "Various Artists"}).json()
    assert s["kuenstler_id"] is None


def test_sampler_aus_einzelalben_wird_eins(client):
    """RAD-182 (18.12.2026, "Aderlass Vol.8" in 31 Einzelalben zerfallen): Wird ein Album zum Sampler und gibt es schon
    einen gleichnamigen Sampler, zeigt die Folge ihn als Ziel und Speichern vereint beide; das Sammelalbum bleibt außen vor."""
    from app.database import db_session
    from app.services.musik import bestand
    with db_session() as conn:
        alben = []
        for name, titel in (("Covenant", "Bullet"), ("VNV Nation", "Illusion"), ("Eisbrecher", "Amok")):
            kid, sch = bestand.kuenstler_fuer(conn, name)
            aid = bestand.album_fuer(conn, "Aderlass Vol.8", kid, sch, None)
            bestand.platz_setzen(conn, aid, bestand.titel_fuer(conn, kid, sch, titel, 240)[0], 1, len(alben) + 1)
            alben.append(aid)
    erstes = client.put(f"/api/musik/alben/{alben[0]}/angaben", json={"titel": "Aderlass Vol.8", "kuenstler": ""}).json()
    assert erstes["kuenstler_id"] is None
    f = client.get(f"/api/musik/alben/{alben[1]}/folge", params={"titel": "Aderlass Vol.8", "kuenstler": ""}).json()
    assert (f["ziel_id"], f["ziel_titel"]) == (erstes["id"], 1)
    for aid in alben[1:]:
        s = client.put(f"/api/musik/alben/{aid}/angaben", json={"titel": "Aderlass Vol.8", "kuenstler": "Various Artists"}).json()
    assert s["kuenstler_id"] is None
    assert sorted(t["kuenstler"] for t in s["titel_liste"]) == ["Covenant", "Eisbrecher", "VNV Nation"]
    with db_session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM musik_album WHERE schluessel = ?", (bestand.schluessel("Aderlass Vol.8"),)).fetchone()[0] == 1
    unbekannt = client.get(f"/api/musik/alben/{alben[2]}/folge", params={"titel": "Aderlass Vol.8", "kuenstler": "Niemand Bekanntes"}).json()
    assert unbekannt["ziel_id"] is None
