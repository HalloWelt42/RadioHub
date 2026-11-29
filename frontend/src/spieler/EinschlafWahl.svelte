<script lang="ts">
  // Wahl des Einschlaf-Timers (RAD-157), der zweite Tipp auf die Taste mit der Stoppuhr: Rest, verlängern, eine andere Zeit, bis zum Ende
  // der Folge (nur bei Folgen und Aufnahmen) und aus. Am Rechner über der Taste, am Telefon als Blatt von unten. Klick
  // daneben oder Escape schließt.
  import { t } from "../lib/i18n.svelte.js";
  import { actions, appState } from "../lib/store.svelte.js";
  import { aus, bisFolgenende, EINSCHLAF_MINUTEN, lauf, mitFolgenende, plan, restUhr, starten, verlaengern, VERLAENGERN_MIN } from "../lib/einschlafen.svelte";

  let { blatt = false }: {
    /** als Blatt von unten (Telefon) statt über der Taste */
    blatt?: boolean;
  } = $props();

  /** Ende einer Aufnahme oder einer Folge */
  const aufnahme = $derived(appState.playerMode === "recording");
  let wurzel = $state<HTMLElement>();
  function draussen(e: PointerEvent) {
    const ziel = e.target as HTMLElement;
    if (wurzel && !wurzel.contains(ziel) && !ziel.closest(".rh-schlaftimer")) lauf.wahlOffen = false;
  }
</script>

<svelte:window onpointerdown={draussen} onkeydown={(e) => { if (e.key === "Escape") lauf.wahlOffen = false; }} />

<div class="rh-einschlaf-wahl" class:blatt bind:this={wurzel} role="dialog" aria-label={t("einschlafen.titel")}>
  <p class="rh-einschlaf-rest"><i class="fa-solid fa-stopwatch"></i>
    {t(lauf.folgenende ? (aufnahme ? "einschlafen.restAufnahme" : "einschlafen.restFolge") : "einschlafen.rest", { zeit: restUhr() })}</p>
  <button class="knopf" type="button" onclick={verlaengern}><i class="fa-solid fa-plus"></i>{t("einschlafen.verlaengern", { n: VERLAENGERN_MIN })}</button>
  <div class="rh-einschlaf-zeiten" role="group" aria-label={t("einschlafen.andereZeit")}>
    {#each EINSCHLAF_MINUTEN as n (n)}
      <button class="knopf" class:primaer={n === plan.minuten} type="button" title={n === plan.minuten ? t("einschlafen.vorgewaehlt") : undefined}
              onclick={() => starten(n)}>{t("einschlafen.minuten", { n })}</button>
    {/each}
  </div>
  {#if mitFolgenende()}
    <button class="knopf" class:aktiv={lauf.folgenende} type="button" onclick={bisFolgenende}><i class="fa-solid fa-flag-checkered"></i>{t(aufnahme ? "einschlafen.aufnahmeende" : "einschlafen.folgenende")}</button>
  {/if}
  <button class="knopf" type="button" onclick={aus}><i class="fa-solid fa-power-off"></i>{t("einschlafen.aus")}</button>
  {#if !blatt}
    <!-- am Rechner gleich zu den Einstellungen des Timers (vorgewählte Zeit, Leiserwerden, von selbst) -->
    <button class="knopf rh-einschlaf-einst" type="button" onclick={() => { lauf.wahlOffen = false; actions.navigateTo("/einstellungen/wecker/einschlafen"); }}>
      <i class="fa-solid fa-gear"></i>{t("einschlafen.einstellungen")}</button>
  {/if}
</div>
