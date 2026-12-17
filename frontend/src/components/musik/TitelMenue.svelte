<script lang="ts">
  // Menü an einem Titel (RAD-182, Entwurf 01): als Nächstes, zur Liste, Favorit, löschen (nicht in einer Liste, dort nimmt das X heraus). Löschen zeigt erst,
  // welche Dateien in den Papierkorb der Kellerwolke gehen, und wartet auf die Bestätigung.
  import { Rueckfrage } from "appkern-oberflaeche";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Liste } from "../../lib/musik/quelle";
  import { alsNaechstes } from "../../lib/musik/spielen.svelte";
  import { favoritUmschalten, titelLoeschen, loeschvorschau, zurListe } from "../../lib/musik/titelaktionen";
  import { eigene } from "../../lib/musik/listen";
  import { musik } from "../../lib/musik/zustand.svelte";

  const m = $derived(musik.menue!);
  let listen = $state<Liste[] | null>(null);
  let hinweis = $state<string | null>(null);
  let beschaeftigt = $state(false);

  $effect(() => {
    void musikquelle.listen().then((l) => (listen = eigene(l))).catch(() => (listen = []));
  });

  const zu = () => (musik.menue = null);

  /** Abstand zum Knopf und zum Fensterrand */
  const LUFT = 4;
  let feld: HTMLElement | undefined = $state();
  let lage = $state({ links: 0, oben: 0 });

  // nach der echten Größe ausrichten: rechtsbündig unter dem Knopf, passt es unten nicht, darüber; nie aus dem Fenster.
  // Neu gemessen bei jeder Größenänderung (Listen kommen nach, die Rückfrage ist breiter).
  function ausrichten() {
    if (!feld) return;
    const a = m.anker, b = feld.offsetWidth, h = feld.offsetHeight;
    const links = Math.max(LUFT, Math.min(a.right - b, innerWidth - b - LUFT));
    const unten = a.bottom + LUFT;
    const oben = unten + h <= innerHeight - LUFT ? unten : Math.max(LUFT, a.top - LUFT - h);
    lage = { links, oben };
  }

  $effect(() => {
    if (!feld) return;
    const beobachter = new ResizeObserver(ausrichten);
    beobachter.observe(feld);
    return () => beobachter.disconnect();
  });

  async function loeschenFragen() {
    try {
      hinweis = await loeschvorschau(m.titel);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function loeschenJa() {
    beschaeftigt = true;
    await titelLoeschen(m.titel);
    beschaeftigt = false;
    zu();
  }
</script>

<div class="mu-schleier" role="presentation" onclick={zu}></div>
<div class="mu-menue" role="menu" bind:this={feld} style:left="{lage.links}px" style:top="{lage.oben}px">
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
    {#if !m.inListe}
    <div class="trenner"></div>
    <button type="button" role="menuitem" class="gefahr" onclick={loeschenFragen}><i class="fa-solid fa-trash-can"></i>{t("musik.titelLoeschen")}</button>
    {/if}
  {/if}
</div>
