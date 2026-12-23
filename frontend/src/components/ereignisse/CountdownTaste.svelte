<script lang="ts">
  // Countdown im Kopf (RAD-198): Symbol des Ereignisses und der Rest, am letzten Tag als Uhr; öffnet die große Ansicht.
  // Ohne Ereignis im Vorlauf steht hier nichts.
  import { ereignisname, ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { dauer } from "../../lib/ereignisse/sprache";
  import { stellen, uhr } from "../../lib/ereignisse/rechnen";

  const c = $derived(ereignisse.countdown);
  const tage = $derived(c ? stellen(c.rest).tage : 0);
  const rest = $derived(!c ? "" : tage ? dauer(tage, "day") : uhr(c.rest));
  const hilfe = $derived(c ? `${ereignisname(c.ereignis)}: ${rest}` : "");
</script>

{#if c}
  <button class="rund er-taste" class:uhr={!tage} type="button" title={hilfe} aria-label={hilfe} onclick={() => (ereignisse.offen = true)}>
    <i class="fa-solid {c.ereignis.symbol}"></i><span class="er-rest">{rest}</span>{#if tage}<span class="rh-geraete-zahl er-kurz">{tage}</span>{/if}</button>
{/if}
