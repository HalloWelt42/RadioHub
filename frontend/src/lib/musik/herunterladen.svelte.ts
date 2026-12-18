// Musik herunterladen (RAD-182, 18.12.2026): ein Titel im Original kommt sofort, alles andere packt ein Auftrag (Umwandeln
// in MP3, ZIP mit Wiedergabeliste). Der Zustand lebt außerhalb der Ansicht: ein Export läuft weiter und bleibt an seiner
// Taste sichtbar, wenn man die Seite wechselt; ist er fertig, lädt der Browser die Datei.
import { hole, type Auftrag } from "appkern-oberflaeche";
import { actions } from "../store.svelte.js";
import { t } from "../i18n.svelte.js";
import { musikquelle, type ExportFormat, type ExportQuelle } from "./quelle";

const TAKT_MS = 1500;
const laeuft = (a: Auftrag | null | undefined): boolean => a?.zustand === "wartet" || a?.zustand === "laeuft";
const schluessel = (quelle: ExportQuelle, id: string) => `${quelle}:${id}`;

function laden(url: string): void {
  const a = Object.assign(document.createElement("a"), { href: url, download: "" });
  document.body.append(a);
  a.click();
  a.remove();
}

class Herunterladen {
  /** laufende und gerade beendete Exporte je Quelle */
  auftraege = $state<Record<string, Auftrag>>({});

  von(quelle: ExportQuelle, id: string): Auftrag | null {
    return this.auftraege[schluessel(quelle, id)] ?? null;
  }

  laeuft(quelle: ExportQuelle, id: string): boolean {
    return laeuft(this.von(quelle, id));
  }

  async starten(quelle: ExportQuelle, id: string, format: ExportFormat): Promise<void> {
    if (quelle === "titel" && format === "original") return laden(musikquelle.titelDatei(id));
    if (this.laeuft(quelle, id)) return;
    try {
      const a = await musikquelle.exportStarten(quelle, id, format);
      await this.verfolgen(schluessel(quelle, id), a.id);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async abbrechen(quelle: ExportQuelle, id: string): Promise<void> {
    const a = this.von(quelle, id);
    if (!a || !laeuft(a)) return;
    this.setzen(schluessel(quelle, id), await hole<Auftrag>(`/auftraege/${encodeURIComponent(a.id)}/abbrechen`, { method: "POST" }));
  }

  private setzen(k: string, a: Auftrag): void {
    this.auftraege = { ...this.auftraege, [k]: a };
  }

  private async verfolgen(k: string, id: string): Promise<void> {
    const a = await hole<Auftrag>(`/auftraege/${encodeURIComponent(id)}`).catch(() => null);
    if (!a) return;
    this.setzen(k, a);
    if (laeuft(a)) {
      setTimeout(() => void this.verfolgen(k, id), TAKT_MS);
      return;
    }
    if (a.zustand === "fertig") {
      laden(musikquelle.exportDatei(a.id));
      const fehlend = (a.ergebnis?.fehlend as string[] | undefined) ?? [];
      if (fehlend.length) actions.showToast(t("musik.exportFehlend", { n: fehlend.length, titel: fehlend.slice(0, 3).join(", ") }), "warning");
    }
    else if (a.zustand !== "abgebrochen") actions.showToast(`${t("musik.exportFehler")}: ${a.fehler ?? ""}`, "error");
  }
}

export const herunterladen = new Herunterladen();
