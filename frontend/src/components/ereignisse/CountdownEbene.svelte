<script lang="ts">
  // Große Ansicht des Countdowns (RAD-198): das Bild (Countdownbild) über der ganzen App, mit Ton, Vollbild und Schließen. Von Hand
  // geöffnet über den Kopf; fünf Minuten vorher öffnet sie sich von selbst, egal was gerade offen ist. In der Weckeransicht
  // (`nurSilvester`) tut sie das nur an Silvester, damit niemand von einem eigenen Ereignis wach wird. Escape, X oder ein
  // Klick schließt; in der letzten Minute kommt sie dann noch einmal.
  import { untrack } from "svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { ereignisname, ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { appState } from "../../lib/store.svelte.js";
  import { EINBLENDEN_MS, SILVESTER } from "../../lib/ereignisse/rechnen";
  import { countdownOffen } from "../../lib/telefon/wachHalten.svelte.js";
  import { vollbild } from "../../lib/vollbild.svelte";
  import Countdownbild from "./Countdownbild.svelte";
  import Ladebild from "./Ladebild.svelte";
  import TonTaste from "./TonTaste.svelte";
  import VollbildTaste from "./VollbildTaste.svelte";

  let { nurSilvester = false }: { nurSilvester?: boolean } = $props();

  const c = $derived(ereignisse.countdown);
  const laedt = $derived(ereignisse.laedt);
  const zeigen = $derived(laedt !== null || !!c && (ereignisse.offen || (ereignisse.draengt && (!nurSilvester || c.ereignis.id === SILVESTER))));
  // von selbst geöffnet knallt es nur, wenn ohnehin gerade etwas zu hören ist
  const tonAn = $derived(ereignisse.ton && (ereignisse.offen || ereignisse.inVorschau || appState.isPlaying));
  let mitShow = $state(false);

  $effect(() => ereignisse.starten());
  // Endspurt und Show laufen ohne Berührung weiter: der Bildschirm bleibt an
  const wach = $derived(zeigen && !!c && c.rest <= EINBLENDEN_MS);
  $effect(() => countdownOffen(wach));
  // im Vollbild geöffnet (Partymodus) bleibt es beim Schließen dabei, hier eingeschaltet endet es mit der Ansicht
  $effect(() => {
    if (!zeigen) return;
    const vorher = untrack(() => vollbild.an);
    return () => { if (!vorher) void vollbild.setzen(false); };
  });
  // ein offenes Hinweisfenster läge sonst darüber (Fenster des Browsers stehen immer zuoberst)
  $effect(() => { if (zeigen) document.querySelectorAll<HTMLDialogElement>("dialog:modal").forEach((d) => d.close()); });
  // ist nichts mehr zu zählen, bleibt die Ansicht nicht offen vorgemerkt
  $effect(() => { if (!c) ereignisse.offen = false; });

  function taste(e: KeyboardEvent) {
    if (!zeigen || e.key !== "Escape") return;
    e.stopImmediatePropagation();                     // schließt nur diese Ebene, nicht auch den Partymodus darunter
    ereignisse.schliessen();
  }
</script>

<svelte:window onkeydowncapture={taste} />
{#if zeigen}
  <!-- immer dunkel: dahinter liegt der Nachthimmel -->
  <div class="er-ebene" data-theme="dunkel" class:feiern={!!c && c.rest <= 0} class:mit-show={mitShow} role="dialog" aria-modal="true" aria-label={c ? ereignisname(c.ereignis) : t("ereignisse.titel")} use:obersteEbene>
    <button class="er-grund" type="button" tabindex="-1" aria-label={t("schale.schliessen")} onclick={() => ereignisse.schliessen()}></button>
    {#if laedt !== null}<Ladebild anteil={laedt} />{:else if c}<Countdownbild {c} {tonAn} bind:mitShow />{/if}
    {#if mitShow}<TonTaste />{/if}
    <VollbildTaste />
    <button class="rund er-zu" type="button" aria-label={t("schale.schliessen")} title={t("schale.schliessen")} onclick={() => ereignisse.schliessen()}><i class="fa-solid fa-xmark"></i></button>
  </div>
{/if}
