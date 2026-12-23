"""Ereignisse mit Countdown (RAD-198): Silvester und eigene, in den Einstellungen gepflegt, für alle Geräte.

Gerechnet wird in der Oberfläche, in der Zeit des Geräts; hier liegen nur die Angaben.
"""
from __future__ import annotations

from datetime import date
import sqlite3
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..database import db_session

router = APIRouter(prefix="/api/ereignisse", tags=["ereignisse"])

SILVESTER = "silvester"
HOECHSTENS = 100
Symbol = Literal["fa-champagne-glasses", "fa-cake-candles", "fa-heart", "fa-plane", "fa-tree", "fa-music", "fa-futbol", "fa-star"]


class EreignisDaten(BaseModel):
    name: str = Field("", max_length=60)
    datum: date
    zeit: str = Field("00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    jaehrlich: bool = False
    symbol: Symbol = "fa-star"
    vorlauf_tage: int = Field(30, ge=1, le=366, description="So viele Tage vorher erscheint der Countdown")
    aktiv: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, wert: str) -> str:
        return " ".join(wert.split())


class Ereignis(EreignisDaten):
    id: str


def _aus_zeile(z: sqlite3.Row) -> Ereignis:
    return Ereignis(**{k: z[k] for k in z.keys()})


def _werte(d: EreignisDaten) -> tuple:
    return (d.name, d.datum.isoformat(), d.zeit, int(d.jaehrlich), d.symbol, d.vorlauf_tage, int(d.aktiv))


def _lesen(conn: sqlite3.Connection, ereignis_id: str) -> Ereignis:
    z = conn.execute("SELECT * FROM ereignis WHERE id = ?", (ereignis_id,)).fetchone()
    if z is None:
        raise HTTPException(404, "Ereignis nicht gefunden")
    return _aus_zeile(z)


def _name_noetig(d: EreignisDaten) -> None:
    if not d.name:
        raise HTTPException(422, "Name fehlt")


@router.get("")
def liste() -> list[Ereignis]:
    with db_session() as conn:
        return [_aus_zeile(z) for z in conn.execute("SELECT * FROM ereignis ORDER BY datum, zeit, id")]


@router.post("", status_code=201)
def anlegen(d: EreignisDaten) -> Ereignis:
    _name_noetig(d)
    with db_session() as conn:
        if conn.execute("SELECT count(*) FROM ereignis").fetchone()[0] >= HOECHSTENS:
            raise HTTPException(409, f"Höchstens {HOECHSTENS} Ereignisse")
        neu = str(uuid.uuid4())
        conn.execute("INSERT INTO ereignis VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (neu, *_werte(d)))
        return _lesen(conn, neu)


@router.put("/{ereignis_id}")
def aendern(ereignis_id: str, d: EreignisDaten) -> Ereignis:
    with db_session() as conn:
        alt = _lesen(conn, ereignis_id)
        if ereignis_id == SILVESTER:                      # Tag, Uhrzeit und Name stehen fest
            d = d.model_copy(update={"name": alt.name, "datum": alt.datum, "zeit": alt.zeit, "jaehrlich": True, "symbol": alt.symbol})
        else:
            _name_noetig(d)
        conn.execute("UPDATE ereignis SET name = ?, datum = ?, zeit = ?, jaehrlich = ?, symbol = ?, vorlauf_tage = ?, aktiv = ? WHERE id = ?",
                     (*_werte(d), ereignis_id))
        return _lesen(conn, ereignis_id)


@router.delete("/{ereignis_id}", status_code=204)
def loeschen(ereignis_id: str) -> None:
    if ereignis_id == SILVESTER:
        raise HTTPException(409, "Silvester lässt sich nur ausschalten")
    with db_session() as conn:
        _lesen(conn, ereignis_id)
        conn.execute("DELETE FROM ereignis WHERE id = ?", (ereignis_id,))
