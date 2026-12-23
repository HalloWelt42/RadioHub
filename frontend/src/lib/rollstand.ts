// Rollstand einer Übersicht (RAD-204): Wer eine Zeile öffnet und zurückkommt, steht wieder an derselben Stelle. Gemerkt wird
// je Übersicht (etwa Künstler, Alben), und nur für dasselbe Suchwort: neue Treffer beginnen oben.

export interface Stelle { uebersicht: string; suche: string }

export class Rollstand {
  #stellen = new Map<string, { suche: string; oben: number }>();

  merken({ uebersicht, suche }: Stelle, oben: number): void {
    this.#stellen.set(uebersicht, { suche, oben });
  }

  oben({ uebersicht, suche }: Stelle): number {
    const s = this.#stellen.get(uebersicht);
    return s?.suche === suche ? s.oben : 0;
  }

  vergessen(uebersicht: string): void {
    this.#stellen.delete(uebersicht);
  }

  /** Als `use:stand.halten={stelle}` an das rollende Element: stellt beim Erscheinen und bei jedem Wechsel die Stelle ein. */
  halten = (knoten: HTMLElement, stelle: Stelle) => {
    let jetzt = stelle;
    const einstellen = () => { knoten.scrollTop = this.oben(jetzt); };
    const rollt = () => this.merken(jetzt, knoten.scrollTop);
    einstellen();
    knoten.addEventListener("scroll", rollt, { passive: true });
    return {
      update: (neu: Stelle) => {
        if (neu.uebersicht === jetzt.uebersicht && neu.suche === jetzt.suche) return;
        jetzt = neu;
        einstellen();
      },
      destroy: () => knoten.removeEventListener("scroll", rollt),
    };
  };
}
