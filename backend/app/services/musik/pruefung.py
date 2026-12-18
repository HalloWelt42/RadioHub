"""Prüfung des Bestands (RAD-182, 17.12.2026): dieselben Regeln wie bei der Übernahme, auf das schon Übernommene
angewandt, als Vorschläge (vorschlaege.py). Ändert nichts; läuft beim Start und auf Wunsch.

- Künstler mit Spurnummer vorn ("(01) And One") oder Gast ("A feat. B"): jeder seiner Titel soll zum Künstler ohne
- Titel mit Gast, Art der Fassung ("(Remastered 2009)") oder Anhängsel ("(Official Video) (192 kbit_s)"): Name ohne
- Titel unter "Unbekannt": Künstler und Titel aus dem Namen deuten, wie bei einem Dateinamen
- HTML-Zeichencodes in Namen ("&amp;") werden die Zeichen selbst
"""
from __future__ import annotations

import html

from ...database import db_session
from . import dateiname
from . import deutung
from .schluessel import kein_kuenstler, kuenstler_zerlegen, ohne_spurnummer, titel_zerlegen
from .vorschlaege import vorschlagen

#: Künstler, unter dem Titel ohne erkennbaren Künstler landen (uebernahme)
UNBEKANNT = "Unbekannt"


def bestand_pruefen() -> int:
    """Liefert die Zahl neuer Vorschläge."""
    neu = 0
    with db_session() as conn:
        anker = deutung.Anker(conn)
        for t in conn.execute("""SELECT t.id, t.titel, t.gaeste, k.name AS kuenstler FROM musik_titel t
                                 JOIN musik_kuenstler k ON k.id = t.kuenstler_id""").fetchall():
            name, gaeste, titel = html.unescape(t["kuenstler"]), [], html.unescape(t["titel"])
            if name == UNBEKANNT or kein_kuenstler(name) or dateiname.nummer_als_kuenstler(name, titel):
                aus_name, titel, _ = dateiname.deuten(titel)
                if not aus_name and (vorn := deutung.kuenstler_vorn_im_titel(titel, anker)) is not None:
                    aus_name, titel = vorn                   # "Acylum Alone": bekannter Künstler am Anfang
                name = aus_name or name
            else:
                titel = dateiname.ohne_anhaengsel(titel)
            haupt = kuenstler_zerlegen(ohne_spurnummer(name)[0])[0]   # Gäste nie aus dem Künstlernamen
            grund, _, gast_im_titel = titel_zerlegen(titel)
            gaeste.append(gast_im_titel)
            if haupt and haupt != t["kuenstler"]:
                neu += vorschlagen(conn, None, t["id"], "kuenstler", t["kuenstler"], haupt)
            if grund and grund != t["titel"]:
                neu += vorschlagen(conn, None, t["id"], "titel", t["titel"], grund)
            alle = ", ".join(g for g in gaeste if g)
            if alle and alle != t["gaeste"]:
                neu += vorschlagen(conn, None, t["id"], "gaeste", t["gaeste"], alle)
    return neu
