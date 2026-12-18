// Liedtext abgleichen (RAD-182): reine Rechnung zur Abgleich-Ansicht, ohne Oberfläche und Wiedergabe.
// Der Versatz der ganzen Spur wird beim Speichern in die Zeiten eingerechnet; was gespeichert ist, stimmt also ohne
// weitere Angabe (anders als in TubeVault, dort ging er beim Speichern verloren).

/** eine Zeile in Arbeit: Beginn in Sekunden (ohne Versatz) oder ohne Zeit */
export interface Arbeitszeile { ab: number | null; text: string }

/** Schritt der Tasten früher und später */
export const SCHRITT_S = 0.1;
/** so viel später als gesungen tippt man beim Mitklopfen; wird abgezogen */
export const REAKTION_S = 0.15;

/** Zeit als mm:ss.cc, wie in LRC */
export function zeitText(s: number): string {
  const hundertstel = Math.max(0, Math.round(s * 100));
  const min = Math.floor(hundertstel / 6000);
  const rest = hundertstel - min * 6000;
  return `${String(min).padStart(2, "0")}:${String(Math.floor(rest / 100)).padStart(2, "0")}.${String(rest % 100).padStart(2, "0")}`;
}

/** ohne Zeitangabe bekommt eine Zeile hinter der letzten so viel Abstand, wenn sich keiner aus dem Text ergibt */
const ABSTAND_S = 3;

/** Zeilen ohne Zeit bekommen eine zwischen ihren Nachbarn (gleichmäßig verteilt); vor der ersten zwischen 0 und ihr,
 *  hinter der letzten im mittleren Abstand der übrigen. Ohne jede Zeit bleibt alles ohne. */
export function zeitenVerteilen(zeilen: Arbeitszeile[]): Arbeitszeile[] {
  const mit = zeilen.flatMap((z, i) => (z.ab === null ? [] : [i]));
  if (!mit.length) return zeilen.map((z) => ({ ...z }));
  const erste = mit[0], letzte = mit[mit.length - 1];
  const spanne = zeilen[letzte].ab! - zeilen[erste].ab!;
  const abstand = mit.length > 1 && spanne > 0 ? spanne / (letzte - erste) : ABSTAND_S;
  const rund = (s: number) => Math.round(s * 100) / 100;
  return zeilen.map((z, i) => {
    if (z.ab !== null) return { ...z };
    if (i < erste) return { ...z, ab: rund((zeilen[erste].ab! * (i + 1)) / (erste + 1)) };
    if (i > letzte) return { ...z, ab: rund(zeilen[letzte].ab! + abstand * (i - letzte)) };
    const vor = mit.filter((n) => n < i).pop()!, nach = mit.find((n) => n > i)!;
    return { ...z, ab: rund(zeilen[vor].ab! + ((zeilen[nach].ab! - zeilen[vor].ab!) * (i - vor)) / (nach - vor)) };
  });
}

/** LRC mit eingerechnetem Versatz. Sobald eine Zeile eine Zeit hat, bekommen alle eine (zeitenVerteilen), damit beim
 *  Einlesen keine verloren geht, und sie stehen in zeitlicher Folge; ganz ohne Zeiten bleibt es reiner Text. */
export function abgleichAlsLrc(zeilen: Arbeitszeile[], versatz: number): string {
  const fertig = zeitenVerteilen(zeilen).map((z) => ({ ab: z.ab === null ? null : Math.max(0, z.ab + versatz), text: z.text.trim() }));
  if (fertig.every((z) => z.ab !== null)) fertig.sort((a, b) => a.ab! - b.ab!);
  return fertig.map((z) => (z.ab === null ? "" : `[${zeitText(z.ab)}]`) + z.text).join("\n");
}
