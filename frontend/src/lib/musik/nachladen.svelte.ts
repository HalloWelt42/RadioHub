// Lange Listen seitenweise vom Server (RAD-182, Nutzer 18.12.2026: "die liste sollte eher dynamisch nachladen"): zuerst eine
// Seite, die nächste, sobald das Ende der Liste in Sicht kommt; die Gesamtzahl fragt eine eigene Abfrage, damit der Kopf die
// ganze Sammlung zählt und nicht nur das Geladene.

/** Einträge je Abruf; die Leiste zeigt etwa 15, eine Seite reicht also für mehrere Bildschirme */
export const SEITE = 100;

export class Nachladen<T> {
  eintraege = $state<T[]>([]);
  gesamt = $state<number | null>(null);
  #laedt = false;
  #fertig = false;
  #lauf = 0;

  /**
   * @param seite  holt `grenze` Einträge ab Stelle `ab` (für den laufenden Bezug)
   * @param zahl   holt die Gesamtzahl
   */
  constructor(private seite: (ab: number, grenze: number) => Promise<T[]>, private zahl: () => Promise<number>) {}

  /** Von vorn (andere Suche, Ordnung, Art oder ein neuer Wurf); ältere Antworten verfallen. */
  neu(): void {
    const lauf = ++this.#lauf;
    this.#fertig = false;
    this.#laedt = false;
    void this.zahl().then((n) => { if (lauf === this.#lauf) this.gesamt = n; }).catch(() => {});
    void this.#holen(lauf, 0, true);
  }

  /** Die nächste Seite, wenn noch etwas fehlt und gerade nichts lädt. */
  mehr(): void {
    if (!this.#laedt && !this.#fertig) void this.#holen(this.#lauf, this.eintraege.length, false);
  }

  async #holen(lauf: number, ab: number, vorn: boolean): Promise<void> {
    this.#laedt = true;
    try {
      const neu = await this.seite(ab, SEITE);
      if (lauf !== this.#lauf) return;
      this.eintraege = vorn ? neu : [...this.eintraege, ...neu];
      this.#fertig = neu.length < SEITE;
    } catch {
      /* die nächste Sicht auf das Listenende versucht es erneut */
    } finally {
      if (lauf === this.#lauf) this.#laedt = false;
    }
  }
}

/** Ruft `beiSicht`, sobald das Element (ans Ende der Liste gesetzt) in Sicht kommt, mit Vorlauf von einem halben Bildschirm. */
export function amEnde(knoten: HTMLElement, beiSicht: () => void) {
  let ruf = beiSicht;
  const beobachter = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) ruf(); }, { rootMargin: "0px 0px 50% 0px" });
  beobachter.observe(knoten);
  return {
    update(neu: () => void) { ruf = neu; },
    destroy() { beobachter.disconnect(); },
  };
}
