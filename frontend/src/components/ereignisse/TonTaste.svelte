<script lang="ts">
  // Klang der Show an und aus, je Gerät gemerkt (RAD-198)
  import { t } from "../../lib/i18n.svelte.js";
  import { ereignisse } from "../../lib/ereignisse/stand.svelte";
</script>

<button class="rund er-ton" type="button" aria-pressed={ereignisse.ton} aria-label={t("ereignisse.ton")} title={t("ereignisse.ton")} onclick={() => ereignisse.tonSetzen(!ereignisse.ton)}><i class="fa-solid {ereignisse.ton ? "fa-volume-high" : "fa-volume-xmark"}"></i></button>
