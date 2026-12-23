"""Verkleinerte Bilder (RAD-200): kleine Fassung, Prüfmarke, Zwischenspeicher; was besser bleibt, bleibt."""
import io

from PIL import Image
import pytest

from app.services import podcast, vorschaubild
from app.services.podcast import podcast_service


def bild(groesse=(1200, 900), art="JPEG") -> bytes:
    z = io.BytesIO()
    farbverlauf = Image.linear_gradient("L").resize(groesse)
    Image.merge("RGB", [farbverlauf, farbverlauf.transpose(Image.Transpose.FLIP_TOP_BOTTOM), Image.effect_noise(groesse, 40)]).save(z, art)
    return z.getvalue()


@pytest.mark.parametrize("kante", [160, 480])
def test_kleine_fassung_behaelt_das_seitenverhaeltnis(kante):
    klein = Image.open(io.BytesIO(vorschaubild.verkleinern(bild(), kante)))
    assert klein.format == "WEBP" and klein.size == (kante, kante * 3 // 4)


def test_durchsichtiges_bleibt_durchsichtig():
    z = io.BytesIO()
    Image.new("RGBA", (800, 800), (200, 40, 40, 90)).save(z, "PNG")
    assert Image.open(io.BytesIO(vorschaubild.verkleinern(z.getvalue(), 160) or z.getvalue())).mode == "RGBA"
    halb = Image.effect_noise((800, 800), 60).convert("RGBA")
    halb.putalpha(90)
    z = io.BytesIO()
    halb.save(z, "PNG")
    assert Image.open(io.BytesIO(vorschaubild.verkleinern(z.getvalue(), 160))).mode == "RGBA"


def test_original_bleibt_bei_kleinem_bewegtem_und_kaputtem():
    z = io.BytesIO()
    Image.new("P", (600, 600)).save(z, "GIF", save_all=True, append_images=[Image.new("P", (600, 600), 5)])
    assert vorschaubild.verkleinern(bild((90, 90)), 160) is None
    assert vorschaubild.verkleinern(z.getvalue(), 160) is None
    assert vorschaubild.verkleinern(b"kein Bild", 160) is None


def test_abruf_mit_kante_pruefmarke_und_neuem_bild(client):
    abo = client.post("/api/podcasts/sammlung", json={"titel": "Bilder"})
    nr = abo.json()["id"]
    gross = bild((1500, 1500))
    assert client.put(f"/api/podcasts/{nr}/bild", content=gross).status_code == 200
    adresse = f"/api/podcasts/{nr}/image"
    assert client.get(adresse).content == gross
    klein = client.get(adresse, params={"kante": 160})
    assert klein.status_code == 200 and klein.headers["content-type"] == "image/webp" and len(klein.content) < len(gross) / 4
    marke = klein.headers["etag"]
    assert client.get(adresse, params={"kante": 160}, headers={"If-None-Match": marke}).status_code == 304
    assert client.get(adresse, params={"kante": 480}, headers={"If-None-Match": marke}).status_code == 200
    assert client.get(adresse, params={"kante": 5000}).status_code == 422
    client.put(f"/api/podcasts/{nr}/bild", content=bild((1400, 1400)))
    neu = client.get(adresse, params={"kante": 160}, headers={"If-None-Match": marke})
    assert neu.status_code == 200 and neu.headers["etag"] != marke


async def test_totes_bild_wird_erst_nach_der_frist_wieder_geholt(client, monkeypatch):
    abrufe: list[str] = []

    class Netz:
        async def get(self, adresse, **_):
            abrufe.append(adresse)
            raise OSError("nicht erreichbar")

    async def netz():
        return Netz()

    monkeypatch.setattr(podcast_service, "_get_client", netz)
    monkeypatch.setattr(podcast_service, "_bild_fehlt", {})
    nr = client.post("/api/podcasts/sammlung", json={"titel": "Totes Bild"}).json()["id"]
    for _ in range(3):
        assert await podcast_service.download_image("https://bilder.test/weg.jpg", nr) is None
    assert abrufe == ["https://bilder.test/weg.jpg"]
    monkeypatch.setattr(podcast, "BILD_WIEDER_S", -1)
    await podcast_service.download_image("https://bilder.test/weg.jpg", nr)
    assert len(abrufe) == 2
