// Ausschnitt in Basic (RAD-172): der Browser liest nur den Teil der MP3, den er braucht (Range), und schneidet ihn an
// Rahmengrenzen. Das geht nur, wo der Server fremden Seiten das Lesen erlaubt (CORS, auch an jeder Weiterleitung);
// pruefen liest dafür vorab den Kopf und merkt sich das Ergebnis je Adresse. Andere Formate als MP3 gehen nur in PRO.
import { bytePosition, id3Ende, kopfLesen, rahmenSchneiden, type Mp3Kopf } from "./mp3";
import { AusschnittFehler, mitFortschritt, type Ausschnitt, type AusschnittFolge, type AusschnittGrenze, type Ausschnittquelle } from "./quelle";

const KOPF_BYTES = 65536;

export class BrowserAusschnitt implements Ausschnittquelle {
  private koepfe = new Map<string, Promise<Mp3Kopf | AusschnittGrenze>>();

  constructor(private abruf: typeof fetch = (...a) => fetch(...a)) {}

  private kopf(adresse: string): Promise<Mp3Kopf | AusschnittGrenze> {
    let k = this.koepfe.get(adresse);
    if (!k) {
      k = this.kopfAus(adresse).catch(() => "server" as const);
      this.koepfe.set(adresse, k);
    }
    return k;
  }

  /** die ersten 64 KB; liegt der erste Rahmen hinter einem längeren ID3-Kopf, noch einmal 64 KB ab dessen Ende */
  private async kopfAus(adresse: string): Promise<Mp3Kopf | AusschnittGrenze> {
    const b = await this.lesen(adresse, 0, KOPF_BYTES - 1);
    const ende = id3Ende(b);
    if (ende + 8192 <= b.length) return kopfLesen(b) ?? "format";
    return kopfLesen(await this.lesen(adresse, ende, ende + KOPF_BYTES - 1), ende) ?? "format";
  }

  private async lesen(adresse: string, von: number, bis: number, fortschritt?: (a: number) => void, signal?: AbortSignal): Promise<Uint8Array<ArrayBuffer>> {
    const antwort = await this.abruf(adresse, { headers: { Range: `bytes=${von}-${bis}` }, signal });
    if (!antwort.ok) throw new AusschnittFehler(`HTTP ${antwort.status}`);
    // ohne Range schickt der Server die ganze Datei; dann nur bis zum gebrauchten Ende lesen wäre Glück, also ablehnen
    if (antwort.status !== 206 && von > 0) throw new AusschnittFehler("Der Server liefert keine Teilstücke");
    return mitFortschritt(antwort, bis - von + 1, fortschritt ?? (() => {}));
  }

  async pruefen(f: AusschnittFolge): Promise<AusschnittGrenze | null> {
    const k = await this.kopf(f.adresse);
    return typeof k === "string" ? k : null;
  }

  async schneiden(f: AusschnittFolge, ab: number, bis: number, fortschritt: (anteil: number) => void, signal?: AbortSignal): Promise<Ausschnitt> {
    const k = await this.kopf(f.adresse);
    if (typeof k === "string") throw new AusschnittFehler(k);
    const gesamt = { bytes: f.groesse || undefined, dauer: f.dauer || undefined };
    const von = bytePosition(k, ab, gesamt);
    const zu = bytePosition(k, bis, gesamt) + 2 * k.rahmen.laenge;
    const teil = rahmenSchneiden(await this.lesen(f.adresse, von, zu, fortschritt, signal), k.rahmen);
    if (!teil.length) throw new AusschnittFehler("Kein Ton in diesem Abschnitt");
    return { daten: new Blob([teil], { type: "audio/mpeg" }), endung: "mp3" };
  }
}
