// Lichtbühne des Partymodus (RAD-182): führt Kern, Klangbild und Effekte zusammen und malt, was die Regie sagt.
import { Kern } from "./kern.js";
import { Klangbild } from "./klangbild.js";
import { MALER } from "./effekte/alle.js";
import { EFFEKTE } from "../verzeichnis";

const PIXEL_START = 2.8e6;                                  // Rechenfläche beim Start; mehr nur, wenn die Karte Luft hat
const MS_VIEL = 14, MS_WENIG = 8.5, BILD_LANG = 1 / 42;
const MASS_MIN = .35;
const linear = (v) => { const x = v / 255; return x <= .04045 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); };

/**
 * @param {HTMLCanvasElement} leinwand
 * @param {import("../regie").Regie} regie
 * @param {import("../klangabgriff").Klangquelle} quelle
 * @param {import("../buehne").BuehnenRahmen} rahmen
 * @returns {Promise<import("../buehne").Zeichner | null>} null, wenn der Browser keine passende Grafikkarte bietet
 */
export async function lichtbuehne(leinwand, regie, quelle, rahmen) {
  const kern = await Kern.neu(leinwand);
  if (!kern) return null;
  const klang = new Klangbild(), gebaut = new Map(), zustaende = new Map();
  let farben = regie.farben().map((f) => f.map(linear)), jetzt = -1, bereit = -1, gewuenscht = -1, blende = 0, coverStand = -1, zeit = 0, wartet = 0, bildzeit = 1 / 60, ende = false;

  kern.g.lost.then(() => { if (!ende) rahmen.beiVerlust(); });

  /* Effekte entstehen beim ersten Gebrauch; bis der neue fertig ist, läuft der alte weiter */
  function bauen(nr) {
    const { id } = EFFEKTE[nr];
    if (!gebaut.has(id)) gebaut.set(id, MALER[id].bauen(kern));
    return gebaut.get(id);
  }
  function wechseln(nr) {
    gewuenscht = nr;
    bauen(nr).then((zustand) => { zustaende.set(EFFEKTE[nr].id, zustand); if (gewuenscht === nr) bereit = nr; },
      (fehler) => { if (ende) return; gebaut.delete(EFFEKTE[nr].id); rahmen.beiFehler(EFFEKTE[nr].id, fehler); });
  }

  function flaeche() { const d = Math.min(devicePixelRatio || 1, 2); return [(leinwand.clientWidth || innerWidth) * d, (leinwand.clientHeight || innerHeight) * d]; }

  /* Die Auflösung folgt der gemessenen Rechenzeit der Grafikkarte, damit es überall flüssig bleibt. Kann der Browser
     sie nicht messen, zählt der Abstand der Bilder; dann wird nur verkleinert, nie auf Verdacht vergrößert */
  function nachregeln(dt) {
    bildzeit += (dt - bildzeit) * .05; wartet += dt;
    if (wartet < .6) return;
    wartet = 0;
    const ms = kern.gpuMs, alt = kern.massstab;
    if (ms ? ms > MS_VIEL : bildzeit > BILD_LANG) kern.massstab = Math.max(MASS_MIN, alt * .88);
    else if (ms && ms < MS_WENIG && alt < 1) kern.massstab = Math.min(1, alt * 1.06);
  }

  const [b, h] = flaeche();
  kern.massstab = Math.max(MASS_MIN, Math.min(1, Math.sqrt(PIXEL_START / (b * h))));

  return {
    art: "licht",
    groesse() { kern.groesse(...flaeche()); },
    zeichnen(t, dt) {
      zeit += dt;
      if (regie.wahl.effekt !== gewuenscht) wechseln(regie.wahl.effekt);
      if (coverStand !== regie.coverStand) { coverStand = regie.coverStand; kern.coverLaden(regie.cover); }
      if (bereit !== jetzt) { blende = Math.max(0, blende - dt * 4); if (blende <= 0 || jetzt < 0) { jetzt = bereit; kern.frisch = true; } } else blende = Math.min(1, blende + dt * 2.5);
      klang.schritt(quelle, regie.ohr, dt);
      if (jetzt < 0) return;
      const ziel = regie.farben(), k = 1 - Math.exp(-dt * 2.5);
      farben = farben.map((f, i) => f.map((v, j) => v + (linear(ziel[i][j]) - v) * k));
      nachregeln(dt);
      this.groesse();
      kern.blende = blende * regie.staerke; kern.titelStand = rahmen.stelle();
      kern.blitz = regie.blitz > .01 ? [...regie.farbe(0).map((v) => v / 255), regie.blitz * regie.staerke] : [0, 0, 0, 0];
      const { id } = EFFEKTE[jetzt];
      kern.bild(MALER[id], zustaende.get(id), klang, farben, zeit, dt);
    },
    frei() { ende = true; kern.frei(); },
  };
}
