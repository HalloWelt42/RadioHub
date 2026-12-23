// Verkleinerte Bilder (RAD-200): eigene Cover und Folgenbilder gibt es auch mit 160, 480 und 960 Punkten Kante. Der Browser
// nimmt die Fassung, die zur gezeigten Größe und zum Bildschirm passt; fremde Adressen bleiben, wie sie sind.

const KANTEN = [160, 480, 960] as const;
export type Bildkante = (typeof KANTEN)[number];
const EIGENE = /\/api\/(musik|podcasts)\/[^?]+\/(bild|image)(\?|$)/;

/** Adresse einer Fassung mit höchstens `kante` Punkten je Seite */
export function bildMitKante(adresse: string, kante: Bildkante): string {
  return EIGENE.test(adresse) ? `${adresse}${adresse.includes("?") ? "&" : "?"}kante=${kante}` : adresse;
}

/** Quellen für ein img; `sizes: auto` nimmt die gezeigte Breite, wo der Browser das kennt, sonst gilt `breite` (CSS-Pixel) */
export function bildquellen(adresse: string, breite = 200): { src: string; srcset?: string; sizes?: string } {
  if (!EIGENE.test(adresse)) return { src: adresse };
  return { src: bildMitKante(adresse, 480), srcset: KANTEN.map((k) => `${bildMitKante(adresse, k)} ${k}w`).join(", "), sizes: `auto, ${breite}px` };
}
