// Verkleinerte Bilder (RAD-200): eigene Cover und Folgenbilder gibt es auch mit 160, 480 und 960 Punkten Kante. Der Browser
// nimmt die Fassung, die zur gezeigten Größe und zum Bildschirm passt; fremde Adressen bleiben, wie sie sind.

const KANTEN = [160, 480, 960] as const;
export type Bildkante = (typeof KANTEN)[number];
const EIGENE = /\/api\/(musik|podcasts)\/[^?]+\/(bild|image)(\?|$)/;

/** Adresse einer Fassung mit höchstens `kante` Punkten je Seite */
export function bildMitKante(adresse: string, kante: Bildkante): string {
  return EIGENE.test(adresse) ? `${adresse}${adresse.includes("?") ? "&" : "?"}kante=${kante}` : adresse;
}

/** Quellen für ein img, das `breite` CSS-Pixel breit gezeigt wird. Nie `sizes: auto`: damit gibt der Browser dem Bild eine
 *  feste Eigenhöhe von 150 Punkten, und kleine Kacheln zeigen nur noch den leeren Rand (Nutzer 23.12.2026) */
export function bildquellen(adresse: string, breite = 200): { src: string; srcset?: string; sizes?: string } {
  if (!EIGENE.test(adresse)) return { src: adresse };
  return { src: bildMitKante(adresse, 480), srcset: KANTEN.map((k) => `${bildMitKante(adresse, k)} ${k}w`).join(", "), sizes: `${breite}px` };
}

/** Svelte-Aktion: nimmt statt der Vorgabe die Breite des Rahmens, in dem das Bild steckt */
export function rahmenbreite(bild: HTMLImageElement) {
  const breite = bild.parentElement?.clientWidth ?? 0;
  if (breite > 0 && bild.srcset) bild.sizes = `${breite}px`;
}
