<script lang="ts">
  // Kennzahlen als Text (RAD-182, Entwurf 03 der Einstellungen): Zahl groß in der Farbe ihrer Bedeutung, darunter das Etikett.
  // Ersetzt die Ziffernanzeigen mit Schrauben, die der Nutzer als übertrieben ohne Mehrwert bemängelt hat.
  export type Farbe = "text" | "gruen" | "bernstein" | "rot";
  export interface Kennzahl { wert: string; etikett: string; farbe?: Farbe }

  let { zahlen }: { zahlen: Kennzahl[] } = $props();
</script>

<dl class="rh-kennzahlen">
  {#each zahlen as z (z.etikett)}
    <div><dt>{z.etikett}</dt><dd class={z.farbe ?? "text"}>{z.wert}</dd></div>
  {/each}
</dl>
