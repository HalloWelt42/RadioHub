// Ereignisse der vollen App im eigenen Backend (/api/ereignisse), für alle Geräte (RAD-198).
import { api } from "../api.js";
import type { Ereignisablage } from "./ablage";
import type { Ereignis, EreignisEntwurf } from "./rechnen";

export class BackendEreignisablage implements Ereignisablage {
  liste(): Promise<Ereignis[]> {
    return api.fetch("/api/ereignisse");
  }

  speichern(e: EreignisEntwurf, id?: string): Promise<Ereignis> {
    return api.fetch(`/api/ereignisse${id ? `/${encodeURIComponent(id)}` : ""}`, { method: id ? "PUT" : "POST", body: JSON.stringify(e) });
  }

  async loeschen(id: string): Promise<void> {
    await api.fetch(`/api/ereignisse/${encodeURIComponent(id)}`, { method: "DELETE" });
  }
}
