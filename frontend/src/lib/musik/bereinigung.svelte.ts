// Bereinigung der Musik (RAD-182): Stand (fehlende Bilder, abgeglichene Alben, offene Vorschläge) und die zwei Aufträge,
// die im Hintergrund laufen (Bilder suchen, Albumangaben abgleichen). Einem schon laufenden folgt die Ansicht beim Öffnen;
// ein laufender lässt sich stoppen, ein gestoppter fortsetzen (mit seinem Zwischenstand, Nutzer 18.12.2026).
import { hole, json, type Auftrag } from "appkern-oberflaeche";
import { musikquelle, type Bereinigung, type Vorschlagsgruppe } from "./quelle";
import { musik } from "./zustand.svelte";

const TAKT_MS = 2000;
export type Lauf = "bilder" | "abgleich";
const laeuft = (a: Auftrag | null): boolean => a?.zustand === "wartet" || a?.zustand === "laeuft";

class Bereinigungsstand {
  stand = $state<Bereinigung | null>(null);
  vorschlaege = $state<Vorschlagsgruppe[]>([]);
  auftraege = $state<Record<Lauf, Auftrag | null>>({ bilder: null, abgleich: null });
  private uhren: Partial<Record<Lauf, ReturnType<typeof setTimeout>>> = {};

  offen(lauf: Lauf): boolean {
    return laeuft(this.auftraege[lauf]);
  }

  /** gestoppt oder durch einen Neustart unterbrochen: lässt sich fortsetzen */
  gestoppt(lauf: Lauf): boolean {
    const z = this.auftraege[lauf]?.zustand;
    return z === "abgebrochen" || z === "unterbrochen";
  }

  async stoppen(lauf: Lauf): Promise<void> {
    const a = this.auftraege[lauf];
    if (!a || !laeuft(a)) return;
    this.auftraege = { ...this.auftraege, [lauf]: await hole<Auftrag>(`/auftraege/${encodeURIComponent(a.id)}/abbrechen`, { method: "POST" }) };
  }

  async fortsetzen(lauf: Lauf): Promise<void> {
    const a = this.auftraege[lauf];
    if (!a || !this.gestoppt(lauf)) return;
    const neu = await hole<Auftrag>(`/auftraege/${encodeURIComponent(a.id)}/wiederholen`, { method: "POST", ...json({}) });
    await this.verfolgen(lauf, neu.id);
  }

  async laden(): Promise<void> {
    const [stand, vorschlaege] = await Promise.all([musikquelle.bereinigung(), musikquelle.vorschlaege()]);
    this.stand = stand;
    this.vorschlaege = vorschlaege;
    for (const [lauf, id] of [["bilder", stand.auftrag_bilder], ["abgleich", stand.auftrag_abgleich]] as const) {
      if (id && id !== this.auftraege[lauf]?.id) void this.verfolgen(lauf, id);
    }
  }

  async starten(lauf: Lauf): Promise<void> {
    if (this.offen(lauf)) return;
    const a = lauf === "bilder" ? await musikquelle.bilderSuchen() : await musikquelle.abgleichen();
    await this.verfolgen(lauf, a.id);
  }

  async annehmen(ids: string[]): Promise<void> {
    await musikquelle.vorschlaegeAnnehmen(ids);
    musik.geaendert();
    await this.laden();
  }

  async verwerfen(ids: string[]): Promise<void> {
    await musikquelle.vorschlaegeVerwerfen(ids);
    await this.laden();
  }

  private async verfolgen(lauf: Lauf, id: string): Promise<void> {
    clearTimeout(this.uhren[lauf]);
    const a = await hole<Auftrag>(`/auftraege/${encodeURIComponent(id)}`).catch(() => null);
    this.auftraege = { ...this.auftraege, [lauf]: a };
    if (laeuft(a)) {
      this.uhren[lauf] = setTimeout(() => void this.verfolgen(lauf, id), TAKT_MS);
      return;
    }
    if (lauf === "bilder") musik.bilder++;
    musik.geaendert();
    await this.laden().catch(() => undefined);
  }
}

export const bereinigung = new Bereinigungsstand();
