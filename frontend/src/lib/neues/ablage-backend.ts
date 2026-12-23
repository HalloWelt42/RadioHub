// Neuigkeiten und Versionen der vollen App im eigenen Backend (RAD-199).
import { api } from "../api.js";
import type { Lage, Neuesablage } from "./ablage";

const FELD = "neues_bestaetigt";

export class BackendNeuesablage implements Neuesablage {
  async bestaetigt(): Promise<string | null> {
    return (await api.fetch(`/api/config/${FELD}`)).value ?? null;
  }

  async bestaetigen(id: string): Promise<void> {
    await api.updateConfig({ [FELD]: id });
  }

  lage(): Promise<Lage> {
    return api.fetch("/api/aktualisierung");
  }

  aktualisieren(): Promise<Lage> {
    return api.fetch("/api/aktualisierung", { method: "POST" });
  }
}
