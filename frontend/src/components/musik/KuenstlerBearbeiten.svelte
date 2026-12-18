<script lang="ts">
  // Künstler bearbeiten (RAD-182, 18.12.2026: "außerdem fehlt die auswahl der bearbeitung, wie sie bei den titel selbst ist
  // inkl der gesamten suche mit vorschlägen"): Aufbau wie Titel bearbeiten. Links der Name mit Vorschlägen (gedeutet, in den
  // Titeln genannt, bekannte Schreibweisen, gewählter Treffer) und der Folge des Speicherns, rechts die Suche im Musikdienst.
  // Trägt ein anderer Künstler den Namen schon, werden beide eins; das Bild des Treffers kommt auf Wunsch mit.
  import { onMount } from "svelte";
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type KuenstlerBearbeitung, type KuenstlerTreffer, type Umbenennung } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { kennung, onzu }: { kennung: string; onzu: () => void } = $props();

  type Quelle = "gedeutet" | "titel" | "schreibweise" | "dienst";
  const SYMBOL: Record<Quelle, string> = { gedeutet: "wand-magic-sparkles", titel: "music", schreibweise: "spell-check", dienst: "globe" };

  let b = $state<KuenstlerBearbeitung | null>(null);
  let neu = $state("");
  let folge = $state<Umbenennung | null>(null);
  let suche = $state("");
  let treffer = $state<KuenstlerTreffer[] | null>(null);
  let sucht = $state(false);
  let suchFehler = $state("");
  let gewaehlt = $state<KuenstlerTreffer | null>(null);
  let bildNehmen = $state(true);
  let speichert = $state(false);
  /** der Künstler hat ein Bild (sonst zeigt der Kopf das Symbol) */
  let bildDa = $state(true);

  const geaendert = $derived(!!b && neu.trim() !== "" && neu.trim() !== b.name);
  const bild = $derived(gewaehlt?.bild && bildNehmen ? gewaehlt.bild : null);

  const vorschlaege = $derived.by(() => {
    if (!b) return [];
    const alle: { quelle: Quelle; wert: string }[] = [
      ...(b.gedeutet ? [{ quelle: "gedeutet" as Quelle, wert: b.gedeutet }] : []),
      ...(b.aus_titeln ? [{ quelle: "titel" as Quelle, wert: b.aus_titeln }] : []),
      ...b.schreibweisen.map((wert) => ({ quelle: "schreibweise" as Quelle, wert })),
      ...(gewaehlt ? [{ quelle: "dienst" as Quelle, wert: gewaehlt.name }] : []),
    ];
    return alle.filter((v, i) => v.wert !== b!.name && alle.findIndex((x) => x.wert === v.wert) === i);
  });

  // Folge des neuen Namens, kurz nach der letzten Taste
  $effect(() => {
    const n = neu.trim();
    folge = null;
    if (!b || !n || n === b.name) return;
    const uhr = setTimeout(() => {
      musikquelle.umbenennenVorschau(kennung, n).then((f) => { if (neu.trim() === n) folge = f; }).catch(() => {});
    }, 250);
    return () => clearTimeout(uhr);
  });

  async function suchen() {
    if (!b || !suche.trim()) return;
    sucht = true;
    suchFehler = "";
    try {
      treffer = await musikquelle.musikdienstKuenstler(suche.trim(), b.name);
    } catch (f) {
      suchFehler = (f as Error).message || t("common.fehler");
      treffer = [];
    } finally {
      sucht = false;
    }
  }

  function waehlen(x: KuenstlerTreffer) {
    gewaehlt = x;
    neu = x.name;
  }

  async function speichern() {
    if (!b) return;
    speichert = true;
    try {
      const f = geaendert ? await musikquelle.umbenennen(kennung, neu.trim()) : null;
      const ziel = f?.ziel_id ?? kennung;
      if (bild) await musikquelle.bildAusNetz("kuenstler", ziel, bild);
      actions.showToast(t("musik.kuenstlerGespeichert"), "success");
      musik.geaendert();
      onzu();
      if (f?.ziel_id) actions.navigateTo(`/musik/kuenstler/${f.ziel_id}`);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
    } finally {
      speichert = false;
    }
  }

  onMount(async () => {
    try {
      b = await musikquelle.kuenstlerBearbeitung(kennung);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
      onzu();
      return;
    }
    neu = b.name;
    suche = b.aus_titeln ?? b.gedeutet ?? b.name;
    void suchen();
  });
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt mu-bearbeiten ohne-quellen" role="dialog" aria-modal="true" aria-label={t("musik.kuenstlerBearbeiten")}>
    <div class="mu-be-kopf">
      <span class="mu-be-bild">{#if bildDa}<img src={musikquelle.kuenstlerBild(kennung)} alt="" onerror={() => (bildDa = false)} />{:else}<i class="fa-solid fa-user"></i>{/if}</span>
      <span><b>{t("musik.kuenstlerBearbeiten")}</b>
        {#if b}<small>{b.name} · {t("musik.titelZahl", { n: b.titelzahl })} · {t("musik.albenZahl", { n: b.albenzahl })}</small>{/if}</span>
      <button class="rund" type="button" aria-label={t("common.schliessen")} title={t("common.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button>
    </div>

    {#if b}
      <div class="mu-be-rollt">
        <div class="mu-be-felder">
          <h4>{t("musik.angaben")}</h4>
          <div class="mu-be-feld"><label class="mu-be-name" for="mu-kb-name">{t("musik.kuenstlerName")}</label>
            <span><span class="eingabe" class:anders={geaendert}><input id="mu-kb-name" type="text" bind:value={neu} maxlength="300" /></span>
              {#if vorschlaege.length}
                <div class="mu-be-vorschlaege">
                  {#each vorschlaege as v (v.quelle + v.wert)}
                    <button type="button" class="mu-be-chip" class:gewaehlt={neu.trim() === v.wert} title={t(`musik.quelle_${v.quelle}`)} onclick={() => (neu = v.wert)}>
                      <i class="fa-solid fa-{SYMBOL[v.quelle]}"></i><b>{v.wert}</b></button>
                  {/each}
                </div>
              {/if}
              {#if folge}
                <p class="mu-be-leise mu-kb-folge"><i class="fa-solid fa-{folge.ziel_id ? 'code-merge' : 'pen'}"></i>
                  {folge.ziel_id ? t("musik.umbenennenZusammen", { name: folge.neu, n: folge.titelzahl, m: folge.ziel_titel }) : t("musik.umbenennenNur", { alt: folge.alt, neu: folge.neu })}</p>
              {/if}</span></div>
          {#if gewaehlt?.bild}
            <div class="mu-be-feld"><span></span>
              <button type="button" class="mu-be-chip mu-be-cover" class:gewaehlt={bildNehmen} aria-pressed={bildNehmen} onclick={() => (bildNehmen = !bildNehmen)}>
                <span class="mu-be-bild mini" style:background-image={`url("${gewaehlt.vorschau}")`}></span>
                <i class="fa-{bildNehmen ? 'solid fa-square-check' : 'regular fa-square'}"></i>{t("musik.bildUebernehmen")}</button></div>
          {/if}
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
              <span class="mu-be-bild klein" style:background-image={x.vorschau ? `url("${x.vorschau}")` : undefined}>{#if !x.vorschau}<i class="fa-solid fa-user"></i>{/if}</span>
              <span><b>{x.name}</b><small>{t("musik.kuenstlerTrefferZahlen", { alben: x.alben, fans: x.fans.toLocaleString() })}</small></span>
              <span class="mu-be-passt" class:an={x.passt}>{#if x.passt}<i class="fa-solid fa-check"></i>{/if}</span>
            </button>
          {/each}
        </div>
      </div>

      <div class="mu-be-fuss">
        <span class="mu-be-leise"><i class="fa-solid fa-circle-info"></i> {t("musik.kuenstlerSpeichernHinweis")}</span>
        <button class="knopf" type="button" onclick={onzu}>{t("musik.abbrechen")}</button>
        <button class="knopf primaer" type="button" disabled={speichert || (!geaendert && !bild) || (geaendert && !folge)} onclick={speichern}>
          <i class="fa-solid fa-{speichert ? 'spinner fa-spin' : 'check'}"></i>{t("musik.speichern")}</button>
      </div>
    {:else}
      <p class="mu-be-leise"><i class="fa-solid fa-spinner fa-spin"></i></p>
    {/if}
  </div>
</div>
