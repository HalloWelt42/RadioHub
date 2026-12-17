<script lang="ts">
  // Güte der besten Fassung mit LED: grün verlustfrei, bernstein ab 256 kbit, darunter grau (Rot hieße Fehler)
  import { t } from "../../lib/i18n.svelte.js";
  import { guetenArt } from "../../lib/musik/quelle";

  let { beste }: { beste: string | null } = $props();
  const art = $derived(guetenArt(beste));
</script>

{#if beste}<span class="mu-qual {art}" title={t(art === "flac" ? "musik.verlustfrei" : "musik.verlustbehaftet")}>{beste}</span>{/if}
