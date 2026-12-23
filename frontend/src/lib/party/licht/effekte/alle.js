// Die Maler der Lichtbühne nach Kennung; Modus, Symbol und Reihenfolge stehen in ../../verzeichnis.ts.
import { kreuzlicht, lauflicht, laserfaecher, spiegelkugel } from "./licht.js";
import { spektrum, rabbithole, strudel, lasertunnel } from "./klangraum.js";
import { funken } from "./funken.js";
import { lagerfeuer } from "./lagerfeuer.js";
import { polarlicht, sternenhimmel, wasserlicht } from "./natur.js";
import { lavalampen, cover, farbnebel } from "./wohnraum.js";

export const MALER = { kreuzlicht, lauflicht, laserfaecher, spiegelkugel, spektrum, farbnebel, cover, funken, kaninchenbau: rabbithole, strudel, lasertunnel,
  lagerfeuer, lavalampen, polarlicht, wasserlicht, sternenhimmel };
