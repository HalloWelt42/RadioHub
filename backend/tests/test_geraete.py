"""Übergabe zwischen Geräten im Radio (RAD-18): Modelle von Zustand und Paket"""
import pytest
from pydantic import ValidationError

from app.geraete import RadioPaket, RadioZustand


def test_paket_braucht_die_quelle_seiner_art():
    p = RadioPaket.model_validate({"art": "folge", "folge": {"id": 7, "title": "Folge"}, "podcast": {"id": 3}, "stelle": 61.5})
    assert p.folge.id == 7 and p.folge.model_dump()["title"] == "Folge" and p.stelle == 61.5
    with pytest.raises(ValidationError):
        RadioPaket.model_validate({"art": "sender", "folge": {"id": 7}})
    with pytest.raises(ValidationError):
        RadioPaket.model_validate({"art": "aufnahme", "aufnahme": {"playUrl": ""}})


def test_zustand_kurz():
    assert RadioZustand(art="sender", titel="MANGORADIO", laeuft=True).laeuft
    with pytest.raises(ValidationError):
        RadioZustand(art="sender", titel="x" * 301)


def test_musik_reist_mit_ihrer_reihe():
    titel = [{"path": f"musik:{i}", "name": f"T{i}", "station_name": "K"} for i in range(3)]
    p = RadioPaket.model_validate({"art": "musik", "musik": {"titel": titel, "aktuell": 1}, "stelle": 12})
    assert p.musik.aktuell == 1 and p.musik.titel[1].model_dump()["name"] == "T1"
    with pytest.raises(ValidationError):
        RadioPaket.model_validate({"art": "musik", "musik": {"titel": titel, "aktuell": 3}})
    with pytest.raises(ValidationError):
        RadioPaket.model_validate({"art": "musik", "musik": {"titel": [], "aktuell": 0}})
    assert RadioZustand(art="musik", titel="Bye Bye Bye", untertitel="*NSYNC").art == "musik"
