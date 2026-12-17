"""Musik (RAD-182): übernehmen, Fassungen, Alben, Abspielen, Zuordnen, Löschen und Sperren, Listen."""
from __future__ import annotations

import subprocess
from pathlib import Path
from urllib.parse import quote

import pytest

from app.database import db_session
from app.services.musik.tags import deuten


@pytest.fixture(autouse=True)
def leere_sammlung(request):
    """Die Testdatenbank teilen alle Tests: jeder Musiktest beginnt mit leerer Sammlung."""
    if "client" in request.fixturenames:
        request.getfixturevalue("client")
        with db_session() as conn:
            for tabelle in ("musik_listenplatz", "musik_liste", "musik_sperrsumme", "musik_sperre", "musik_fassung",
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
    assert client.post(f"/api/musik/titel/{mp3['titel_id']}/gespielt").status_code == 204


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


def test_loeschen_sperrt_und_legt_in_den_papierkorb(client, speicher, tmp_path):
    datei = _ton(tmp_path / "a.mp3", kuenstler="Hamidshax", titel="About You")
    t = _hoch(client, datei)
    pfade = client.delete(f"/api/musik/titel/{t['titel_id']}").json()["pfade"]
    assert pfade == [t["pfad"]]
    assert client.get("/api/musik/stand").json()["titel"] == 0
    assert _hoch(client, datei)["art"] == "abgelehnt"
    anders = _hoch(client, _ton(tmp_path / "b.flac", kuenstler="hamidshax", titel="About you", flac=True))
    assert anders["art"] == "abgelehnt"                                          # nach Namen gesperrt, auch als andere Datei
    sperre = client.get("/api/musik/sperren").json()[0]
    assert client.delete(f"/api/musik/sperren/{sperre['id']}").status_code == 204
    assert _hoch(client, datei)["art"] == "neu"


def test_listen(client, tmp_path):
    t = _hoch(client, _ton(tmp_path / "a.mp3", kuenstler="VNV Nation", titel="Illusion"))
    liste = client.post("/api/musik/listen", json={"name": "Abends"}).json()
    voll = client.post(f"/api/musik/listen/{liste['id']}/titel", json={"titel_ids": [t["titel_id"]]}).json()
    assert [x["titel"] for x in voll["titel_liste"]] == ["Illusion"]
    assert client.delete(f"/api/musik/listen/{liste['id']}").status_code == 204
    assert client.get("/api/musik/stand").json()["titel"] == 1


def test_keine_tondatei(client):
    r = client.post("/api/musik/dateien", content=b"kein Ton", headers={"X-Dateiname": "notiz.txt"})
    assert r.status_code == 415
