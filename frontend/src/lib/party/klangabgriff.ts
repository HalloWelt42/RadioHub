// Abgriff der laufenden Musik für den Partymodus (RAD-182): ein Analysator hört mit, ohne die Wiedergabe zu stören.
//
// Wege, in dieser Reihenfolge:
// 1. Mitschnitt des Tonelements (captureStream): das Element spielt weiter wie immer, der Analysator bekommt eine Kopie.
//    Gilt für Radio über HLS ebenso wie für Musik und Folgen, weil in PRO alles vom eigenen Server kommt.
// 2. Wo es keinen Mitschnitt gibt (manche Browser): das Element einmalig durch Web Audio leiten. Das bleibt für die
//    Seite bestehen, deshalb nur am Rechner und nur bei Ton vom eigenen Server; fremde Ströme würden sonst stumm.
// 3. Sonst kein Abgriff: die Bühne läuft mit freiem Takt weiter.

export type Abgriffsweg = "mitschnitt" | "umleitung" | "keiner";

/** was Gehör und Bühnen von der Musik brauchen */
export interface Klangquelle {
  readonly ctx: AudioContext | null;
  readonly analysator: AnalyserNode | null;
  readonly daten: Uint8Array | null;
  /** Wellenform des letzten Augenblicks (Zeitwerte um 128), für Effekte, die den Klang selbst zeichnen */
  readonly welle: Uint8Array | null;
  /** spielt gerade etwas (das Element läuft) */
  readonly laeuft: boolean;
  lesen(): void;
  /** die jüngsten Abtastwerte (-1 bis 1), so viele wie das Feld fasst */
  probenLesen(ziel: Float32Array<ArrayBuffer>): void;
}

export interface Abgriff extends Klangquelle {
  readonly weg: Abgriffsweg;
  /** in einer Geste aufrufen: weckt den Tonkontext */
  wecken(): void;
  frei(): void;
}

type MitschnittElement = HTMLMediaElement & { captureStream?: () => MediaStream };

let ctx: AudioContext | null = null;
/** Umleitung (Weg 2) ist endgültig: je Element nur einmal möglich */
const umgeleitet = new WeakMap<HTMLMediaElement, MediaElementAudioSourceNode>();

function kontext(): AudioContext {
  if (!ctx) ctx = new AudioContext();
  return ctx;
}

const eigeneQuelle = (el: HTMLMediaElement): boolean => {
  const src = el.currentSrc || el.src;
  if (!src || src.startsWith("blob:")) return true;   // HLS über Media Source: Teile kommen vom eigenen Server
  try { return new URL(src, location.href).origin === location.origin; } catch { return false; }
};

/** Mitschnitt nur dort, wo er das Element nicht stummschaltet (ein Browser schaltet beim Mitschnitt die Wiedergabe ab) */
const mitschnittMoeglich = (el: MitschnittElement): boolean => typeof el.captureStream === "function" && !/firefox/i.test(navigator.userAgent);

export function abgreifen(el: HTMLMediaElement, opt: { umleitenErlaubt: boolean }): Abgriff {
  const k = kontext();
  const analysator = k.createAnalyser();
  analysator.fftSize = 2048; analysator.smoothingTimeConstant = 0; analysator.minDecibels = -90; analysator.maxDecibels = -18;
  const daten = new Uint8Array(analysator.frequencyBinCount);
  const welle = new Uint8Array(analysator.fftSize);
  let weg: Abgriffsweg = "keiner";
  let strom: MediaStreamAudioSourceNode | null = null;
  const m = el as MitschnittElement;

  /* Weg 1: nach jedem Quellenwechsel neue Spuren, deshalb bei jedem Start neu ansetzen */
  const neuAnsetzen = () => {
    if (weg !== "mitschnitt") return;
    try {
      const s = m.captureStream!();
      if (!s.getAudioTracks().length) return;
      strom?.disconnect();
      strom = k.createMediaStreamSource(s); strom.connect(analysator);
    } catch { /* fremde Quelle: kein Mitschnitt, die Bühne läuft frei */ }
  };

  if (mitschnittMoeglich(m)) {
    weg = "mitschnitt";
    el.addEventListener("playing", neuAnsetzen); el.addEventListener("loadeddata", neuAnsetzen);
    neuAnsetzen();
  } else if (opt.umleitenErlaubt && eigeneQuelle(el)) {
    let quelle = umgeleitet.get(el);
    if (!quelle) { quelle = k.createMediaElementSource(el); quelle.connect(k.destination); umgeleitet.set(el, quelle); }
    quelle.connect(analysator);
    weg = "umleitung";
  }

  return {
    get ctx() { return weg === "keiner" ? null : k; },
    get analysator() { return weg === "keiner" ? null : analysator; },
    daten,
    welle,
    get laeuft() { return !el.paused && !el.ended; },
    weg,
    lesen() { analysator.getByteFrequencyData(daten); analysator.getByteTimeDomainData(welle); },
    probenLesen(ziel) { analysator.getFloatTimeDomainData(ziel); },
    wecken() { if (k.state !== "running") void k.resume().catch(() => {}); },
    frei() {
      el.removeEventListener("playing", neuAnsetzen); el.removeEventListener("loadeddata", neuAnsetzen);
      strom?.disconnect(); strom = null;
      umgeleitet.get(el)?.disconnect(analysator);
      analysator.disconnect();
    },
  };
}
