// Arten der Abos (RAD-181): Podcasts und Hörspiele sind dieselbe Seite, nur nach der Art der Abos gefiltert. Was je Art
// anders ist, steht nur hier: Pfad und Bereich der Navigation, Symbol, Vorgabe der Sortierung und ob die Seitenleiste
// "Weiterhören" zeigt. Eine neue Art ist ein Eintrag hier (und in der Datenbank), kein zweiter Code.
import type { Aboart, Einordnung, Gattung, Podcastsortierung } from "./typen";

export interface Arteigenschaften {
  /** Pfad der Seite und Bereich der Navigation (router.js) */
  pfad: string;
  bereich: "podcasts" | "hoerspiele";
  symbol: string;
  /** Schlüssel der Bezeichnung (i18n) */
  text: string;
  /** Vorgabe der Sortierung der Folgen: Hörspiele in Reihe (älteste zuerst) */
  sortierung: Podcastsortierung;
  /** angefangene Folgen je Abo oben in der Seitenleiste */
  weiterhoeren: boolean;
  /** Schalter der Werbung im Kopf eines Abos (Hörspiele haben keine) */
  werbung: boolean;
}

export const ARTEN: Record<Aboart, Arteigenschaften> = {
  podcast: { pfad: "/podcasts", bereich: "podcasts", symbol: "fa-podcast", text: "schale.podcasts", sortierung: "neu", weiterhoeren: false, werbung: true },
  hoerspiel: { pfad: "/hoerspiele", bereich: "hoerspiele", symbol: "fa-masks-theater", text: "schale.hoerspiele", sortierung: "alt", weiterhoeren: true, werbung: false },
};

/** die Wahl im Kopf eines Abos: Podcast, Hörspiel, Hörbuch; Hörspiel und Hörbuch stehen beide unter Hörspiele */
export const EINORDNUNGEN: readonly Einordnung[] = ["podcast", "hoerspiel", "hoerbuch"];

/** Kennzeichen eines Hörbuchs, überall wo es unter Hörspiele auftaucht */
export const HOERBUCH = { symbol: "fa-book-open", text: "podcastAnsicht.hoerspiel.art_hoerbuch" } as const;

export function einordnungVon(abo: { art: Aboart; gattung?: Gattung }): Einordnung {
  return abo.art === "podcast" ? "podcast" : (abo.gattung ?? "hoerspiel");
}

/** Art und Gattung zu einer Einordnung */
export function nachEinordnung(e: Einordnung): { art: Aboart; gattung: Gattung } {
  return e === "podcast" ? { art: "podcast", gattung: "hoerspiel" } : { art: "hoerspiel", gattung: e };
}

/** die Art zu einem Pfad der App (/hoerspiele/...), sonst Podcast */
export function artVonPfad(pfad: string): Aboart {
  return (Object.keys(ARTEN) as Aboart[]).find((a) => pfad === ARTEN[a].pfad || pfad.startsWith(`${ARTEN[a].pfad}/`)) ?? "podcast";
}

/** die Art zu einem Bereich der Navigation, null für andere Bereiche */
export function artVonBereich(bereich: string): Aboart | null {
  return (Object.keys(ARTEN) as Aboart[]).find((a) => ARTEN[a].bereich === bereich) ?? null;
}

/** die Abos einer Art; ein Abo ohne Angabe ist ein Podcast */
export function abosDerArt<T extends { art?: Aboart }>(abos: readonly T[], art: Aboart): T[] {
  return abos.filter((a) => (a.art ?? "podcast") === art);
}

/** neue Reihenfolge der Abos einer Art in die aller Abos einsetzen: deren Plätze bleiben, nur ihre Abfolge ändert sich,
 *  die Abos anderer Arten bleiben, wo sie sind */
export function reihenfolgeEinsetzen<K>(alle: readonly K[], teil: readonly K[]): K[] {
  const drin = new Set(teil);
  const neu = [...teil];
  return [...alle.map((id) => (drin.has(id) ? neu.shift()! : id)), ...neu];
}

type Baumordner = { id: string; art?: Aboart; elternId?: string | null };

/** der Ordner und alle darin, beliebig tief (RAD-184) */
export function ordnerUndDarin(ordner: readonly Baumordner[], id: string): Set<string> {
  const drin = new Set([id]);
  for (let neu = true; neu; ) {
    neu = false;
    for (const o of ordner) if (o.elternId && drin.has(o.elternId) && !drin.has(o.id)) { drin.add(o.id); neu = true; }
  }
  return drin;
}

/** Ordner, die eine Art zeigt: die mit Abos dieser Art, auch in Unterordnern; leere nur in dem Bereich, in dem sie
 *  angelegt wurden (RAD-181) */
export function ordnerDerArt<O extends Baumordner>(ordner: readonly O[], abos: readonly { art?: Aboart; ordnerId: string | null }[], art: Aboart): O[] {
  const belegt = (o: O, a?: Aboart) => {
    const drin = ordnerUndDarin(ordner, o.id);
    return abos.some((x) => !!x.ordnerId && drin.has(x.ordnerId) && (a === undefined || (x.art ?? "podcast") === a));
  };
  return ordner.filter((o) => belegt(o, art) || ((o.art ?? "podcast") === art && !belegt(o)));
}
