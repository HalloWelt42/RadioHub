<script lang="ts">
  // Fenster "Was ist neu" (RAD-199): geht nach einer neuen Version einmal auf, kurz und bündig, und bleibt nach der
  // Bestätigung weg bis zur nächsten; auf Wunsch über die Einstellungen. Nie über Countdown, Partymodus oder der
  // Weckeransicht (`ruhig`), es wartet dann.
  import { t } from "../../lib/i18n.svelte.js";
  import { AUSGABE } from "$ziel/neues";
  import { neues } from "../../lib/neues/stand.svelte";
  import VersionTeil from "./VersionTeil.svelte";

  let { ruhig = false }: { ruhig?: boolean } = $props();
  let fenster = $state<HTMLDialogElement>();
  const zeigen = $derived(!!neues.punkte && !(ruhig && neues.vonSelbst));

  $effect(() => neues.starten(AUSGABE));
  $effect(() => { if (zeigen && fenster && !fenster.open) fenster.showModal(); });
</script>

{#if zeigen}
  <dialog class="rh-hinweise nu-fenster" bind:this={fenster} aria-label={t("neues.wasNeu")} onclose={() => neues.schliessen()} onkeydown={(e) => e.stopPropagation()}>
    <div class="rh-hinweise-blatt">
      <div class="rh-hinweise-kopf"><h2><i class="fa-solid fa-wand-magic-sparkles"></i>{t("neues.wasNeu")}</h2><span class="rh-still">{__APP_FASSUNG__}</span></div>
      <div class="rh-hinweise-text">
        <ul class="nu-punkte">
          {#each neues.punkte ?? [] as p (p.text)}<li><i class="fa-solid {p.symbol}"></i><span>{t(`neues.p_${p.text}`)}</span></li>{/each}
        </ul>
        <VersionTeil />
        <!-- svelte-ignore a11y_autofocus -->
        <button class="knopf primaer nu-ok" type="button" autofocus onclick={() => fenster?.close()}><i class="fa-solid fa-check"></i>{t("neues.ok")}</button>
      </div>
    </div>
  </dialog>
{/if}
