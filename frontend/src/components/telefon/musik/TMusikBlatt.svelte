<script lang="ts">
  // Blatt eines Titels am Telefon (Entwurf 02, Nummer 9): als Nächstes, Favorit, zur Liste; darunter löschen
  // als Taste, die man lange drücken muss. Was in den Papierkorb geht, steht vorher mit den Pfaden auf der Taste.
  import { onDestroy } from "svelte";
  import { t } from "../../../lib/i18n.svelte.js";
  import { musikquelle, type Liste, type Titel } from "../../../lib/musik/quelle";
  import { alsNaechstes } from "../../../lib/musik/spielen.svelte";
  import { favoritUmschalten, titelLoeschen, loeschvorschau, zurListe } from "../../../lib/musik/titelaktionen";
  import { eigene } from "../../../lib/musik/listen";
  import Cover from "../../musik/Cover.svelte";

  /** so lange hält man, bis gelöscht wird */
  const HALTEN_MS = 1200;

  let { titel: x, onzu }: { titel: Titel; onzu: () => void } = $props();
  let listen = $state<Liste[] | null>(null);
  let listenOffen = $state(false);
  let hinweis = $state("");
  let anteil = $state(0);
  let beschaeftigt = $state(false);
  let rahmen = 0;

  $effect(() => {
    void musikquelle.listen().then((l) => (listen = eigene(l))).catch(() => (listen = []));
    void loeschvorschau(x).then((h) => (hinweis = h)).catch(() => {});
  });

  function haltenBeginnen() {
    if (beschaeftigt || rahmen) return;
    const start = performance.now();
    const schritt = (jetzt: number) => {
      anteil = Math.min(1, (jetzt - start) / HALTEN_MS);
      if (anteil < 1) { rahmen = requestAnimationFrame(schritt); return; }
      rahmen = 0;
      void loeschen();
    };
    rahmen = requestAnimationFrame(schritt);
  }

  function haltenEnde() {
    if (rahmen) cancelAnimationFrame(rahmen);
    rahmen = 0;
    if (!beschaeftigt) anteil = 0;
  }

  async function loeschen() {
    beschaeftigt = true;
    if (await titelLoeschen(x)) onzu();
    beschaeftigt = false;
    anteil = 0;
  }

  onDestroy(haltenEnde);
</script>

<button class="t-schleier" type="button" aria-label={t("common.schliessen")} onclick={onzu}></button>
<div class="t-blatt mt-blatt" role="dialog" aria-label={x.titel}>
  <div class="t-blatt-kopf">
    <div class="mt-blatt-titel"><span class="mu-cover"><Cover albumId={x.album_id} /></span>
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
        <button type="button" onclick={() => { alsNaechstes(x); onzu(); }}><i class="fa-solid fa-forward"></i>{t("musik.alsNaechstes")}</button>
        <button type="button" onclick={() => { void favoritUmschalten(x); onzu(); }}>
          <i class="fa-{x.favorit ? 'solid' : 'regular'} fa-heart"></i>{t(x.favorit ? "musik.favoritAus" : "musik.favoritAn")}</button>
        {#if listen?.length}
          <button type="button" onclick={() => (listenOffen = true)}><i class="fa-solid fa-list-ul"></i>{t("musik.zurListe")}</button>
        {/if}
      </div>
      <button class="mt-loeschen" type="button" disabled={beschaeftigt}
              onpointerdown={haltenBeginnen} onpointerup={haltenEnde} onpointerleave={haltenEnde} onpointercancel={haltenEnde}
              onkeydown={(e) => { if ((e.key === "Enter" || e.key === " ") && !e.repeat) { e.preventDefault(); haltenBeginnen(); } }}
              onkeyup={haltenEnde} oncontextmenu={(e) => e.preventDefault()}>
        <i class="fa-solid fa-trash-can"></i>
        <span><b>{t("musik.langeDruecken")}</b><small>{hinweis}</small></span>
        <span class="fuellung" style:width="{anteil * 100}%"></span>
      </button>
    {/if}
  </div>
</div>
