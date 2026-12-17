<script lang="ts">
  // Listen (RAD-182): feste Listen anlegen, öffnen, abspielen, löschen. Titel kommen über das Menü eines Titels dazu.
  import { Rueckfrage } from "appkern-oberflaeche";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Liste, type ListeMitTiteln } from "../../lib/musik/quelle";
  import { spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import TitelListe from "./TitelListe.svelte";
  import { ausListe } from "../../lib/musik/titelaktionen";
  import { eigene, listenName, listenSymbol } from "../../lib/musik/listen";

  let { kennung = null }: { kennung?: string | null } = $props();
  let listen = $state<Liste[]>([]);
  let offen = $state<ListeMitTiteln | null>(null);
  let name = $state("");
  let fragen = $state(false);

  $effect(() => {
    void musik.fassung;
    void musikquelle.listen().then((l) => (listen = l)).catch((f: Error) => actions.showToast(f.message, "error"));
  });
  $effect(() => {
    void musik.fassung;
    const k = kennung;
    if (!k) { offen = null; return; }
    void musikquelle.liste(k).then((l) => { if (k === kennung) offen = l; }).catch((f: Error) => actions.showToast(f.message, "error"));
  });

  async function anlegen(e: SubmitEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      const neu = await musikquelle.listeAnlegen(name);
      name = "";
      musik.geaendert();
      actions.navigateTo(`/musik/listen/${neu.id}`);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function wuerfeln() {
    try {
      offen = await musikquelle.wuerfeln();
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function loeschen() {
    if (!offen) return;
    try {
      await musikquelle.listeLoeschen(offen.id);
      fragen = false;
      musik.geaendert();
      actions.navigateTo("/musik/listen");
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
</script>

<div class="mu-gross mu-listen">
  <section class="mu-spalte">
    <form class="mu-neu-liste" onsubmit={anlegen}>
      <div class="auswahl rh-suchfeld" style="flex:1"><label class="suche"><i class="fa-solid fa-list-ul"></i>
        <input type="text" bind:value={name} maxlength="200" placeholder={t("musik.neueListe")} aria-label={t("musik.neueListe")} /></label></div>
      <button type="submit" class="rund" title={t("musik.anlegen")} aria-label={t("musik.anlegen")} disabled={!name.trim()}><i class="fa-solid fa-plus"></i></button>
    </form>
    {#each listen as l (l.id)}
      <button type="button" class="mu-listeintrag" class:magisch={!!l.magisch} class:aktiv={l.id === kennung} onclick={() => actions.navigateTo(`/musik/listen/${l.id}`)}>
        <i class="fa-solid fa-{listenSymbol(l)} mu-listsymbol"></i><span>{listenName(l)}</span><span>{l.titelzahl}</span></button>
    {/each}
    {#if !eigene(listen).length}<div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.keineListen")}</div>{/if}
  </section>
  <section class="mu-spalte">
    {#if offen}
      <div class="mu-ergebnis"><b>{listenName(offen)}</b><span>{t("musik.titelZahl", { n: offen.titelzahl })}</span>
        <span class="mu-akt">
          <button type="button" class="rund" title={t("musik.allesSpielen")} aria-label={t("musik.allesSpielen")} disabled={!offen.titel_liste.length} onclick={() => spielen(offen!.titel_liste)}><i class="fa-solid fa-play"></i></button>
          <button type="button" class="rund" title={t("musik.zufaellig")} aria-label={t("musik.zufaellig")} disabled={!offen.titel_liste.length} onclick={() => spielen(offen!.titel_liste, undefined, true)}><i class="fa-solid fa-shuffle"></i></button>
          {#if offen.magisch === "zufall"}
            <button type="button" class="rund" title={t("musik.neuWuerfeln")} aria-label={t("musik.neuWuerfeln")} onclick={wuerfeln}><i class="fa-solid fa-dice"></i></button>
          {:else if !offen.magisch}
            <button type="button" class="rund" title={t("musik.listeLoeschen")} aria-label={t("musik.listeLoeschen")} onclick={() => (fragen = true)}><i class="fa-solid fa-trash-can"></i></button>
          {/if}
        </span></div>
      {#if fragen}
        <Rueckfrage frage={t("musik.listeLoeschenFrage", { name: offen.name })} hinweis={t("musik.listeLoeschenHinweis")} knopf={t("musik.listeLoeschen")}
          beschaeftigt={false} onabbrechen={() => (fragen = false)} onja={loeschen} />
      {/if}
      {#if offen.magisch}<div class="mu-hinweis"><i class="fa-solid fa-wand-magic-sparkles"></i>{t("musik.magischHilfe")}</div>
      {:else if !offen.titel_liste.length}<div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.listeLeer")}</div>{/if}
      <TitelListe titel={offen.titel_liste} onentfernen={offen.magisch ? undefined : (stelle) => void ausListe(offen!, stelle)} />
    {:else}
      <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.listeWaehlen")}</div>
    {/if}
  </section>
</div>
