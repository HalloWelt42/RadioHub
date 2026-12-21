// Musik (RAD-182) gegen das eigene Backend (/api/musik): Typen wie dort (services/musik/modell.py) und jede Anfrage an einer
// Stelle. Bilder und Ton kommen über die eigene App.
import { api } from "../api.js";

export interface Titel {
  id: string; titel: string; gaeste?: string; kuenstler_id: string; kuenstler: string; dauer_s: number; favorit: boolean; gespielt: number;
  beste: string | null; fassungen: number; scheibe?: number | null; nummer?: number | null; album_id?: string | null; auch_in: { id: string; titel: string }[];
}
export interface Album { id: string; titel: string; kuenstler_id: string | null; kuenstler: string | null; jahr: number | null; titelzahl: number; bild: boolean }
export interface AlbumMitTiteln extends Album { titel_liste: Titel[] }
/** `bild`: eigenes Künstlerbild (aus dem Netz gewählt); sonst steht `bild_album_id` für ihn */
export interface Kuenstler { id: string; name: string; titelzahl: number; albenzahl: number; bild_album_id: string | null; bild?: boolean }
export interface Schreibweise { text: string; herkunft: "auto" | "hand" }
/** Liedtext (RAD-182): Zeilen mit Beginn in Sekunden, wenn die Quelle Zeitmarken hat */
export interface Liedzeile { ab: number | null; text: string }
/** Treffer des Liedtextdiensts zur Wahl von Hand */
/** Ähnliches: welcher Weg greift (KI über Einbettungen oder konventionell) und warum */
export type AehnlichMethode = "merkmale" | "verlauf" | "liedtext";
export interface Lernstand { gelernt: number; gesamt: number; meldung: string }
export interface Aehnliches {
  methode: AehnlichMethode;
  weg: "ki" | "verlauf" | "liedtext" | "konventionell";
  /** warum die gewählte Methode nicht greift */
  ausweich: "" | "wenig_verlauf" | "ohne_liedtext" | "liedtext_lernt" | "liedtext_fehler" | "abgeschaltet" | "ohne_leitstelle";
  /** warum der konventionelle Weg greift */
  grund: "" | "abgeschaltet" | "ohne_leitstelle" | "lernt" | "fehler";
  modell: string;
  merkmale: Lernstand;
  liedtext: Lernstand | null;
  titel: Titel[];
}
/** Ordnung der linken Leiste; Zufall würfelt bei jedem Abruf neu */
export type Ordnung = "name" | "titel" | "neu" | "gehoert" | "zuletzt" | "jahr" | "zufall";
/** aus dem Gesang gehörter Text: ein Vorschlag, gilt erst nach Prüfung im Abgleich (RAD-182) */
export interface Liedvorschlag { text: string; zeilen: Liedzeile[]; sprache: string; modell: string; gehoert_am: string }
export interface Hoerstand { vorschlag: Liedvorschlag | null; auftrag: string | null }
export interface Liedkandidat { kuenstler: string; titel: string; album: string; dauer_s: number | null; zeitlich: boolean; text: string }
export interface Liedtext { herkunft: "datei" | "dienst" | "hand" | "keiner"; zeitlich: boolean; zeilen: Liedzeile[] }
export type Folge = "gehoert" | "original" | "name" | "eigene";
export interface KuenstlerSeite extends Kuenstler { schreibweisen: Schreibweise[]; alben: Album[]; top: Titel[]; folge: Folge }
export interface Fassung { id: string; format: string; verlustfrei: boolean; bits: number | null; rate: number | null; kbit: number | null; groesse: number; dauer_s: number; pfad: string; zusatz?: string }
export interface Stand { kuenstler: number; alben: number; titel: number; fassungen: number; groesse: number; gesperrt: number }
export interface Sperre { id: string; kuenstler: string; titel: string; gesperrt_am: string }
export type Magisch = "zuletzt" | "meist" | "favoriten" | "zufall" | "nie";
/** `magisch`: füllt sich selbst, steht oben, lässt sich nicht von Hand ändern (Name dann aus den Texten) */
export interface Liste { id: string; name: string; titelzahl: number; magisch?: Magisch | null }
export interface ListeMitTiteln extends Liste { titel_liste: Titel[] }
export interface OffeneZuordnung { text: string; kuenstler_id: string; titelzahl: number; beispiel: string; vorschlag_id: string | null; vorschlag: string | null }
/** Künstler, der eigentlich ein anderer mit Gästen ist ("50 Cent, Akon"); ziel_id leer: der Hauptkünstler entsteht erst */
/** Album bearbeiten: Angaben mit dem Namen ohne Klammerzusatz als Vorschlag */
export interface AlbumBearbeitung { album_id: string; titel: string; jahr: number | null; kuenstler: string; titelzahl: number; gedeutet: string | null }
/** Album im Musikarchiv oder Musikdienst */
export interface AlbumTreffer { quelle: "archiv" | "dienst"; name: string; kuenstler: string; jahr: number | null; titelzahl: number;
  vorschau: string; bild: string; passt: boolean }
/** Folge des Speicherns: ein gleichnamiges Album desselben Künstlers nimmt dieses auf */
export interface AlbumFolge { ziel_id: string | null; ziel_titel: number; titelzahl: number }
/** Künstler bearbeiten: Name mit Vorschlägen aus Deutung, Titeln und bekannten Schreibweisen */
export interface KuenstlerBearbeitung { kuenstler_id: string; name: string; titelzahl: number; albenzahl: number;
  gedeutet: string | null; aus_titeln: string | null; schreibweisen: string[] }
/** Künstler im Musikdienst */
export interface KuenstlerTreffer { name: string; vorschau: string; bild: string; alben: number; fans: number; passt: boolean }
/** Folge eines neuen Künstlernamens: nur umbenennen oder in einem vorhandenen Künstler aufgehen */
export interface Umbenennung { alt: string; neu: string; ziel_id: string | null; ziel_titel: number; titelzahl: number }
/** Folgen von "Alles von diesem Künstler löschen" (RAD-197): Titel mit Dateien, Alben, Listen */
export interface LoeschDatei { pfad: string; format: string; groesse: number }
export interface KuenstlerLoeschung {
  kuenstler_id: string; name: string; titel: { id: string; titel: string; alben: string[]; dateien: LoeschDatei[] }[];
  dateizahl: number; groesse: number; alben_weg: string[]; alben_kuerzer: string[]; listen: string[]; favoriten: number;
}
export interface KuenstlerGeloescht { titelzahl: number; pfade: string[]; fehlgeschlagen: string[] }
export interface Zusammenfuehrung { kuenstler_id: string; name: string; ziel: string; ziel_id: string | null; titelzahl: number; titel: string; grund: string }
export interface Doppel { titel: Titel; fassungen: Fassung[] }
/** Bild aus dem Netz zur Wahl; `passt`: Künstler (und Album) stimmen überein. `vorschau` geht über die eigene App */
export interface Netzbild { quelle: string; titel: string; bild: string; passt: boolean; vorschau: string }
export type Bildbesitzer = "alben" | "kuenstler";
/** Stand der Bereinigung mit offenen Aufträgen (zum Verfolgen) */
export interface Bereinigung {
  alben_ohne_bild: number; kuenstler_ohne_bild: number; alben: number; abgeglichen: number; vorschlaege: number;
  auftrag_bilder: string | null; auftrag_abgleich: string | null;
}
export type Vorschlagsfeld = "album" | "jahr" | "nummer" | "scheibe" | "titel" | "kuenstler" | "gaeste";
export interface Aenderung { id: string; feld: Vorschlagsfeld; titel_id: string | null; titel: string; alt: string; neu: string }
/** Vorschläge eines Albums oder, für Titel ohne Albumbezug, eines Künstlers (gruppe ist dann seine Kennung) */
export interface Vorschlagsgruppe { gruppe: string; art: "album" | "kuenstler"; name: string; kuenstler: string; aenderungen: Aenderung[] }

/** Titel bearbeiten (RAD-182): was sich ändern lässt, Vorschläge einer Quelle (null: kennt sie nicht), Treffer im Musikdienst */
export interface TitelAngaben {
  titel: string; zusatz: string; kuenstler: string; gaeste: string; album: string; albumkuenstler: string;
  nummer: number; scheibe: number; jahr: number | null; genre: string;
}
export type Angabenfeld = keyof TitelAngaben;
export type Vorschlag = { [F in Angabenfeld]?: TitelAngaben[F] | null };
export interface Bearbeitung {
  titel_id: string; album_id: string | null; fassung_id: string; pfad: string; guete: string; dauer_s: number;
  jetzt: TitelAngaben; gedeutet: Vorschlag;
}
export interface Treffer {
  art: "titel" | "album"; name: string; kuenstler: string; album: string; jahr: number | null; titelzahl: number | null; genre: string;
  dauer_s: number | null; bild: string; cover: string; passt: boolean; angaben: Vorschlag; vorschau: string;
}

/** Was herunterladen: ein Titel, ein Album, eine Liste; im Original oder verlustfreie Titel als MP3 */
export type ExportQuelle = "titel" | "album" | "liste";
export type ExportFormat = "original" | "mp3";
export interface ExportVorschau { name: string; titel: number; ohne_datei: number; verlustfrei: number; groesse: number; groesse_mp3: number; kbit: number }

const q = (werte: Record<string, string | number>) => new URLSearchParams(Object.entries(werte).map(([k, v]) => [k, String(v)])).toString();
const json = (methode: string, daten?: unknown): RequestInit => ({ method: methode, body: daten === undefined ? undefined : JSON.stringify(daten) });
const P = "/api/musik";

export const musikquelle = {
  stand: (): Promise<Stand> => api.fetch(`${P}/stand`),
  kuenstler: (suche = "", grenze = 500, ordnung: Ordnung = "name", ab = 0, saat = 0): Promise<Kuenstler[]> =>
    api.fetch(`${P}/kuenstler?${q({ suche, grenze, ordnung, ab, saat })}`),
  kuenstlerZahl: (suche = ""): Promise<number> => api.fetch(`${P}/kuenstler-zahl?${q({ suche })}`).then((a: { zahl: number }) => a.zahl),
  albumBearbeitung: (id: string): Promise<AlbumBearbeitung> => api.fetch(`${P}/alben/${encodeURIComponent(id)}/bearbeitung`),
  albumFolge: (id: string, titel: string, kuenstler: string): Promise<AlbumFolge> =>
    api.fetch(`${P}/alben/${encodeURIComponent(id)}/folge?${q({ titel, kuenstler })}`),
  albumSpeichern: (id: string, angaben: { titel: string; jahr: number | null; kuenstler: string; cover: string | null }): Promise<AlbumMitTiteln> =>
    api.fetch(`${P}/alben/${encodeURIComponent(id)}/angaben`, json("PUT", angaben)),
  musikdienstAlben: (suche: string, kuenstler: string, titel: string): Promise<AlbumTreffer[]> =>
    api.fetch(`${P}/musikdienst/alben?${q({ q: suche, kuenstler, titel })}`),
  kuenstlerBearbeitung: (id: string): Promise<KuenstlerBearbeitung> => api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/bearbeitung`),
  musikdienstKuenstler: (suche: string, name: string): Promise<KuenstlerTreffer[]> => api.fetch(`${P}/musikdienst/kuenstler?${q({ q: suche, name })}`),
  umbenennenVorschau: (id: string, name: string): Promise<Umbenennung> =>
    api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/umbenennen?${q({ name })}`),
  umbenennen: (id: string, name: string): Promise<Umbenennung> => api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/name`, json("PUT", { name })),
  kuenstlerLoeschvorschau: (id: string): Promise<KuenstlerLoeschung> => api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/loeschen`),
  /** löscht genau die Titel der gezeigten Vorschau; hat sich der Bestand seither geändert, weist das Backend ab */
  kuenstlerLoeschen: (id: string, titelIds: string[]): Promise<KuenstlerGeloescht> =>
    api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/loeschen`, json("POST", { titel_ids: titelIds })),
  kuenstlerSeite: (id: string, folge: Folge = "gehoert"): Promise<KuenstlerSeite> => api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}?${q({ folge })}`),
  aehnliches: (titelId: string | null, kuenstlerId: string | null, methode: AehnlichMethode): Promise<Aehnliches> =>
    api.fetch(`${P}/aehnliches?${q({ ...(titelId ? { titel_id: titelId } : { kuenstler_id: kuenstlerId ?? "" }), methode })}`),
  liedkandidaten: (id: string, q?: string): Promise<Liedkandidat[]> =>
    api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext/kandidaten${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  liedtextVonHand: (id: string, text: string): Promise<Liedtext> =>
    api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext/hand`, json("PUT", { text })),
  liedtextVerwerfen: (id: string): Promise<Liedtext> => api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext`, { method: "DELETE" }),
  liedtextHoeren: (id: string): Promise<{ id: string }> => api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext/hoeren`, json("POST", {})),
  liedtextGehoert: (id: string): Promise<Hoerstand> => api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext/gehoert`),
  liedtext: (id: string, neu = false): Promise<Liedtext> => api.fetch(`${P}/titel/${encodeURIComponent(id)}/liedtext${neu ? "?neu=true" : ""}`),
  folgeSetzen: (id: string, titelIds: string[]) => api.fetch(`${P}/kuenstler/${encodeURIComponent(id)}/folge`, json("PUT", { titel_ids: titelIds })),
  alben: (suche = "", grenze = 500, ordnung: Ordnung = "name", ab = 0, saat = 0): Promise<Album[]> =>
    api.fetch(`${P}/alben?${q({ suche, grenze, ordnung, ab, saat })}`),
  albenZahl: (suche = ""): Promise<number> => api.fetch(`${P}/alben-zahl?${q({ suche })}`).then((a: { zahl: number }) => a.zahl),
  album: (id: string): Promise<AlbumMitTiteln> => api.fetch(`${P}/alben/${encodeURIComponent(id)}`),
  titel: (suche = "", grenze = 200, kuenstler?: string): Promise<Titel[]> => api.fetch(`${P}/titel?${q({ suche, grenze, ...(kuenstler ? { kuenstler } : {}) })}`),
  fassungen: (titelId: string): Promise<Fassung[]> => api.fetch(`${P}/titel/${encodeURIComponent(titelId)}/fassungen`),
  gespielt: (titelId: string) => api.fetch(`${P}/titel/${encodeURIComponent(titelId)}/gespielt`, json("POST")),
  favorit: (titelId: string, an: boolean) => api.fetch(`${P}/titel/${encodeURIComponent(titelId)}/favorit`, json("PUT", { an })),
  titelLoeschen: (titelId: string): Promise<{ pfade: string[] }> => api.fetch(`${P}/titel/${encodeURIComponent(titelId)}`, json("DELETE")),
  fassungEntfernen: (id: string): Promise<{ pfade: string[] }> => api.fetch(`${P}/fassungen/${encodeURIComponent(id)}`, json("DELETE")),
  sperren: (): Promise<Sperre[]> => api.fetch(`${P}/sperren`),
  sperreAufheben: (id: string) => api.fetch(`${P}/sperren/${encodeURIComponent(id)}`, json("DELETE")),
  offen: (): Promise<OffeneZuordnung[]> => api.fetch(`${P}/zuordnungen/offen`),
  zuordnen: (text: string, kuenstlerId: string | null): Promise<KuenstlerSeite> => api.fetch(`${P}/zuordnungen`, json("POST", { text, kuenstler_id: kuenstlerId })),
  zusammenfuehrungen: (): Promise<Zusammenfuehrung[]> => api.fetch(`${P}/zusammenfuehrungen`),
  zusammenfuehren: (ids: string[]): Promise<{ zahl: number }> => api.fetch(`${P}/zusammenfuehrungen`, json("POST", { kuenstler_ids: ids })),
  doppel: (): Promise<Doppel[]> => api.fetch(`${P}/doppel`),
  listen: (): Promise<Liste[]> => api.fetch(`${P}/listen`),
  liste: (id: string): Promise<ListeMitTiteln> => api.fetch(`${P}/listen/${encodeURIComponent(id)}`),
  listeAnlegen: (name: string): Promise<Liste> => api.fetch(`${P}/listen`, json("POST", { name })),
  listeErweitern: (id: string, titelIds: string[]): Promise<ListeMitTiteln> => api.fetch(`${P}/listen/${encodeURIComponent(id)}/titel`, json("POST", { titel_ids: titelIds })),
  /** die magische Liste Zufall neu füllen (50 Titel) */
  wuerfeln: (): Promise<ListeMitTiteln> => api.fetch(`${P}/listen/magisch-zufall/wuerfeln`, json("POST")),
  ausListe: (id: string, stelle: number) => api.fetch(`${P}/listen/${encodeURIComponent(id)}/titel/${stelle}`, { method: "DELETE" }),
  listeLoeschen: (id: string) => api.fetch(`${P}/listen/${encodeURIComponent(id)}`, json("DELETE")),
  /** Bilder aus dem Netz (RAD-182): Vorschläge zur Wahl und Übernehmen; die Vorschau lädt über die eigene App */
  bildVorschlaege: async (art: Bildbesitzer, id: string, suche?: string): Promise<Netzbild[]> =>
    ((await api.fetch(`${P}/${art}/${encodeURIComponent(id)}/bild-vorschlaege${suche ? `?${q({ q: suche })}` : ""}`)) as Omit<Netzbild, "vorschau">[])
      .map((v) => ({ ...v, vorschau: `${api.baseUrl}/api/podcasts/cover-vorschau?${q({ adresse: v.bild })}` })),
  bildAusNetz: (art: Bildbesitzer, id: string, adresse: string) => api.fetch(`${P}/${art}/${encodeURIComponent(id)}/bild-aus-netz`, json("POST", { adresse })),
  bereinigung: (): Promise<Bereinigung> => api.fetch(`${P}/bereinigung`),
  bilderSuchen: (): Promise<{ id: string }> => api.fetch(`${P}/bilder-suchen`, json("POST")),
  abgleichen: (alle = false): Promise<{ id: string }> => api.fetch(`${P}/abgleichen`, json("POST", { alle })),
  vorschlaege: (): Promise<Vorschlagsgruppe[]> => api.fetch(`${P}/vorschlaege`),
  vorschlaegeAnnehmen: (ids: string[]) => api.fetch(`${P}/vorschlaege/annehmen`, json("POST", { ids })),
  vorschlaegeVerwerfen: (ids: string[]) => api.fetch(`${P}/vorschlaege/verwerfen`, json("POST", { ids })),
  bearbeitung: (titelId: string, albumId?: string | null): Promise<Bearbeitung> =>
    api.fetch(`${P}/titel/${encodeURIComponent(titelId)}/bearbeitung${albumId ? `?${q({ album_id: albumId })}` : ""}`),
  angabenDerDatei: (titelId: string): Promise<Vorschlag> => api.fetch(`${P}/titel/${encodeURIComponent(titelId)}/angaben-der-datei`),
  titelSpeichern: (titelId: string, angaben: TitelAngaben, albumId: string | null, fassungId: string, cover: string | null): Promise<Titel> =>
    api.fetch(`${P}/titel/${encodeURIComponent(titelId)}`, json("PUT", { angaben, album_id: albumId, fassung_id: fassungId, cover })),
  musikdienst: async (suche: string, dauer: number, titel: string): Promise<Treffer[]> =>
    ((await api.fetch(`${P}/musikdienst/suche?${q({ q: suche, dauer_s: dauer, titel })}`)) as Omit<Treffer, "vorschau">[])
      .map((v) => ({ ...v, vorschau: v.bild ? `${api.baseUrl}/api/podcasts/cover-vorschau?${q({ adresse: v.bild })}` : "" })),
  /** Adressen für Bild und Ton (Sitzung über den Keks wie bei den Podcasts) */
  albumBild: (albumId: string) => `${api.baseUrl}${P}/alben/${encodeURIComponent(albumId)}/bild`,
  kuenstlerBild: (kuenstlerId: string, stand = "") => `${api.baseUrl}${P}/kuenstler/${encodeURIComponent(kuenstlerId)}/bild${stand ? `?v=${stand}` : ""}`,
  ton: (titelId: string) => `${api.baseUrl}${P}/titel/${encodeURIComponent(titelId)}/ton`,
  titelDatei: (titelId: string) => `${api.baseUrl}${P}/titel/${encodeURIComponent(titelId)}/datei`,
  exportVorschau: (quelle: ExportQuelle, id: string): Promise<ExportVorschau> => api.fetch(`${P}/export/vorschau?${q({ quelle, id })}`),
  exportStarten: (quelle: ExportQuelle, id: string, format: ExportFormat): Promise<{ id: string }> =>
    api.fetch(`${P}/export`, json("POST", { quelle, id, format })),
  exportDatei: (auftragId: string) => `${api.baseUrl}${P}/export/${encodeURIComponent(auftragId)}/datei`,
  fassungTon: (fassungId: string) => `${api.baseUrl}${P}/fassungen/${encodeURIComponent(fassungId)}/ton`,
};

/** Güte für die LED: grün verlustfrei, bernstein ab 256 kbit, grau darunter */
export function guetenArt(beste: string | null): "flac" | "mp3hoch" | "mp3tief" {
  if (!beste) return "mp3tief";
  const [format, wert] = beste.split(" ");
  if (wert?.includes("/") || ["FLAC", "ALAC", "WAV"].includes(format)) return "flac";
  return Number(wert) >= 256 ? "mp3hoch" : "mp3tief";
}

export function zeit(s: number): string {
  const sek = Math.round(s || 0);
  return `${Math.floor(sek / 60)}:${String(sek % 60).padStart(2, "0")}`;
}

/** Cover für die Collage eines Künstlers: vier ergeben ein 2x2-Feld, weniger nur das erste über die ganze Fläche */
export const collageWahl = <T>(mitBild: T[]): T[] => (mitBild.length >= 4 ? mitBild.slice(0, 4) : mitBild.slice(0, 1));
