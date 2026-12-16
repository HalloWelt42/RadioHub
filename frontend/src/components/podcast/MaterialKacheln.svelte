<script lang="ts">
  // Zusatzmaterial als Kacheln (RAD-181, Entwurf RAD-181/02): Bilder als Vorschau, PDF und Text mit ihrem Symbol;
  // ein Klick öffnet die Großansicht ab diesem Stück.
  import type { Zusatzstueck } from "../../lib/podcasts";

  let { stuecke, onzeigen }: { stuecke: Zusatzstueck[]; onzeigen: (stueck: Zusatzstueck) => void } = $props();

  const SYMBOL = { pdf: "fa-file-pdf", text: "fa-file-lines" } as const;
</script>

<ul class="rh-material-kacheln">
  {#each stuecke as s (s.id)}
    <li><button type="button" title={s.titel} onclick={() => onzeigen(s)}>
      <span class="flaeche">{#if s.art === "bild"}<img src={s.adresse} alt="" loading="lazy" />{:else}<i class="fa-solid {SYMBOL[s.art]}"></i>{/if}</span>
      <span class="titel">{s.titel}</span>
    </button></li>
  {/each}
</ul>
