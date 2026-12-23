"""Ereignisse mit Countdown (RAD-198): Silvester ist da und bleibt, eigene anlegen, ändern, löschen, Grenzen."""
import pytest

WEG = "/api/ereignisse"
FEST = {"name": "Sommerfest", "datum": "2027-07-03", "zeit": "18:30", "symbol": "fa-music", "vorlauf_tage": 60}


def test_silvester_ist_da_und_laesst_sich_nur_ausschalten(client):
    s = next(e for e in client.get(WEG).json() if e["id"] == "silvester")
    assert (s["datum"][5:], s["zeit"], s["jaehrlich"], s["aktiv"]) == ("01-01", "00:00", True, True)
    r = client.put(f"{WEG}/silvester", json={**s, "name": "Anders", "datum": "2027-05-05", "aktiv": False, "vorlauf_tage": 3})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["datum"], r.json()["aktiv"], r.json()["vorlauf_tage"]) == ("", s["datum"], False, 3)
    assert client.delete(f"{WEG}/silvester").status_code == 409
    client.put(f"{WEG}/silvester", json=s)


def test_eigenes_ereignis_anlegen_aendern_loeschen(client):
    e = client.post(WEG, json=FEST)
    assert e.status_code == 201 and e.json()["name"] == "Sommerfest" and e.json()["zeit"] == "18:30"
    nr = e.json()["id"]
    r = client.put(f"{WEG}/{nr}", json={**FEST, "name": "  Großes   Sommerfest ", "jaehrlich": True})
    assert r.json()["name"] == "Großes Sommerfest" and r.json()["jaehrlich"] is True
    assert nr in [x["id"] for x in client.get(WEG).json()]
    assert client.delete(f"{WEG}/{nr}").status_code == 204
    assert client.delete(f"{WEG}/{nr}").status_code == 404


@pytest.mark.parametrize("falsch", [{"name": "  "}, {"datum": "2027-02-30"}, {"zeit": "25:00"}, {"vorlauf_tage": 0}, {"symbol": "fa-bug"}, {"name": "x" * 61}])
def test_falsche_angaben(client, falsch):
    assert client.post(WEG, json={**FEST, **falsch}).status_code == 422
