<script lang="ts">
  import { untrack } from "svelte";
  // Liedtext zum laufenden Musiktitel (RAD-182, "Karaokemodus" = Liedtext mitlaufend): die aktuelle Zeile hervorgehoben
  // und in der Mitte gehalten; ein Klick auf eine Zeile springt dorthin. Ohne Zeitmarken steht der Text still da.
  // Rechner (rechte Spalte) und Telefon (Blatt) nutzen dieselbe Ansicht.
  import { t } from "../../lib/i18n.svelte.js";
  import { appState } from "../../lib/store.svelte.js";
  import { musikquelle, zeit as dauer, type Liedkandidat, type Liedtext } from "../../lib/musik/quelle";
  import { actions } from "../../lib/store.svelte.js";
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import LiedtextAbgleich from "./LiedtextAbgleich.svelte";
  import { liedhoeren } from "../../lib/musik/liedhoeren.svelte";
  import { laufenderTitel } from "../../lib/musik/spielen.svelte";
  import { aktuelleZeile } from "../../lib/musik/liedtext";
  import { anhaengen, tonelement } from "../../spieler/tonelement";

  /** schlicht (Telefon, Nutzer 18.12.2026: "keine Bearbeitung, sparsamer mit den Elementen"): nur der mitlaufende
   *  Text, ohne eigenen Kopf, Tasten und Bearbeitungswege; der Kopf des Blatts nennt schon den Liedtext */
  let { schlicht = false }: { schlicht?: boolean } = $props();

  const titelId = $derived(laufenderTitel());
  const titel = $derived(titelId ? (appState.currentRecording as { name?: string; station_name?: string } | null) : null);
  let text = $state<Liedtext | null>(null);
  let laedt = $state(false);
  let fehler = $state("");
  let zeit = $state(0);
  let feld: HTMLElement | undefined = $state();

  async function holen(id: string, neu = false) {
    laedt = true;
    fehler = "";
    try {
      const r = await musikquelle.liedtext(id, neu);
      if (id === titelId) text = r;
    } catch (f) {
      if (id === titelId) { fehler = (f as Error).message; text = null; }
    } finally {
      laedt = false;
    }
  }

  $effect(() => {
    const id = titelId;
    text = null;
    if (id) void holen(id);
  });

  $effect(() => {
    const ton = tonelement();
    const stellen = () => (zeit = ton.currentTime || 0);
    stellen();
    return anhaengen({ timeupdate: stellen, seeked: stellen });
  });

  const jetzt = $derived(text?.zeitlich ? aktuelleZeile(text.zeilen, zeit) : -1);

  // die aktuelle Zeile mittig halten, ohne die Seite zu rollen
  // vor der ersten Zeile (Titelanfang, neuer Titel) steht das Feld oben (Nutzer 18.12.2026: blieb am Ende des alten Titels)
  $effect(() => {
    const i = jetzt;
    if (!feld) return;
    const zeile = i >= 0 ? feld.querySelector<HTMLElement>(`[data-zeile="${i}"]`) : null;
    if (!zeile) { feld.scrollTo({ top: 0, behavior: "smooth" }); return; }
    feld.scrollTo({ top: zeile.offsetTop - feld.clientHeight / 2 + zeile.clientHeight / 2, behavior: "smooth" });
  });

  // ein neuer Text (anderer Titel, anderer Treffer) springt ohne Rollbewegung an seine Stelle: oben oder, mitten im
  // Titel geöffnet, gleich an die laufende Zeile
  $effect(() => {
    void text;
    const f = feld;
    if (!f) return;
    const i = untrack(() => jetzt);
    const zeile = i >= 0 ? f.querySelector<HTMLElement>(`[data-zeile="${i}"]`) : null;
    f.scrollTop = zeile ? zeile.offsetTop - f.clientHeight / 2 + zeile.clientHeight / 2 : 0;
  });

  // Falscher Liedtext (Nutzer 18.12.2026): andere Treffer wählen (mit Vorschau), von Hand bearbeiten oder entfernen.
  // Gewähltes und Bearbeitetes gilt fest; "Neu suchen" fragt den Dienst wieder automatisch.
  type Modus = "lesen" | "wahl" | "bearbeiten" | "abgleich";
  let modus = $state<Modus>("lesen");
  let suche = $state("");
  let kandidaten = $state<Liedkandidat[] | null>(null);
  let gewaehlt = $state<Liedkandidat | null>(null);
  let entwurf = $state("");

  $effect(() => {
    const id = titelId;
    modus = "lesen";
    vorlage = null;
    if (id && !schlicht) void liedhoeren.laden(id).catch(() => undefined);
  });

  // Aus dem Gesang hören (RAD-182): das Ergebnis ist ein Vorschlag und öffnet sich zum Prüfen im Abgleich
  let vorlage = $state<Liedtext | null>(null);
  const hoeren = $derived(titelId ? liedhoeren.von(titelId) : null);
  const hoertGerade = $derived(!!titelId && liedhoeren.hoert(titelId));

  function vorschlagOeffnen() {
    const v = hoeren?.vorschlag;
    if (!v) return;
    vorlage = { herkunft: "hand", zeitlich: true, zeilen: v.zeilen };
    modus = "abgleich";
  }

  async function hoerenStarten() {
    if (!titelId) return;
    try {
      await liedhoeren.starten(titelId);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  function ohrGedrueckt() {
    if (!titelId) return;
    if (hoertGerade) void liedhoeren.stoppen(titelId);
    else if (hoeren?.vorschlag) vorschlagOeffnen();
    else void hoerenStarten();
  }

  $effect(() => {
    if (schlicht) return;
    liedhoeren.fertig = (id, vorschlag, fehlerText) => {
      if (fehlerText) { actions.showToast(t("musik.gehoertFehler", { fehler: fehlerText }), "error"); return; }
      if (!vorschlag) return;
      actions.showToast(t("musik.gehoertFertig", { n: vorschlag.zeilen.length }), "success");
      if (id === untrack(() => titelId) && untrack(() => modus) === "lesen") vorschlagOeffnen();
    };
    return () => { liedhoeren.fertig = null; };
  });

  async function treffer(q?: string) {
    if (!titelId) return;
    kandidaten = null;
    gewaehlt = null;
    try {
      kandidaten = await musikquelle.liedkandidaten(titelId, q);
    } catch (f) {
      kandidaten = [];
      actions.showToast((f as Error).message, "error");
    }
  }

  function wahlOeffnen() {
    suche = "";
    modus = "wahl";
    void treffer();
  }

  /** zurück in LRC, damit die Zeitmarken beim Bearbeiten erhalten bleiben */
  function alsText(l: Liedtext): string {
    const marke = (s: number) => `[${String(Math.floor(s / 60)).padStart(2, "0")}:${(s % 60).toFixed(2).padStart(5, "0")}]`;
    return l.zeilen.map((z) => (z.ab !== null ? marke(z.ab) : "") + z.text).join("\n");
  }

  function bearbeitenOeffnen() {
    entwurf = text ? alsText(text) : "";
    modus = "bearbeiten";
  }

  async function uebernehmen(neu: string) {
    if (!titelId) return;
    try {
      text = await musikquelle.liedtextVonHand(titelId, neu);
      modus = "lesen";
      vorlage = null;
      actions.showToast(t("musik.liedtextGespeichert"), "success");
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function entfernen() {
    if (!titelId) return;
    try {
      text = await musikquelle.liedtextVerwerfen(titelId);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  function springen(ab: number | null) {
    if (ab !== null) tonelement().currentTime = ab;
  }
</script>

<section class="mu-liedtext" class:schlicht aria-label={t("musik.liedtext")}>
  {#if !titelId}
    <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.liedtextOhneMusik")}</div>
  {:else}
    {#if !schlicht}
    <div class="mu-liedkopf">
      <span><b>{titel?.name ?? ""}</b><small>{titel?.station_name ?? ""}</small></span>
      <span class="mu-liedtasten">
      <button type="button" class="rund" title={t("musik.liedtextNeu")} aria-label={t("musik.liedtextNeu")} disabled={laedt}
        onclick={() => { modus = "lesen"; if (titelId) void holen(titelId, true); }}><i class="fa-solid fa-rotate" class:fa-spin={laedt}></i></button>
      <button type="button" class="rund" class:aktiv={modus === "wahl"} title={t("musik.liedtextAndere")} aria-label={t("musik.liedtextAndere")}
        onclick={() => (modus === "wahl" ? (modus = "lesen") : wahlOeffnen())}><i class="fa-solid fa-list-check"></i></button>
      <button type="button" class="rund" class:aktiv={hoertGerade}
        title={hoertGerade ? t("musik.hoerenStoppen") : hoeren?.vorschlag ? t("musik.gehoertPruefen") : t("musik.liedtextHoeren")}
        aria-label={hoertGerade ? t("musik.hoerenStoppen") : hoeren?.vorschlag ? t("musik.gehoertPruefen") : t("musik.liedtextHoeren")}
        onclick={ohrGedrueckt}><i class="fa-solid {hoertGerade ? 'fa-spinner fa-spin' : 'fa-ear-listen'}"></i></button>
      <button type="button" class="rund" class:aktiv={modus === "abgleich"} title={t("musik.liedtextAbgleichen")} aria-label={t("musik.liedtextAbgleichen")}
        disabled={!text} onclick={() => { vorlage = null; modus = modus === "abgleich" ? "lesen" : "abgleich"; }}><i class="fa-solid fa-sliders"></i></button>
      <button type="button" class="rund" class:aktiv={modus === "bearbeiten"} title={t("musik.liedtextBearbeiten")} aria-label={t("musik.liedtextBearbeiten")}
        onclick={() => (modus === "bearbeiten" ? (modus = "lesen") : bearbeitenOeffnen())}><i class="fa-solid fa-pen"></i></button>
      <HaltenTaste klasse="rund" titel={`${t("musik.langeDruecken")}\n${t("musik.liedtextEntfernenHinweis")}`} gesperrt={!text?.zeilen.length}
        onausgeloest={entfernen}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
      </span>
    </div>
    {/if}
    {#if hoertGerade && !schlicht}
      <div class="mu-hinweis"><i class="fa-solid fa-ear-listen"></i>{t("musik.liedtextHoertZu")}{hoeren?.auftrag?.schritt ? `: ${hoeren.auftrag.schritt}` : ""}</div>
    {/if}
    {#if modus === "wahl"}
      <div class="mu-liedwahl">
        <form class="auswahl rh-suchfeld" onsubmit={(e) => { e.preventDefault(); void treffer(suche.trim() || undefined); }}>
          <label class="suche"><i class="fa-solid fa-magnifying-glass"></i>
            <input type="search" bind:value={suche} maxlength="300" placeholder={t("musik.liedtextSuchfeld")} aria-label={t("musik.liedtextSuchfeld")} /></label></form>
        <div class="mu-liedtreffer">
          {#if kandidaten === null}<div class="mu-hinweis"><i class="fa-solid fa-spinner fa-spin"></i>{t("musik.liedtextSucht")}</div>
          {:else if !kandidaten.length}<div class="mu-hinweis"><i class="fa-solid fa-microphone-slash"></i>{t("musik.liedtextKeiner")}</div>
          {:else}
            {#each kandidaten as k, i (i)}
              <button type="button" class="mu-liedkandidat" class:aktiv={gewaehlt === k} onclick={() => (gewaehlt = k)}>
                <span><b>{k.titel}</b><small>{k.kuenstler}{k.album ? ` · ${k.album}` : ""}</small></span>
                {#if k.zeitlich}<i class="fa-solid fa-clock" title={t("musik.liedtextMitZeit")}></i>{/if}
                <span class="laenge">{k.dauer_s ? dauer(k.dauer_s) : ""}</span></button>
            {/each}
          {/if}
        </div>
        {#if gewaehlt}
          <pre class="mu-liedvorschau">{gewaehlt.text.replace(/\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\]/g, "")}</pre>
          <div class="mu-akt"><button type="button" class="knopf" onclick={() => (modus = "lesen")}>{t("musik.abbrechen")}</button>
            <button type="button" class="knopf primaer" onclick={() => uebernehmen(gewaehlt!.text)}>{t("musik.liedtextUebernehmen")}</button></div>
        {/if}
      </div>
    {:else if modus === "abgleich" && (vorlage ?? text)}
      {#key `${titelId}|${vorlage ? hoeren?.vorschlag?.gehoert_am : ""}`}<LiedtextAbgleich text={(vorlage ?? text)!} gehoert={!!vorlage}
        onhoeren={hoertGerade ? undefined : () => { modus = "lesen"; void hoerenStarten(); }}
        onspeichern={uebernehmen} onabbrechen={() => { vorlage = null; modus = "lesen"; }} />{/key}
    {:else if modus === "bearbeiten"}
      <div class="mu-liedwahl">
        <span class="eingabe mu-liedfeld"><textarea bind:value={entwurf} spellcheck="false" aria-label={t("musik.liedtextBearbeiten")}></textarea></span>
        <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.liedtextBearbeitenHilfe")}</div>
        <div class="mu-akt"><button type="button" class="knopf" onclick={() => (modus = "lesen")}>{t("musik.abbrechen")}</button>
          <button type="button" class="knopf primaer" disabled={!entwurf.trim()} onclick={() => uebernehmen(entwurf)}>{t("musik.speichern")}</button></div>
      </div>
    {:else}
    <div class="mu-liedzeilen" bind:this={feld}>
      {#if fehler}
        <div class="mu-hinweis"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</div>
      {:else if text && text.zeilen.length}
        {#each text.zeilen as z, i (i)}
          {#if text.zeitlich}
            <button type="button" class="mu-liedzeile" class:jetzt={i === jetzt} class:vorbei={i < jetzt} data-zeile={i}
              onclick={() => springen(z.ab)}>{z.text || "\u00a0"}</button>
          {:else}
            <p class="mu-liedzeile still">{z.text || "\u00a0"}</p>
          {/if}
        {/each}
        {#if !text.zeitlich}<div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.liedtextOhneZeit")}</div>{/if}
      {:else if text}
        <div class="mu-liedleer">
          <div class="mu-hinweis"><i class="fa-solid fa-microphone-slash"></i>{t("musik.liedtextKeiner")}</div>
          {#if !schlicht}<div class="mu-akt mu-liedwege">
            <button type="button" class="knopf" onclick={wahlOeffnen}><i class="fa-solid fa-list-check"></i>{t("musik.liedtextAndere")}</button>
            <button type="button" class="knopf" onclick={bearbeitenOeffnen}><i class="fa-solid fa-pen"></i>{t("musik.liedtextSelbst")}</button>
            <button type="button" class="knopf" onclick={() => (modus = "abgleich")}><i class="fa-solid fa-sliders"></i>{t("musik.liedtextAbgleichen")}</button>
            {#if hoeren?.vorschlag}
              <button type="button" class="knopf" onclick={vorschlagOeffnen}><i class="fa-solid fa-ear-listen"></i>{t("musik.gehoertPruefen")}</button>
            {:else}
              <button type="button" class="knopf" disabled={hoertGerade} onclick={hoerenStarten}><i class="fa-solid fa-ear-listen"></i>{t("musik.liedtextHoeren")}</button>
            {/if}
          </div>{/if}
        </div>
      {:else}
        <div class="mu-liedleer"><div class="mu-hinweis"><i class="fa-solid fa-spinner fa-spin"></i>{t("musik.liedtextSucht")}</div></div>
      {/if}
    </div>
    {/if}
  {/if}
</section>
