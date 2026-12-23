<script lang="ts">
  // Darstellung > Silvester & Ereignisse (RAD-198): die Feier jederzeit ansehen, mit den Schaltern darüber, und gleich
  // daneben, wie lange sie geht: kurz (eine Minute) oder lang mit 5 bis 90 Minuten. Je Ereignis steht dieselbe Vorschau
  // unter Allgemein > Ereignisse.
  import { Auswahl } from "appkern-oberflaeche";
  import { t } from "../../lib/i18n.svelte.js";
  import { ereignisse, LANGE_SHOW } from "../../lib/ereignisse/stand.svelte";
  import { dauer } from "../../lib/ereignisse/sprache";
  import { SILVESTER } from "../../lib/ereignisse/rechnen";
  import Schalter from "../bausteine/Schalter.svelte";

  const silvester = $derived(ereignisse.liste.find((e) => e.id === SILVESTER));
  const optionen = $derived(Array.from({ length: (LANGE_SHOW.max - LANGE_SHOW.min) / LANGE_SHOW.schritt + 1 }, (_, i) => LANGE_SHOW.min + i * LANGE_SHOW.schritt)
    .map((n) => ({ wert: String(n), titel: dauer(n, "minute") })));
</script>

{#if silvester}
  <div class="er-ansehen">
    <button class="knopf er-neu" type="button" onclick={() => ereignisse.vorschauZeigen($state.snapshot(silvester))}><i class="fa-solid fa-play"></i>{t("ereignisse.vorschau")}</button>
    <Schalter an={ereignisse.lang} symbol="fa-clock" text={t("ereignisse.lang")} onwechsel={(an) => ereignisse.langSetzen(an)} />
    {#if ereignisse.lang}<Auswahl wert={String(ereignisse.minuten)} {optionen} titel={t("ereignisse.lang")} onwahl={(w: string) => ereignisse.minutenSetzen(Number(w))} />{/if}
  </div>
{/if}
