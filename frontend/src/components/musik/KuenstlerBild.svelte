<script lang="ts">
  // Bild eines Künstlers (RAD-182): das eigene Künstlerbild, sonst das Cover seines neuesten Albums, sonst der Anfangsbuchstabe
  import { musikquelle, type Kuenstler } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Vorschaubild from "../bausteine/Vorschaubild.svelte";
  import Cover from "./Cover.svelte";

  let { kuenstler }: { kuenstler: Pick<Kuenstler, "id" | "name" | "bild" | "bild_album_id"> } = $props();
  let kaputt = $state(false);
  $effect(() => { void kuenstler.id; kaputt = false; });
</script>

{#if kuenstler.bild && !kaputt}
  <Vorschaubild adresse={musikquelle.kuenstlerBild(kuenstler.id, String(musik.bilder))} onerror={() => (kaputt = true)} />
{:else if kuenstler.bild_album_id}
  <Cover albumId={kuenstler.bild_album_id} />
{:else}
  <span class="mu-ohne" style="font-size:1em">{kuenstler.name[0]}</span>
{/if}
