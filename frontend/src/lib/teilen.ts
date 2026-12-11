// Teilen (RAD-171): ein Sender oder eine Stelle einer Folge als Link. Der Link führt immer auf RadioHub Basic, auch aus
// PRO, denn Empfänger erreichen das Heimnetz nicht. Ein Podcast-Link trägt Feed und guid selbst (in Basic liegen Abos nur
// im Browser des Gebers), dazu ab und wahlweise bis in ganzen Sekunden; geschnitten wird nichts.
//   Sender: <Basic>/radio/<uuid>?geteilt
//   Stelle: <Basic>/podcasts?geteilt&feed=<Feed>&folge=<guid>&ab=<s>&bis=<s>
import { BASIC_ADRESSE } from "./ausgabe";

export type Teilziel =
  | { art: "sender"; uuid: string }
  | { art: "stelle"; feed: string; guid: string; ab: number | null; bis: number | null };

/** Merkmal eines geteilten Links in der Adresse */
const MERKMAL = "geteilt";
const TEILFELDER = [MERKMAL, "feed", "folge", "ab", "bis"];

const sekunden = (w: string | null): number | null => {
  if (w === null || !/^\d{1,7}$/.test(w)) return null;
  return Number(w);
};

/** Ab und Bis in Ordnung bringen: Bis gilt nur nach Ab */
export function stelleOrdnen(ab: number | null, bis: number | null): { ab: number | null; bis: number | null } {
  const a = ab === null ? null : Math.max(0, Math.floor(ab));
  const b = a === null || bis === null ? null : Math.floor(bis);
  return { ab: a, bis: b !== null && b > a! ? b : null };
}

export function teilLink(ziel: Teilziel, basis: string = BASIC_ADRESSE): string {
  const wurzel = basis.replace(/\/+$/, "");
  if (ziel.art === "sender") return `${wurzel}/radio/${encodeURIComponent(ziel.uuid)}?${MERKMAL}`;
  const { ab, bis } = stelleOrdnen(ziel.ab, ziel.bis);
  const p = new URLSearchParams({ feed: ziel.feed, folge: ziel.guid });
  if (ab !== null) p.set("ab", String(ab));
  if (bis !== null) p.set("bis", String(bis));
  return `${wurzel}/podcasts?${MERKMAL}&${p}`;
}

/** Geteiltes Ziel aus Pfad der App (ohne Basis, etwa /radio/<uuid>) und Suchteil; null, wenn es kein geteilter Link ist */
export function teilLesen(pfad: string, suche: string): Teilziel | null {
  const p = new URLSearchParams(suche);
  if (!p.has(MERKMAL)) return null;
  const teile = pfad.split("/").filter(Boolean);
  if (teile[0] === "radio" && teile.length === 2) return { art: "sender", uuid: decodeURIComponent(teile[1]) };
  const feed = p.get("feed") ?? "";
  const guid = p.get("folge") ?? "";
  if (teile[0] === "podcasts" && /^https?:\/\//i.test(feed) && guid) return { art: "stelle", feed, guid, ...stelleOrdnen(sekunden(p.get("ab")), sekunden(p.get("bis"))) };
  return null;
}

/** Suchteil ohne die Felder des Teilens (die Karte ist gelesen, ein Neuladen zeigt sie nicht noch einmal) */
export function teilEntfernen(suche: string): string {
  const p = new URLSearchParams(suche);
  for (const f of TEILFELDER) p.delete(f);
  const rest = p.toString();
  return rest ? `?${rest}` : "";
}

/** Zeit einer Stelle: m:ss, ab einer Stunde h:mm:ss */
export function stellenzeit(s: number): string {
  const g = Math.max(0, Math.floor(s));
  const h = Math.floor(g / 3600), m = Math.floor((g % 3600) / 60), x = g % 60;
  const zwei = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${zwei(m)}:${zwei(x)}` : `${m}:${zwei(x)}`;
}

// Dateiname eines Ausschnitts als Audiodatei (RAD-172)
/** Teil eines Dateinamens: ohne Zeichen, die Dateisysteme oder Messenger ablehnen, Leerraum zusammengefasst */
export function namensteil(text: string): string {
  // Uhrzeiten wie 20:00 bleiben als 20.00 lesbar; sonst sind diese Zeichen in Dateinamen verboten oder heikel
  return text.normalize("NFC").replace(/(\d):(\d)/g, "$1.$2").replace(/[\u0000-\u001f\u007f/\\:*?"<>|]+/g, " ").replace(/\s+/g, " ").replace(/^[\s.]+|[\s.]+$/g, "");
}

/** Podcast - Thema - Zeitabschnitt.mp3; das Thema wird gekürzt, wenn der Name zu lang würde */
export function ausschnittName(podcast: string, thema: string, ab: number, bis: number, endung = "mp3", hoechstens = 120): string {
  const zeit = `${stellenzeit(ab).replaceAll(":", ".")} bis ${stellenzeit(bis).replaceAll(":", ".")}`;
  const p = namensteil(podcast).slice(0, 50).trim();
  const platz = Math.max(10, hoechstens - p.length - zeit.length - endung.length - 7);
  let t = namensteil(thema);
  if (t.length > platz) t = t.slice(0, platz).replace(/\s+\S*$/, "").trim() || t.slice(0, platz).trim();
  return `${[p, t, zeit].filter(Boolean).join(" - ")}.${endung}`;
}
