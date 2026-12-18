<script lang="ts">
  // Listenleiste rechts neben der Sammlung (RAD-182, Nutzer 17.12.2026): alle Listen als Ablageziele. Ein Titel, den man
  // auf eine Liste zieht, kommt hinten an; ein Klick öffnet die Liste. Neue Listen entstehen oben im Feld. Dieselbe Leiste
  // ist die linke Spalte der Seite Listen (dort mit der offenen Liste hervorgehoben, eine neue öffnet sich gleich).
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Liste } from "../../lib/musik/quelle";
  import { ALBUM_TYP, TITEL_TYP } from "../../lib/musik/ziehen";
  import { albumZurListe, zurListe } from "../../lib/musik/titelaktionen";
  import { eigene, listenName, listenSymbol } from "../../lib/musik/listen";
  import { musik } from "../../lib/musik/zustand.svelte";
  import RundTaste from "./RundTaste.svelte";

  let { aktiv = null, neueOeffnen = false }: { aktiv?: string | null; neueOeffnen?: boolean } = $props();
  let listen = $state<Liste[]>([]);
  let name = $state("");
  let ziel = $state<string | null>(null);

  $effect(() => {
    void musik.fassung;
    void musikquelle.listen().then((l) => (listen = l)).catch((f: Error) => actions.showToast(f.message, "error"));
  });

  function ueber(e: DragEvent, l: Liste) {
    const typen = e.dataTransfer?.types ?? [];
    if (l.magisch || !e.dataTransfer || !(typen.includes(TITEL_TYP) || typen.includes(ALBUM_TYP))) return;   // magische Listen füllen sich selbst
    const id = l.id;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    ziel = id;
  }

  async function ablegen(e: DragEvent, l: Liste) {
    e.preventDefault();
    ziel = null;
    const titel = musik.gezogen, album = musik.gezogenesAlbum;
    musik.gezogen = null;
    musik.gezogenesAlbum = null;
    if (titel && e.dataTransfer?.getData(TITEL_TYP) === titel.id) await zurListe(titel, l);
    else if (album && e.dataTransfer?.getData(ALBUM_TYP) === album.id) await albumZurListe(album, l);
  }

  async function anlegen(e: SubmitEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      const neu = await musikquelle.listeAnlegen(name);
      name = "";
      musik.geaendert();
      if (neueOeffnen) actions.navigateTo(`/musik/listen/${neu.id}`);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
</script>

<section class="mu-listenleiste" class:zieht={!!musik.gezogen || !!musik.gezogenesAlbum} aria-label={t("musik.listen")}>
  <!-- Kopf steht (Überschrift mit kurzem Hinweis, neue Liste), nur die Listen rollen (Nutzer 18.12.2026) -->
  <div class="mu-listenkopf">
  <div class="mu-abschnitt"><h3>{t("musik.listen")}</h3><span class="mu-listenhinweis" title={t("musik.listenZiehen")}><i class="fa-solid fa-hand-pointer"></i>{t("musik.listenZiehen")}</span><span>{listen.length}</span></div>
  <form class="mu-neu-liste" onsubmit={anlegen}>
    <div class="auswahl rh-suchfeld" style="flex:1"><label class="suche"><i class="fa-solid fa-list-ul"></i>
      <input type="text" bind:value={name} maxlength="200" placeholder={t("musik.neueListe")} aria-label={t("musik.neueListe")} />
      {#if name}<RundTaste symbol="xmark" text={t("musik.eingabeLeeren")} onclick={() => (name = "")} />{/if}</label></div>
    <RundTaste typ="submit" symbol="plus" text={t("musik.anlegen")} gesperrt={!name.trim()} />
  </form>
  </div>
  <div class="mu-rollt">
  {#each listen as l (l.id)}
    <button type="button" class="mu-listeintrag" class:magisch={!!l.magisch} class:ziel={ziel === l.id} class:aktiv={l.id === aktiv} title={l.magisch ? `${listenName(l)}: ${t("musik.magischHilfe")}` : l.name}
      onclick={() => actions.navigateTo(`/musik/listen/${l.id}`)}
      ondragover={(e) => ueber(e, l)} ondragleave={() => ziel === l.id && (ziel = null)} ondrop={(e) => ablegen(e, l)}>
      <i class="fa-solid fa-{(ziel === l.id || musik.gezogen || musik.gezogenesAlbum) && !l.magisch ? 'circle-plus' : listenSymbol(l)} mu-listsymbol"></i><span>{listenName(l)}</span><span>{l.titelzahl}</span></button>
  {/each}
  {#if !eigene(listen).length}<div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.keineListen")}</div>{/if}
  </div>
</section>
