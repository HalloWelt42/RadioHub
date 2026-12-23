// Was man mit einem Titel der Sammlung tun kann (RAD-182), für das Menü am Rechner und das Blatt am Telefon: jede Aktion
// meldet ihr Ergebnis und sagt den Ansichten, dass sich die Sammlung geändert hat.
import { actions } from "../store.svelte.js";
import { t } from "../i18n.svelte.js";
import { ausReiheNehmen, gestarteteAendern } from "./spielen.svelte";
import { musikquelle, type Album, type Liste, type Titel } from "./quelle";
import { musik } from "./zustand.svelte";
import { listenName } from "./listen";

async function ausfuehren(arbeit: () => Promise<unknown>, meldung?: string): Promise<boolean> {
  try {
    await arbeit();
    if (meldung) actions.showToast(meldung, "success");
    musik.geaendert();
    return true;
  } catch (f) {
    actions.showToast((f as Error).message || t("common.fehler"), "error");
    return false;
  }
}

export const favoritUmschalten = (x: Titel) => ausfuehren(async () => {
  await musikquelle.favorit(x.id, !x.favorit);
  gestarteteAendern(x.id, { favorit: !x.favorit });
});

export const zurListe = (x: Titel, l: Liste) =>
  ausfuehren(() => musikquelle.listeErweitern(l.id, [x.id]), t("musik.inListe", { name: listenName(l) }));

/** alle Titel eines Albums in Albumfolge hinten an die Liste */
export const albumZurListe = (a: Album, l: Liste) =>
  ausfuehren(async () => {
    const titel = (await musikquelle.album(a.id)).titel_liste;
    if (titel.length) await musikquelle.listeErweitern(l.id, titel.map((x) => x.id));
  }, t("musik.inListe", { name: listenName(l) }));

/** nimmt den Titel an Stelle `stelle` aus der Liste; er bleibt in der Sammlung */
export const ausListe = (l: Liste, stelle: number) =>
  ausfuehren(() => musikquelle.ausListe(l.id, stelle));

/** nimmt den Titel aus der Sammlung, alle Fassungen gehen in den Papierkorb der Kellerwolke (ohne Sperre, Nutzer 17.12.2026) */
export const titelLoeschen = (x: Titel) =>
  ausfuehren(() => {
    ausReiheNehmen(x.id);
    return musikquelle.titelLoeschen(x.id);
  }, t("musik.geloescht", { titel: x.titel }));

/** Hinweis vor dem Löschen: welche Dateien in den Papierkorb gehen */
export async function loeschvorschau(x: Titel): Promise<string> {
  const f = await musikquelle.fassungen(x.id);
  return t("musik.loeschenHinweis", { n: f.length, pfade: f.map((d) => d.pfad).join("\n") });
}
