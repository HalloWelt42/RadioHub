<script lang="ts">
  // Kopf einer Seite der Sammlung (RAD-182, Nutzer 18.12.2026: "die Darstellung des Albums vs. der Künstler ist völlig
  // unterschiedlich"): Album und Künstler zeigen denselben Aufbau. Links das Bild (Cover, Künstlerbild oder Collage), so
  // hoch wie der Textblock, mindestens BILD_MIN; rechts Art, Name, Angaben, Hinweise und die Tastenleiste der Seite.
  import type { Snippet } from "svelte";

  let { art, titel, bild, meta, chips, tasten }: {
    /** kleine Zeile über dem Namen ("Album · 2002", "Künstler") */
    art: string;
    titel: string;
    bild: Snippet;
    meta: Snippet;
    chips?: Snippet;
    tasten: Snippet;
  } = $props();

  const BILD_MIN = 150;
  let hoehe = $state(0);
</script>

<div class="mu-seitenkopf" style:--mu-bildkante="{Math.max(BILD_MIN, hoehe)}px">
  <div class="mu-seitenbild">{@render bild()}</div>
  <div bind:clientHeight={hoehe}>
    <span class="art">{art}</span>
    <h2>{titel}</h2>
    <div class="mu-meta">{@render meta()}</div>
    {#if chips}<div class="mu-chips">{@render chips()}</div>{/if}
    <div class="mu-akt mu-seitentasten">{@render tasten()}</div>
  </div>
</div>
