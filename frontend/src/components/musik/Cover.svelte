<script lang="ts">
  // Cover eines Albums aus der Sammlung, ohne Cover eine Scheibe als Platzhalter
  import { musikquelle } from "../../lib/musik/quelle";

  let { albumId = null, bild = true }: { albumId?: string | null; bild?: boolean } = $props();
  let kaputt = $state(false);
  $effect(() => { void albumId; kaputt = false; });
</script>

{#if albumId && bild && !kaputt}
  <img alt="" loading="lazy" src={musikquelle.albumBild(albumId)} onerror={() => (kaputt = true)} />
{:else}
  <span class="mu-ohne"><i class="fa-solid fa-compact-disc"></i></span>
{/if}
