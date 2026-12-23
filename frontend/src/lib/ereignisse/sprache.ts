// Zeiteinheiten in der Sprache der App (RAD-198): Mehrzahl und Schreibweise kennt der Browser, eigene Texte dafür braucht es nicht.
import { currentLanguage, t } from "../i18n.svelte.js";

export type Einheit = "day" | "hour" | "minute" | "second";

function teile(n: number, einheit: Einheit): Intl.NumberFormat {
  t("ereignisse.titel");                                    // hängt die Anzeige an den Sprachwechsel
  return new Intl.NumberFormat(currentLanguage(), { style: "unit", unit: einheit, unitDisplay: "long" });
}
/** "8 Tage" */
export const dauer = (n: number, einheit: Einheit) => teile(n, einheit).format(n);
/** nur das Wort: "Tage" */
export const einheit = (n: number, e: Einheit) => teile(n, e).formatToParts(n).filter((p) => p.type === "unit").map((p) => p.value).join("").trim();
/** Datum und Uhrzeit in der Sprache der App */
export const zeitpunkt = (ms: number, lang = false) => { t("ereignisse.titel"); return new Date(ms).toLocaleString(currentLanguage(), { dateStyle: lang ? "full" : "medium", timeStyle: "short" }); };
