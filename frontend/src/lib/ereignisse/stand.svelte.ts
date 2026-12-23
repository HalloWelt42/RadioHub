// Stand der Ereignisse (RAD-198): die Liste, einmal geladen und von Kopf, großer Ansicht und Einstellungen geteilt, dazu
// eine gemeinsame Sekundenuhr. Ob sich die große Ansicht in der letzten Minute von selbst öffnet, gilt je Gerät.
import { ereignisablage } from "$ziel/ereignisse";
import { t } from "../i18n.svelte.js";
import { aktueller, ENDSPURT_MS, FEIER_MS, SILVESTER, type Countdown, type Ereignis, type EreignisEntwurf } from "./rechnen";

const SCHLUESSEL_OEFFNEN = "radiohub_countdown_oeffnen";
const SCHLUESSEL_SHOW = "radiohub_countdown_show";
const SCHLUESSEL_TON = "radiohub_countdown_ton";
const NEU_LADEN_MS = 10 * 60_000;      // ein anderes Gerät kann etwas geändert haben
export const VORSCHAU_MS = 10_000;

function gemerkt(schluessel: string): boolean {
  try { return localStorage.getItem(schluessel) !== "nein"; } catch { return true; }
}
function merken(schluessel: string, an: boolean): void {
  try { localStorage.setItem(schluessel, an ? "ja" : "nein"); } catch { /* privates Fenster: gilt bis zum Schließen */ }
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
  private vorschau = $state<{ ereignis: Ereignis; ziel: number } | null>(null);
  /** Zeitpunkt, dessen große Ansicht geschlossen wurde: sie öffnet sich dafür nicht noch einmal */
  private geschlossen = $state(0);

  readonly countdown = $derived<Countdown | null>(this.vorschau
    ? { ...this.vorschau, rest: this.vorschau.ziel - this.jetzt } : aktueller(this.liste, this.jetzt));
  readonly inVorschau = $derived(!!this.vorschau);
  /** die letzte Minute oder das Feiern danach läuft und wurde nicht weggeklickt */
  readonly draengt = $derived(!!this.countdown && (!!this.vorschau
    || (this.vonSelbst && this.countdown.rest <= ENDSPURT_MS && this.countdown.ziel !== this.geschlossen)));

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

  vorschauZeigen(ereignis: Ereignis): void {
    this.jetzt = Date.now();
    this.vorschau = { ereignis, ziel: this.jetzt + VORSCHAU_MS };
  }

  schliessen(): void {
    if (this.vorschau) this.vorschau = null;
    else if (this.countdown && this.countdown.rest <= ENDSPURT_MS) this.geschlossen = this.countdown.ziel;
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

  /** Uhr und Liste, solange die App offen ist; liefert das Aufräumen */
  starten(): () => void {
    void this.laden();
    let uhr = 0;
    const tick = () => {
      this.jetzt = Date.now();
      if (this.vorschau && this.jetzt > this.vorschau.ziel + FEIER_MS) this.vorschau = null;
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
