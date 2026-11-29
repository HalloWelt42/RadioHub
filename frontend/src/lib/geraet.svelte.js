/**
 * Welche Oberfläche gilt: eigene Telefonansicht unter 900 Pixeln Breite (die Rechneransicht braucht gemessen gut
 * 830), bei niedriger Höhe (Telefon quer) oder bei Fingerbedienung bis 1100 Pixel; quer und niedrig ist die
 * Weckeransicht. Die Rechneransicht bleibt sonst.
 *
 * Ein Telefon erkennt man an der kurzen Seite unter 600 Pixeln mit Fingerbedienung (die Grenze, ab der Android von
 * einem Tablet spricht). Quer liegt sie in der Höhe: übliche Telefone haben dort 320 bis 450 Pixel, mit kleiner
 * Anzeigegröße oder verkleinerter Seite aber auch über 500 (RAD-168). Ohne Fingerbedienung (Rechnerfenster) gilt
 * weiter 500 Pixel Höhe.
 */

const KURZ = '(pointer: coarse) and (max-height: 599px)';
const TELEFON = `(max-width: 899px), (max-height: 500px), (pointer: coarse) and (max-width: 1100px), ${KURZ}`;
const QUER = `(orientation: landscape) and (max-height: 500px), (orientation: landscape) and ${KURZ}`;

export const geraet = $state({ telefon: false, quer: false });

function binden(abfrage, feld) {
  const m = window.matchMedia(abfrage);
  geraet[feld] = m.matches;
  m.addEventListener('change', (e) => { geraet[feld] = e.matches; });
}

if (typeof window !== 'undefined' && window.matchMedia) {
  binden(TELEFON, 'telefon');
  binden(QUER, 'quer');
}
