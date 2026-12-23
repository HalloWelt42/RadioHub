<script lang="ts">
  // Große Ansicht des Countdowns (RAD-198): Name und vier Segmentanzeigen über der Silvestershow (lib/ereignisse/show). In
  // den letzten zehn Sekunden und danach schreibt die Show selbst Zahlen, Jahr oder Namen in den Himmel; ohne passende
  // Grafikkarte stehen sie als Schrift da, mit einem einfachen Feuerwerk. Von Hand geöffnet über den Kopf; in der letzten Minute öffnet sie sich von selbst,
  // außer in der Weckeransicht (`vonSelbst` aus), damit niemand davon wach wird. Escape, X oder ein Klick schließt.
  import { t } from "../../lib/i18n.svelte.js";
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { ENDSPURT_MS, naechster, stellen, SILVESTER, zwei } from "../../lib/ereignisse/rechnen";
  import { ereignisname, ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { einheit, zeitpunkt } from "../../lib/ereignisse/sprache";
  import { appState } from "../../lib/store.svelte.js";
  import type { Show } from "../../lib/ereignisse/show/buehne";
  import { feuerwerk } from "./feuerwerk";

  let { vonSelbst = true }: { vonSelbst?: boolean } = $props();

  const LETZTE_S = 10;
  const FELDER = [["tage", "day"], ["stunden", "hour"], ["minuten", "minute"], ["sekunden", "second"]] as const;
  const c = $derived(ereignisse.countdown);
  const zeigen = $derived(!!c && (ereignisse.offen || (vonSelbst && ereignisse.draengt)));
  const s = $derived(stellen(c?.rest ?? 0));
  const sekunden = $derived(Math.ceil((c?.rest ?? 0) / 1000));
  const feiern = $derived(sekunden <= 0);
  const name = $derived(c ? ereignisname(c.ereignis) : "");
  // auch in der Vorschau das Jahr, das wirklich kommt
  const jahr = $derived(c ? new Date(naechster(c.ereignis, c.ziel) ?? c.ziel).getFullYear() : 0);

  /** aus Funken geschrieben: bei Silvester das Jahr, sonst der Name, solange er lesbar bleibt */
  const NAME_HOECHSTENS = 24;
  const himmelstext = $derived(!c ? "" : c.ereignis.id === SILVESTER ? String(jahr) : name.length <= NAME_HOECHSTENS ? name : "");
  let show = $state<Show | null>(null);
  // von selbst geöffnet knallt es nur, wenn ohnehin gerade etwas zu hören ist
  const tonAn = $derived(ereignisse.ton && (ereignisse.offen || ereignisse.inVorschau || appState.isPlaying));
  $effect(() => show?.ton(tonAn));

  function himmel(leinwand: HTMLCanvasElement) {
    let weg = false, laufend: Show | null = null;
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches && "gpu" in navigator) {
      const ziel = c?.ziel ?? 0;
      import("../../lib/ereignisse/show/buehne").then(({ showStarten }) => showStarten(leinwand, {
        rest: () => ziel - Date.now(), text: himmelstext, schrift: getComputedStyle(document.body).fontFamily, beiVerlust: () => (show = null),
      })).then((s) => { if (weg) s?.beenden(); else show = laufend = s; }).catch((f: Error) => console.error("Silvestershow:", f));
    }
    return { destroy() { weg = true; laufend?.beenden(); show = null; } };
  }

  $effect(() => ereignisse.starten());
  // ist nichts mehr zu zählen, bleibt die Ansicht nicht offen vorgemerkt
  $effect(() => { if (!c) ereignisse.offen = false; });

  function taste(e: KeyboardEvent) {
    if (!zeigen || e.key !== "Escape") return;
    e.stopImmediatePropagation();                     // schließt nur diese Ebene, nicht auch den Partymodus darunter
    ereignisse.schliessen();
  }
</script>

<svelte:window onkeydowncapture={taste} />
{#if zeigen && c}
  <div class="er-ebene" class:feiern class:mit-show={!!show} role="dialog" aria-modal="true" aria-label={name} use:obersteEbene>
    <button class="er-grund" type="button" tabindex="-1" aria-label={t("schale.schliessen")} onclick={() => ereignisse.schliessen()}></button>
    {#if ereignisse.show}{#key c.ziel}<canvas class="er-feuerwerk er-show" aria-hidden="true" use:himmel></canvas>{/key}{/if}
    {#if ereignisse.show && feiern && !show}<canvas class="er-feuerwerk" aria-hidden="true" use:feuerwerk></canvas>{/if}
    <div class="er-mitte">
      {#if feiern}
        <p class="er-gruss" class:am-himmel={!!show && himmelstext === name} role="status">{c.ereignis.id === SILVESTER ? t("ereignisse.neujahr", { jahr }) : name}</p>
      {:else}
        <h2><i class="fa-solid {c.ereignis.symbol}"></i>{name}</h2>
        {#if sekunden <= LETZTE_S}
          {#key sekunden}<span class="er-zahl" class:am-himmel={!!show} role="timer">{sekunden}</span>{/key}
        {:else}
          <div class="er-stellen" role="timer">
            {#each FELDER.filter(([f]) => f !== "tage" || s.tage) as [f, e] (f)}
              <span class="er-feld"><ak-segmente art="7" stellen={f === "tage" && s.tage > 99 ? 3 : 2} farbe="bernstein" text={zwei(s[f])}></ak-segmente><small>{einheit(s[f], e)}</small></span>
            {/each}
          </div>
          <p class="er-wann">{zeitpunkt(c.ziel, true)}</p>
          {#if !ereignisse.inVorschau && c.rest > ENDSPURT_MS}
            <button class="knopf er-testen" type="button" onclick={() => ereignisse.vorschauZeigen($state.snapshot(c.ereignis))}><i class="fa-solid fa-play"></i>{t("ereignisse.vorschau")}</button>
          {/if}
        {/if}
      {/if}
    </div>
    {#if show}<button class="rund er-ton" type="button" aria-pressed={ereignisse.ton} aria-label={t("ereignisse.ton")} title={t("ereignisse.ton")} onclick={() => ereignisse.tonSetzen(!ereignisse.ton)}><i class="fa-solid {ereignisse.ton ? 'fa-volume-high' : 'fa-volume-xmark'}"></i></button>{/if}
    <button class="rund er-zu" type="button" aria-label={t("schale.schliessen")} title={t("schale.schliessen")} onclick={() => ereignisse.schliessen()}><i class="fa-solid fa-xmark"></i></button>
  </div>
{/if}
