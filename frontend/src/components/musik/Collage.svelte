<script lang="ts">
  // Bildfläche aus Albumcovern (Künstler ohne eigenes Bild, Listen): vier Cover als 2x2, sonst nur das erste über die
  // ganze Fläche (eines oder zwei in vier Feldern würden gestaucht); ohne Cover das leere Cover.
  import { collageWahl } from "../../lib/musik/quelle";
  import Cover from "./Cover.svelte";

  /** Alben mit Bild, in der gewünschten Reihenfolge */
  let { alben }: { alben: string[] } = $props();
  const wahl = $derived(collageWahl(alben));
</script>

<div class="mu-collage" class:einzeln={wahl.length < 4}>
  {#each wahl.length ? wahl : [null] as id, i (id ?? i)}<Cover albumId={id} />{/each}
</div>
