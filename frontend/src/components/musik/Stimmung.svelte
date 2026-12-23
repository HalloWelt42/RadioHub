<script lang="ts">
  // Stimmung hinter Künstler- und Albumseite (Nutzer 18.12.2026: "vom cover geprägt ... stark weich", "ansonsten mit
  // farben arbeiten"): das Bild der Seite stark weichgezeichnet und leicht durchscheinend über den ganzen Bereich; ohne
  // Bild zwei Farbflächen, deren Ton aus dem Namen folgt (derselbe Name, dieselbe Farbe).
  import { bildMitKante } from "../../lib/vorschaubild";
  import { musik } from "../../lib/musik/zustand.svelte";

  function ton(name: string): number {
    let h = 0;
    for (const z of name) h = (h * 31 + z.codePointAt(0)!) % 360;
    return h;
  }
  const s = $derived(musik.stimmung);
</script>

{#if s}
  <div class="mu-stimmung" aria-hidden="true">
    {#if s.bild}
      {#key s.bild}<div class="bild" style:background-image="url({JSON.stringify(bildMitKante(s.bild, 480))})"></div>{/key}
    {:else}
      <div class="farbe" style:--ton={ton(s.name)}></div>
    {/if}
  </div>
{/if}
