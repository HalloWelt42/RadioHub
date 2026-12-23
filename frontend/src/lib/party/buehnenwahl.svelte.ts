// Welche Bühne der Partymodus nutzt (RAD-182), je Gerät: die neue auf der Grafikkarte oder die klassische mit den
// bisherigen Effekten. Geändert wird sie in den Einstellungen unter Darstellung, gelesen beim Öffnen des Partymodus.

export type Buehnenwahl = "neu" | "klassisch";
export const BUEHNEN: readonly Buehnenwahl[] = ["neu", "klassisch"];

const SCHLUESSEL = "radiohub_party_buehne";
const gemerkt = (): Buehnenwahl => (typeof localStorage !== "undefined" && localStorage.getItem(SCHLUESSEL) === "klassisch" ? "klassisch" : "neu");

/** ohne WebGPU bleibt nur die klassische Bühne */
export const neueBuehneMoeglich = (): boolean => typeof navigator !== "undefined" && "gpu" in navigator;

export const buehnenwahl = $state({ wert: gemerkt() });

export function buehneSetzen(wert: Buehnenwahl): void {
  buehnenwahl.wert = wert;
  localStorage.setItem(SCHLUESSEL, wert);
}
