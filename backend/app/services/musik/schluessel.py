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


def kompakt(text: str) -> str:
    """Ohne Leerraum und Satzzeichen, für zusammengeschriebene Namen ("LadyGaga" = "Lady Gaga")."""
    return _ZEICHEN.sub("", schluessel(text))


#: Angaben, die keinen Künstler nennen ("<Unbekannt>", "Unknown Artist"): als Albumkünstler wird das Album ein Sampler, als
#: Titelkünstler steht der echte meist im Titel ("Alice Cooper - Poison"; Nutzer 18.12.2026: "sammel-CDs haben keine künstler")
_KEIN_KUENSTLER = {"unbekannt", "unknown", "unknownartist", "unbekannterkunstler", "unbekannterinterpret", "artist", "interpret"}


def kein_kuenstler(name: str) -> bool:
    return kompakt(name or "") in _KEIN_KUENSTLER


#: Albumnamen, die keinen nennen: Platzhalter der Brennprogramme ("Unbekanntes Album (27.08.2018 00:52:14)", "<Unbekannt>")
_KEIN_ALBUM = {"unbekannt", "unbekanntesalbum", "unknown", "unknownalbum", "untitled", "ohnetitel", "album"}
_KLAMMERZUSATZ = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")


def kein_albumname(titel: str) -> bool:
    return kompakt(_KLAMMERZUSATZ.sub("", titel or "")) in _KEIN_ALBUM


def titelschluessel(text: str) -> str:
    """Für Titel: nur Buchstaben und Ziffern, damit Satzzeichen nicht trennen ("I'm" = "I m" = "Im")."""
    return _ZEICHEN.sub("", schluessel(text))


def sortname(name: str) -> str:
    """Zum Sortieren: ohne führenden Artikel (The Cure unter C)."""
    return _ARTIKEL.sub("", schluessel(name))


def sperrschluessel(kuenstler: str, titel: str) -> str:
    return f"{schluessel(kuenstler)}\x1f{titelschluessel(titel)}"


# --- Zusätze in Titeln (RAD-182, 17.12.2026) ---------------------------------------------------------------------------
#: Gäste: "(feat. X)", "[ft. X]", "feat. X" am Ende, "featuring X"
_GAESTE = re.compile(r"\s*[\(\[]\s*(?:feat\.?|ft\.?|featuring)\s+([^\)\]]+?)\s*[\)\]]"
                     r"|\s+(?:feat\.|ft\.|featuring)\s+(.+)$", re.IGNORECASE)
#: Zusätze, die nur eine Fassung desselben Stücks bezeichnen (nicht Live, Remix oder Akustik: die klingen anders)
_FASSUNG = (r"(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?remaster(?:ed)?(?:\s+(?:version|\d{4}))*(?:\s+\d{4})?"
            r"|radio\s+(?:edit|version|cut)|single\s+(?:edit|version|mix)|album\s+version|edit|short\s+version"
            r"|mono(?:\s+version)?|stereo(?:\s+version)?|original\s+version")
_ZUSATZ_KLAMMER = re.compile(rf"\s*[\(\[]\s*({_FASSUNG})\s*[\)\]]", re.IGNORECASE)
_ZUSATZ_STRICH = re.compile(rf"\s+-\s+({_FASSUNG})\s*$", re.IGNORECASE)


def titel_zerlegen(titel: str) -> tuple[str, str, str]:
    """(Grundtitel, Zusatz der Fassung, Gäste): "Song (feat. X) - Remastered 2009" = ("Song", "Remastered 2009", "X")."""
    gaeste: list[str] = []

    def gast(m: re.Match[str]) -> str:
        gaeste.append((m.group(1) or m.group(2) or "").strip())
        return ""

    rest = _GAESTE.sub(gast, titel or "")
    zusatz = ""
    for muster in (_ZUSATZ_KLAMMER, _ZUSATZ_STRICH):
        if m := muster.search(rest):
            zusatz = zusatz or m.group(1).strip()
            rest = muster.sub("", rest)
    rest = _LEER.sub(" ", rest).strip(" -")
    return (rest or (titel or "").strip(), zusatz, ", ".join(g for g in gaeste if g))


_GAST_IM_KUENSTLER = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+(.+)$", re.IGNORECASE)
#: Gäste in Klammern, auch ohne schließende ("Eminem (feat. Proof)", "Eminem (with DJ Buttafingaz")
_GAST_IN_KLAMMER = re.compile(r"\s*[(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s+([^)\]]+)[)\]]?\s*$", re.IGNORECASE)


def kuenstler_zerlegen(name: str) -> tuple[str, str]:
    """(Künstler, Gäste): "Eminem feat. Rihanna" = ("Eminem", "Rihanna"), ebenso "Eminem (feat. Proof)";
    "Simon & Garfunkel" bleibt ganz."""
    for muster in (_GAST_IN_KLAMMER, _GAST_IM_KUENSTLER):
        if (m := muster.search(name or "")) and name[:m.start()].strip():
            return name[:m.start()].strip(), m.group(1).strip()
    return (name or "").strip(), ""


#: Zusatz automatisch angelegter Kanäle aus Videoquellen ("Indila - Topic", "LadyGagaVEVO"): gehört nie zum Namen
#: (Nutzer 18.12.2026: "titel und künstler vermischt")
_KANALZUSATZ = re.compile(r"(?:\s+-\s+topic|(?<=\w)vevo)$", re.IGNORECASE)


def ohne_kanalzusatz(name: str) -> str:
    """"Indila - Topic" = "Indila", "LadyGagaVEVO" = "LadyGaga" (zusammengeschrieben findet ihn kompakt()); sonst bleibt er."""
    return _KANALZUSATZ.sub("", name or "").strip()


#: Spurnummer vor dem Künstler ("(01) And One", "004 Elton John"); echte Namen mit Zahl ("2 Unlimited", "50 Cent")
#: beginnen nie mit einer Null oder einer Klammer
_NUMMER_VORN = re.compile(r"^(?:\((\d{1,3})\)\s*|(0\d{1,2})\s+)(?=\S)")


def ohne_spurnummer(name: str) -> tuple[str, int]:
    """(Name, Nummer): "(01) And One" = ("And One", 1); ohne Nummer vorn bleibt der Name, Nummer 0."""
    if m := _NUMMER_VORN.match(name or ""):
        return name[m.end():].strip(), int(m.group(1) or m.group(2))
    return (name or "").strip(), 0
