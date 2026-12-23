<script lang="ts">
  // Bild des Countdowns (RAD-198): Name und vier Segmentanzeigen über der Silvestershow (lib/ereignisse/show). In den
  // letzten zehn Sekunden und danach schreibt die Show selbst Zahlen, Jahr oder Namen in den Himmel; ohne passende
  // Grafikkarte stehen sie als Schrift da, mit einem einfachen Feuerwerk. Steckt in der großen Ansicht der App
  // (CountdownEbene) und in der eigenen Webseite "Countdown" (RAD-201, übernimmt diese Datei).
  import { t } from "../../lib/i18n.svelte.js";
  import { ENDSPURT_MS, naechster, stellen, SILVESTER, zwei, type Countdown } from "../../lib/ereignisse/rechnen";
  import { ereignisname, ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { einheit, zeitpunkt } from "../../lib/ereignisse/sprache";
  import type { Show } from "../../lib/ereignisse/show/buehne";
  import { feuerwerk } from "./feuerwerk";

  let { c, tonAn, mitShow = $bindable(false) }: {
    c: Countdown;
    /** die Show darf jetzt klingen */
    tonAn: boolean;
    /** die Show läuft auf der Grafikkarte */
    mitShow?: boolean;
  } = $props();

  const LETZTE_S = 10;
  const FELDER = [["tage", "day"], ["stunden", "hour"], ["minuten", "minute"], ["sekunden", "second"]] as const;
  const s = $derived(stellen(c.rest));
  const sekunden = $derived(Math.ceil(c.rest / 1000));
  const feiern = $derived(sekunden <= 0);
  const name = $derived(ereignisname(c.ereignis));
  // auch in der Vorschau das Jahr, das wirklich kommt
  const jahr = $derived(new Date(naechster(c.ereignis, c.ziel) ?? c.ziel).getFullYear());

  /** aus Funken geschrieben: bei Silvester das Jahr, sonst der Name, solange er lesbar bleibt */
  const NAME_HOECHSTENS = 24;
  const himmelstext = $derived(c.ereignis.id === SILVESTER ? String(jahr) : name.length <= NAME_HOECHSTENS ? name : "");
  let show = $state<Show | null>(null);
  $effect(() => show?.ton(tonAn));
  $effect(() => { mitShow = !!show; });

  function himmel(leinwand: HTMLCanvasElement) {
    let weg = false, laufend: Show | null = null;
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches && "gpu" in navigator) {
      const ziel = c.ziel;
      import("../../lib/ereignisse/show/buehne").then(({ showStarten }) => showStarten(leinwand, {
        rest: () => ziel - Date.now(), dauer: () => ereignisse.feierMs, text: himmelstext, schrift: getComputedStyle(document.body).fontFamily, beiVerlust: () => (show = null),
      })).then((s) => { if (weg) s?.beenden(); else show = laufend = s; }).catch((f: Error) => console.error("Silvestershow:", f));
    }
    return { destroy() { weg = true; laufend?.beenden(); show = null; } };
  }
</script>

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
