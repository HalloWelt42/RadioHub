"""Musik (RAD-182): Sammlung lesen, Dateien übernehmen, abspielen, zuordnen, löschen, frühere Sperren, Listen."""
from __future__ import annotations

import asyncio
import uuid
from typing import Optional
from pathlib import Path as Path_
from urllib.parse import unquote

import httpx
from appkern.auftraege import Auftrag

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..ablage.wiedergabe import ausliefern
from ..config import get_arbeit_dir
from ..database import db_session
from ..services.musik import abgleich, aehnlich, bearbeiten, bestand, export, gehoert, liedtext, netzbilder, pruefung, uebernahme, vorschlaege
from ..services.musik.liedtext import Liedtext
from ..services.musik.bestand import MusikFehler
from ..services.musik.modell import (Umbenennung, Album, AlbumMitTiteln, Doppel, Ergebnis, Fassung, Folge, Kuenstler, KuenstlerGeloescht, KuenstlerLoeschung,
                                     KuenstlerSeite, Liste, ListeMitTiteln,
                                     OffeneZuordnung, Sperre, Stand, Titel, Zusammenfuehrung)
from ..services.vorschaubild import Kante, bildantwort
from ..services.podcast import EIGENES_BILD_HOECHSTENS, PodcastService
from ..services.musik.tags import KeinTon

router = APIRouter(prefix="/api/musik", tags=["musik"])


class Geloescht(BaseModel):
    pfade: list[str] = Field(description="Dateien, die im Papierkorb der Kellerwolke liegen")


class Ok(BaseModel):
    ok: bool = True


def _fehler(f: MusikFehler) -> HTTPException:
    return HTTPException(f.status, str(f))


@router.get("/stand")
def stand() -> Stand:
    return bestand.stand()


class Anzahl(BaseModel):
    zahl: int


@router.get("/kuenstler")
def kuenstler(suche: str = Query("", max_length=200), grenze: int = Query(200, ge=1, le=1000),
              ab: int = Query(0, ge=0), ordnung: bestand.Ordnung = "name",
              saat: int = Query(0, ge=0, le=2**31, description="Startwert der Zufallsordnung")) -> list[Kuenstler]:
    return bestand.kuenstler_liste(suche, grenze, ab, ordnung, saat)


class NeuerName(BaseModel):
    name: str = Field(min_length=1, max_length=300)


@router.get("/alben/{album_id}/bearbeitung")
def album_bearbeitung(album_id: str) -> bearbeiten.AlbumBearbeitung:
    try:
        return bearbeiten.album_bearbeitung(album_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/alben/{album_id}/folge")
def album_folge(album_id: str, titel: str = Query(..., min_length=1, max_length=300),
                kuenstler: str = Query("", max_length=300)) -> bearbeiten.AlbumFolge:
    """Was Speichern bewirkt: ein gleichnamiges Album desselben Künstlers wird mit diesem eins."""
    return bearbeiten.album_folge(album_id, titel, kuenstler)


@router.put("/alben/{album_id}/angaben")
async def album_angaben(album_id: str, angaben: bearbeiten.AlbumAngaben) -> AlbumMitTiteln:
    """Angaben des Albums übernehmen; wird es mit einem gleichnamigen eins, kommt jenes zurück."""
    try:
        return bestand.album(await bearbeiten.album_speichern(album_id, angaben))
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/musikdienst/alben")
async def musikdienst_alben(q: str = Query(min_length=1, max_length=200), kuenstler: str = Query("", max_length=300),
                            titel: str = Query("", max_length=300)) -> list[bearbeiten.AlbumTreffer]:
    """Alben im Musikarchiv und im Musikdienst als Vorschläge zum Angleichen (passende zuerst)."""
    try:
        return await bearbeiten.alben_suchen(q, kuenstler, titel)
    except (MusikFehler, httpx.HTTPError) as f:
        raise _netzfehler(f) from f


@router.get("/kuenstler/{kuenstler_id}/bearbeitung")
def kuenstler_bearbeitung(kuenstler_id: str) -> bearbeiten.KuenstlerBearbeitung:
    try:
        return bearbeiten.kuenstler_bearbeitung(kuenstler_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/musikdienst/kuenstler")
async def musikdienst_kuenstler(q: str = Query(min_length=1, max_length=200), name: str = Query("", max_length=300)) -> list[bearbeiten.KuenstlerTreffer]:
    """Künstler im Musikdienst als Vorschläge zum Bearbeiten (gleichnamige zuerst)."""
    try:
        return await bearbeiten.kuenstler_suchen(q, name)
    except (MusikFehler, httpx.HTTPError) as f:
        raise _netzfehler(f) from f


@router.get("/kuenstler/{kuenstler_id}/umbenennen")
def kuenstler_umbenennen_vorschau(kuenstler_id: str, name: str = Query(..., min_length=1, max_length=300)) -> Umbenennung:
    try:
        return bestand.umbenennen_vorschau(kuenstler_id, name)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.put("/kuenstler/{kuenstler_id}/name")
def kuenstler_umbenennen(kuenstler_id: str, eingabe: NeuerName) -> Umbenennung:
    try:
        return bestand.umbenennen(kuenstler_id, eingabe.name)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/kuenstler-zahl")
def kuenstler_zahl(suche: str = Query("", max_length=200)) -> Anzahl:
    return Anzahl(zahl=bestand.kuenstler_zahl(suche))


class Titelauswahl(BaseModel):
    titel_ids: list[str] = Field(min_length=1)


@router.get("/kuenstler/{kuenstler_id}")
def kuenstler_seite(kuenstler_id: str, folge: Folge = "gehoert") -> KuenstlerSeite:
    try:
        return bestand.kuenstler_seite(kuenstler_id, folge)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/kuenstler/{kuenstler_id}/loeschen")
def kuenstler_loeschvorschau(kuenstler_id: str) -> KuenstlerLoeschung:
    """Folgenvorschau für "Alles von diesem Künstler löschen" (RAD-197): Titel, Dateien mit Pfaden, Alben, Listen."""
    try:
        return bestand.kuenstler_loeschvorschau(kuenstler_id)
    except MusikFehler as f:
        raise _fehler(f) from f


class Loeschbestaetigung(BaseModel):
    titel_ids: list[str] = Field(description="die Titel der bestätigten Vorschau; weicht der Bestand ab, geschieht nichts (409)")


@router.post("/kuenstler/{kuenstler_id}/loeschen")
async def kuenstler_loeschen(kuenstler_id: str, bestaetigt: Loeschbestaetigung) -> KuenstlerGeloescht:
    """Alles von diesem Künstler löschen: Titel aus der Sammlung, Dateien in den Papierkorb der Kellerwolke (ohne Sperre)."""
    try:
        return await uebernahme.kuenstler_loeschen(kuenstler_id, bestaetigt.titel_ids)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.put("/kuenstler/{kuenstler_id}/folge")
def folge_setzen(kuenstler_id: str, auswahl: Titelauswahl) -> Ok:
    """Eigene Reihenfolge der Titel eines Künstlers (alle Titel in der neuen Folge)."""
    try:
        bestand.folge_setzen(kuenstler_id, auswahl.titel_ids)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


@router.get("/alben/{album_id}")
def album(album_id: str) -> AlbumMitTiteln:
    try:
        return bestand.album(album_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/alben/{album_id}/bild")
def album_bild(album_id: str, request: Request, kante: Kante = None) -> Response:
    bild = bestand.albumbild(album_id)
    if bild is None:
        raise HTTPException(404, "Kein Cover")
    return bildantwort(request, bild[0], bild[1], kante)


@router.put("/alben/{album_id}/bild")
async def album_bild_setzen(album_id: str, request: Request, nur_wenn_leer: bool = False) -> Ok:
    """Eigenes Cover für ein Album (PNG, JPEG, WebP oder GIF; Körper ist das Bild); `nur_wenn_leer`: nur, wenn es noch
    keins hat (Cover aus dem Ordner der Sammlung)."""
    inhalt = await request.body()
    if len(inhalt) > EIGENES_BILD_HOECHSTENS:
        raise HTTPException(413, f"Das Bild ist größer als {EIGENES_BILD_HOECHSTENS // 1_000_000} MB")
    typ = PodcastService.bildtyp(inhalt)
    if typ is None:
        raise HTTPException(415, "Nur PNG, JPEG, WebP oder GIF")
    try:
        bestand.albumbild_setzen(album_id, inhalt, typ, nur_wenn_leer=nur_wenn_leer)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


@router.get("/alben")
def alben(suche: str = Query("", max_length=200), grenze: int = Query(200, ge=1, le=1000), ab: int = Query(0, ge=0),
          ordnung: bestand.Ordnung = "name", saat: int = Query(0, ge=0, le=2**31)) -> list[Album]:
    return bestand.alben(suche, grenze, ab, ordnung, saat)


@router.get("/alben-zahl")
def alben_zahl(suche: str = Query("", max_length=200)) -> Anzahl:
    return Anzahl(zahl=bestand.alben_zahl(suche))


@router.get("/titel")
def titel(suche: str = Query("", max_length=200), grenze: int = Query(100, ge=1, le=5000), ab: int = Query(0, ge=0),
          kuenstler: Optional[str] = Query(None, max_length=64)) -> list[Titel]:
    return bestand.titel_suche(suche, grenze, ab, kuenstler)




@router.get("/zuordnungen/offen")
def offene_zuordnungen() -> list[OffeneZuordnung]:
    return bestand.offene_zuordnungen()


@router.get("/zusammenfuehrungen")
def zusammenfuehrungen() -> list[Zusammenfuehrung]:
    """Künstler, die eigentlich ein anderer mit Gästen sind ("50 Cent, Akon"), zum Zusammenführen."""
    return bestand.zusammenfuehrungen()


class Kuenstlerauswahl(BaseModel):
    kuenstler_ids: list[str] = Field(min_length=1, max_length=5000)


class Zusammengefuehrt(BaseModel):
    zahl: int


@router.post("/zusammenfuehrungen")
def zusammenfuehren(wahl: Kuenstlerauswahl) -> Zusammengefuehrt:
    return Zusammengefuehrt(zahl=bestand.zusammenfuehren(wahl.kuenstler_ids))


@router.get("/doppel")
def doppel(grenze: int = Query(100, ge=1, le=1000)) -> list[Doppel]:
    return bestand.doppel(grenze)


@router.delete("/fassungen/{fassung_id}")
async def fassung_entfernen(fassung_id: str) -> Geloescht:
    """Eine schwächere Fassung aus der Sammlung nehmen, ihre Datei in den Papierkorb (ohne Sperre)."""
    try:
        return Geloescht(pfade=[await uebernahme.fassung_entfernen(fassung_id)])
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/dateien")
async def datei_uebernehmen(request: Request, dateiname: str = Header("", alias="X-Dateiname", max_length=500),
                            ordner: str = Header("", alias="X-Ordner", max_length=1000)) -> Ergebnis:
    """Eine Tondatei in die Sammlung nehmen. Der Körper ist die Datei, der Kopf X-Dateiname ihr Name (URL-kodiert),
    X-Ordner wahlweise die Ordner darüber in der Quelle (URL-kodiert, mit / getrennt, etwa "Künstler/Album"): sie gelten,
    wo der Datei Künstler oder Album fehlen. Die Antwort sagt, ob ein neuer Titel entstand, eine weitere Fassung, ob sie
    schon da war oder abgelehnt wurde."""
    datei = get_arbeit_dir("musik") / f"{uuid.uuid4().hex}.part"
    try:
        with datei.open("wb") as ziel:
            async for stueck in request.stream():
                ziel.write(stueck)
        teile = tuple(t for t in unquote(ordner).split("/") if t.strip())
        return await uebernahme.uebernehmen(datei, unquote(dateiname), teile)
    except KeinTon as f:
        raise HTTPException(415, str(f)) from f
    finally:
        datei.unlink(missing_ok=True)


@router.get("/titel/{titel_id}/fassungen")
def fassungen(titel_id: str) -> list[Fassung]:
    return bestand.fassungen(titel_id)


@router.get("/titel/{titel_id}/bearbeitung")
def titel_bearbeitung(titel_id: str, album_id: Optional[str] = Query(None, max_length=64)) -> bearbeiten.Bearbeitung:
    """Angaben des Titels zum Bearbeiten, dazu, was sich aus seinem jetzigen Titel deuten lässt."""
    try:
        return bearbeiten.bearbeitung(titel_id, album_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/titel/{titel_id}/angaben-der-datei")
async def titel_angaben_der_datei(titel_id: str) -> bearbeiten.Vorschlag:
    """Was in der besten Fassung selbst steht (Tags), gelesen wie bei der Übernahme."""
    try:
        return await bearbeiten.aus_datei(titel_id)
    except MusikFehler as f:
        raise _fehler(f) from f
    except KeinTon as f:
        raise HTTPException(422, str(f)) from f


@router.put("/titel/{titel_id}")
async def titel_speichern(titel_id: str, aenderung: bearbeiten.Aenderung) -> Titel:
    """Bearbeitete Angaben übernehmen; heißt der Titel danach wie ein anderer des Künstlers, werden beide eins (dessen Titel kommt zurück)."""
    try:
        neu = await bearbeiten.speichern(titel_id, aenderung)
        return bestand.titel(neu)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/musikdienst/suche")
async def musikdienst_suche(q: str = Query(min_length=1, max_length=200), dauer_s: float = Query(0, ge=0),
                            titel: str = Query("", max_length=500)) -> list[bearbeiten.Treffer]:
    """Titel und Alben im Musikdienst als Vorschläge zum Bearbeiten (passende Länge und Alben mit dem Titel zuerst)."""
    try:
        return await bearbeiten.suchen(q, dauer_s, titel)
    except (MusikFehler, httpx.HTTPError) as f:
        raise _netzfehler(f) from f


@router.get("/titel/{titel_id}/ton")
async def titel_ton(titel_id: str, request: Request):
    """Die beste Fassung des Titels zum Abspielen (mit Spulen über Range)."""
    beste = bestand.fassungen(titel_id)
    if not beste:
        raise HTTPException(404, "Titel nicht gefunden")
    return await ausliefern(beste[0].pfad, request)


class Gesetzt(BaseModel):
    gesetzt: bool


@router.get("/titel/{titel_id}/datei")
async def titel_datei(titel_id: str, request: Request):
    """Die beste Fassung des Titels zum Herunterladen, im Original und unter Künstler - Titel."""
    beste = bestand.fassungen(titel_id)
    if not beste:
        raise HTTPException(404, "Titel nicht gefunden")
    t = bestand.titel(titel_id)
    name = export.dateiname(f"{t.kuenstler} - {t.titel}") + Path_(beste[0].pfad).suffix.lower()
    return await ausliefern(beste[0].pfad, request, herunterladen=True, dateiname=name)


@router.get("/export/vorschau")
def export_vorschau(quelle: export.Quelle, id: str = Query(min_length=1, max_length=64)) -> export.Vorschau:
    """Was ein Export umfasst: Titel, davon verlustfrei, Größe im Original und als MP3 (geschätzt)."""
    try:
        return export.vorschau(quelle, id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/export", status_code=202)
async def export_starten(wunsch: export.ExportEingabe, request: Request) -> Auftrag:
    """Titel, Album oder Liste zum Herunterladen packen (Auftrag); die Datei holt GET /export/{auftrag}/datei."""
    return await request.app.state.geruest.auftraege.einreihen(export.ART, wunsch, titel="Musik herunterladen", von="RadioHub")


@router.get("/export/{auftrag_id}/datei")
def export_datei(auftrag_id: str) -> FileResponse:
    """Die fertige Datei eines Exports."""
    datei = export.datei(auftrag_id)
    if datei is None:
        raise HTTPException(404, "Export nicht (mehr) vorhanden")
    return FileResponse(datei, filename=datei.name, media_type="application/zip" if datei.suffix == ".zip" else None)


@router.get("/titel/{titel_id}/alben")
def titel_alben(titel_id: str) -> list[Album]:
    """Alben, auf denen der Titel steht (für Werkzeuge, die Cover aus einem Ordner zuordnen)."""
    try:
        return bestand.alben_des_titels(titel_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.put("/titel/{titel_id}/liedtext")
async def titel_liedtext_setzen(titel_id: str, request: Request) -> Gesetzt:
    """Liedtext aus einer Begleitdatei (Körper ist der Text, LRC oder schlicht; UTF-8 oder Windows-1252)."""
    roh = await request.body()
    if len(roh) > 200_000:
        raise HTTPException(413, "Der Liedtext ist zu lang")
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", errors="replace")
    try:
        return Gesetzt(gesetzt=liedtext.aus_begleitdatei(titel_id, text))
    except MusikFehler as f:
        raise _fehler(f) from f


class LiedtextVonHand(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)


@router.put("/titel/{titel_id}/liedtext/hand")
def titel_liedtext_von_hand(titel_id: str, wahl: LiedtextVonHand) -> Liedtext:
    """Gewählten Treffer oder bearbeiteten Text übernehmen; gilt fest wie einer aus der Datei."""
    try:
        return liedtext.von_hand(titel_id, wahl.text)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.delete("/titel/{titel_id}/liedtext")
def titel_liedtext_verwerfen(titel_id: str) -> Liedtext:
    """Ein falscher Liedtext verschwindet; neu suchen holt wieder einen."""
    try:
        return liedtext.verwerfen(titel_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/titel/{titel_id}/liedtext/hoeren", status_code=202)
async def titel_liedtext_hoeren(titel_id: str, request: Request) -> Auftrag:
    """Den Liedtext aus dem Gesang hören lassen (Leitstelle); das Ergebnis ist ein Vorschlag. Läuft schon einer für den
    Titel, kommt dieser zurück."""
    return await request.app.state.geruest.auftraege.einreihen(gehoert.ART, gehoert.HoerenEingabe(titel_id=titel_id),
                                                              titel="Liedtext hören", von="RadioHub")


@router.get("/titel/{titel_id}/liedtext/gehoert")
async def titel_liedtext_gehoert(titel_id: str, request: Request) -> gehoert.Hoerstand:
    """Der gehörte Vorschlag des Titels und ein laufender Auftrag dazu."""
    offen = (await request.app.state.geruest.auftraege.liste(zustand=["wartet", "laeuft"], art=gehoert.ART, grenze=50)).eintraege
    auftrag = next((a.id for a in offen if a.eingabe.get("titel_id") == titel_id), None)
    return gehoert.Hoerstand(vorschlag=gehoert.vorschlag(titel_id), auftrag=auftrag)


@router.get("/titel/{titel_id}/liedtext/kandidaten")
async def titel_liedtext_kandidaten(titel_id: str, q: Optional[str] = Query(None, max_length=300)) -> list[liedtext.Kandidat]:
    """Treffer des Liedtextdiensts zur Wahl von Hand (passende Länge und Zeitmarken zuerst)."""
    try:
        return await liedtext.kandidaten(titel_id, q)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/aehnliches")
async def aehnliches(titel_id: Optional[str] = Query(None, max_length=64), kuenstler_id: Optional[str] = Query(None, max_length=64),
                     methode: aehnlich.Methode = "merkmale") -> aehnlich.Aehnliches:
    """Ähnliche Titel zu einem Titel oder Künstler nach der gewählten Methode; die Antwort nennt, was greift und warum."""
    try:
        # Datenbank und Rechnen im Arbeitsfaden, damit die Ereignisschleife frei bleibt (gemessen 18.12.2026: hinter den
        # Coverabrufen eines Seitenaufbaus wartete die Antwort bis 1,1 s, gerechnet sind es 0,04 s)
        return await asyncio.to_thread(aehnlich.aehnliches, asyncio.get_running_loop(), titel_id, kuenstler_id, methode)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/titel/{titel_id}/liedtext")
async def titel_liedtext(titel_id: str, neu: bool = False) -> Liedtext:
    """Liedtext zum Mitlesen, aus der Datei oder vom Liedtextdienst; `neu` sucht erneut statt das Gemerkte zu liefern."""
    try:
        return await liedtext.liedtext(titel_id, neu)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/fassungen/{fassung_id}/ton")
async def fassung_ton(fassung_id: str, request: Request):
    try:
        f = bestand.fassung(fassung_id)
    except MusikFehler as e:
        raise _fehler(e) from e
    return await ausliefern(f.pfad, request)


@router.post("/titel/{titel_id}/gespielt")
def gespielt(titel_id: str) -> Ok:
    try:
        bestand.gespielt(titel_id)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


class FavoritWunsch(BaseModel):
    an: bool


@router.put("/titel/{titel_id}/favorit")
def favorit(titel_id: str, wunsch: FavoritWunsch) -> Ok:
    try:
        bestand.favorit(titel_id, wunsch.an)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


@router.delete("/titel/{titel_id}")
async def titel_loeschen(titel_id: str) -> Geloescht:
    """Titel aus der Sammlung nehmen, seine Dateien in den Papierkorb (ohne Sperre); frühere Sperren bleiben zurücknehmbar."""
    try:
        return Geloescht(pfade=await uebernahme.titel_loeschen(titel_id))
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/sperren")
def sperren() -> list[Sperre]:
    return bestand.sperrliste()


@router.delete("/sperren/{sperre_id}")
def sperre_aufheben(sperre_id: str) -> Ok:
    try:
        bestand.sperre_aufheben(sperre_id)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


class Zuordnung(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    kuenstler_id: Optional[str] = Field(None, description="leer: ein neuer Künstler, der so heißt")


@router.post("/zuordnungen")
def zuordnen(z: Zuordnung) -> KuenstlerSeite:
    """Eine Schreibweise von Hand einem Künstler geben; alle Titel dieses Namens ziehen mit."""
    try:
        return bestand.zuordnen(z.text, z.kuenstler_id)
    except MusikFehler as f:
        raise _fehler(f) from f


class NeueListe(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.get("/listen")
def listen() -> list[Liste]:
    return bestand.listen()


@router.post("/listen", status_code=201)
def liste_anlegen(neu: NeueListe) -> Liste:
    try:
        return bestand.liste_anlegen(neu.name)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/listen/magisch-zufall/wuerfeln")
def wuerfeln() -> ListeMitTiteln:
    """Die magische Liste Zufall mit 50 neuen Titeln füllen (die Taste Zufall würfelt und spielt sie)."""
    return bestand.wuerfeln()


@router.get("/listen/{liste_id}")
def liste(liste_id: str) -> ListeMitTiteln:
    try:
        return bestand.liste(liste_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/listen/{liste_id}/titel")
def liste_erweitern(liste_id: str, auswahl: Titelauswahl) -> ListeMitTiteln:
    try:
        return bestand.liste_erweitern(liste_id, auswahl.titel_ids)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.delete("/listen/{liste_id}/titel/{stelle}")
def aus_liste(liste_id: str, stelle: int = Path(ge=0)) -> ListeMitTiteln:
    """Nimmt einen Titel aus der Liste, ohne ihn aus der Sammlung zu löschen."""
    try:
        return bestand.aus_liste(liste_id, stelle)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.delete("/listen/{liste_id}")
def liste_loeschen(liste_id: str) -> Ok:
    try:
        bestand.liste_loeschen(liste_id)
    except MusikFehler as f:
        raise _fehler(f) from f
    return Ok()


# --- Bereinigung (RAD-182, 17.12.2026): Bilder aus dem Netz, Abgleich der Albumangaben ---------------------------------


class BildAusNetz(BaseModel):
    adresse: str = Field(min_length=8, max_length=2000)


class Bereinigung(BaseModel):
    alben_ohne_bild: int
    kuenstler_ohne_bild: int
    alben: int
    abgeglichen: int
    vorschlaege: int
    #: letzter Auftrag der Art, solange er läuft oder wartet (zum Verfolgen und Stoppen) oder abgebrochen ist (zum Fortsetzen)
    auftrag_bilder: Optional[str] = None
    auftrag_abgleich: Optional[str] = None


async def _offen(request: Request, art: str) -> Optional[str]:
    letzter = (await request.app.state.geruest.auftraege.liste(art=art, grenze=1)).eintraege
    return letzter[0].id if letzter and letzter[0].zustand in ("wartet", "laeuft", "abgebrochen", "unterbrochen") else None


@router.get("/bereinigung")
async def bereinigung(request: Request) -> Bereinigung:
    with db_session() as conn:
        z = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
        vorschlaege = z("SELECT COUNT(*) FROM musik_vorschlag WHERE stand = 'offen'")
    # gezählt wird, was der Abgleich sucht: Alben eines Künstlers und Alben mit Platzhalter statt Namen
    alben = len(abgleich.zu_pruefen(True)) + len(abgleich.ohne_namen(True))
    zahlen = dict(alben=alben, abgeglichen=alben - len(abgleich.zu_pruefen(False)) - len(abgleich.ohne_namen(False)),
                  vorschlaege=vorschlaege)
    return Bereinigung(alben_ohne_bild=len(netzbilder.alben_ohne_bild()), kuenstler_ohne_bild=len(netzbilder.kuenstler_ohne_bild()),
                       auftrag_bilder=await _offen(request, netzbilder.ART_BILDER),
                       auftrag_abgleich=await _offen(request, abgleich.ART_ABGLEICH), **zahlen)


@router.post("/bilder-suchen", status_code=202)
async def bilder_suchen(request: Request) -> Auftrag:
    """Fehlende Albumcover und Künstlerbilder suchen; übernommen wird nur, was eindeutig passt."""
    return await request.app.state.geruest.auftraege.einreihen(netzbilder.ART_BILDER, {}, titel="Cover und Künstlerbilder suchen",
                                                              von="RadioHub")


@router.post("/abgleichen", status_code=202)
async def abgleichen(request: Request, eingabe: abgleich.AbgleichEingabe) -> Auftrag:
    """Albumangaben mit dem Musikdienst abgleichen; Unterschiede werden Vorschläge."""
    return await request.app.state.geruest.auftraege.einreihen(abgleich.ART_ABGLEICH, eingabe, titel="Albumangaben abgleichen",
                                                              von="RadioHub")


@router.get("/vorschlaege")
def vorschlagsliste() -> list[vorschlaege.Vorschlagsgruppe]:
    return vorschlaege.liste()


@router.post("/bestand-pruefen")
def bestand_pruefen() -> Ok:
    """Den Bestand nach den Regeln der Übernahme prüfen; Unterschiede werden Vorschläge (ändert nichts)."""
    pruefung.bestand_pruefen()
    return Ok()


class Vorschlagswahl(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=5000)


@router.post("/vorschlaege/annehmen")
def vorschlaege_annehmen(wahl: Vorschlagswahl) -> Ok:
    vorschlaege.annehmen(wahl.ids)
    return Ok()


@router.post("/vorschlaege/verwerfen")
def vorschlaege_verwerfen(wahl: Vorschlagswahl) -> Ok:
    vorschlaege.verwerfen(wahl.ids)
    return Ok()


def _netzfehler(f: Exception) -> HTTPException:
    if isinstance(f, MusikFehler):
        return _fehler(f)
    if isinstance(f, ValueError):
        return HTTPException(422, str(f))
    return HTTPException(502, "Der Bilderdienst antwortet gerade nicht")


@router.get("/alben/{album_id}/bild-vorschlaege")
async def album_bild_vorschlaege(album_id: str, q: Optional[str] = Query(None, max_length=200)) -> list[netzbilder.Netzbild]:
    try:
        return await netzbilder.album_vorschlaege(album_id, q)
    except (MusikFehler, httpx.HTTPError) as f:
        raise _netzfehler(f) from f


@router.post("/alben/{album_id}/bild-aus-netz")
async def album_bild_aus_netz(album_id: str, wahl: BildAusNetz) -> Ok:
    try:
        inhalt, typ = await netzbilder.bild_laden(wahl.adresse)
        bestand.albumbild_setzen(album_id, inhalt, typ)
    except (MusikFehler, ValueError, httpx.HTTPError) as f:
        raise _netzfehler(f) from f
    return Ok()


@router.get("/kuenstler/{kuenstler_id}/bild")
def kuenstler_bild(kuenstler_id: str, request: Request, kante: Kante = None) -> Response:
    bild = netzbilder.kuenstlerbild(kuenstler_id)
    if bild is None:
        raise HTTPException(404, "Kein Bild")
    return bildantwort(request, bild[0], bild[1], kante)


@router.get("/kuenstler/{kuenstler_id}/bild-vorschlaege")
async def kuenstler_bild_vorschlaege(kuenstler_id: str, q: Optional[str] = Query(None, max_length=200)) -> list[netzbilder.Netzbild]:
    try:
        return await netzbilder.kuenstler_vorschlaege(kuenstler_id, q)
    except (MusikFehler, httpx.HTTPError) as f:
        raise _netzfehler(f) from f


@router.post("/kuenstler/{kuenstler_id}/bild-aus-netz")
async def kuenstler_bild_aus_netz(kuenstler_id: str, wahl: BildAusNetz) -> Ok:
    try:
        inhalt, typ = await netzbilder.bild_laden(wahl.adresse)
        netzbilder.kuenstlerbild_setzen(kuenstler_id, inhalt, typ)
    except (MusikFehler, ValueError, httpx.HTTPError) as f:
        raise _netzfehler(f) from f
    return Ok()
