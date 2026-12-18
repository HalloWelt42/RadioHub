// Lange Listen stückweise aufbauen (RAD-182, gemessen 18.12.2026: 940 Titel einer Künstlerseite kosteten am Stück
// eine halbe Sekunde, in der die Oberfläche stand). Zuerst so viele Zeilen, wie ein Bildschirm zeigt, der Rest folgt
// in Happen je Bild; dazwischen bleibt die Bedienung frei.

/** Zeilen im ersten Bild und je weiterem Happen */
export const ERSTE = 60;
export const HAPPEN = 150;

export class Stueckweise<T> {
  #anzahl = $state(ERSTE);
  readonly zeilen: T[];

  /**
   * @param liste  die ganze Liste (reaktiv gelesen)
   * @param bezug  wechselt er (anderer Künstler, andere Ordnung), beginnt der Aufbau neu; ändert sich nur die Liste
   *               (Umsortieren, Entfernen), bleiben die schon gezeigten Zeilen stehen und die Rollstelle hält
   */
  constructor(liste: () => T[], bezug: () => unknown) {
    this.zeilen = $derived(liste().slice(0, this.#anzahl));
    $effect.pre(() => {
      void bezug();
      this.#anzahl = ERSTE;
    });
    $effect(() => {
      const gesamt = liste().length;
      if (this.#anzahl >= gesamt) return;
      const bild = requestAnimationFrame(() => (this.#anzahl += HAPPEN));
      return () => cancelAnimationFrame(bild);
    });
  }
}
