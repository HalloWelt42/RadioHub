<script lang="ts">
  // Blatt eines Titels am Telefon (Entwurf 02, Nummer 9): Favorit, zur Liste; darunter löschen
  // als Taste, die man lange drücken muss. Was in den Papierkorb geht, steht vorher mit den Pfaden auf der Taste.
  import { t } from "../../../lib/i18n.svelte.js";
  import { musikquelle, type Liste, type Titel } from "../../../lib/musik/quelle";
  import { favoritUmschalten, titelLoeschen, loeschvorschau, zurListe } from "../../../lib/musik/titelaktionen";
  import { eigene } from "../../../lib/musik/listen";
  import Cover from "../../musik/Cover.svelte";
  import HaltenTaste from "../../bausteine/HaltenTaste.svelte";
  import { musik } from "../../../lib/musik/zustand.svelte";

  let { titel: x, onzu }: { titel: Titel; onzu: () => void } = $props();
  let listen = $state<Liste[] | null>(null);
  let listenOffen = $state(false);
  let hinweis = $state("");

  $effect(() => {
    void musikquelle.listen().then((l) => (listen = eigene(l))).catch(() => (listen = []));
    void loeschvorschau(x).then((h) => (hinweis = h)).catch(() => {});
  });

  async function loeschen() {
    if (await titelLoeschen(x)) onzu();
  }
</script>

<button class="t-schleier" type="button" aria-label={t("common.schliessen")} onclick={onzu}></button>
<div class="t-blatt mt-blatt" role="dialog" aria-label={x.titel}>
  <div class="t-blatt-kopf">
    <div class="mt-blatt-titel"><span class="mu-cover"><Cover albumId={x.album_id} gross /></span>
      <span><b>{x.titel}</b><small>{x.kuenstler}{#if x.beste} · {x.beste}{/if}</small></span></div>
    <button class="rund" type="button" aria-label={t("common.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button>
  </div>
  <div class="t-blatt-rollt">
    {#if listenOffen}
      <div class="mt-listenwahl">
        {#each listen ?? [] as l (l.id)}
          <button type="button" class="knopf" onclick={() => { void zurListe(x, l); onzu(); }}><i class="fa-solid fa-list-ul"></i>{l.name}</button>
        {/each}
      </div>
    {:else}
      <div class="mt-wahl">
        <button type="button" onclick={() => { void favoritUmschalten(x); onzu(); }}>
          <i class="fa-{x.favorit ? 'solid' : 'regular'} fa-heart"></i>{t(x.favorit ? "musik.favoritAus" : "musik.favoritAn")}</button>
        <button type="button" onclick={() => { musik.bearbeiten = { titelId: x.id, albumId: x.album_id ?? null }; onzu(); }}>
          <i class="fa-solid fa-pen"></i>{t("musik.bearbeiten")}</button>
        {#if listen?.length}
          <button type="button" onclick={() => (listenOffen = true)}><i class="fa-solid fa-list-ul"></i>{t("musik.zurListe")}</button>
        {/if}
      </div>
      <HaltenTaste klasse="mt-loeschen" titel={t("musik.langeDruecken")} onausgeloest={loeschen}>
        <i class="fa-solid fa-trash-can"></i>
        <span><b>{t("musik.langeDruecken")}</b><small>{hinweis}</small></span>
      </HaltenTaste>
    {/if}
  </div>
</div>
