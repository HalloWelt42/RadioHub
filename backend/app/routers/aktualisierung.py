"""Neue Versionen (RAD-199): Lage und Sterne für die Oberfläche, Aktualisieren auf Knopfdruck."""
from fastapi import APIRouter, HTTPException

from ..services import rec_manager
from ..services.aktualisierung import Lage, NichtMoeglich, aktualisierung

router = APIRouter(prefix="/api/aktualisierung", tags=["aktualisierung"])


@router.get("")
async def lage() -> Lage:
    return await aktualisierung.lage()


@router.post("", status_code=202)
async def aktualisieren() -> Lage:
    try:
        return await aktualisierung.beauftragen(aufnahme=bool(rec_manager.get_status().get("recording")))
    except NichtMoeglich as f:
        raise HTTPException(409, str(f)) from f
