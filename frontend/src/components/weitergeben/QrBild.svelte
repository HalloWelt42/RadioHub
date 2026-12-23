<script lang="ts">
  // QR-Code als Bild (RAD-206): immer dunkel auf weiß mit vollem Rand, auch im dunklen Modus; umgekehrt lesen ihn viele
  // Kameras nicht. Ein Pfad aus Rechtecken, gestochen scharf in jeder Größe.
  import { encode } from "uqr";

  let { text, name }: { text: string; name: string } = $props();

  const RAND = 4;   // Ruhezone nach Norm, in Modulen
  const code = $derived(encode(text, { ecc: "M", border: RAND }));
  const pfad = $derived(code.data.flatMap((zeile, y) => zeile.map((an, x) => (an ? `M${x} ${y}h1v1h-1z` : ""))).join(""));
</script>

<svg class="rh-qr" viewBox="0 0 {code.size} {code.size}" role="img" aria-label={name} shape-rendering="crispEdges">
  <rect width="100%" height="100%" fill="#fff" /><path d={pfad} fill="#000" />
</svg>
