<script lang="ts">
  // Ladeanzeige der Silvestershow (RAD-201): ein Ring aus Leuchtstrichen füllt sich mit dem Fortschritt, dahinter läuft
  // ein Licht um, damit auch bei stockendem Netz etwas in Bewegung ist.
  import { t } from "../../lib/i18n.svelte.js";

  let { anteil }: { anteil: number } = $props();
  const STRICHE = 36;
  const prozent = $derived(Math.round(anteil * 100));
</script>

<div class="er-laden" role="progressbar" aria-label={t("ereignisse.laedt")} aria-valuemin="0" aria-valuemax="100" aria-valuenow={prozent}>
  <div class="er-laden-ring">
    {#each { length: STRICHE } as _, i (i)}
      <i class:an={i < anteil * STRICHE} style:--w="{(i / STRICHE) * 360}deg" style:--n={i / STRICHE}></i>
    {/each}
    <b>{prozent}<small>%</small></b>
  </div>
  <p>{t("ereignisse.laedt")}</p>
</div>
