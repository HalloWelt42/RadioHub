<script lang="ts">
  // Ähnliches (RAD-182, Nutzer 18.12.2026): zum laufenden Titel, ohne Musik zur offenen Künstlerseite. Die Methode wählt die
  // zweite Tastenzeile (Merkmale, Verlauf, Liedtext; gespeichert); darunter steht immer, was greift und warum: die gewählte
  // Methode, die Merkmale als Ersatz oder der konventionelle Weg (Genre, Jahr, Gäste).
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Aehnliches, type AehnlichMethode } from "../../lib/musik/quelle";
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
  const SCHLUESSEL = "radiohub_musik_aehnlich";
  const METHODEN: { id: AehnlichMethode; symbol: string; text: string }[] = [
    { id: "merkmale", symbol: "tags", text: "musik.methodeMerkmale" },
    { id: "verlauf", symbol: "clock-rotate-left", text: "musik.methodeVerlauf" },
    { id: "liedtext", symbol: "microphone-lines", text: "musik.methodeLiedtext" },
  ];
  const gespeichert = localStorage.getItem(SCHLUESSEL);
  let methode = $state<AehnlichMethode>(METHODEN.some((m) => m.id === gespeichert) ? (gespeichert as AehnlichMethode) : "merkmale");
  function waehlen(neu: AehnlichMethode) {
    methode = neu;
    localStorage.setItem(SCHLUESSEL, neu);
  }
  const SYMBOL = { ki: "tags", verlauf: "clock-rotate-left", liedtext: "microphone-lines", konventionell: "scale-balanced" } as const;
  const WEG = { ki: "musik.wegKi", verlauf: "musik.wegVerlauf", liedtext: "musik.wegLiedtext", konventionell: "musik.wegKonventionell" } as const;
  function erklaerung(a: Aehnliches): string {
    if (a.weg === "verlauf") return t("musik.verlaufErklaerung");
    if (a.weg !== "konventionell") return a.modell;
    return t(`musik.grund_${a.grund}`, { n: a.merkmale.gelernt, von: a.merkmale.gesamt });
  }

  $effect(() => {
    void musik.fassung;
    const m = methode;
    const bezug = titelId ? { titel: titelId } : kuenstlerId ? { kuenstler: kuenstlerId } : null;
    antwort = null;
    fehler = "";
    if (!bezug) return;
    let uhr: ReturnType<typeof setTimeout> | undefined;
    let aus = false;
    const holen = async () => {
      try {
        const a = await musikquelle.aehnliches(bezug.titel ?? null, bezug.kuenstler ?? null, m);
        if (aus) return;
        antwort = a;
        if (a.grund === "lernt" || a.ausweich === "liedtext_lernt") uhr = setTimeout(holen, NACHFRAGEN_MS);
      } catch (f) {
        if (!aus) fehler = (f as Error).message;
      }
    };
    void holen();
    return () => { aus = true; clearTimeout(uhr); };
  });
</script>

<section class="mu-aehnlich" aria-label={t("musik.aehnliches")}>
  <div class="segment mu-aehnlich-wahl" role="group" aria-label={t("musik.methodeWahl")}>
    {#each METHODEN as x (x.id)}
      <button type="button" class:aktiv={methode === x.id} aria-pressed={methode === x.id} title={t(x.text)} aria-label={t(x.text)}
              onclick={() => waehlen(x.id)}><i class="fa-solid fa-{x.symbol}"></i><span class="mu-reitertext">{t(x.text)}</span></button>
    {/each}
  </div>
  {#if !titelId && !kuenstlerId}
    <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.aehnlichOhneBezug")}</div>
  {:else if fehler}
    <div class="mu-hinweis"><i class="fa-solid fa-triangle-exclamation"></i>{fehler}</div>
  {:else if !antwort}
    <div class="mu-hinweis"><i class="fa-solid fa-spinner fa-spin"></i></div>
  {:else}
    <div class="mu-aehnlich-weg" class:ki={antwort.weg !== "konventionell"}>
      <i class="fa-solid fa-{SYMBOL[antwort.weg]}"></i>
      <span><b>{t(WEG[antwort.weg])}</b>
        <small>{erklaerung(antwort)}</small>
        {#if antwort.ausweich}<small class="mu-aehnlich-ausweich"><i class="fa-solid fa-circle-info"></i>
          {t(`musik.ausweich_${antwort.ausweich}`, { n: antwort.liedtext?.gelernt ?? 0, von: antwort.liedtext?.gesamt ?? 0 })}</small>{/if}
        {#each [antwort.liedtext?.meldung, antwort.merkmale.meldung].filter(Boolean) as m (m)}
          <small class="mu-aehnlich-meldung"><i class="fa-solid fa-triangle-exclamation"></i> {m}</small>{/each}</span>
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
