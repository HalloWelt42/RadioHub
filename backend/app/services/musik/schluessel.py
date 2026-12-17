"""Vergleichsschlüssel für Namen: was hier gleich ist, gilt als gleich geschrieben."""
from __future__ import annotations

import re
import unicodedata

_LEER = re.compile(r"\s+")
_ARTIKEL = re.compile(r"^(the|die|der|das|les|la|le) ")


def schluessel(text: str) -> str:
    """Kleingeschrieben, Unicode vereinheitlicht, Leerraum zusammengefasst (Depeche  Mode = depeche mode)."""
    t = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return _LEER.sub(" ", t).strip()


_ZEICHEN = re.compile(r"[\W_]+", re.UNICODE)


def titelschluessel(text: str) -> str:
    """Für Titel: nur Buchstaben und Ziffern, damit Satzzeichen nicht trennen ("I'm" = "I m" = "Im")."""
    return _ZEICHEN.sub("", schluessel(text))


def sortname(name: str) -> str:
    """Zum Sortieren: ohne führenden Artikel (The Cure unter C)."""
    return _ARTIKEL.sub("", schluessel(name))


def sperrschluessel(kuenstler: str, titel: str) -> str:
    return f"{schluessel(kuenstler)}\x1f{titelschluessel(titel)}"
