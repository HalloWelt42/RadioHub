<script lang="ts" module>
  // Eine Titelzeile für alle Seiten der Musik (RAD-182, Nutzer 18.12.2026: die Zeilen beim Abspielen waren je Seite
  // andere, "redundanter Code"): Album, Künstler, Listen, Suche und Ähnliches zeichnen dieselbe Zeile mit derselben
  // Markierung des laufenden Titels. Welche Spalten eine Seite zeigt, sagt `Spalten`; `spaltenRaster` gibt das Raster
  // für Zeile und Kopfzeile, damit beide fluchten.
  export interface Spalten {
    nr?: boolean;
    cover?: boolean;
    /** Breite der Zusatzspalte hinter dem Titel ("Auch in", Beliebtheit), leer: keine */
    zusatz?: string;
    guete?: boolean;
    laenge?: boolean;
    /** Tasten der Zeile: drei (Abspielen, Favorit, Menü), in einer eigenen Liste vier (dazu das X) */
    tasten?: 3 | 4;
  }

  export function spaltenRaster(s: Spalten): string {
    return [s.nr && "26px", s.cover && "40px", "minmax(0, 1fr)", s.zusatz, s.guete && "100px", s.laenge && "52px",
      `calc(${s.tasten ?? 3} * var(--knopf-hoehe) + ${((s.tasten ?? 3) - 1) * 6}px)`].filter(Boolean).join(" ");
  }
</script>

<script lang="ts">
  import type { Snippet } from "svelte";
  import type { HTMLAttributes } from "svelte/elements";
  import { zeit, type Titel } from "../../lib/musik/quelle";
  import { laufenderTitel } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import Guete from "./Guete.svelte";
  import TitelTasten from "./TitelTasten.svelte";

  let { titel: x, spalten, nr = "", unterzeile, zusatz, klasse = "", onspielen, onentfernen, ...rest }: {
    titel: Titel;
    spalten: Spalten;
    nr?: string | number;
    /** zweite Zeile unter dem Titel (Künstler, Gäste, Favorit) */
    unterzeile?: Snippet;
    /** Inhalt der Zusatzspalte */
    zusatz?: Snippet;
    /** weitere Klassen der Zeile (etwa die Marke beim Umsortieren) */
    klasse?: string;
    onspielen: () => void;
    onentfernen?: () => void;
  } & HTMLAttributes<HTMLDivElement> = $props();
</script>

<div class="mu-zeile {klasse}" class:spielt={laufenderTitel() === x.id} class:wird-gezogen={musik.gezogen?.id === x.id}
     style:grid-template-columns={spaltenRaster(spalten)} use:titelZiehen={x} {...rest}>
  {#if spalten.nr}<span class="nr">{nr}</span>{/if}
  {#if spalten.cover}<span class="mu-cover"><Cover albumId={x.album_id} gross /></span>{/if}
  <span class="titel"><b>{x.titel}</b>{#if unterzeile}<small>{@render unterzeile()}</small>{/if}</span>
  {#if spalten.zusatz}<span class="zusatz">{@render zusatz?.()}</span>{/if}
  {#if spalten.guete}<Guete beste={x.beste} />{/if}
  {#if spalten.laenge}<span class="laenge">{zeit(x.dauer_s)}</span>{/if}
  <TitelTasten titel={x} {onspielen} {onentfernen} />
</div>
