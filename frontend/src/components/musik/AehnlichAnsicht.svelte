<script lang="ts">
  // Ähnliches (RAD-182, Nutzer 18.12.2026): zum laufenden Titel, ohne Musik zur offenen Künstlerseite. Oben steht immer,
  // welcher Weg greift: die KI (Einbettungen der Leitstelle) oder der konventionelle (Genre, Jahr, Gäste) und warum.
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Aehnliches } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Cover from "./Cover.svelte";
  import TitelTasten from "./TitelTasten.svelte";

  let { kuenstlerId = null }: { kuenstlerId?: string | null } = $props();
  const titelId = $derived(laufenderTitel());
  let antwort = $state<Aehnliches | null>(null);
  let fehler = $state("");
  /** während die KI lernt, so oft neu fragen (Stand sichtbar, Wechsel zur KI ohne Zutun) */
  const NACHFRAGEN_MS = 15_000;

  $effect(() => {
    void musik.fassung;
    const bezug = titelId ? { titel: titelId } : kuenstlerId ? { kuenstler: kuenstlerId } : null;
    antwort = null;
    fehler = "";
    if (!bezug) return;
    let uhr: ReturnType<typeof setTimeout> | undefined;
    let aus = false;
    const holen = async () => {
      try {
        const a = await musikquelle.aehnliches(bezug.titel ?? null, bezug.kuenstler ?? null);
        if (aus) return;
        antwort = a;
        if (a.grund === "lernt") uhr = setTimeout(holen, NACHFRAGEN_MS);
      } catch (f) {
        if (!aus) fehler = (f as Error).message;
      }
    };
    void holen();
    return () => { aus = true; clearTimeout(uhr); };
  });
</script>

<section class="mu-aehnlich" aria-label={t("musik.aehnliches")}>
  {#if !titelId && !kuenstlerId}
    <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.aehnlichOhneBezug")}</div>
  {:else if fehler}
    <div class="mu-hinweis"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</div>
  {:else if !antwort}
    <div class="mu-hinweis"><i class="fa-solid fa-spinner fa-spin"></i></div>
  {:else}
    <div class="mu-aehnlich-weg" class:ki={antwort.weg === "ki"}>
      <i class="fa-solid fa-{antwort.weg === 'ki' ? 'circle-nodes' : 'tags'}"></i>
      <span><b>{t(antwort.weg === "ki" ? "musik.wegKi" : "musik.wegKonventionell")}</b>
        <small>{antwort.weg === "ki" ? antwort.modell : t(`musik.grund_${antwort.grund}`, { n: antwort.gelernt, von: antwort.gesamt })}</small>
        {#if antwort.meldung}<small class="mu-aehnlich-meldung"><i class="fa-solid fa-triangle-exclamation"></i> {antwort.meldung}</small>{/if}</span>
    </div>
    <div class="mu-aehnlich-liste">
      {#each antwort.titel as x (x.id)}
        <div class="mu-aehnlich-zeile" class:spielt={titelId === x.id}>
          <span class="mu-cover"><Cover albumId={x.album_id} /></span>
          <span class="titel"><b>{x.titel}</b><small>{x.kuenstler}</small></span>
          <TitelTasten titel={x} onspielen={() => spielen(antwort!.titel, x)} />
        </div>
      {:else}
        <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.aehnlichKeins")}</div>
      {/each}
    </div>
  {/if}
</section>
