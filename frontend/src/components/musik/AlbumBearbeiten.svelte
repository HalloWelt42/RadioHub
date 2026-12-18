<script lang="ts">
  // Album bearbeiten (RAD-182, 18.12.2026: "albumname muss auch wie bei künstler bearbeitbar, suchbar sein um anzugleichen"):
  // Aufbau wie Künstler und Titel bearbeiten. Links Name, Jahr und Albumkünstler mit Vorschlägen und der Folge des
  // Speicherns, rechts die Suche im Musikarchiv (Sampler und Nischen) und im Musikdienst; ein Treffer füllt die Felder,
  // sein Cover kommt auf Wunsch mit. Trägt ein anderes Album desselben Künstlers den Namen schon, werden beide eins.
  import { onMount } from "svelte";
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type AlbumBearbeitung, type AlbumFolge, type AlbumTreffer } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { kennung, onzu }: { kennung: string; onzu: () => void } = $props();

  type Quelle = "gedeutet" | "archiv" | "dienst";
  const SYMBOL: Record<Quelle, string> = { gedeutet: "wand-magic-sparkles", archiv: "box-archive", dienst: "globe" };

  let b = $state<AlbumBearbeitung | null>(null);
  let titel = $state("");
  let jahr = $state<number | null>(null);
  let kuenstler = $state("");
  let folge = $state<AlbumFolge | null>(null);
  let suche = $state("");
  let treffer = $state<AlbumTreffer[] | null>(null);
  let sucht = $state(false);
  let suchFehler = $state("");
  let gewaehlt = $state<AlbumTreffer | null>(null);
  let coverNehmen = $state(true);
  let speichert = $state(false);
  let bildDa = $state(true);

  const anders = {
    titel: () => !!b && titel.trim() !== b.titel,
    jahr: () => !!b && (jahr || null) !== (b.jahr || null),
    kuenstler: () => !!b && kuenstler.trim() !== b.kuenstler,
  };
  const geaendert = $derived(anders.titel() || anders.jahr() || anders.kuenstler());
  const cover = $derived(gewaehlt?.bild && coverNehmen ? gewaehlt.bild : null);

  function chips(feld: "titel" | "jahr" | "kuenstler"): { quelle: Quelle; wert: string | number }[] {
    if (!b) return [];
    const alle: { quelle: Quelle; wert: string | number | null | undefined }[] = [
      ...(feld === "titel" && b.gedeutet ? [{ quelle: "gedeutet" as Quelle, wert: b.gedeutet }] : []),
      ...(gewaehlt ? [{ quelle: gewaehlt.quelle, wert: gewaehlt[feld === "titel" ? "name" : feld] }] : []),
    ];
    const jetzt = feld === "titel" ? b.titel : feld === "jahr" ? b.jahr : b.kuenstler;
    return alle.filter((v): v is { quelle: Quelle; wert: string | number } => v.wert !== null && v.wert !== undefined && v.wert !== "" && v.wert !== jetzt);
  }

  // Folge des Speicherns, kurz nach der letzten Taste
  $effect(() => {
    const n = titel.trim(), k = kuenstler.trim();
    folge = null;
    if (!b || !n) return;
    const uhr = setTimeout(() => {
      musikquelle.albumFolge(kennung, n, k).then((f) => { if (titel.trim() === n && kuenstler.trim() === k) folge = f; }).catch(() => {});
    }, 250);
    return () => clearTimeout(uhr);
  });

  async function suchen() {
    if (!b || !suche.trim()) return;
    sucht = true;
    suchFehler = "";
    try {
      treffer = await musikquelle.musikdienstAlben(suche.trim(), b.kuenstler, b.titel);
    } catch (f) {
      suchFehler = (f as Error).message || t("common.fehler");
      treffer = [];
    } finally {
      sucht = false;
    }
  }

  function waehlen(x: AlbumTreffer) {
    gewaehlt = x;
    titel = x.name;
    if (x.jahr) jahr = x.jahr;
    if (x.kuenstler) kuenstler = x.kuenstler;
  }

  async function speichern() {
    if (!b || !titel.trim()) return;
    speichert = true;
    try {
      const a = await musikquelle.albumSpeichern(kennung, { titel: titel.trim(), jahr: jahr || null, kuenstler: kuenstler.trim(), cover });
      actions.showToast(t("musik.albumGespeichert"), "success");
      musik.geaendert();
      onzu();
      if (a.id !== kennung) actions.navigateTo(`/musik/album/${a.id}`);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
    } finally {
      speichert = false;
    }
  }

  onMount(async () => {
    try {
      b = await musikquelle.albumBearbeitung(kennung);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
      onzu();
      return;
    }
    titel = b.titel;
    jahr = b.jahr;
    kuenstler = b.kuenstler;
    suche = `${b.kuenstler} ${b.gedeutet ?? b.titel}`.trim();
    void suchen();
  });
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt mu-bearbeiten ohne-quellen" role="dialog" aria-modal="true" aria-label={t("musik.albumBearbeiten")}>
    <div class="mu-be-kopf">
      <span class="mu-be-bild">{#if bildDa}<img src={musikquelle.albumBild(kennung)} alt="" onerror={() => (bildDa = false)} />{:else}<i class="fa-solid fa-compact-disc"></i>{/if}</span>
      <span><b>{t("musik.albumBearbeiten")}</b>
        {#if b}<small>{b.titel}{#if b.kuenstler}{` · ${b.kuenstler}`}{/if} · {t("musik.titelZahl", { n: b.titelzahl })}</small>{/if}</span>
      <button class="rund" type="button" aria-label={t("common.schliessen")} title={t("common.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button>
    </div>

    {#if b}
      <div class="mu-be-rollt">
        <div class="mu-be-felder">
          <h4>{t("musik.angaben")}</h4>
          <div class="mu-be-feld"><label class="mu-be-name" for="mu-ab-titel">{t("musik.feld_album")}</label>
            <span><span class="eingabe" class:anders={anders.titel()}><input id="mu-ab-titel" type="text" bind:value={titel} maxlength="300" /></span>
              {@render vorschlaege("titel", (w) => (titel = String(w)))}
              {#if folge?.ziel_id}
                <p class="mu-be-leise mu-kb-folge"><i class="fa-solid fa-code-merge"></i>{t("musik.albumZusammen", { n: folge.titelzahl, m: folge.ziel_titel })}</p>
              {/if}</span></div>
          <div class="mu-be-feld"><label class="mu-be-name" for="mu-ab-kuenstler">{t("musik.feld_albumkuenstler")}</label>
            <span><span class="eingabe" class:anders={anders.kuenstler()}><input id="mu-ab-kuenstler" type="text" bind:value={kuenstler} maxlength="300" placeholder={t("musik.sampler")} /></span>
              {@render vorschlaege("kuenstler", (w) => (kuenstler = String(w)))}</span></div>
          <div class="mu-be-feld"><label class="mu-be-name" for="mu-ab-jahr">{t("musik.feld_jahr")}</label>
            <span><span class="eingabe mu-ab-jahr" class:anders={anders.jahr()}><input id="mu-ab-jahr" type="number" min="1000" max="2999" value={jahr || ""}
                oninput={(e) => (jahr = Number((e.currentTarget as HTMLInputElement).value) || null)} /></span>
              {@render vorschlaege("jahr", (w) => (jahr = Number(w)))}</span></div>
          {#if gewaehlt?.bild}
            <div class="mu-be-feld"><span></span>
              <button type="button" class="mu-be-chip mu-be-cover" class:gewaehlt={coverNehmen} aria-pressed={coverNehmen} onclick={() => (coverNehmen = !coverNehmen)}>
                <span class="mu-be-bild mini" style:background-image={`url("${gewaehlt.vorschau}")`}></span>
                <i class="fa-{coverNehmen ? 'solid fa-square-check' : 'regular fa-square'}"></i>{t("musik.coverUebernehmen")}</button></div>
          {/if}
        </div>

        <div class="mu-be-suche">
          <h4>{t("musik.imArchivUndDienst")}</h4>
          <form class="mu-be-suchfeld" onsubmit={(e) => { e.preventDefault(); void suchen(); }}>
            <span class="eingabe"><input type="search" bind:value={suche} aria-label={t("musik.imArchivUndDienst")} /></span>
            <button class="knopf" type="submit" disabled={sucht}><i class="fa-solid fa-{sucht ? 'spinner fa-spin' : 'magnifying-glass'}"></i>{t("musik.suchenKnopf")}</button>
          </form>
          {#if suchFehler}<small class="mu-be-leise">{suchFehler}</small>
          {:else if treffer && !treffer.length}<small class="mu-be-leise">{t("musik.keineTreffer")}</small>{/if}
          {#each treffer ?? [] as x, i (i)}
            <button type="button" class="mu-be-treffer" class:gewaehlt={gewaehlt === x} onclick={() => waehlen(x)}>
              <span class="mu-be-bild klein">{#if x.vorschau}<img src={x.vorschau} alt="" loading="lazy" onerror={(e) => (e.currentTarget as HTMLImageElement).remove()} />{/if}<i class="fa-solid fa-compact-disc"></i></span>
              <span><b>{x.name}</b>
                <small><i class="fa-solid fa-{SYMBOL[x.quelle]}" title={t(`musik.quelle_${x.quelle}`)}></i> {x.kuenstler || t("musik.sampler")}{#if x.jahr}{` · ${x.jahr}`}{/if}{#if x.titelzahl}{` · ${t("musik.titelZahl", { n: x.titelzahl }`})}{/if}</small></span>
              <span class="mu-be-passt" class:an={x.passt}>{#if x.passt}<i class="fa-solid fa-check"></i>{/if}</span>
            </button>
          {/each}
        </div>
      </div>

      <div class="mu-be-fuss">
        <span class="mu-be-leise"><i class="fa-solid fa-circle-info"></i> {t("musik.albumSpeichernHinweis")}</span>
        <button class="knopf" type="button" onclick={onzu}>{t("musik.abbrechen")}</button>
        <button class="knopf primaer" type="button" disabled={speichert || !titel.trim() || (!geaendert && !cover)} onclick={speichern}>
          <i class="fa-solid fa-{speichert ? 'spinner fa-spin' : 'check'}"></i>{t("musik.speichern")}</button>
      </div>
    {:else}
      <p class="mu-be-leise"><i class="fa-solid fa-spinner fa-spin"></i></p>
    {/if}
  </div>
</div>

{#snippet vorschlaege(feld: "titel" | "jahr" | "kuenstler", setzen: (w: string | number) => void)}
  {@const alle = chips(feld)}
  {#if alle.length}
    <div class="mu-be-vorschlaege">
      {#each alle as v (v.quelle + v.wert)}
        <button type="button" class="mu-be-chip" title={t(`musik.quelle_${v.quelle}`)} onclick={() => setzen(v.wert)}>
          <i class="fa-solid fa-{SYMBOL[v.quelle]}"></i><b>{v.wert}</b></button>
      {/each}
    </div>
  {/if}
{/snippet}
