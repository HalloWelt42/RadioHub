<script lang="ts">
  // Cover eines Albums aus der Sammlung, ohne Cover eine Scheibe als Platzhalter. `gross`: ein Klick zeigt es groß
  // (CoverGross); nur dort, wo das Cover nicht selbst Taste ist (Kacheln, die zum Album führen).
  import Vorschaubild from "../bausteine/Vorschaubild.svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { albumId = null, bild = true, gross = false }: { albumId?: string | null; bild?: boolean; gross?: boolean } = $props();
  let kaputt = $state(false);
  $effect(() => { void albumId; kaputt = false; });
</script>

{#if albumId && bild && !kaputt && gross}
  <button type="button" class="mu-cover-gross" title={t("musik.coverGross")} aria-label={t("musik.coverGross")}
    onclick={(e) => { e.stopPropagation(); musik.grossbild = albumId; }}><Vorschaubild adresse={musikquelle.albumBild(albumId)} onerror={() => (kaputt = true)} /></button>
{:else if albumId && bild && !kaputt}
  <Vorschaubild adresse={musikquelle.albumBild(albumId)} onerror={() => (kaputt = true)} />
{:else}
  <span class="mu-ohne"><i class="fa-solid fa-compact-disc"></i></span>
{/if}
