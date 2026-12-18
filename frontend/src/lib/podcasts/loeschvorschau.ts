// Folgen vor dem Löschen einer gespeicherten Folge (RAD-26): jede Datei, die mit ihr in den Papierkorb kommt (die Folge,
// vertonte Fassungen, Transkripte), mit Größe. Die Halten-Taste zeigt sie in ihrer Erklärung.
import { t } from "../i18n.svelte.js";
import { megabyte } from "./anzeige";
import { podcastquelle, type Folge } from "./index";

export async function loeschvorschau(folge: Folge): Promise<string> {
  const dateien = await podcastquelle.dateien(folge.id);
  const groesse = dateien.reduce((summe, d) => summe + d.groesse, 0);
  return dateien.length > 1
    ? t("podcastAnsicht.loeschenMehrere", { n: dateien.length, mb: megabyte(groesse), pfade: dateien.map((d) => d.pfad).join("\n") })
    : t("podcastAnsicht.loeschenHinweis", { pfad: dateien[0]?.pfad || folge.ablagePfad || folge.titel, mb: megabyte(groesse || folge.groesse) });
}
