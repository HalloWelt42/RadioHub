<script lang="ts">
  // Einstellungen > Allgemein > Ereignisse (RAD-198): Silvester und eigene Ereignisse mit Countdown. Silvester lässt sich
  // aus- und umstellen, eigene auch ändern und (1 Sekunde halten) löschen; Vorschau zeigt die letzten zehn Sekunden.
  import { Auswahl } from "appkern-oberflaeche";
  import { t } from "../../lib/i18n.svelte.js";
  import { actions } from "../../lib/store.svelte.js";
  import { ereignisname, ereignisse } from "../../lib/ereignisse/stand.svelte";
  import { dauer, einheit, zeitpunkt } from "../../lib/ereignisse/sprache";
  import { naechster, SILVESTER, stellen, SYMBOLE, VORLAUF_TAGE, type Ereignis, type EreignisEntwurf } from "../../lib/ereignisse/rechnen";
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import Schalter from "../bausteine/Schalter.svelte";
  import Karte from "./Karte.svelte";

  /** aus: ohne Wahl, ab wann der Countdown erscheint; dann gibt es an Silvester nichts zu bearbeiten (Webseite "Countdown", RAD-201) */
  let { vorlauf = true }: { vorlauf?: boolean } = $props();

  const leer = (): EreignisEntwurf => ({ name: "", datum: "", zeit: "00:00", jaehrlich: false, symbol: SYMBOLE[0], vorlauf_tage: 30, aktiv: true });
  /** Kennung des bearbeiteten Ereignisses, "neu" oder null */
  let offen = $state<string | null>(null);
  let entwurf = $state<EreignisEntwurf>(leer());
  let laeuft = $state(false);
  const fest = $derived(offen === SILVESTER);
  const fertig = $derived(fest || (!!entwurf.name.trim() && !!entwurf.datum && !!entwurf.zeit));

  function bearbeiten(e: Ereignis | null) {
    if (offen === (e?.id ?? "neu")) return void (offen = null);
    if (e) { const { id: _, ...werte } = $state.snapshot(e); entwurf = werte; } else entwurf = leer();
    offen = e?.id ?? "neu";
  }

  async function sichern(werte: EreignisEntwurf, id?: string): Promise<boolean> {
    laeuft = true;
    try {
      await ereignisse.speichern(werte, id);
      return true;
    } catch (f) {
      actions.showToast((f as Error).message, "error");
      return false;
    } finally {
      laeuft = false;
    }
  }

  async function speichern() {
    if (fertig && !laeuft && await sichern($state.snapshot(entwurf), offen === "neu" ? undefined : offen!)) offen = null;
  }

  /** auch vor dem Speichern */
  function testen() {
    ereignisse.vorschauZeigen({ ...$state.snapshot(entwurf), id: offen ?? "neu" });
  }

  function schalten(e: Ereignis, aktiv: boolean) {
    const { id, ...werte } = $state.snapshot(e);
    void sichern({ ...werte, aktiv }, id);
  }

  async function loeschen(e: Ereignis) {
    try {
      await ereignisse.loeschen(e.id);
      if (offen === e.id) offen = null;
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  function wann(e: Ereignis): string {
    const ziel = naechster(e, ereignisse.jetzt);
    if (ziel === null) return t("ereignisse.vorbei");
    const tag = zeitpunkt(ziel);
    return e.jaehrlich ? `${tag}, ${t("ereignisse.jaehrlich")}` : tag;
  }
  const nochTage = (e: Ereignis) => { const z = naechster(e, ereignisse.jetzt); return z === null ? null : stellen(z - ereignisse.jetzt).tage; };
</script>

{#snippet formular()}
  <form class="er-formular" onsubmit={(e) => { e.preventDefault(); void speichern(); }}>
    {#if !fest}
      <label class="er-name"><span>{t("ereignisse.name")}</span><span class="suche rh-e-eingabe"><input type="text" bind:value={entwurf.name} maxlength="60" required /></span></label>
      <label><span>{t("ereignisse.datum")}</span><span class="suche rh-e-eingabe"><input type="date" bind:value={entwurf.datum} required /></span></label>
      <label><span>{t("ereignisse.zeit")}</span><span class="suche rh-e-eingabe"><input type="time" bind:value={entwurf.zeit} required /></span></label>
      <Schalter an={entwurf.jaehrlich} symbol="fa-repeat" text={t("ereignisse.jaehrlich")} onwechsel={(an) => (entwurf.jaehrlich = an)} />
    {/if}
    {#if vorlauf}<div class="er-vorlauf"><span>{t("ereignisse.vorlauf")}</span>
      <Auswahl wert={String(entwurf.vorlauf_tage)} titel={t("ereignisse.vorlauf")} symbol="fa-hourglass-start"
               optionen={[...new Set([...VORLAUF_TAGE, entwurf.vorlauf_tage])].sort((a, b) => a - b).map((n) => ({ wert: String(n), titel: n >= 366 ? t("ereignisse.immer") : t("ereignisse.vorher", { dauer: dauer(n, "day") }) }))}
               onwahl={(w: string) => (entwurf.vorlauf_tage = Number(w))} /></div>{/if}
    {#if !fest}
      <div class="er-symbole" role="radiogroup" aria-label={t("ereignisse.symbol")}>
        {#each SYMBOLE as s (s)}
          <button class="rund" class:aktiv={entwurf.symbol === s} type="button" role="radio" aria-checked={entwurf.symbol === s} aria-label={s.slice(3)} onclick={() => (entwurf.symbol = s)}><i class="fa-solid {s}"></i></button>
        {/each}
      </div>
    {/if}
    <span class="er-knoepfe">
      <button class="knopf er-vorschau" type="button" disabled={!fest && !entwurf.name.trim()} onclick={testen}><i class="fa-solid fa-play"></i>{t("ereignisse.vorschau")}</button>
      <button class="knopf" type="button" onclick={() => (offen = null)}>{t("einstellungen.abbrechen")}</button>
      <button class="knopf primaer" type="submit" disabled={!fertig || laeuft}><i class="fa-solid fa-floppy-disk"></i>{t("einstellungen.leiste.speichern")}</button>
    </span>
  </form>
{/snippet}

<Karte titel={t("ereignisse.titel")} symbol="fa-hourglass-half">
  <div class="er-liste">
    {#each ereignisse.liste as e (e.id)}
      {@const tage = nochTage(e)}
      <div class="er-zeile" class:aus={!e.aktiv || tage === null}>
        <span class="rh-regel-art"><i class="fa-solid {e.symbol}"></i></span>
        <span class="rh-regel-text"><b>{ereignisname(e)}</b><span>{wann(e)}</span></span>
        <span class="rh-regel-zahl">{#if tage !== null}<b>{tage}</b>{einheit(tage, "day")}{/if}</span>
        <Schalter an={e.aktiv} text={e.aktiv ? t("einstellungen.an") : t("einstellungen.aus")} hilfe={ereignisname(e)} onwechsel={(an) => schalten(e, an)} />
        <span class="er-tasten">
          <button class="rund" type="button" title={t("ereignisse.vorschau")} aria-label={t("ereignisse.vorschau")} onclick={() => ereignisse.vorschauZeigen($state.snapshot(e))}><i class="fa-solid fa-play"></i></button>
          {#if vorlauf || e.id !== SILVESTER}<button class="rund" class:aktiv={offen === e.id} type="button" title={t("ereignisse.bearbeiten")} aria-label={t("ereignisse.bearbeiten")} aria-expanded={offen === e.id} onclick={() => bearbeiten(e)}><i class="fa-solid fa-pen"></i></button>{:else}<span class="er-leer" aria-hidden="true"></span>{/if}
          {#if e.id !== SILVESTER}
            <HaltenTaste klasse="rund" titel={t("common.halten", { was: t("ereignisse.loeschen", { name: e.name }) })} onausgeloest={() => loeschen(e)}><i class="fa-solid fa-trash"></i></HaltenTaste>
          {:else}<span class="er-leer" aria-hidden="true"></span>{/if}
        </span>
      </div>
      {#if offen === e.id}{@render formular()}{/if}
    {/each}
  </div>
  {#if offen === "neu"}{@render formular()}
  {:else}<button class="knopf er-neu" type="button" onclick={() => bearbeiten(null)}><i class="fa-solid fa-plus"></i>{t("ereignisse.neu")}</button>{/if}
</Karte>
