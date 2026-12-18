<script lang="ts">
  // Bild aus dem Netz wählen (RAD-181, für die Musik verallgemeinert RAD-182): sucht nach einem Begriff (änderbar), zeigt
  // die Vorschläge der Quellen zur Wahl, passende zuerst und markiert; ein Klick übernimmt das Bild. Was gesucht und
  // übernommen wird, entscheidet der Aufrufer (Abo, Album, Künstler).
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { onMount } from "svelte";
  import { t } from "../../lib/i18n.svelte.js";

  export interface Bildfund { quelle: string; titel: string; bild: string; vorschau: string; passt?: boolean }
  export interface Bildtexte { kopf: string; feld: string; laedt: string; keine: string; passt?: string }

  let { anfang, texte, symbol = "image", suchen, uebernehmen, onzu }: {
    anfang: string; texte: Bildtexte; symbol?: string;
    suchen: (suche?: string) => Promise<Bildfund[]>;
    uebernehmen: (fund: Bildfund) => Promise<void>;
    onzu: () => void;
  } = $props();

  let suche = $state("");
  let funde = $state<Bildfund[]>([]);
  let sucht = $state(false);
  let fehler = $state("");
  let uebernimmt = $state("");
  /** Vorschläge, deren Vorschaubild nicht lädt: sie fallen aus der Wahl, statt als leere Fläche mit Bildnamen zu stehen */
  let kaputt = $state<string[]>([]);
  const sichtbar = $derived(funde.filter((v) => !kaputt.includes(v.bild)));

  async function los() {
    sucht = true;
    fehler = "";
    try {
      kaputt = [];
      funde = await suchen(suche.trim() || undefined);
    } catch (f) {
      fehler = f instanceof Error ? f.message : String(f);
      funde = [];
    } finally {
      sucht = false;
    }
  }

  async function nehmen(v: Bildfund) {
    uebernimmt = v.bild;
    fehler = "";
    try {
      await uebernehmen(v);
    } catch (f) {
      fehler = f instanceof Error ? f.message : String(f);
    } finally {
      uebernimmt = "";
    }
  }

  onMount(() => {
    suche = anfang;
    void los();
  });
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" role="presentation" use:obersteEbene onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt rh-coversuche" role="dialog" aria-modal="true" aria-label={texte.kopf}>
    <p class="rh-geteilt-kopf"><i class="fa-solid fa-{symbol}"></i>{texte.kopf}
      <button class="rund rh-geteilt-zu" type="button" aria-label={t("radio.schliessen")} title={t("radio.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button></p>
    <form class="rh-coversuche-feld" onsubmit={(e) => { e.preventDefault(); void los(); }}>
      <span class="eingabe"><input type="search" bind:value={suche} maxlength="200" placeholder={texte.feld} aria-label={texte.feld} /></span>
      <button class="rund" type="submit" disabled={sucht} aria-label={texte.kopf} title={texte.kopf}><i class="fa-solid fa-magnifying-glass" class:fa-beat-fade={sucht}></i></button>
    </form>
    {#if sucht}
      <p class="rh-still">{texte.laedt}</p>
    {:else if fehler}
      <p class="rh-still rh-fehler">{fehler}</p>
    {:else if !sichtbar.length}
      <p class="rh-still">{texte.keine}</p>
    {/if}
    {#if sichtbar.length}
      <div class="rh-coversuche-funde">
        {#each sichtbar as v (v.bild)}
          <button type="button" class="rh-coversuche-fund" class:passt={v.passt} disabled={!!uebernimmt} title="{v.titel} ({v.quelle})" onclick={() => void nehmen(v)}>
            <img src={v.vorschau} alt="" loading="lazy" onerror={() => (kaputt = [...kaputt, v.bild])} />
            <small>{#if v.passt && texte.passt}<i class="fa-solid fa-circle-check" title={texte.passt} aria-label={texte.passt}></i> {/if}{v.quelle}</small>
            {#if uebernimmt === v.bild}<i class="fa-solid fa-spinner fa-spin" aria-hidden="true"></i>{/if}
          </button>
        {/each}
      </div>
    {/if}
  </div>
</div>
