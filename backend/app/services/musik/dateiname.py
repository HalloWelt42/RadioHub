"""Künstler und Titel aus einem Dateinamen ohne Angaben (RAD-182, 17.12.2026).

Geladene Videos und alte Sammlungen heißen etwa "Alison Wonderland \u2013 Run (Official Video) (192 kbit_s)" (mit langem Strich),
"and one- no song for you", "Adel Tawil _Unsere Lieder_" oder "07 - Depeche Mode - Halo". Die Regeln:
- Anhängsel weg, die nichts über das Stück sagen: Datenrate ("(192 kbit_s)"), Video- und Liedtextvermerke
- Spurnummer vorn weg, wenn sie eine ist: mit Trennzeichen ("07 - ", "07. "), mit führender Null ("07 ") oder vor einem
  Titel ohne Künstler ("12 Halo"); "5 Seconds Of Summer - Hey" und "50 Cent - Candy Shop" behalten die Zahl
- Künstler und Titel trennt ein Strich: " - ", der lange Strich (U+2013, U+2014) und ein Strich mit Leerraum auf einer Seite;
  ein Strich ohne Leerraum ("Jay-Z", "And One-My Warrior") trennt nicht, das ist nicht sicher zu entscheiden
- "Künstler _Titel_": Unterstriche stehen in Dateinamen für Anführungszeichen
"""
from __future__ import annotations

import re

#: Datenrate, auch abgeschnitten am Ende eines zu langen Namens ("(192 kbit")
_RATE = re.compile(r"\s*[\(\[]\s*\d{2,4}\s*(?:kbit_?s|kbit/s|kbps|k)\s*[\)\]]|\s*[\(\[]\s*\d{2,4}\s*kbi?t?\w*$", re.IGNORECASE)
_VERMERK = re.compile(
    r"\s*[\(\[]\s*(?:official|offiziell\w*)?\s*(?:music\s*|musik\s*)?(?:video(?:clip)?|audio|lyrics?(?:\s*video)?|"
    r"visuali[sz]er|hd|hq|4k|full\s*hd|official|offiziell\w*)(?:\s*(?:hd|hq|4k))?\s*[\)\]]", re.IGNORECASE)
_TRENNER = re.compile("\\s+[-\u2013\u2014]\\s+|\\s*[\u2013\u2014]\\s*|\\s+-(?=\\S)|(?<=\\S)-\\s+")
_NUMMER_MIT_ZEICHEN = re.compile(r"^(\d{1,3})\s*[.\-_)]\s*(?=\S)")
_NUMMER_MIT_NULL = re.compile(r"^(0\d{1,2})\s+(?=\S)")
_NUMMER_LEER = re.compile(r"^(\d{1,3})\s+(?=\S)")
_ANFUEHRUNG = re.compile(r"^(.+?)\s+_(.+?)_\s*$")
_LEER = re.compile(r"\s+")


def ohne_anhaengsel(text: str) -> str:
    """Ohne Datenrate und Video- oder Liedtextvermerk; Unterstriche statt Leerraum werden Leerraum."""
    rest = _VERMERK.sub("", _RATE.sub("", text or ""))
    rest = _RATE.sub("", rest)
    if "_" in rest and " " not in rest.strip():
        rest = rest.replace("_", " ")
    return _LEER.sub(" ", rest).strip(" -")


def nummer_als_kuenstler(kuenstler: str, titel: str) -> bool:
    """Steht im Künstlerfeld nur die Spurnummer, mit der auch der Titel beginnt ("04" und "04 - Nirvana - The Man Who Sold
    the World"), ist der Titel ein ganzer Dateiname (Nutzer 18.12.2026: "es gibt künstler 04 nicht. allein schon am titel
    erkennt man was echt ist"); "883" mit "Nord Sud Ovest Est" bleibt eine Band."""
    k = (kuenstler or "").strip()
    return k.isdigit() and len(k) <= 3 and bool(re.match(rf"^{k}\s*[.\-_)]\s*\S", (titel or "").strip()))


def deuten(stamm: str) -> tuple[str, str, int]:
    """(Künstler, Titel, Spurnummer) aus dem Namen ohne Endung; Künstler leer, wenn der Name keinen nennt."""
    text = ohne_anhaengsel(stamm)
    nummer = 0
    if m := (_NUMMER_MIT_ZEICHEN.match(text) or _NUMMER_MIT_NULL.match(text)):
        nummer, text = int(m.group(1)), text[m.end():]
    elif (m := _NUMMER_LEER.match(text)) and not _TRENNER.search(text):
        nummer, text = int(m.group(1)), text[m.end():]
    teile = _TRENNER.split(text, maxsplit=1)
    if len(teile) == 2 and all(t.strip() for t in teile):
        kuenstler, titel = teile
    elif m := _ANFUEHRUNG.match(text):
        kuenstler, titel = m.group(1), m.group(2)
    else:
        kuenstler, titel = "", text
    return kuenstler.strip(), titel.strip().strip("_").strip(), nummer
