"""Modelle der Musik, die Router und Dienste austauschen."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Herkunft = Literal["auto", "hand"]


class Angaben(BaseModel):
    """Was eine Tondatei über sich sagt (Tags und Tonspur)."""
    kuenstler: str = ""
    albumkuenstler: str = ""
    album: str = ""
    titel: str = ""
    #: Gastkünstler aus "feat." im Titel oder Künstler
    gaeste: str = ""
    #: Art der Fassung aus dem Titel (Remastered, Radio Edit); der Titel steht ohne
    zusatz: str = ""
    nummer: int = 0
    scheibe: int = 1
    jahr: Optional[int] = None
    genre: str = ""
    format: str
    verlustfrei: bool
    bits: Optional[int] = None
    rate: Optional[int] = None
    kbit: Optional[int] = None
    dauer_s: float = 0


class Fassung(BaseModel):
    id: str
    format: str
    verlustfrei: bool
    bits: Optional[int] = None
    rate: Optional[int] = None
    kbit: Optional[int] = None
    groesse: int
    dauer_s: float
    pfad: str
    zusatz: str = Field("", description="Art der Fassung aus dem Titel, etwa Remastered 2009 oder Radio Edit")

    @property
    def rang(self) -> tuple:
        """Je größer, desto besser: verlustfrei vor verlustbehaftet, dann Auflösung, dann Datenrate."""
        return (self.verlustfrei, (self.bits or 0) * (self.rate or 0), self.kbit or 0)

    @property
    def guete(self) -> str:
        """Kurz für die Anzeige: "FLAC 16/44" oder "MP3 320"."""
        if self.verlustfrei:
            return f"{self.format} {self.bits or 16}/{round((self.rate or 44100) / 1000)}"
        return f"{self.format} {self.kbit or '?'}"


class Titel(BaseModel):
    id: str
    titel: str
    gaeste: str = Field("", description="Gastkünstler (aus feat. im Titel oder Künstler)")
    kuenstler_id: str
    kuenstler: str
    dauer_s: float
    favorit: bool
    gespielt: int
    beste: Optional[str] = Field(None, description="Güte der besten Fassung, etwa FLAC 16/44")
    fassungen: int = 0
    scheibe: Optional[int] = None
    nummer: Optional[int] = None
    album_id: Optional[str] = Field(None, description="ein Album des Titels, für das Cover (mit Cover zuerst)")
    auch_in: list["AlbumVerweis"] = Field(default_factory=list, description="andere Alben mit demselben Titel (nur in der Albumansicht)")


class AlbumVerweis(BaseModel):
    """ein anderes Album, auf dem ein Titel auch steht: anklickbar in der Albumansicht (Nutzer 18.12.2026)"""
    id: str
    titel: str


class Album(BaseModel):
    id: str
    titel: str
    kuenstler_id: Optional[str]
    kuenstler: Optional[str]
    jahr: Optional[int]
    titelzahl: int
    bild: bool = False
    sammel: bool = Field(False, description="Sammelalbum für Titel von Künstlern ohne eigenes Album")


class AlbumMitTiteln(Album):
    titel_liste: list[Titel]


class Schreibweise(BaseModel):
    text: str
    herkunft: Herkunft


class Kuenstler(BaseModel):
    id: str
    name: str
    titelzahl: int
    albenzahl: int
    bild_album_id: Optional[str] = Field(None, description="Album, dessen Cover für den Künstler steht")
    bild: bool = Field(False, description="eigenes Künstlerbild (sonst steht ein Albumcover für ihn)")


#: Reihenfolge der Titel auf der Künstlerseite: nach deinem Hören, wie auf den Alben, nach Namen oder deine eigene
Folge = Literal["gehoert", "original", "name", "eigene"]


class KuenstlerSeite(Kuenstler):
    schreibweisen: list[Schreibweise]
    alben: list[Album]
    #: die Titel des Künstlers in der gewählten Folge
    top: list[Titel]
    folge: Folge = "gehoert"


class Sperre(BaseModel):
    id: str
    kuenstler: str
    titel: str
    gesperrt_am: str


class Stand(BaseModel):
    kuenstler: int
    alben: int
    titel: int
    fassungen: int
    groesse: int
    gesperrt: int


class Ergebnis(BaseModel):
    """Was eine Übernahme mit einer Datei gemacht hat."""
    art: Literal["neu", "fassung", "schon_da", "abgelehnt"]
    titel_id: Optional[str] = None
    fassung_id: Optional[str] = None
    pfad: Optional[str] = None
    meldung: str = ""


Magisch = Literal["zuletzt", "meist", "favoriten", "zufall", "nie"]


class Liste(BaseModel):
    id: str
    name: str
    titelzahl: int
    #: magische Listen füllen sich selbst und stehen immer oben; der Name kommt dann aus der Oberfläche
    magisch: Optional[Magisch] = None


class ListeMitTiteln(Liste):
    titel_liste: list[Titel]


class Umbenennung(BaseModel):
    """Folge eines neuen Künstlernamens: nur umbenennen oder mit einem vorhandenen Künstler zusammenführen."""
    alt: str
    neu: str
    ziel_id: Optional[str] = Field(None, description="trägt schon ein anderer Künstler den Namen, gehen beide in ihm auf")
    ziel_titel: int = 0
    titelzahl: int


class LoeschDatei(BaseModel):
    pfad: str
    format: str
    groesse: int


class LoeschTitel(BaseModel):
    id: str
    titel: str
    alben: list[str] = Field(default_factory=list, description="Alben, in denen der Titel steht")
    dateien: list[LoeschDatei]


class KuenstlerLoeschung(BaseModel):
    """Folgen, bevor alles eines Künstlers gelöscht wird (RAD-197): jeder Titel mit seinen Dateien, die in den Papierkorb
    der Kellerwolke gehen, Alben, die danach leer sind und verschwinden, und Listen, die Titel verlieren."""
    kuenstler_id: str
    name: str
    titel: list[LoeschTitel]
    dateizahl: int
    groesse: int
    alben_weg: list[str] = Field(description="Alben, die danach keinen Titel mehr haben und verschwinden")
    alben_kuerzer: list[str] = Field(description="Alben mit Titeln anderer Künstler, die nur diese Titel verlieren")
    listen: list[str] = Field(description="Wiedergabelisten, aus denen Titel verschwinden")
    favoriten: int = 0


class KuenstlerGeloescht(BaseModel):
    titelzahl: int
    pfade: list[str] = Field(description="Dateien, die im Papierkorb der Kellerwolke liegen")
    fehlgeschlagen: list[str] = Field(default_factory=list, description="Dateien, die nicht in den Papierkorb gingen")


class Zusammenfuehrung(BaseModel):
    """Ein Künstler, dessen Name fremden Inhalt trägt ("Fedez, Robert Miles", "Eminem Whoo Kid", "Indila - Topic")."""
    kuenstler_id: str
    name: str
    ziel: str = Field(description="der Hauptkünstler, zu dem die Titel gehen")
    ziel_id: Optional[str] = Field(None, description="schon vorhanden; leer: entsteht beim Zusammenführen")
    titelzahl: int
    titel: str = Field("", description="stand der Titel im Künstlernamen (Titel nur \"Unknown\"), wird er dieser")
    grund: str = Field("anker", description="Schicht der Deutung (deutung.Grund): schreibweise, kanal, werbung, klammer, album, anker, haeufig, "
                                            "titel_hinten, titel_vorn, platzhalter, fremd")


class OffeneZuordnung(BaseModel):
    """Eine Schreibweise, die die App nicht sicher zuordnen kann, mit Vorschlag."""
    text: str
    kuenstler_id: str
    titelzahl: int
    beispiel: str = ""
    vorschlag_id: Optional[str] = None
    vorschlag: Optional[str] = None


class Doppel(BaseModel):
    """Ein Titel mit mehreren Fassungen; die erste ist die beste und bleibt."""
    titel: Titel
    fassungen: list[Fassung]
