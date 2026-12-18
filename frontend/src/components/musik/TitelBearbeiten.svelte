<script lang="ts">
  // Titel bearbeiten (RAD-182, Entwurf 03): links die Angaben, unter jedem Feld Vorschläge zum Übernehmen (aus der Datei,
  // aus dem jetzigen Titel gedeutet, aus dem gewählten Treffer des Musikdiensts), rechts die Suche im Musikdienst. Ein
  // gewählter Treffer füllt die Felder als Vorschlag; geändert wird erst mit Speichern. Am Telefon stehen die Spalten
  // untereinander.
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { onMount } from "svelte";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, zeit, type Angabenfeld, type Bearbeitung, type TitelAngaben, type Treffer, type Vorschlag } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { titelId, albumId = null }: { titelId: string; albumId?: string | null } = $props();

  type Quelle = "datei" | "gedeutet" | "dienst";
  const SYMBOL: Record<Quelle, string> = { datei: "file-audio", gedeutet: "wand-magic-sparkles", dienst: "globe" };
  const TEXTFELDER: Angabenfeld[] = ["titel", "zusatz", "kuenstler", "gaeste", "album", "albumkuenstler"];
  const ZAHLFELDER: Angabenfeld[] = ["nummer", "scheibe", "jahr"];

  let b = $state<Bearbeitung | null>(null);
  let werte = $state<TitelAngaben | null>(null);
  let datei = $state<Vorschlag | null>(null);
  let dateiFehler = $state("");
  let suche = $state("");
  let treffer = $state<Treffer[] | null>(null);
  let sucht = $state(false);
  let suchFehler = $state("");
  let gewaehlt = $state<Treffer | null>(null);
  let speichert = $state(false);
  /** das Cover des gewählten Treffers mit übernehmen (Nutzer 18.12.2026) */
  let coverNehmen = $state(true);
  const cover = $derived(gewaehlt?.cover && coverNehmen && werte?.album.trim() ? gewaehlt.cover : null);

  const zu = () => (musik.bearbeiten = null);

  const quellen = $derived<Record<Quelle, Vorschlag | null>>({
    datei, gedeutet: b?.gedeutet ?? null, dienst: gewaehlt?.angaben ?? null,
  });

  /** gleich, ohne Rücksicht auf leer gegen 0 oder null */
  const gleich = (a: unknown, c: unknown) => String(a ?? "").trim() === String(c ?? "").trim() || (!a && !c);

  function vorschlaege(feld: Angabenfeld): { quelle: Quelle; wert: string | number }[] {
    const da: { quelle: Quelle; wert: string | number }[] = [];
    for (const quelle of ["datei", "gedeutet", "dienst"] as Quelle[]) {
      const wert = quellen[quelle]?.[feld];
      if (wert === null || wert === undefined || wert === "" || !b || gleich(wert, b.jetzt[feld])) continue;
      if (!da.some((d) => gleich(d.wert, wert))) da.push({ quelle, wert });
    }
    return da;
  }

  function setzen(feld: Angabenfeld, wert: string | number | null) {
    if (!werte) return;
    (werte as Record<Angabenfeld, unknown>)[feld] = wert;
  }

  function allesAus(quelle: Quelle) {
    const v = quellen[quelle];
    if (!v || !werte) return;
    for (const [feld, wert] of Object.entries(v) as [Angabenfeld, string | number | null][]) {
      if (wert !== null && wert !== undefined && wert !== "") setzen(feld, wert);
    }
  }

  function waehlen(x: Treffer) {
    gewaehlt = x;
    allesAus("dienst");
  }

  async function suchen() {
    if (!b || !suche.trim()) return;
    sucht = true;
    suchFehler = "";
    try {
      treffer = await musikquelle.musikdienst(suche.trim(), b.dauer_s, b.gedeutet.titel ?? b.jetzt.titel);
    } catch (f) {
      suchFehler = (f as Error).message || t("common.fehler");
      treffer = [];
    } finally {
      sucht = false;
    }
  }

  async function speichern() {
    if (!b || !werte || !werte.titel.trim() || !werte.kuenstler.trim()) return;
    speichert = true;
    try {
      await musikquelle.titelSpeichern(b.titel_id, { ...werte, jahr: werte.jahr || null }, b.album_id, b.fassung_id, cover);
      actions.showToast(t("musik.gespeichert"), "success");
      musik.geaendert();
      zu();
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
    } finally {
      speichert = false;
    }
  }

  onMount(async () => {
    try {
      b = await musikquelle.bearbeitung(titelId, albumId);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
      zu();
      return;
    }
    werte = { ...b.jetzt };
    suche = `${b.gedeutet.kuenstler ?? b.jetzt.kuenstler} ${b.gedeutet.titel ?? b.jetzt.titel}`;
    void suchen();
    musikquelle.angabenDerDatei(titelId).then((v) => (datei = v)).catch((f) => (dateiFehler = (f as Error).message));
  });

  const geaendert = (feld: Angabenfeld) => !!b && !!werte && !gleich(werte[feld], b.jetzt[feld]);
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") zu(); }} />

<div class="rh-geteilt-schleier mu-be-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) zu(); }}>
  <div class="rh-geteilt mu-bearbeiten" role="dialog" aria-modal="true" aria-label={t("musik.bearbeitenKopf")}>
    <div class="mu-be-kopf">
      <span class="mu-be-bild" style:background-image={b?.album_id ? `url("${musikquelle.albumBild(b.album_id)}")` : undefined}><i class="fa-solid fa-compact-disc"></i></span>
      <span><b>{t("musik.bearbeitenKopf")}</b>
        {#if b}<small>{b.jetzt.titel} · {b.jetzt.kuenstler}</small><small>{b.pfad} · {b.guete} · {zeit(b.dauer_s)}</small>{/if}</span>
      <button class="rund" type="button" aria-label={t("common.schliessen")} title={t("common.schliessen")} onclick={zu}><i class="fa-solid fa-xmark"></i></button>
    </div>

    {#if b && werte}
      <div class="mu-be-quellen"><span class="mu-be-etikett">{t("musik.allesAus")}</span>
        <button class="knopf" type="button" disabled={!datei} title={dateiFehler || undefined} onclick={() => allesAus("datei")}>
          <i class="fa-solid fa-{datei || dateiFehler ? SYMBOL.datei : 'spinner fa-spin'}"></i>{t("musik.ausDatei")}</button>
        <button class="knopf" type="button" onclick={() => allesAus("gedeutet")}><i class="fa-solid fa-{SYMBOL.gedeutet}"></i>{t("musik.ausGedeutet")}</button>
        <button class="knopf" type="button" disabled={!gewaehlt} onclick={() => allesAus("dienst")}><i class="fa-solid fa-{SYMBOL.dienst}"></i>{t("musik.ausTreffer")}</button>
      </div>

      <div class="mu-be-rollt">
        <div class="mu-be-felder">
          <h4>{t("musik.angaben")}</h4>
          {#each TEXTFELDER as feld (feld)}
            {@render zeile(feld)}
            {#if feld === "album" && gewaehlt?.cover}
              <div class="mu-be-feld"><span></span>
                <button type="button" class="mu-be-chip mu-be-cover" class:gewaehlt={coverNehmen} aria-pressed={coverNehmen} onclick={() => (coverNehmen = !coverNehmen)}>
                  <span class="mu-be-bild mini" style:background-image={`url("${gewaehlt.vorschau}")`}></span>
                  <i class="fa-{coverNehmen ? 'solid fa-square-check' : 'regular fa-square'}"></i>{t("musik.coverUebernehmen")}</button></div>
            {/if}
          {/each}
          <div class="mu-be-feld"><span class="mu-be-name">{t("musik.feld_nummer")} · {t("musik.feld_scheibe")} · {t("musik.feld_jahr")}</span>
            <div><div class="mu-be-zahlen">
              {#each ZAHLFELDER as feld (feld)}
                <span class="eingabe" class:anders={geaendert(feld)}><input type="number" min="0" aria-label={t(`musik.feld_${feld}`)} placeholder={t(`musik.feld_${feld}`)}
                  value={werte[feld] || ""} oninput={(e) => setzen(feld, Number((e.currentTarget as HTMLInputElement).value) || (feld === "jahr" ? null : feld === "scheibe" ? 1 : 0))} /></span>
              {/each}
            </div>{@render chips(ZAHLFELDER)}</div></div>
          {@render zeile("genre")}
        </div>

        <div class="mu-be-suche">
          <h4>{t("musik.imMusikdienst")}</h4>
          <form class="mu-be-suchfeld" onsubmit={(e) => { e.preventDefault(); void suchen(); }}>
            <span class="eingabe"><input type="search" bind:value={suche} aria-label={t("musik.imMusikdienst")} /></span>
            <button class="knopf" type="submit" disabled={sucht}><i class="fa-solid fa-{sucht ? 'spinner fa-spin' : 'magnifying-glass'}"></i>{t("musik.suchenKnopf")}</button>
          </form>
          {#if suchFehler}<small class="mu-be-leise">{suchFehler}</small>
          {:else if treffer && !treffer.length}<small class="mu-be-leise">{t("musik.keineTreffer")}</small>{/if}
          {#each treffer ?? [] as x, i (i)}
            <button type="button" class="mu-be-treffer" class:gewaehlt={gewaehlt === x} onclick={() => waehlen(x)}>
              <span class="mu-be-bild klein" style:background-image={x.vorschau ? `url("${x.vorschau}")` : undefined}>{#if !x.vorschau}<i class="fa-solid fa-compact-disc"></i>{/if}</span>
              <span><b>{x.name}</b>
                <small>{x.art === "album" ? t("musik.feld_album") : x.kuenstler}{#if x.art === "album"}{` · ${x.kuenstler}`}{:else if x.album}{` · ${x.album}`}{/if}{#if x.jahr}{` · ${x.jahr}`}{/if}{#if x.genre}{` · ${x.genre}`}{/if}</small></span>
              <span class="mu-be-passt" class:an={x.passt}>{#if x.art === "titel" && x.dauer_s}{zeit(x.dauer_s)}{/if}{#if x.passt} <i class="fa-solid fa-check"></i>{/if}</span>
            </button>
          {/each}
        </div>
      </div>

      <div class="mu-be-fuss">
        <span class="mu-be-leise"><i class="fa-solid fa-circle-info"></i> {t("musik.speichernHinweis")}</span>
        <button class="knopf" type="button" onclick={zu}>{t("musik.abbrechen")}</button>
        <button class="knopf primaer" type="button" disabled={speichert || !werte.titel.trim() || !werte.kuenstler.trim()} onclick={speichern}>
          <i class="fa-solid fa-{speichert ? 'spinner fa-spin' : 'check'}"></i>{t("musik.speichern")}</button>
      </div>
    {:else}
      <p class="mu-be-leise"><i class="fa-solid fa-spinner fa-spin"></i></p>
    {/if}
  </div>
</div>

{#snippet chips(felder: Angabenfeld[])}
  {@const alle = felder.flatMap((feld) => vorschlaege(feld).map((v) => ({ ...v, feld })))}
  {#if alle.length}
    <div class="mu-be-vorschlaege">
      {#each alle as v (v.feld + v.quelle)}
        <button type="button" class="mu-be-chip" class:gewaehlt={!!werte && gleich(werte[v.feld], v.wert)} title={t(`musik.quelle_${v.quelle}`)}
          onclick={() => setzen(v.feld, v.wert)}>
          <i class="fa-solid fa-{SYMBOL[v.quelle]}"></i>{#if felder.length > 1}{t(`musik.feld_${v.feld}`)} {/if}<b>{v.wert}</b></button>
      {/each}
    </div>
  {/if}
{/snippet}

{#snippet zeile(feld: Angabenfeld)}
  {#if werte}
    <div class="mu-be-feld"><label class="mu-be-name" for="mu-be-{feld}">{t(`musik.feld_${feld}`)}</label>
      <span><span class="eingabe" class:anders={geaendert(feld)}><input id="mu-be-{feld}" type="text" value={werte[feld] ?? ""}
          placeholder={feld === "albumkuenstler" ? werte.kuenstler : ""} oninput={(e) => setzen(feld, (e.currentTarget as HTMLInputElement).value)} /></span>
        {@render chips([feld])}</span></div>
  {/if}
{/snippet}
