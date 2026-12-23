<script lang="ts">
  // Bild in einer Liste oder Kachel, in passender Größe geladen (RAD-200); das Original nur, wo es groß gezeigt wird
  import { bildquellen } from "../../lib/vorschaubild";

  let { adresse, alt = "", onerror, onload }: { adresse: string; alt?: string; onerror?: (e: Event) => void; onload?: (e: Event) => void } = $props();
</script>

<img {alt} loading="lazy" {...bildquellen(adresse)} {onerror} {onload} />
