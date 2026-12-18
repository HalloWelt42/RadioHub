<script lang="ts">
  // Spaltenköpfe über Titelzeilen (RAD-182): dasselbe Raster wie TitelZeile, darum fluchten Köpfe und Zeilen auf jeder
  // Seite. `zusatz` beschriftet die Zusatzspalte ("Auch in", "Gehört").
  import { t } from "../../lib/i18n.svelte.js";
  import { spaltenRaster, type Spalten } from "./TitelZeile.svelte";

  let { spalten, zusatz = "" }: { spalten: Spalten; zusatz?: string } = $props();
</script>

<div class="mu-kopfzeile" style:grid-template-columns={spaltenRaster(spalten)}>
  {#if spalten.nr}<span>{t("musik.nr")}</span>{/if}
  {#if spalten.cover}<span></span>{/if}
  <span>{t("musik.titel")}</span>
  {#if spalten.zusatz}<span>{zusatz}</span>{/if}
  {#if spalten.guete}<span>{t("musik.guete")}</span>{/if}
  {#if spalten.laenge}<span>{t("musik.laenge")}</span>{/if}
  <span></span>
</div>
