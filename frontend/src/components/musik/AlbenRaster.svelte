<script lang="ts">
  // Alben eines Künstlers als Raster (RAD-182): auf der Künstlerseite neben den Titeln, in enger Ansicht als Reiter der
  // rechten Spalte. Ein Klick öffnet das Album, Ziehen legt alle seine Titel auf eine Liste.
  import { actions } from "../../lib/store.svelte.js";
  import type { Album } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { albumZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";

  let { alben }: { alben: Album[] } = $props();
</script>

<div class="mu-alben">
  {#each alben as a (a.id)}
    <button type="button" class="mu-album" class:wird-gezogen={musik.gezogenesAlbum?.id === a.id} use:albumZiehen={a} onclick={() => actions.navigateTo(`/musik/album/${a.id}`)}>
      <div class="mu-cover"><Cover albumId={a.id} bild={a.bild} /></div><b title={a.titel}>{a.titel}</b>
      <small><span>{a.jahr ?? ""}</span><span>{a.titelzahl}</span></small></button>
  {/each}
</div>
