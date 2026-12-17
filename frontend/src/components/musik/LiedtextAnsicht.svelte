<script lang="ts">
  // Liedtext zum laufenden Musiktitel (RAD-182, "Karaokemodus" = Liedtext mitlaufend): die aktuelle Zeile hervorgehoben
  // und in der Mitte gehalten; ein Klick auf eine Zeile springt dorthin. Ohne Zeitmarken steht der Text still da.
  // Rechner (rechte Spalte) und Telefon (Blatt) nutzen dieselbe Ansicht.
  import { t } from "../../lib/i18n.svelte.js";
  import { appState } from "../../lib/store.svelte.js";
  import { musikquelle, type Liedtext } from "../../lib/musik/quelle";
  import { laufenderTitel } from "../../lib/musik/spielen.svelte";
  import { aktuelleZeile } from "../../lib/musik/liedtext";
  import { anhaengen, tonelement } from "../../spieler/tonelement";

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
  $effect(() => {
    const i = jetzt;
    const zeile = feld?.querySelector<HTMLElement>(`[data-zeile="${i}"]`);
    if (!feld || !zeile) return;
    feld.scrollTo({ top: zeile.offsetTop - feld.clientHeight / 2 + zeile.clientHeight / 2, behavior: "smooth" });
  });

  function springen(ab: number | null) {
    if (ab !== null) tonelement().currentTime = ab;
  }
</script>

<section class="mu-liedtext" aria-label={t("musik.liedtext")}>
  {#if !titelId}
    <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.liedtextOhneMusik")}</div>
  {:else}
    <div class="mu-liedkopf">
      <span><b>{titel?.name ?? ""}</b><small>{titel?.station_name ?? ""}</small></span>
      <button type="button" class="rund" title={t("musik.liedtextNeu")} aria-label={t("musik.liedtextNeu")} disabled={laedt}
        onclick={() => titelId && holen(titelId, true)}><i class="fa-solid fa-rotate" class:fa-spin={laedt}></i></button>
    </div>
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
        <div class="mu-hinweis"><i class="fa-solid fa-microphone-slash"></i>{t("musik.liedtextKeiner")}</div>
      {:else}
        <div class="mu-hinweis"><i class="fa-solid fa-spinner fa-spin"></i>{t("musik.liedtextSucht")}</div>
      {/if}
    </div>
  {/if}
</section>
