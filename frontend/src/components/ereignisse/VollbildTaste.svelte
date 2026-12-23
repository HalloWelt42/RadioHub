<script lang="ts">
  // Vollbild an und aus; fehlt, wo der Browser keines kann (RAD-198)
  import { t } from "../../lib/i18n.svelte.js";
  import { vollbild } from "../../lib/vollbild.svelte";
</script>

{#if vollbild.moeglich}
  <button class="rund er-voll" type="button" aria-pressed={vollbild.an} aria-label={t("ereignisse.vollbild")} title={t("ereignisse.vollbild")} onclick={() => vollbild.umschalten()}><i class="fa-solid {vollbild.an ? "fa-compress" : "fa-expand"}"></i></button>
{/if}
