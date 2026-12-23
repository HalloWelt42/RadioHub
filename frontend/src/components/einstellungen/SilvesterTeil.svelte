<script lang="ts">
  // Darstellung > Silvester & Ereignisse (RAD-198): die Feier jederzeit ansehen, mit den Schaltern darüber. Je Ereignis
  // steht dieselbe Vorschau unter Allgemein > Ereignisse.
  import { t } from "../../lib/i18n.svelte.js";
  import { ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { SILVESTER } from "../../lib/ereignisse/rechnen";

  const silvester = $derived(ereignisse.liste.find((e) => e.id === SILVESTER));
</script>

{#if silvester}
  <button class="knopf er-neu" type="button" onclick={() => ereignisse.vorschauZeigen($state.snapshot(silvester))}><i class="fa-solid fa-play"></i>{t("ereignisse.vorschau")}</button>
{/if}
