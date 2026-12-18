// Liedtext aus dem Gesang hören (RAD-182): je Titel der gehörte Vorschlag und der Auftrag, der ihn gerade hört. Der Zustand
// lebt außerhalb der Ansicht, damit ein Hören weiterläuft und sichtbar bleibt, wenn man den Titel wechselt und zurückkommt.
import { hole, type Auftrag } from "appkern-oberflaeche";
import { musikquelle, type Liedvorschlag } from "./quelle";

const TAKT_MS = 2000;
const laeuft = (a: Auftrag | null): boolean => a?.zustand === "wartet" || a?.zustand === "laeuft";

export interface Hoeren { vorschlag: Liedvorschlag | null; auftrag: Auftrag | null }

class Liedhoeren {
  stand = $state<Record<string, Hoeren>>({});
  /** wird gerufen, wenn ein Hören fertig ist (Titel, Vorschlag oder Fehler) */
  fertig: ((titelId: string, vorschlag: Liedvorschlag | null, fehler: string | null) => void) | null = null;
  private uhren = new Map<string, ReturnType<typeof setTimeout>>();

  von(titelId: string): Hoeren {
    return this.stand[titelId] ?? { vorschlag: null, auftrag: null };
  }

  hoert(titelId: string): boolean {
    return laeuft(this.von(titelId).auftrag);
  }

  async laden(titelId: string): Promise<void> {
    const s = await musikquelle.liedtextGehoert(titelId);
    this.setzen(titelId, { vorschlag: s.vorschlag });
    if (s.auftrag && !this.uhren.has(titelId)) void this.verfolgen(titelId, s.auftrag, false);
  }

  async starten(titelId: string): Promise<void> {
    if (this.hoert(titelId)) return;
    const a = await musikquelle.liedtextHoeren(titelId);
    await this.verfolgen(titelId, a.id, true);
  }

  async stoppen(titelId: string): Promise<void> {
    const a = this.von(titelId).auftrag;
    if (!a || !laeuft(a)) return;
    this.setzen(titelId, { auftrag: await hole<Auftrag>(`/auftraege/${encodeURIComponent(a.id)}/abbrechen`, { method: "POST" }) });
  }

  private setzen(titelId: string, teil: Partial<Hoeren>): void {
    this.stand = { ...this.stand, [titelId]: { ...this.von(titelId), ...teil } };
  }

  private async verfolgen(titelId: string, id: string, melden: boolean): Promise<void> {
    clearTimeout(this.uhren.get(titelId));
    const a = await hole<Auftrag>(`/auftraege/${encodeURIComponent(id)}`).catch(() => null);
    this.setzen(titelId, { auftrag: a });
    if (laeuft(a)) {
      this.uhren.set(titelId, setTimeout(() => void this.verfolgen(titelId, id, true), TAKT_MS));
      return;
    }
    this.uhren.delete(titelId);
    const s = await musikquelle.liedtextGehoert(titelId).catch(() => null);
    this.setzen(titelId, { vorschlag: s?.vorschlag ?? null });
    if (melden && a?.zustand !== "abgebrochen") this.fertig?.(titelId, a?.zustand === "fertig" ? (s?.vorschlag ?? null) : null, a?.fehler ?? null);
  }
}

export const liedhoeren = new Liedhoeren();
