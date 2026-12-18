<script lang="ts">
  // Cover groß (Nutzer 18.12.2026: "klick aufs cover sollte das in groß anzeigen"): über der Seite auf abgedunkeltem
  // Grund, so groß wie das Fenster erlaubt; Klick, Escape oder X schließt.
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  const zu = () => (musik.grossbild = null);
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") zu(); }} />
{#if musik.grossbild}
  <div class="mu-grossbild" role="dialog" aria-modal="true" aria-label={t("musik.coverGross")}>
    <button class="mu-grossbild-grund" type="button" aria-label={t("common.schliessen")} onclick={zu}></button>
    <img src={musikquelle.albumBild(musik.grossbild)} alt="" />
    <button class="rund mu-grossbild-zu" type="button" aria-label={t("common.schliessen")} title={t("common.schliessen")} onclick={zu}><i class="fa-solid fa-xmark"></i></button>
  </div>
{/if}
