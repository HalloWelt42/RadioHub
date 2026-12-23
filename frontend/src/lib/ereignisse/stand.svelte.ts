// Stand der Ereignisse (RAD-198): die Liste, einmal geladen und von Kopf, großer Ansicht und Einstellungen geteilt, dazu
// eine gemeinsame Sekundenuhr. Ob sich die große Ansicht fünf Minuten vorher von selbst öffnet, gilt je Gerät.
import { ereignisablage } from "$ziel/ereignisse";
import { untrack } from "svelte";
import { t } from "../i18n.svelte.js";
import { aktueller, ENDSPURT_MS, FEIER_MS, SILVESTER, stufe, type Countdown, type Ereignis, type EreignisEntwurf } from "./rechnen";

const SCHLUESSEL_OEFFNEN = "radiohub_countdown_oeffnen";
const SCHLUESSEL_SHOW = "radiohub_countdown_show";
const SCHLUESSEL_TON = "radiohub_countdown_ton";
const SCHLUESSEL_LANG = "radiohub_countdown_lang";
const SCHLUESSEL_MINUTEN = "radiohub_countdown_minuten";
const NEU_LADEN_MS = 10 * 60_000;      // ein anderes Gerät kann etwas geändert haben
export const VORSCHAU_MS = 10_000;
/** länger wartet niemand auf die Show; was dann fehlt, kommt nach */
const LADEN_HOECHSTENS_MS = 20_000;
/** Länge der langen Show in Minuten */
export const LANGE_SHOW = { min: 5, max: 90, schritt: 5, vorgabe: 10 } as const;

function gemerkt(schluessel: string): boolean {
  try { return localStorage.getItem(schluessel) !== "nein"; } catch { return true; }
}
function merken(schluessel: string, an: boolean): void {
  try { localStorage.setItem(schluessel, an ? "ja" : "nein"); } catch { /* privates Fenster: gilt bis zum Schließen */ }
}

function gemerkteMinuten(): number {
  let n = NaN;
  try { n = Number(localStorage.getItem(SCHLUESSEL_MINUTEN) ?? NaN); } catch { /* gesperrt: Vorgabe */ }
  return n >= LANGE_SHOW.min && n <= LANGE_SHOW.max ? n : LANGE_SHOW.vorgabe;
}

class Ereignisstand {
  liste = $state<Ereignis[]>([]);
  jetzt = $state(Date.now());
  /** große Ansicht von Hand geöffnet */
  offen = $state(false);
  vonSelbst = $state(gemerkt(SCHLUESSEL_OEFFNEN));
  /** Feuerwerk hinter der großen Ansicht, je Gerät */
  show = $state(gemerkt(SCHLUESSEL_SHOW));
  /** Klang der Show, je Gerät */
  ton = $state(gemerkt(SCHLUESSEL_TON));
  /** nach dem großen Moment weiterfeiern statt nur eine Minute, je Gerät */
  lang = $state(gemerkt(SCHLUESSEL_LANG));
  minuten = $state(gemerkteMinuten());
  /** so lange wird gefeiert */
  readonly feierMs = $derived(this.lang ? this.minuten * 60_000 : FEIER_MS);
  /** Fortschritt der Show, die gerade geladen wird, 0 bis 1; sonst null */
  laedt = $state<number | null>(null);
  private bereit = false;
  private vorschauNr = 0;
  private vorschau = $state<{ ereignis: Ereignis; ziel: number } | null>(null);
  /** Zeitpunkt, dessen große Ansicht geschlossen wurde, und bis zu welcher Stufe: in der letzten Minute kommt sie noch einmal,
   *  damit niemand den Moment verpasst */
  private geschlossen = $state({ ziel: 0, stufe: 0 });

  readonly countdown = $derived<Countdown | null>(this.vorschau
    ? { ...this.vorschau, rest: this.vorschau.ziel - this.jetzt } : aktueller(this.liste, this.jetzt, this.feierMs));
  readonly inVorschau = $derived(!!this.vorschau);
  /** die letzten Minuten oder das Feiern danach laufen und wurden nicht weggeklickt */
  readonly draengt = $derived(!!this.countdown && (!!this.vorschau
    || (this.vonSelbst && stufe(this.countdown.rest) > (this.countdown.ziel === this.geschlossen.ziel ? this.geschlossen.stufe : 0))));

  async laden(): Promise<void> {
    try { this.liste = await ereignisablage.liste(); } catch { /* nicht erreichbar: die bekannte Liste gilt weiter */ }
  }

  async speichern(e: EreignisEntwurf, id?: string): Promise<void> {
    await ereignisablage.speichern(e, id);
    this.liste = await ereignisablage.liste();
  }

  async loeschen(id: string): Promise<void> {
    await ereignisablage.loeschen(id);
    this.liste = this.liste.filter((e) => e.id !== id);
  }

  /** Klänge und Feuerwerk vor dem ersten Start holen, damit danach nichts stockt */
  async bereiten(): Promise<void> {
    if (this.bereit || !this.show) return;
    this.laedt ??= 0;
    try {
      const { vorratLaden } = await import("./show/vorrat");
      await Promise.race([vorratLaden((anteil) => { if (this.laedt !== null) this.laedt = anteil; }), new Promise((ok) => setTimeout(ok, LADEN_HOECHSTENS_MS))]);
    } catch { /* ohne Vorrat startet die Show trotzdem und lädt nach */ }
    this.bereit = true;
    this.laedt = null;
  }

  async vorschauZeigen(ereignis: Ereignis): Promise<void> {
    const nr = ++this.vorschauNr;
    await this.bereiten();
    if (nr !== this.vorschauNr) return;                       // inzwischen geschlossen oder eine andere gewählt
    this.jetzt = Date.now();
    this.vorschau = { ereignis, ziel: this.jetzt + VORSCHAU_MS };
  }

  schliessen(): void {
    this.vorschauNr++;
    if (this.laedt !== null) this.laedt = null;
    else if (this.vorschau) this.vorschau = null;
    else if (this.countdown) this.geschlossen = { ziel: this.countdown.ziel, stufe: stufe(this.countdown.rest) };
    this.offen = false;
  }

  vonSelbstSetzen(an: boolean): void {
    this.vonSelbst = an;
    merken(SCHLUESSEL_OEFFNEN, an);
  }

  showSetzen(an: boolean): void {
    this.show = an;
    merken(SCHLUESSEL_SHOW, an);
  }

  tonSetzen(an: boolean): void {
    this.ton = an;
    merken(SCHLUESSEL_TON, an);
  }

  langSetzen(an: boolean): void {
    this.lang = an;
    merken(SCHLUESSEL_LANG, an);
  }

  minutenSetzen(n: number): void {
    this.minuten = Math.min(LANGE_SHOW.max, Math.max(LANGE_SHOW.min, n));
    try { localStorage.setItem(SCHLUESSEL_MINUTEN, String(this.minuten)); } catch { /* privates Fenster: gilt bis zum Schließen */ }
  }

  /** Uhr und Liste, solange die App offen ist; liefert das Aufräumen. Steht in einem $effect und darf dort nichts beobachten:
   *  sie liest, was sie selbst schreibt, und stieße sich sonst ohne Ende neu an */
  starten(): () => void { return untrack(() => this.laufen()); }

  private laufen(): () => void {
    void this.laden();
    let uhr = 0;
    const tick = () => {
      this.jetzt = Date.now();
      if (this.vorschau) {
        // die Vorschau macht Platz, sobald ein echtes Ereignis in seine letzte Minute geht
        const echt = aktueller(this.liste, this.jetzt, this.feierMs);
        if (this.jetzt > this.vorschau.ziel + this.feierMs || (echt && echt.rest > 0 && echt.rest <= ENDSPURT_MS)) this.vorschau = null;
      }
      uhr = window.setTimeout(tick, 1000 - (Date.now() % 1000) + 5);        // auf den Wechsel der Sekunde
    };
    tick();
    const liste = setInterval(() => void this.laden(), NEU_LADEN_MS);
    const sichtbar = () => { if (document.visibilityState === "visible") { this.jetzt = Date.now(); void this.laden(); } };
    document.addEventListener("visibilitychange", sichtbar);
    return () => { clearTimeout(uhr); clearInterval(liste); document.removeEventListener("visibilitychange", sichtbar); };
  }
}

export const ereignisse = new Ereignisstand();

export const ereignisname = (e: Pick<Ereignis, "id" | "name">) => (e.id === SILVESTER ? t("ereignisse.silvester") : e.name);
