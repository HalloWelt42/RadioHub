"""Künstlernamen deuten (RAD-182, Nutzer 18.12.2026: "du musst dein strategie zum bereinigen logisch aufbauen, mehrschichtig
und ausschlüsse, bekannte künstler ist gutes matching für solche fälle").

Ein Name aus Tags oder Videoquellen mischt oft Künstler, Gäste und Titel ("Fedez, Robert Miles", "Eminem Whoo Kid",
"Nik Kershaw - I Won't", "Indila - Topic"). Die Deutung läuft in festen Schichten; jede Schicht nennt ihren Grund, damit die
Vorschau zeigt, warum ein Name aufgeht:

0. Ausschluss sicherer Namen: was ein Musikarchiv bestätigt hat (Abgleich fand ein Album genau dieses Künstlers) oder von Hand
   gesetzt ist, bleibt immer (Nutzer 18.12.2026: "100% sichere nicht einbeziehen, wo Archive bestätigen, dass es korrekt ist").
1. Schreibweise: gleicher Name ohne Leerraum und Satzzeichen ("16 Volt" und "16Volt") ist derselbe Künstler; es gilt der mit
   den meisten Titeln.
1b. Beiwerk: Kanalzusatz ("- Topic", "VEVO"), Werbung ("(get tune.net)") und Gäste in Klammern fallen immer weg.
2. Ausschluss: ist der bereinigte Name selbst ein Anker (eigenes Album, genug Titel oder von Hand gesetzt), bleibt er.
3. Gruppen: an starken Trennern (Komma, Semikolon, Schrägstrich, feat, x, vs, with, presents) zerlegt. Der Anker ist der
   Name, den die Albumangabe nennt, sonst der erste bekannte Künstler, auch in einer späteren Gruppe ("Fedez, Robert Miles").
   "&" und " - " trennen schwach: nur die ganze Gruppe oder ihr erster Name kann Anker sein ("K-Ci & JoJo" bleibt).
4. Wortfolge ohne Trenner: ein Anker vorn oder hinten, der Rest ist Titel (passt zu einem Titel), wird Titel (Titel heißt nur
   "Unknown") oder fremder Inhalt (zwei Wörter und mehr, kein Bandzusatz wie "Orchestra" oder "Part II").

Der Rest gehört nie zum Künstler und wird auch kein Gast (Nutzer 18.12.2026: "es gibt keine Gäste in Künstlernamen"); Gäste
kommen nur aus ausdrücklichen Angaben im Titelfeld.

Anker sind nur Künstler mit sauberem Namen (ohne Trenner) und Gewicht; jeder falsche Eintrag existiert ja auch als Künstler.
"""
from __future__ import annotations

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from .schluessel import kein_kuenstler, kompakt, ohne_kanalzusatz, schluessel

Grund = Literal["schreibweise", "kanal", "werbung", "klammer", "album", "anker", "haeufig", "titel_hinten", "titel_vorn", "platzhalter", "fremd"]

#: Trenner zwischen Künstlern; "&" und " - " sind schwächer (echte Namen: "Simon & Garfunkel", "Rosenstein - Wagener") und
#: zählen nur, wenn ein Anker darin steht
_TRENNER = re.compile(r"\s*[,;]\s*|\s+/\s+|\s+(?:feat\.?|ft\.?|featuring|x|vs\.?|with|presents|pres\.|meets)\s+", re.IGNORECASE)
_UND = re.compile(r"\s+&\s+")
_STRICH = re.compile(r"\s+-\s+")
_KLAMMERGAST = re.compile(r"\s*[(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s+([^)\]]+)[)\]]?\s*$", re.IGNORECASE)
_WERBUNG = re.compile(r"\s*[(\[][^)\]]*\.(?:net|com|de|org|ru|info|to)\b[^)\]]*[)\]]", re.IGNORECASE)
_PLATZHALTER = re.compile(r"^(?:unknown|unbekannt|untitled|ohne titel|(?:track|titel|spur)\s*\d*)?$", re.IGNORECASE)
#: Zusätze, die zum Bandnamen gehören und nie fremder Inhalt sind ("Electric Light Orchestra Part II", "Nik Kershaw Band")
_BANDZUSATZ = re.compile(r"^(?:band|orchestra|orchester|experience|project|projekt|part|teil|trio|quartet|quartett|ensemble|group|"
                         r"gruppe|choir|chor|tribute|family|brothers|sisters|boys|girls|crew|allstars|revival|show|and|und|&|"
                         r"[ivx]+|\d+)\b", re.IGNORECASE)
#: so viele Zeichen (ohne Leerraum und Satzzeichen) braucht ein Anker in einer Wortfolge ohne Trenner ("Pink" in "Pink Floyd"
#: zählt nicht) und ein Rest, der als Titel gelten soll
KERN_MIN = 5
#: so viele Titel machen einen Künstler ohne eigenes Album zum Anker
ANKER_TITEL = 3


def platzhalter(titel: str) -> bool:
    return bool(_PLATZHALTER.match((titel or "").strip()))


def sauber(name: str) -> bool:
    """Ohne starken Trenner, Strich und Beiwerk: kann ein Anker sein; "&" darf darin stehen (Duos: "Simon & Garfunkel")."""
    return not (_TRENNER.search(name) or _STRICH.search(name) or _KLAMMERGAST.search(name) or ohne_kanalzusatz(name) != name)


@dataclass(frozen=True)
class Deutung:
    kuenstler: str
    titel: str = ""          # nur gesetzt, wenn der Titel ein Platzhalter war und im Namen stand
    grund: Grund = "anker"


class Anker:
    """Bekannte Künstler, nach denen gedeutet wird: sauberer Name und eigenes Album, genug Titel oder von Hand gesetzt.
    Gefunden wird genau oder zusammengeschrieben ("LadyGaga" = "Lady Gaga")."""

    def __init__(self, conn: sqlite3.Connection):
        self._genau: dict[str, tuple[str, str]] = {}
        self._kompakt: dict[str, tuple[str, str]] = {}
        gewicht: dict[str, int] = {}
        self.hand: set[str] = set()
        #: Schreibweisen von Künstlern, deren Album ein Musikarchiv bestätigt hat
        self.bestaetigt: set[str] = set()
        zeilen = conn.execute("""SELECT s.schluessel, s.herkunft, k.id, k.name,
                EXISTS (SELECT 1 FROM musik_album a JOIN musik_abgleich g ON g.album_id = a.id
                        WHERE a.kuenstler_id = k.id AND g.gefunden = 1) AS archiv,
                (SELECT COUNT(*) FROM musik_titel t WHERE t.kuenstler_id = k.id) AS titel,
                EXISTS (SELECT 1 FROM musik_album a WHERE a.kuenstler_id = k.id AND a.sammel = 0
                        AND substr(a.titel, 1, 1) <> '_') AS album
            FROM musik_schreibweise s JOIN musik_kuenstler k ON k.id = s.kuenstler_id""").fetchall()
        for sch, herkunft, kid, name, archiv, titel, album in zeilen:
            if herkunft == "hand":
                self.hand.add(sch)
            if archiv:
                self.bestaetigt.add(sch)
            if sauber(name) and not kein_kuenstler(name) and (archiv or album or titel >= ANKER_TITEL or herkunft == "hand"):
                self._genau.setdefault(sch, (kid, name))
                # zusammengeschrieben zählt der gewichtigste ("16Volt" mit 13 Titeln vor "16 Volt" mit 2)
                k = kompakt(sch)
                if k and titel + (1000 if archiv else 0) > gewicht.get(k, -1):
                    self._kompakt[k], gewicht[k] = (kid, name), titel + (1000 if archiv else 0)

    def staerkster(self, text: str) -> tuple[str, str] | None:
        """Der gewichtigste Anker mit derselben Schreibweise ohne Leerraum und Satzzeichen."""
        return self._kompakt.get(kompakt(text)) if kompakt(text) else None

    def finden(self, text: str) -> tuple[str, str] | None:
        """(Künstler, Name) des Ankers oder None."""
        if not text.strip():
            return None
        return self._genau.get(schluessel(text)) or self._kompakt.get(kompakt(text))


def erster_teil(name: str) -> str | None:
    """Der erste Name vor einem starken Trenner ("Argy" aus "Argy, Mama"), für die Zählung häufiger Hauptkünstler."""
    teile = _TRENNER.split(name, maxsplit=1)
    return teile[0].strip() if len(teile) == 2 and teile[0].strip() else None


def _beiwerk(name: str) -> tuple[str, Grund | None]:
    """Schicht 1: (bereinigter Name, Grund)."""
    grund: Grund | None = None
    if (ohne := ohne_kanalzusatz(name)) != name:
        name, grund = ohne, "kanal"
    if (ohne := _WERBUNG.sub("", name).strip()) != name:
        name, grund = ohne, grund or "werbung"
    if (m := _KLAMMERGAST.search(name)) and name[:m.start()].strip():
        name, grund = name[:m.start()].strip(), grund or "klammer"
    return name, grund


def _gruppen(text: str) -> list[list[str]]:
    """Schicht 3: Gruppen an starken Trennern (Komma, feat, with ...); je Gruppe die möglichen Anker in Reihenfolge: die ganze
    Gruppe ("Dimitri Vegas & Like Mike"), dann ihr erster Name vor " - " oder "&" ("Nik Kershaw - I Won't", "Blutengel &
    Meinhard"). Spätere Namen einer "&"-Gruppe gehören zu ihr und sind nie Anker ("K-Ci & JoJo" ist nicht JoJo), ebenso
    das Werk hinter " - "."""
    gruppen: list[list[str]] = []
    for g in (t.strip() for t in _TRENNER.split(text)):
        if not g:
            continue
        vorn = _UND.split(_STRICH.split(g, maxsplit=1)[0], maxsplit=1)[0].strip()
        gruppen.append([g, vorn] if vorn and vorn != g else [g])
    return gruppen


def deuten(name: str, titel: list[str], albumkuenstler: list[str], anker: Anker,
           haeufig_vorn: Counter[str] | None = None) -> Deutung | None:
    """Die Deutung eines Künstlernamens oder None, wenn er so bleibt (auch, wenn sie nur denselben Namen ergäbe: "C & C
    Music Factory" auf einem Album von C & C Music Factory)."""
    d = _deuten(name, titel, albumkuenstler, anker, haeufig_vorn)
    return None if d is None or (schluessel(d.kuenstler) == schluessel(name) and not d.titel) else d


def _deuten(name: str, titel: list[str], albumkuenstler: list[str], anker: Anker,
            haeufig_vorn: Counter[str] | None) -> Deutung | None:
    if schluessel(name) in anker.hand or schluessel(name) in anker.bestaetigt:
        return None
    # Schicht 1: nur anders geschrieben als ein gewichtigerer Künstler
    if (st := anker.staerkster(name)) is not None and schluessel(st[1]) != schluessel(name):
        return Deutung(st[1], grund="schreibweise")
    rein, grund = _beiwerk(name)
    # Schicht 2: der bereinigte Name ist selbst ein Anker
    if (selbst := anker.finden(rein)) is not None:
        return Deutung(selbst[1], grund=grund) if grund else None
    # Schicht 3: Teile mit Trennern
    gruppen = _gruppen(rein)
    if len(gruppen) > 1 or len(gruppen[0]) > 1:
        return _nach_teilen(gruppen, albumkuenstler, anker, haeufig_vorn)
    # Schicht 4: Wortfolge ohne Trenner
    if (d := _nach_woertern(rein, titel, anker)) is not None:
        return d
    return Deutung(rein, grund=grund) if grund else None


def _nach_teilen(gruppen: list[list[str]], albumkuenstler: list[str], anker: Anker,
                 haeufig_vorn: Counter[str] | None) -> Deutung | None:
    album = {schluessel(a) for a in albumkuenstler if a}
    kandidaten = [k for g in gruppen for k in g]
    # der Name, den die Albumangabe nennt ("Secret Garden, Elaine Paige" auf einem Album von Secret Garden)
    for k in kandidaten:
        if schluessel(k) in album:
            return Deutung((anker.finden(k) or ("", k))[1], grund="album")
    # sonst der erste bekannte Künstler, auch in einer späteren Gruppe ("Fedez, Robert Miles")
    for k in kandidaten:
        if (a := anker.finden(k)) is not None:
            return Deutung(a[1], grund="anker")
    # sonst ein erster Name, der mehrfach so vorn steht ("Argy, Mama", "Argy, TMB")
    if haeufig_vorn is not None and len(gruppen) > 1 and len(gruppen[0]) == 1 and haeufig_vorn[schluessel(gruppen[0][0])] >= 2:
        return Deutung(gruppen[0][0], grund="haeufig")
    return None


def _nach_woertern(name: str, titel: list[str], anker: Anker) -> Deutung | None:
    woerter = name.split()
    ohne_namen = bool(titel) and all(platzhalter(t) for t in titel)
    # Anker vorn, Rest dahinter ("Eminem Whoo Kid", "Ich und Ich Du erinnerst mich an Liebe")
    for n in range(len(woerter) - 1, 0, -1):
        vorn, rest = " ".join(woerter[:n]), " ".join(woerter[n:])
        if len(kompakt(vorn)) < KERN_MIN or (a := anker.finden(vorn)) is None:
            continue
        if len(kompakt(rest)) >= KERN_MIN and any(kompakt(rest) in kompakt(t) or kompakt(t) in kompakt(rest)
                                                  for t in titel if len(kompakt(t)) >= KERN_MIN):
            return Deutung(a[1], grund="titel_hinten")
        if ohne_namen and len(kompakt(rest)) >= KERN_MIN:
            return Deutung(a[1], titel=rest.strip(" -"), grund="platzhalter")
        if len(woerter) - n >= 2 and not _BANDZUSATZ.match(rest):
            return Deutung(a[1], grund="fremd")
        return None
    # Anker hinten, Titel davor ("Du erinnerst mich an Liebe Ich und Ich")
    for n in range(1, len(woerter)):
        vorn, hinten = " ".join(woerter[:n]), " ".join(woerter[n:])
        if len(kompakt(hinten)) < KERN_MIN or (a := anker.finden(hinten)) is None:
            continue
        if len(kompakt(vorn)) >= KERN_MIN and any(kompakt(vorn) in kompakt(t) or kompakt(t) in kompakt(vorn)
                                                  for t in titel if len(kompakt(t)) >= KERN_MIN):
            return Deutung(a[1], grund="titel_vorn")
        if ohne_namen and len(kompakt(vorn)) >= KERN_MIN:
            return Deutung(a[1], titel=vorn, grund="platzhalter")
        return None
    return None


def kuenstler_vorn_im_titel(titel: str, anker: Anker) -> tuple[str, str] | None:
    """(Künstler, Titel) aus einem Titel ohne Trenner, der mit einem bekannten Künstler beginnt ("Acylum Alone" unter
    "Unbekannt"); nur, wenn ein Rest bleibt."""
    woerter = titel.split()
    for n in range(len(woerter) - 1, 0, -1):
        vorn = " ".join(woerter[:n])
        if len(kompakt(vorn)) >= KERN_MIN and (a := anker.finden(vorn)) is not None:
            return a[1], " ".join(woerter[n:]).strip(" -_")
    return None
