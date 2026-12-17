<script lang="ts">
  // Menü an einem Titel (RAD-182, Entwurf 01): als Nächstes, zur Liste, Favorit, löschen und sperren. Löschen zeigt erst,
  // welche Dateien in den Papierkorb der Kellerwolke gehen, und wartet auf die Bestätigung.
  import { Rueckfrage } from "appkern-oberflaeche";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Liste } from "../../lib/musik/quelle";
  import { alsNaechstes } from "../../lib/musik/spielen.svelte";
  import { favoritUmschalten, loeschenUndSperren, loeschvorschau, zurListe } from "../../lib/musik/titelaktionen";
  import { musik } from "../../lib/musik/zustand.svelte";

  const m = $derived(musik.menue!);
  let listen = $state<Liste[] | null>(null);
  let hinweis = $state<string | null>(null);
  let beschaeftigt = $state(false);

  $effect(() => {
    void musikquelle.listen().then((l) => (listen = l)).catch(() => (listen = []));
  });

  const zu = () => (musik.menue = null);

  async function loeschenFragen() {
    try {
      hinweis = await loeschvorschau(m.titel);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function loeschenJa() {
    beschaeftigt = true;
    await loeschenUndSperren(m.titel);
    beschaeftigt = false;
    zu();
  }
</script>

<div class="mu-schleier" role="presentation" onclick={zu}></div>
<div class="mu-menue" role="menu" style:left="{m.x - 230}px" style:top="{m.y}px">
  {#if hinweis}
    <Rueckfrage frage={t("musik.loeschenFrage", { titel: m.titel.titel })} {hinweis}
      knopf={t("musik.loeschenKnopf")} {beschaeftigt} onabbrechen={() => (hinweis = null)} onja={loeschenJa} />
  {:else}
    <button type="button" role="menuitem" onclick={() => { alsNaechstes(m.titel); zu(); }}><i class="fa-solid fa-forward"></i>{t("musik.alsNaechstes")}</button>
    <button type="button" role="menuitem" onclick={() => { const titel = m.titel; zu(); void favoritUmschalten(titel); }}>
      <i class="fa-{m.titel.favorit ? 'solid' : 'regular'} fa-heart"></i>{t(m.titel.favorit ? "musik.favoritAus" : "musik.favoritAn")}</button>
    {#if listen?.length}
      <div class="trenner"></div>
      <div class="unter">{t("musik.zurListe")}</div>
      {#each listen as l (l.id)}
        <button type="button" role="menuitem" onclick={() => { const titel = m.titel; zu(); void zurListe(titel, l); }}><i class="fa-solid fa-list-ul"></i>{l.name}</button>
      {/each}
    {/if}
    <div class="trenner"></div>
    <button type="button" role="menuitem" class="gefahr" onclick={loeschenFragen}><i class="fa-solid fa-ban"></i>{t("musik.loeschenUndSperren")}</button>
  {/if}
</div>
