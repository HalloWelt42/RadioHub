// Ausschnitt in PRO (RAD-172): der Pi schneidet mit ffmpeg (GET /api/podcasts/episodes/<id>/ausschnitt), aus der
// gespeicherten Datei oder vom Anbieter, für jede Folge und jedes Format. Die Oberfläche nennt nur Folge und Stelle.
import { antwortPruefen, kopf } from "../../sitzung";
import { AusschnittFehler, mitFortschritt, type Ausschnitt, type AusschnittFolge, type AusschnittGrenze, type Ausschnittquelle } from "./quelle";

export class BackendAusschnitt implements Ausschnittquelle {
  constructor(private basis: string, private abruf: typeof fetch = (...a) => fetch(...a)) {}

  async pruefen(): Promise<AusschnittGrenze | null> {
    return null;
  }

  async schneiden(f: AusschnittFolge, ab: number, bis: number, fortschritt: (anteil: number) => void, signal?: AbortSignal): Promise<Ausschnitt> {
    const suche = new URLSearchParams({ ab: String(ab), bis: String(bis), ...(f.fassung ? { fassung: f.fassung } : {}) });
    const antwort = await this.abruf(`${this.basis}/api/podcasts/episodes/${f.id}/ausschnitt?${suche}`, { headers: kopf(), signal });
    antwortPruefen(antwort);
    if (!antwort.ok) {
      const detail = await antwort.json().then((j) => j?.detail).catch(() => null);
      throw new AusschnittFehler(typeof detail === "string" ? detail : `HTTP ${antwort.status}`);
    }
    const typ = antwort.headers.get("content-type") ?? "audio/mpeg";
    const daten = await mitFortschritt(antwort, Number(antwort.headers.get("content-length")) || 0, fortschritt);
    return { daten: new Blob([daten], { type: typ }), endung: typ.includes("mp4") ? "m4a" : "mp3" };
  }
}
