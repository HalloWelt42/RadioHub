"""Falsch gelesene Zeichen in Namen reparieren (RAD-182, 17.12.2026).

Ältere Dateien und Ordner tragen Namen, die in einer anderen Kodierung geschrieben und als Latin-1 gelesen wurden: deutsche
Umlaute als UTF-8 ("LÃ¶cher" statt "Löcher"), Russisch als Windows-1251 ("Ëþäè" statt "Люди"), Chinesisch als GBK
("ÎÚ¶à" statt "乌多"). Repariert wird nur, was eindeutig so aussieht; echte Namen mit Umlauten oder Hochzahlen
("Größenwahn", "Chaos Total²³") bleiben, wie sie sind.
"""
from __future__ import annotations

import re

_FREMD = re.compile(r"[^\u0000-ÿ]")          # schon echte Zeichen jenseits von Latin-1: nichts zu reparieren
_HOCH = re.compile(r"[\u0080-ÿ]")
_LAUF = re.compile(r"[\u0080-ÿ]{3,}")         # drei und mehr hohe Zeichen am Stück: so schreibt kein Mensch Latin-1
_CJK = re.compile(r"[㐀-鿿]")
_KYRILLISCH = re.compile(r"[Ѐ-ӿ]")


def _buchstaben(s: str) -> int:
    return sum(c.isascii() and c.isalpha() for c in s)


def _als(s: str, kodierung: str) -> str | None:
    try:
        return s.encode("latin-1").decode(kodierung)
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None


def reparieren(s: str) -> str:
    """Name mit falsch gelesenen Zeichen in die richtigen Zeichen; alles andere unverändert."""
    if not s or _FREMD.search(s) or not _HOCH.search(s):
        return s
    utf = _als(s, "utf-8")
    if utf is not None and utf != s:
        return utf                                  # gültiges UTF-8 aus mehreren hohen Bytes ist kein Zufall
    if not _LAUF.search(s):
        return s
    hoch = {ord(c) for c in _HOCH.findall(s)}
    if all(b >= 0xC0 or b in (0xA8, 0xB8) for b in hoch):
        neu = _als(s, "cp1251")                     # Kyrillisch liegt in Windows-1251 auf C0 bis FF (dazu Ё und ё)
        return neu if neu and _KYRILLISCH.search(neu) else s
    neu = _als(s, "gbk")
    if neu and _CJK.search(neu) and not _HOCH.search(neu) and _buchstaben(neu) == _buchstaben(s):
        return neu                                  # kein lateinischer Buchstabe darf dabei verschluckt werden
    return s
