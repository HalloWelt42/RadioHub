"""Musik (RAD-182): Sammlung lesen, Dateien übernehmen, abspielen, zuordnen, löschen und sperren, Listen."""
from __future__ import annotations

import uuid
from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ..ablage.wiedergabe import ausliefern
from ..config import get_arbeit_dir
from ..services.musik import bestand, uebernahme
from ..services.musik.bestand import MusikFehler
from ..services.musik.modell import (AlbumMitTiteln, Ergebnis, Fassung, Kuenstler, KuenstlerSeite, Liste, ListeMitTiteln,
                                     Sperre, Stand)
from ..services.musik.tags import KeinTon

router = APIRouter(prefix="/api/musik", tags=["musik"])


def _fehler(f: MusikFehler) -> HTTPException:
    return HTTPException(f.status, str(f))


@router.get("/stand")
def stand() -> Stand:
    return bestand.stand()


@router.get("/kuenstler")
def kuenstler(suche: str = Query("", max_length=200), grenze: int = Query(200, ge=1, le=1000),
              ab: int = Query(0, ge=0)) -> list[Kuenstler]:
    return bestand.kuenstler_liste(suche, grenze, ab)


@router.get("/kuenstler/{kuenstler_id}")
def kuenstler_seite(kuenstler_id: str) -> KuenstlerSeite:
    try:
        return bestand.kuenstler_seite(kuenstler_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/alben/{album_id}")
def album(album_id: str) -> AlbumMitTiteln:
    try:
        return bestand.album(album_id)
    except MusikFehler as f:
        raise _fehler(f) from f


@router.post("/dateien")
async def datei_uebernehmen(request: Request, dateiname: str = Header("", alias="X-Dateiname", max_length=500)) -> Ergebnis:
    """Eine Tondatei in die Sammlung nehmen. Der Körper ist die Datei, der Kopf X-Dateiname ihr Name (URL-kodiert). Die
    Antwort sagt, ob ein neuer Titel entstand, eine weitere Fassung, ob sie schon da war oder abgelehnt wurde."""
    datei = get_arbeit_dir("musik") / f"{uuid.uuid4().hex}.part"
    try:
        with datei.open("wb") as ziel:
            async for stueck in request.stream():
                ziel.write(stueck)
        return await uebernahme.uebernehmen(datei, unquote(dateiname))
    except KeinTon as f:
        raise HTTPException(415, str(f)) from f
    finally:
        datei.unlink(missing_ok=True)


@router.get("/titel/{titel_id}/fassungen")
def fassungen(titel_id: str) -> list[Fassung]:
    return bestand.fassungen(titel_id)


@router.get("/titel/{titel_id}/ton")
async def titel_ton(titel_id: str, request: Request):
    """Die beste Fassung des Titels zum Abspielen (mit Spulen über Range)."""
    beste = bestand.fassungen(titel_id)
    if not beste:
        raise HTTPException(404, "Titel nicht gefunden")
    return await ausliefern(beste[0].pfad, request)


@router.get("/fassungen/{fassung_id}/ton")
async def fassung_ton(fassung_id: str, request: Request):
    try:
        f = bestand.fassung(fassung_id)
    except MusikFehler as e:
        raise _fehler(e) from e
    return await ausliefern(f.pfad, request)


@router.post("/titel/{titel_id}/gespielt", status_code=204)
def gespielt(titel_id: str) -> None:
    try:
        bestand.gespielt(titel_id)
    except MusikFehler as f:
        raise _fehler(f) from f


class FavoritWunsch(BaseModel):
    an: bool


@router.put("/titel/{titel_id}/favorit", status_code=204)
def favorit(titel_id: str, wunsch: FavoritWunsch) -> None:
    try:
        bestand.favorit(titel_id, wunsch.an)
    except MusikFehler as f:
        raise _fehler(f) from f


class Geloescht(BaseModel):
    pfade: list[str] = Field(description="Dateien, die im Papierkorb der Kellerwolke liegen")


@router.delete("/titel/{titel_id}")
async def loeschen_und_sperren(titel_id: str) -> Geloescht:
    """Titel aus der Sammlung nehmen, seine Dateien in den Papierkorb und den Titel auf die Sperrliste."""
    try:
        return Geloescht(pfade=await uebernahme.loeschen_und_sperren(titel_id))
    except MusikFehler as f:
        raise _fehler(f) from f


@router.get("/sperren")
def sperren() -> list[Sperre]:
    return bestand.sperrliste()


@router.delete("/sperren/{sperre_id}", status_code=204)
def sperre_aufheben(sperre_id: str) -> None:
    try:
        bestand.sperre_aufheben(sperre_id)
    except MusikFehler as f:
        raise _fehler(f) from f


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


class Titelauswahl(BaseModel):
    titel_ids: list[str] = Field(min_length=1)


@router.get("/listen")
def listen() -> list[Liste]:
    return bestand.listen()


@router.post("/listen", status_code=201)
def liste_anlegen(neu: NeueListe) -> Liste:
    try:
        return bestand.liste_anlegen(neu.name)
    except MusikFehler as f:
        raise _fehler(f) from f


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


@router.delete("/listen/{liste_id}", status_code=204)
def liste_loeschen(liste_id: str) -> None:
    try:
        bestand.liste_loeschen(liste_id)
    except MusikFehler as f:
        raise _fehler(f) from f
