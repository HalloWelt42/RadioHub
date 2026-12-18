<script lang="ts">
  // Menü an einem Titel (RAD-182, Entwurf 01): bearbeiten, herunterladen, zur Liste und löschen; Favorit steht als Taste an der Zeile, aus einer Liste
  // nimmt dort das X. Unter Löschen steht, welche Dateien in den Papierkorb der Kellerwolke gehen; es geschieht erst
  // nach langem Drücken (HaltenTaste), ohne zweite Frage.
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import AufklappFeld from "./AufklappFeld.svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Liste } from "../../lib/musik/quelle";
  import { titelLoeschen, loeschvorschau, zurListe } from "../../lib/musik/titelaktionen";
  import { eigene } from "../../lib/musik/listen";
  import { musik } from "../../lib/musik/zustand.svelte";

  const m = $derived(musik.menue!);
  let listen = $state<Liste[] | null>(null);
  let hinweis = $state<string | null>(null);

  $effect(() => {
    void musikquelle.listen().then((l) => (listen = eigene(l))).catch(() => (listen = []));
    void loeschvorschau(m.titel).then((h) => (hinweis = h)).catch(() => {});
  });

  const zu = () => (musik.menue = null);

  async function loeschen() {
    if (await titelLoeschen(m.titel)) zu();
  }
</script>

<AufklappFeld anker={m.anker} onzu={zu}>
    <button type="button" role="menuitem" onclick={() => { musik.bearbeiten = { titelId: m.titel.id, albumId: m.titel.album_id ?? null }; zu(); }}>
      <i class="fa-solid fa-pen"></i>{t("musik.bearbeiten")}</button>
    <button type="button" role="menuitem" onclick={() => { musik.herunterladen = { quelle: "titel", id: m.titel.id, anker: m.anker }; zu(); }}>
      <i class="fa-solid fa-download"></i>{t("musik.herunterladen")}</button>
    <div class="trenner"></div>
    {#if listen?.length}
      <div class="unter">{t("musik.zurListe")}</div>
      {#each listen as l (l.id)}
        <button type="button" role="menuitem" onclick={() => { const titel = m.titel; zu(); void zurListe(titel, l); }}><i class="fa-solid fa-list-ul"></i>{l.name}</button>
      {/each}
      <div class="trenner"></div>
    {/if}
    <HaltenTaste klasse="gefahr" rolle="menuitem" titel={t("musik.langeDruecken")} gesperrt={hinweis === null} onausgeloest={loeschen}>
      <i class="fa-solid fa-trash-can"></i><span>{t("musik.langeDruecken")}{#if hinweis}<small class="mu-menue-hinweis">{hinweis}</small>{/if}</span>
    </HaltenTaste>
</AufklappFeld>
