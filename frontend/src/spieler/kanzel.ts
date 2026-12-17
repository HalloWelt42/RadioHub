// Zuordnung Zustand -> Anzeige der Kanzel (Abspielleiste am Rechner, Entwurf mockups/radio-filter/rechner.html, RAD-8).
// Eine Stelle, die aus dem Zustand der Wiedergabe (appState und was der Tonausgang meldet) ableitet, was die Module
// zeigen: Statuszeile, Punktmatrix, Titelzeile, Quelle, Zeit, welche Zeile unter der Zeit steht und wie die Tasten der
// Steuerung leuchten, gesperrt sind und heißen. Ohne Svelte und ohne Seiteneffekte, darum mit vitest prüfbar
// (tests/kanzel.test.ts); die Bausteine setzen das Ergebnis nur ein.
import type { Leuchtfarbe } from "appkern-oberflaeche/instrumente";
import { formatTime, formatTimeShort } from "../lib/formatters.js";
import { nachbarstelle } from "../lib/reihenfolge.js";

export type Uebersetzer = (schluessel: string, werte?: Record<string, string | number>) => string;

/** Was das Audio-Element meldet: Laden, Puffern, Spielen oder Fehler (Code des MediaError) */
export type Medium = "ruhe" | "laedt" | "puffert" | "spielt" | "fehler";

/** Zustände der Kanzel, wie im Entwurf (ohne "fern" und "web": Übergabe kommt mit Etappe 4) */
export type Zustand = "leer" | "laedt" | "puffert" | "live" | "versatz" | "pause" | "podcast" | "wiedergabe" | "aufnahme" | "fehler";

export type Leuchtzustand = "an" | "aus" | "blinkt" | "atmet";

interface Sender { uuid?: string; name?: string; codec?: string; bitrate?: number }
interface Folge { title?: string; duration?: number; podcast?: { title?: string } | null }
interface Aufnahme { name?: string; station_name?: string; source?: string; path?: string }
export interface HlsStand {
  first_segment?: number | null;
  last_segment?: number | null;
  segment_duration?: number;
  buffered_seconds?: number;
  max_segments?: number;
  /** RAD-33: Werbestellen im Puffer, Sekunden des Tons wie die Segmente (bis null: läuft noch) */
  werbestellen?: { von: number; bis: number | null }[];
  /** Ton unverändert vom Sender (RAD-92); false: umgewandelt, auch wenn Original gewählt war */
  original?: boolean;
}

/** Ausschnitt aus appState und dem Tonausgang, den die Kanzel liest */
export interface Stand {
  isPlaying: boolean;
  isPaused: boolean;
  isRecording: boolean;
  playerMode: string;
  isLive: boolean;
  currentStation: Sender | null;
  currentEpisode: Folge | null;
  currentRecording: Aufnahme | null;
  streamTitle: string | null;
  streamQuality: { inputCodec?: string; inputBitrate?: number; outputBitrate?: number } | null;
  hlsStatus: HlsStand | null;
  hlsActive: boolean;
  currentSegment: number | null;
  recordingElapsed: number;
  /** die Aufnahme wird gerade beendet */
  recordingStoppt: boolean;
  recordingIcyCount: number;
  canPlayDirect: boolean;
  canPlayHLS: boolean | null;
  playMode: string;
  stations: Sender[];
  podcastPlaylist: Folge[];
  currentEpisodeIndex: number;
  recordingPlaylist: Aufnahme[];
  medium: Medium;
  fehlerCode: number | null;
  zeit: number;
  dauer: number;
  /** Lage auf der Spulbahn, 0 bis 100 (Engine) */
  lage: number;
  hoerdauer: number;
  /** was der Weg der Wiedergabe kann (wiedergabeweg.js); ohne Angabe alles wie in der vollen App */
  weg?: { zeitversatz: boolean; aufnahme: boolean };
  /** RAD-33: Werbung läuft und ist nicht zu hören (Spot beim Verbinden abgewartet, live stumm); rest in Sekunden */
  werbung?: { art: "verbinden" | "stumm"; rest: number | null } | null;
}

/** Woher der Ton kommt, unabhängig davon, ob er gerade läuft */
export type Art = "keine" | "sender" | "podcast" | "aufnahme";

export function artVon(s: Stand): Art {
  if (s.currentEpisode) return "podcast";
  if (s.currentRecording) return "aufnahme";
  if (s.currentStation) return "sender";
  return "keine";
}

/** Sekunden hinter der Live-Kante im Zeitversatz (HLS): Segmente bis zum letzten mal ihre Länge */
export function sekundenHinterLive(hls: HlsStand | null, segment: number | null): number {
  if (hls?.last_segment == null || segment == null) return 0;
  return Math.max(0, (hls.last_segment - segment) * (hls.segment_duration || 1));
}

/** Zeitversatz des Senders (HLS, keine Folge): nur dann stehen 30 s zurück, Puffer und Live */
export const hatZeitversatz = (s: Stand): boolean => s.playerMode === "hls" && !!s.currentStation && !s.currentEpisode;

/** Vor und Zurück springen durch die Titel (RAD-60): im Zeitversatz hinter live; live, ohne Puffer, bei Folgen und
 *  Aufnahmen wechseln sie wie bisher (lang gedrückt immer) */
export const springtTitel = (s: Pick<Stand, "playerMode" | "currentStation" | "currentEpisode" | "isLive">): boolean =>
  hatZeitversatz(s as Stand) && !s.isLive;

/** Titel einer Aufnahme: Zurück geht an den Anfang des Titels, kurz nach dem Anfang zum vorherigen (wie im Zeitversatz);
 *  am ersten Titel immer an seinen Anfang */
export const ZURUECK_SCHWELLE_S = 5;
export const zumTitelanfang = (s: Stand): boolean =>
  s.playerMode === "recording" && (s.zeit > ZURUECK_SCHWELLE_S || nachbar(s, -1) === null);

/** Während einer Aufnahme bleibt der Sender (RAD-83, Nutzer 22.11.2026): Zurück und Vor springen nur durch die Titel
 *  des Puffers, auch lang gedrückt; ohne Zeitversatz sind sie gesperrt, an der Live-Kante gibt es kein Vor */
export const blaetternInAufnahme = (s: Pick<Stand, "isRecording" | "playerMode" | "currentStation" | "currentEpisode" | "isLive">,
  schritt: -1 | 1): boolean => hatZeitversatz(s as Stand) && (schritt < 0 || !s.isLive);

/** Spulen über die Position: Folgen und Aufnahmen */
export const hatPosition = (s: Stand): boolean => artVon(s) === "podcast" || artVon(s) === "aufnahme";

export function zustandVon(s: Stand): Zustand {
  const art = artVon(s);
  if (s.isRecording) return "aufnahme";
  if (art === "keine" || (!s.isPlaying && !s.isPaused)) return "leer";
  if (s.medium === "fehler") return "fehler";
  if (s.isPaused) return "pause";
  if (s.medium === "laedt") return "laedt";
  if (s.medium === "puffert") return "puffert";
  if (art === "podcast") return "podcast";
  if (art === "aufnahme") return "wiedergabe";
  if (hatZeitversatz(s) && !s.isLive) return "versatz";
  return "live";
}

const QUELLFARBE: Record<Zustand, Leuchtfarbe> = {
  leer: "blau", laedt: "gelb", puffert: "gelb", live: "blau", versatz: "bernstein", pause: "gelb", podcast: "gruen",
  wiedergabe: "gruen", aufnahme: "rot", fehler: "rot",
};

export interface Anzeige {
  zustand: Zustand;
  /** Statuszeile: was gerade geschieht */
  art: string;
  /** Statuszeile: Codec und Bitrate, bei Aufnahme Bitrate und erkannte Titel */
  format: string | null;
  /** Punktmatrix: Sender, Podcast oder aufgenommener Sender (die Matrix schreibt in Versalien) */
  sender: string;
  /** Titelzeile, nur mit Titel */
  titel: string | null;
  quelle: { text: string; farbe: Leuchtfarbe };
  zeit: string;
  /** Anzeige getönt: rot bei Fehler, bernstein, solange Werbung nicht zu hören ist */
  ton: "fehler" | "werbung" | "";
  /** Zeile unter Quelle und Zeit: Zeitversatz (Sender im HLS), Position (Folge, Aufnahme) oder keine */
  zeile: "zeitversatz" | "position" | null;
}

function quelltext(z: Zustand, s: Stand, t: Uebersetzer): string {
  switch (z) {
    case "leer": return "";
    case "live": return t(s.playerMode === "direct" ? "kanzel.quelle_direkt" : "kanzel.quelle_live");
    case "wiedergabe": {
      const herkunft = s.currentRecording?.source;
      return t(herkunft === "cutter" ? "kanzel.quelle_schnitt" : herkunft === "file" ? "kanzel.quelle_datei"
        : herkunft === "podcast" ? "kanzel.quelle_podcast" : herkunft === "musik" ? "kanzel.quelle_musik" : "kanzel.quelle_archiv");
    }
    default: return t(`kanzel.quelle_${z}`);
  }
}

function artText(z: Zustand, s: Stand, t: Uebersetzer): string {
  switch (z) {
    // "Originalstrom" nur, wo es auch einen Zeitversatz gibt (nicht in der Webversion)
    case "live": return t(s.playerMode === "direct" && s.weg?.zeitversatz !== false ? "kanzel.art_direkt" : "kanzel.art_live");
    case "versatz": return t("kanzel.art_versatz", { zeit: formatTimeShort(sekundenHinterLive(s.hlsStatus, s.currentSegment)) });
    case "aufnahme": return t("kanzel.art_aufnahme", { zeit: formatTime(s.recordingElapsed) });
    case "fehler": return t(s.fehlerCode === 2 ? "kanzel.art_fehler_netz" : s.fehlerCode === 3 ? "kanzel.art_fehler_format" : "kanzel.art_fehler");
    default: return t(`kanzel.art_${z}`);
  }
}

function formatText(z: Zustand, s: Stand, t: Uebersetzer): string | null {
  const q = s.streamQuality;
  if (z === "aufnahme") {
    const br = q?.outputBitrate || q?.inputBitrate;
    if (!br) return null;
    const bitrate = t("kanzel.kbit", { n: br });
    return s.recordingIcyCount > 0 ? `${bitrate} · ${t("kanzel.titelZahl", { n: s.recordingIcyCount })}` : bitrate;
  }
  if (z === "leer") return null;
  const art = artVon(s);
  if (art === "podcast" && s.playerMode === "hls") return `AAC ${t("kanzel.kbit", { n: q?.outputBitrate || 128 })}`;
  if (art !== "sender") return null;
  const codec = q?.inputCodec || s.currentStation?.codec || "";
  const br = q?.inputBitrate || s.currentStation?.bitrate || 0;
  const teile = [codec.toUpperCase(), br > 0 ? t("kanzel.kbit", { n: br }) : ""].filter(Boolean);
  return teile.length ? teile.join(" ") : null;
}

function senderUndTitel(s: Stand): { sender: string; titel: string | null } {
  const folge = s.currentEpisode, aufnahme = s.currentRecording, station = s.currentStation;
  if (folge) {
    const podcast = folge.podcast?.title || "";
    return podcast ? { sender: podcast, titel: folge.title || null } : { sender: folge.title || "", titel: null };
  }
  if (aufnahme) {
    const sender = aufnahme.station_name || aufnahme.name || "";
    return { sender, titel: aufnahme.name && aufnahme.name !== sender ? aufnahme.name : null };
  }
  if (station) return { sender: station.name || "", titel: s.streamTitle || null };
  return { sender: "", titel: null };
}

function zeitText(z: Zustand, s: Stand): string {
  if (z === "aufnahme") return formatTime(s.recordingElapsed);
  if (z === "leer" || z === "laedt" || z === "fehler") return "--:--:--";
  if (z === "versatz") return `-${formatTime(sekundenHinterLive(s.hlsStatus, s.currentSegment))}`;
  return formatTime(hatPosition(s) ? s.zeit : s.hoerdauer);
}

/** Restzeit der Werbung für Anzeige und Zeit, ohne Ende "--" */
const restText = (rest: number | null): string => (rest === null ? "--" : formatTimeShort(rest));

export function kanzelAnzeige(s: Stand, t: Uebersetzer): Anzeige {
  const zustand = zustandVon(s);
  const aktiv = zustand !== "leer" || s.isRecording;
  const { sender, titel } = aktiv ? senderUndTitel(s) : { sender: "", titel: null };
  // Werbung, die nicht zu hören ist (RAD-33): Anzeige und Quelle bernstein, statt des Titels die Restzeit
  const w = s.werbung && artVon(s) === "sender" && zustand !== "fehler" && zustand !== "pause" && zustand !== "aufnahme" ? s.werbung : null;
  if (w) {
    return {
      zustand,
      art: t(`kanzel.art_werbung_${w.art}`),
      format: formatText(zustand, s, t),
      sender,
      titel: t(`kanzel.titel_werbung_${w.art}`, { zeit: restText(w.rest) }),
      quelle: { text: t("kanzel.quelle_werbung"), farbe: "bernstein" },
      zeit: w.art === "verbinden" ? (w.rest === null ? "--:--:--" : `-${formatTime(w.rest)}`) : zeitText(zustand, s),
      ton: "werbung",
      zeile: hatZeitversatz(s) ? "zeitversatz" : null,
    };
  }
  return {
    zustand,
    art: artText(zustand, s, t),
    format: formatText(zustand, s, t),
    sender,
    titel,
    quelle: { text: quelltext(zustand, s, t), farbe: QUELLFARBE[zustand] },
    zeit: zeitText(zustand, s),
    ton: zustand === "fehler" ? "fehler" : "",
    zeile: !aktiv ? null : hatZeitversatz(s) ? "zeitversatz" : hatPosition(s) ? "position" : null,
  };
}

// ═══ Steuerung ═══

export interface Taste {
  /** ganze Kappe leuchtet */
  an: boolean;
  /** Tastenlicht (Lichtschlitz in der Kappe) */
  licht: Leuchtzustand;
  gesperrt: boolean;
  hilfe: string;
}
export interface Tasten {
  zurueck: Taste;
  stopp: Taste;
  /** nach einem Fehler: Neu verbinden (lädt die Quelle von vorn) statt Spielen oder Anhalten */
  spielen: Taste & { symbol: string; neuVerbinden: boolean; farbe: Leuchtfarbe };
  aufnahme: Taste;
  vor: Taste & { gespiegelt: boolean };
  /** Original oder Zeitversatz; immer da, gesperrt außer bei Sendern mit möglichem Wechsel (wie in HiFiPlayer) */
  modus: Taste & { symbol: string; farbe: Leuchtfarbe };
  /** linear, rückwärts, Schleife, Zufall; immer da, gesperrt außer bei Folgen und Aufnahmen (wie in HiFiPlayer) */
  reihenfolge: Taste & { symbol: string; farbe: Leuchtfarbe };
  /** Fokus auf den laufenden Sender ein oder aus (RAD-19, Licht = ein); nach einem Fehler beim Sender: andere Variante */
  quelle: Taste & { varianten: boolean };
}

const REIHENFOLGE: Record<string, { symbol: string; farbe: Leuchtfarbe; text: string }> = {
  linear: { symbol: "fa-arrow-right", farbe: "blau", text: "player.linear" },     // Betriebstasten leuchten blau (RAD-58)
  reverse: { symbol: "fa-arrow-left", farbe: "bernstein", text: "player.rueckwaerts" },
  loop: { symbol: "fa-repeat", farbe: "gruen", text: "player.endlosschleife" },
  shuffle: { symbol: "fa-shuffle", farbe: "gelb", text: "player.zufall" },
};
export const REIHENFOLGEN = ["linear", "reverse", "loop", "shuffle"] as const;

/** Name des Nachbarn in der Liste (Sender, Folge oder Titel), nach derselben Regel wie die Aktionen im Store: Folgen und Titel
 *  folgen der Reihenfolge (lib/reihenfolge), Sender laufen rundum. Leer: es gibt einen, der Zufall wählt ihn; null: keinen. */
export function nachbar(s: Stand, schritt: -1 | 1): string | null {
  const aus = (namen: (string | undefined)[], stelle: number): string | null => {
    const ziel = nachbarstelle(namen.length, stelle, schritt, s.playMode);
    return ziel === null ? null : s.playMode === "shuffle" ? "" : (namen[ziel] ?? "");
  };
  if (s.currentEpisode) return aus(s.podcastPlaylist.map((x) => x.title), s.currentEpisodeIndex);
  if (s.playerMode === "recording")
    return aus(s.recordingPlaylist.map((x) => x.name), s.recordingPlaylist.findIndex((x) => x.path === s.currentRecording?.path));
  if (!s.currentStation || !s.stations.length) return null;
  const i = s.stations.findIndex((x) => x.uuid === s.currentStation?.uuid);
  if (i < 0) return null;
  const n = s.stations.length;
  return s.stations[(i + schritt + n) % n]?.name ?? null;
}

/** Blättern möglich: ein laufender Sender in einer Liste mit Nachbarn; bei Folgen und Titeln, wenn es in dieser Richtung einen
 *  Nachbarn gibt. Eine Taste ohne Wirkung ist gesperrt statt wirkungslos (RAD-28, RAD-140). */
export const kannBlaettern = (s: Stand, schritt: -1 | 1): boolean =>
  s.currentEpisode || s.playerMode === "recording" ? nachbar(s, schritt) !== null : !!s.currentStation && s.stations.length > 1;

export const kannModusWechseln = (s: Stand): boolean =>
  !s.currentEpisode && ((s.playerMode === "hls" && s.canPlayDirect) || (s.playerMode === "direct" && s.canPlayHLS === true));

export function kanzelTasten(s: Stand, t: Uebersetzer, modusWechselt = false, fokusAn = false): Tasten {
  const art = artVon(s), rec = s.isRecording, laeuft = s.isPlaying && !s.isPaused;
  const folge = art === "podcast", aufnahme = s.playerMode === "recording";
  const mitTaste = (text: string, taste: string) => t("kanzel.taste", { text, taste });

  const blatt = (schritt: -1 | 1): Taste => {
    const richtung = schritt < 0 ? "prev" : "next";
    const blaettern = kannBlaettern(s, schritt);
    let hilfe: string;
    if (rec) {
      const frei = blaetternInAufnahme(s, schritt);
      hilfe = frei ? mitTaste(t(schritt < 0 ? "kanzel.titelZurueckKurz" : "kanzel.titelVorKurz"), schritt < 0 ? "←" : "→")
        : t(hatZeitversatz(s) ? "kanzel.aufnahmeLive" : "kanzel.aufnahmeOhnePuffer");
      return { an: false, licht: "aus", gesperrt: !frei, hilfe };
    }
    if (springtTitel(s)) {
      const sender = blaettern ? nachbar(s, schritt) || t(`player.${richtung}Sender`) : null;
      const titel = t(schritt < 0 ? "kanzel.titelZurueckKurz" : "kanzel.titelVorKurz");
      hilfe = mitTaste(sender ? t("kanzel.kurzLang", { kurz: titel, lang: sender }) : titel, schritt < 0 ? "←" : "→");
      return { an: false, licht: "aus", gesperrt: false, hilfe };
    }
    if (aufnahme && schritt < 0 && zumTitelanfang(s)) {
      const vorher = nachbar(s, -1);
      hilfe = mitTaste(vorher === null ? t("kanzel.titelAnfang") : t("kanzel.kurzLang", { kurz: t("kanzel.titelAnfang"), lang: vorher || t("player.prevTitel") }), "←");
      return { an: false, licht: "aus", gesperrt: false, hilfe };
    }
    if (!blaettern) hilfe = t(folge ? `player.keine${schritt < 0 ? "Prev" : "Next"}Episode` : aufnahme ? `player.keine${schritt < 0 ? "Prev" : "Next"}Titel` : `player.kein${schritt < 0 ? "Prev" : "Next"}`);
    else hilfe = mitTaste(nachbar(s, schritt) || t(folge ? `player.${richtung}Episode` : aufnahme ? `player.${richtung}Titel` : `player.${richtung}Sender`), schritt < 0 ? "←" : "→");
    return { an: false, licht: "aus", gesperrt: !blaettern, hilfe };
  };

  const quelleDa = art !== "keine";
  const fehler = zustandVon(s) === "fehler";
  const spielen: Tasten["spielen"] = fehler
    ? { an: false, licht: "atmet", farbe: "rot", gesperrt: false, symbol: "fa-play", neuVerbinden: true, hilfe: t("kanzel.neuVerbindenHilfe") }
    : {
      // bleibt Spielen (Symbol und Weg, aktionen.spielenOderPause): das Licht zeigt, ob es spielt (an), lädt (blinkt)
      // oder pausiert (atmet); beendet wird nur über Stopp (Nutzer 20.11.2026)
      an: laeuft,
      licht: laeuft && zustandVon(s) !== "laedt" ? "an" : laeuft ? "blinkt" : s.isPaused ? "atmet" : "aus",
      farbe: "gruen",                // Abspielen leuchtet grün (Nutzer 22.11.2026, RAD-57)
      gesperrt: !quelleDa,
      symbol: "fa-play",
      neuVerbinden: false,
      hilfe: mitTaste(laeuft ? t("player.pause") : s.isPaused ? t(s.playerMode === "direct" ? "kanzel.weiterLive" : "kanzel.weiter") : t("player.play"), t("kanzel.leertaste")),
    };

  const aufnahmeMoeglich = art === "sender" && s.isPlaying && !aufnahme;
  // Aufnahme: leuchtet, solange sie läuft; ein Druck darauf beendet sie, Stopp beendet sie ebenso (RAD-83)
  const aufnehmen: Taste = {
    an: rec, licht: s.recordingStoppt ? "atmet" : rec ? "blinkt" : "aus", gesperrt: s.recordingStoppt || (!rec && !aufnahmeMoeglich),
    hilfe: s.recordingStoppt ? t("aufnahmenAnsicht.wirdBeendet") : rec ? t("kanzel.aufnahmeBeendenHilfe") : aufnahme ? t("player.nichtBeiWiedergabe") : art !== "sender" ? t("player.keinSender")
      : !s.isPlaying ? t("player.keinPlay") : t("player.recStart"),
  };

  const stopp: Taste = { an: false, licht: "aus", gesperrt: s.recordingStoppt || (!s.isPlaying && !s.isPaused && !rec),
    hilfe: t(rec ? "kanzel.stoppHilfeAufnahme" : s.weg?.aufnahme === false ? "kanzel.stoppHilfeOhneAufnahme" : "kanzel.stoppHilfe") };

  const kann = kannModusWechseln(s);
  const stromModus = s.playerMode === "hls" || s.playerMode === "direct";
  const modus: Tasten["modus"] = {
    an: false, licht: modusWechselt ? "atmet" : stromModus && art === "sender" ? "an" : "aus", gesperrt: !kann || modusWechselt,
    symbol: s.playerMode === "hls" ? "fa-arrows-rotate" : "fa-wave-square",
    farbe: "blau",                 // Betriebstaste: blau wie Fokus und Reihenfolge (RAD-58); den Modus sagt das Symbol
    hilfe: modusWechselt ? t("player.moduswechsel") : !kann ? t("player.moduswechselNicht")
      : s.playerMode === "hls" ? t("player.directMode") : t("player.hlsMode"),
  };

  const mitListe = s.playerMode === "podcast" || aufnahme;
  const r = REIHENFOLGE[s.playMode] ?? REIHENFOLGE.linear;
  const reihenfolge: Tasten["reihenfolge"] = {
    an: false, licht: mitListe ? "an" : "aus", gesperrt: !mitListe, symbol: r.symbol, farbe: r.farbe,
    hilfe: mitListe ? t(r.text) : t("player.wiedergabeModus"),
  };

  // Fokus auf den laufenden Sender: ein Schalter, das blaue Licht heißt ein (RAD-19, Nutzer 20.11.2026); immer schaltbar,
  // auch bevor etwas spielt. Nach einem Fehler beim Sender (Codec, Verbindung) wählt dieselbe Taste eine andere Variante.
  const varianten = fehler && art === "sender";
  const quelle: Tasten["quelle"] = {
    an: false, licht: varianten ? "atmet" : fokusAn ? "an" : "aus", gesperrt: false, varianten,
    hilfe: varianten ? t("kanzel.andereVariante") : t(FOKUSHILFE[artVon(s)][fokusAn ? 1 : 0]),
  };

  return {
    quelle,
    zurueck: blatt(-1),
    stopp,
    spielen,
    aufnahme: aufnehmen,
    vor: { ...blatt(1), gespiegelt: s.playMode === "reverse" },
    modus,
    reihenfolge,
  };
}

/** Worauf der Fokus springt, hängt davon ab, was spielt (RAD-140): [aus, ein] */
const FOKUSHILFE: Record<Art, [string, string]> = {
  keine: ["kanzel.fokusAus", "kanzel.fokusAn"], sender: ["kanzel.fokusAus", "kanzel.fokusAn"],
  podcast: ["kanzel.fokusAusFolge", "kanzel.fokusAnFolge"], aufnahme: ["kanzel.fokusAusTitel", "kanzel.fokusAnTitel"],
};

/** Nächste Reihenfolge der Wiedergabe: linear, rückwärts, Schleife, Zufall, wieder linear */
export function naechsteReihenfolge(jetzt: string): string {
  const i = REIHENFOLGEN.indexOf(jetzt as (typeof REIHENFOLGEN)[number]);
  return REIHENFOLGEN[(i + 1) % REIHENFOLGEN.length];
}

// ═══ Zeilen unter Quelle und Zeit ═══

export interface Spulstand {
  /** gefüllter Teil des Balkens in Prozent: Puffer im Zeitversatz, sonst die Position */
  fuellung: number;
  /** Breite der bedienbaren Bahn in Prozent: im Zeitversatz nur über den Puffer */
  bahn: number;
  text: string;
  /** Schrittweite des Reglers in Prozent */
  schritt: number;
  gesperrt: boolean;
}

/** Ohne Zeitversatz und ohne Position (nichts gewählt, direkter Strom): die Zeile steht trotzdem, ganz gesperrt
 *  (Nutzer 20.11.2026: "das immer einblenden, auch bei inaktivität", "aber als inaktiv") */
export const SPUL_RUHE: Spulstand & { live: boolean; max: string } = { fuellung: 0, bahn: 100, text: "--:--", schritt: 1, gesperrt: true, live: false, max: "--" };

/** Zeitversatz: wie viel gepuffert ist (von höchstens), Spulen nur über die Segmente */
export function zeitversatzStand(s: Stand, t: Uebersetzer): Spulstand & { live: boolean; max: string } {
  const hls = s.hlsStatus;
  const gepuffert = hls?.buffered_seconds || 0;
  const max = (hls?.max_segments || 0) * (hls?.segment_duration || 1);
  const bereich = hls?.last_segment != null && hls?.first_segment != null ? hls.last_segment - hls.first_segment : 0;
  const puffer = max > 0 ? Math.min(100, (gepuffert / max) * 100) : 0;
  return {
    fuellung: puffer,
    bahn: puffer,
    text: t("kanzel.von", { a: formatTimeShort(gepuffert), b: formatTimeShort(max) }),
    max: formatTimeShort(max),
    schritt: bereich > 0 && !s.isLive ? 100 / bereich : 0.1,
    gesperrt: bereich <= 0,      // eine Aufnahme hängt nicht am Zeitversatz (RAD-46): Spulen bleibt frei
    live: s.isLive,
  };
}

/** Zeile unter dem Balken im Zeitversatz (RAD-54): Länge des Puffers von höchstens und die Zahl der Titel. Den Abstand
 *  zu live zeigen Uhr und Anzeige, eine Aufnahme die rote Taste, die Uhr und der rote Teil des Balkens (RAD-61). */
export function pufferZeile(p: { gepuffert: number; max: number; titel: number }, t: Uebersetzer): string {
  return t("puffer.zeileVersatz", { laenge: formatTimeShort(p.gepuffert), max: formatTimeShort(p.max), titel: p.titel });
}

/** Werbestellen im Zeitversatz als Marken auf dem Balken (RAD-33): gleicher Maßstab wie die Füllung (Anteil des
 *  größten Puffers), links beginnt der älteste Ton im Puffer; eine laufende Stelle reicht bis zur Live-Kante */
export function pufferMarken(s: Stand): { von: number; breite: number }[] {
  const hls = s.hlsStatus;
  const max = (hls?.max_segments || 0) * (hls?.segment_duration || 1);
  if (!hls?.werbestellen?.length || !max || hls.first_segment == null || hls.last_segment == null) return [];
  const dauer = hls.segment_duration || 1, anfang = hls.first_segment * dauer, ende = (hls.last_segment + 1) * dauer;
  return hls.werbestellen.map((w) => {
    const von = Math.max(w.von, anfang), bis = Math.min(w.bis ?? ende, ende);
    return { von: ((von - anfang) / max) * 100, breite: Math.max(0.4, ((bis - von) / max) * 100) };
  }).filter((m) => m.breite > 0 && m.von < 100);
}

/** Maßstab des Balkens im Zeitversatz: links der älteste Ton im Puffer, die volle Breite ist der größte Puffer */
function pufferMassstab(s: Stand): { anfang: number; groesste: number; ende: number } | null {
  const hls = s.hlsStatus;
  const dauer = hls?.segment_duration || 1, groesste = (hls?.max_segments || 0) * dauer;
  if (!groesste || hls?.first_segment == null || hls?.last_segment == null) return null;
  return { anfang: hls.first_segment * dauer, groesste, ende: (hls.last_segment + 1) * dauer };
}

/** Titelgrenzen im Zeitversatz als Striche (RAD-46): Anfang jedes Abschnitts außer dem ältesten, in Prozent */
export function pufferStriche(s: Stand, abschnitte: { von: number }[]): number[] {
  const m = pufferMassstab(s);
  if (!m) return [];
  return abschnitte.filter((a) => a.von > m.anfang + 0.5 && a.von < m.ende).map((a) => ((a.von - m.anfang) / m.groesste) * 100);
}

/** Teil des Balkens, der gerade aufgenommen wird (RAD-46): die letzten `sekunden` bis zur Live-Kante */
export function pufferAufnahme(s: Stand, sekunden: number): { von: number; breite: number } | null {
  const m = pufferMassstab(s);
  if (!m || sekunden <= 0) return null;
  const von = Math.max(m.anfang, m.ende - sekunden);
  return { von: ((von - m.anfang) / m.groesste) * 100, breite: Math.max(0.4, ((m.ende - von) / m.groesste) * 100) };
}

/** Sekunde des Puffers an einer Stelle des Balkens (Prozent der Breite); null außerhalb des Gepufferten */
export function pufferSekunde(s: Stand, prozent: number): number | null {
  const m = pufferMassstab(s);
  if (!m) return null;
  const t = m.anfang + (prozent / 100) * m.groesste;
  return t >= m.anfang && t <= m.ende ? t : null;
}

/** Prozent einer Sekunde des Puffers auf dem Balken */
export function pufferProzent(s: Stand, sekunde: number): number {
  const m = pufferMassstab(s);
  return m ? ((sekunde - m.anfang) / m.groesste) * 100 : 0;
}

/** Lage des Reglers (0 bis 100 über das Gepufferte) zu einer Sekunde des Puffers und zurück */
export function lageZuSekunde(s: Stand, lage: number): number | null {
  const m = pufferMassstab(s);
  return m ? m.anfang + (lage / 100) * (m.ende - m.anfang) : null;
}
export function sekundeZuLage(s: Stand, sekunde: number): number {
  const m = pufferMassstab(s);
  return m && m.ende > m.anfang ? ((sekunde - m.anfang) / (m.ende - m.anfang)) * 100 : 0;
}

/** Position einer Folge oder Aufnahme */
export function positionStand(s: Stand, t: Uebersetzer): Spulstand {
  return {
    fuellung: s.dauer > 0 ? Math.min(100, Math.max(0, s.lage)) : 0,
    bahn: 100,
    text: t("kanzel.von", { a: formatTimeShort(s.zeit), b: formatTimeShort(s.dauer) }),
    schritt: 0.1,
    gesperrt: !(s.dauer > 0),
  };
}

// ═══ Bitrate des Zeitversatzes ═══ Drehwahl in der Steuerung (Nutzer 17.11.2026: klein und gerätetypisch, keine Reihe
// gleichförmiger Tasten): erste Stellung "wie gesendet", dann die Stufen. Bedienbar nur, solange der Zeitversatz
// puffert; bei Aufnahme gesperrt, bei einer Folge im Puffer fest 128, sonst gesperrt (wie die Leuchten der alten Leiste).

export const BITRATEN = [32, 48, 64, 96, 128, 192, 256, 320] as const;

export type BitrateLage = "frei" | "gesperrt" | "fest" | "aus";

export function bitrateLage(s: Stand): BitrateLage {
  if (s.currentEpisode && s.playerMode === "hls") return "fest";
  if (hatZeitversatz(s) && s.hlsActive) return "frei";       // eine Aufnahme hängt nicht am Puffer (RAD-46)
  return "aus";
}

/** Stellungen der Drehwahl als Raster des Appkerns ("|"-getrennt) */
/** Wahl der Bitrate (RAD-92): Original (unverändert), voll (umgewandelt in der Bitrate des Senders) oder eine Stufe */
export type Bitratenwahl = "original" | "voll" | number;

export const bitrateRaster = (t: Uebersetzer): string =>
  [t("kanzel.bitrateOriginalName"), t("kanzel.bitrateVollName"), ...BITRATEN.map(String)].join("|");

/** Tempo einer Folge (RAD-17, Entwurf podcasts.html): Drehwahl an der Stelle der Bitrate, solange eine Folge spielt */
export const TEMPI = [0.75, 1, 1.25, 1.5, 1.75, 2] as const;
export const tempoRaster = (): string => TEMPI.map((x) => String(x).replace(".", ",")).join("|");
export function tempoStellung(tempo: number): number {
  const i = TEMPI.findIndex((x) => Math.abs(x - tempo) < 0.01);
  return i < 0 ? 1 : i;
}
export const tempoAusStellung = (stellung: number): number => TEMPI[Math.min(TEMPI.length - 1, Math.max(0, Math.round(stellung)))];

/** Stellung der Drehwahl für eine Vorgabe (0: wie gesendet) und zurück */
export function bitrateStellung(wahl: Bitratenwahl): number {
  if (wahl === "original") return 0;
  if (wahl === "voll") return 1;
  const i = BITRATEN.indexOf(wahl as (typeof BITRATEN)[number]);
  return i < 0 ? 1 : i + 2;
}
export function bitrateAusStellung(stellung: number): Bitratenwahl {
  if (stellung <= 0) return "original";
  if (stellung === 1) return "voll";
  return BITRATEN[Math.min(BITRATEN.length, stellung - 1) - 1];
}

/** Leuchtschrift im Glas: welche Bitrate der Zeitversatz nimmt (nur Zustand, keine Bedienung) */
export function bitrateText(s: Stand, vorgabe: Bitratenwahl, wechselt: boolean, t: Uebersetzer): string | null {
  const lage = bitrateLage(s);
  if (lage === "aus" || lage === "gesperrt") return null;
  if (wechselt) return t("kanzel.pufferWechselt");
  if (lage === "fest") return t("kanzel.pufferBitrate", { wert: t("kanzel.kbit", { n: 128 }) });
  // Original gewählt, das Format des Senders aber nicht übernehmbar: der Puffer wandelt um (RAD-92)
  if (vorgabe === "original") return t("kanzel.pufferBitrate", { wert: t(s.hlsStatus?.original === false ? "kanzel.bitrateOriginalUmgewandelt" : "kanzel.bitrateOriginal") });
  if (vorgabe === "voll") return t("kanzel.pufferBitrate", { wert: t("kanzel.bitrateVoll") });
  return t("kanzel.pufferBitrate", { wert: t("kanzel.kbit", { n: vorgabe }) });
}
