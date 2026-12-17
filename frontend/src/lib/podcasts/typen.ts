// Datenmodell der Podcasts (RAD-17), unabhängig vom Backend: die Ansichten kennen nur diese Typen, die Quelle bildet die
// Antworten darauf ab (backend.ts). Zeiten in Sekunden, Daten als ISO-Text.

/** Art eines Abos (RAD-181): bestimmt den Menüpunkt, unter dem es steht; die Seite ist dieselbe, nur danach gefiltert */
export type Aboart = "podcast" | "hoerspiel";
export const ABOARTEN: readonly Aboart[] = ["podcast", "hoerspiel"];
/** Gattung unter Hörspiele: ein Hörspiel oder ein Hörbuch (Lesung), klar gekennzeichnet; ein Podcast trägt die Vorgabe */
export type Gattung = "hoerspiel" | "hoerbuch";
/** wie ein Abo eingeordnet ist, in einer Wahl: Podcast, Hörspiel oder Hörbuch (Art und Gattung zusammen) */
export type Einordnung = "podcast" | Gattung;

export interface Abo {
  id: number;
  art: Aboart;
  gattung: Gattung;
  titel: string;
  autor: string;
  beschreibung: string;
  /** Adresse des Bilds, über die eigene App (nie direkt fremde Server) */
  bild: string;
  feed: string;
  /** neue Folgen von selbst in der Kellerwolke speichern */
  autoLaden: boolean;
  /** oben angeheftet (steht vor den übrigen) */
  angeheftet: boolean;
  /** gemerkte Sortierung der Folgen dieses Abos, leer: die der Ansicht */
  sortierung: Podcastsortierung | "";
  /** eigener Ordner (Gruppierung in der Seitenleiste), null: lose */
  ordnerId: string | null;
  /** zuletzt aktualisiert (ISO) oder leer */
  aktualisiert: string;
  folgen: number;
  /** Zahl der in der Kellerwolke gespeicherten Folgen */
  gespeichert: number;
  ungehoert: number;
  heuteUngehoert: number;
  wocheUngehoert: number;
  monatUngehoert: number;
  /** Länge aller Folgen in Sekunden */
  dauerGesamt: number;
  /** Werbestellen beim Hören überspringen (RAD-32) */
  werbungUeberspringen: boolean;
  /** neue Folgen von selbst auf Werbung durchsuchen */
  werbungPruefen: boolean;
  /** Zahl der Folgen mit Werbestellen */
  werbungFolgen: number;
  /** Stücke Zusatzmaterial der Sammlung selbst, ohne die der Folgen (RAD-181) */
  zusatzmaterial: number;
}

/** Ein Stück Zusatzmaterial eines Abos oder einer Folge (RAD-181): Vorder- und Rückseite, Booklet, Inhaltsangabe */
export interface Zusatzstueck {
  id: number;
  titel: string;
  /** Bild, PDF oder Text */
  art: "bild" | "pdf" | "text";
  /** Gliederung im Material einer Sammlung, etwa "Folge 16: Kurs auf Wega 5"; leer ohne */
  gruppe: string;
  groesse: number;
  /** Adresse des Inhalts zum Anzeigen und Herunterladen */
  adresse: string;
}

/** eigener Ordner der Abos (RAD-23); löschen nimmt nur die Gruppierung */
export interface Ordner {
  id: string;
  name: string;
  /** Bereich, in dem er angelegt wurde; leer zeigt nur dieser ihn (RAD-181) */
  art: Aboart;
  /** Ordner, in dem er liegt; null auf der obersten Ebene (RAD-184) */
  elternId: string | null;
  /** aufgeklappt */
  offen: boolean;
}

/** Sprungmarke in einer Folge (RAD-181), etwa ein Kapitel einer Hörspielfolge */
export interface Kapitel {
  /** Beginn in Sekunden */
  start: number;
  titel: string;
}

export interface Folge {
  id: number;
  aboId: number;
  titel: string;
  beschreibung: string;
  /** Länge in Sekunden, 0 unbekannt */
  dauer: number;
  /** veröffentlicht (ISO) */
  datum: string;
  /** zuletzt gehörte Stelle in Sekunden */
  stelle: number;
  gehoert: boolean;
  /** in der Kellerwolke gespeichert (Ablage), hörbar auch wenn der Feed sie nicht mehr hat */
  gespeichert: boolean;
  /** Pfad der gespeicherten Datei in der Ablage, leer ohne */
  ablagePfad: string;
  /** Größe der gespeicherten Datei in Bytes */
  groesse: number;
  bild: string;
  /** Werbestellen dieser Folge: Zahl und Dauer in Sekunden (RAD-32) */
  werbung: { anzahl: number; dauer: number };
  /** Kapitel in ihrer Reihenfolge, leer ohne */
  kapitel: Kapitel[];
  /** Stücke Zusatzmaterial dieser Folge (RAD-181) */
  zusatzmaterial: number;
  /** nur in Listen über mehrere Abos */
  aboTitel?: string;
}

/** Eine Datei, die zu einer gespeicherten Folge gehört (sie selbst, ihre Fassungen und Transkripte) */
export interface Folgendatei {
  pfad: string;
  groesse: number;
}

/** Welche Folgen: ein Filter für Rechner und Telefon (früher dort heute/Woche/alle, hier alle/ungehört/geladen) */
export type Folgenfilter = "alle" | "heute" | "woche" | "ungehoert" | "gespeichert" | "gehoert" | "angefangen";
export const FOLGENFILTER: readonly Folgenfilter[] = ["alle", "heute", "woche", "ungehoert", "gespeichert", "gehoert", "angefangen"];

/** Sortierung der Folgen in der Ansicht (und je Abo gemerkt) */
export type Podcastsortierung = "neu" | "alt" | "titel" | "laenge";
export const PODCASTSORTIERUNG: readonly Podcastsortierung[] = ["neu", "alt", "titel", "laenge"];

export type Folgensortierung = "datum" | "titel" | "dauer";

export interface Folgenabfrage {
  /** nur Abos dieser Art (RAD-181); fehlt: alle Arten */
  art?: Aboart;
  /** nur diese Abos; leer oder fehlt: alle */
  abos?: number[];
  filter?: Folgenfilter;
  sortierung?: Folgensortierung;
  /** neueste zuerst (Vorgabe) bzw. absteigend */
  absteigend?: boolean;
  anzahl?: number;
  /** Zeiger der vorigen Seite */
  nach?: string | null;
}

export interface Folgenseite {
  folgen: Folge[];
  gesamt: number;
  /** Zeiger auf die nächste Seite, null am Ende */
  weiter: string | null;
}

/** Ein Covervorschlag aus dem Netz (RAD-181) */
export interface Covervorschlag {
  quelle: string;
  titel: string;
  /** Adresse des Bildes an der Quelle (zum Übernehmen) */
  bild: string;
  /** Vorschau über die eigene App: der Browser lädt nie direkt von fremden Servern */
  vorschau: string;
}

/** Treffer der Suche im Verzeichnis (zum Abonnieren) */
export interface Fundstueck {
  titel: string;
  autor: string;
  bild: string;
  feed: string;
  beschreibung: string;
  /** woher (Verzeichnis); ob schon abonniert, sagt die Aboliste (gleicher Feed) */
  herkunft: string;
  /** hier nicht abrufbar (Webversion: der Server des Podcasts erlaubt es dem Browser nicht); er steht trotzdem da, blass (RAD-149) */
  gesperrt?: boolean;
}

export interface Aktualisierungsstand {
  /** nächste automatische Aktualisierung (ISO) oder null */
  naechste: string | null;
  abstandStunden: number;
  automatisch: boolean;
}
