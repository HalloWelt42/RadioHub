<script lang="ts">
  // Rechte Spalte der Sammlung (RAD-182): Listen zum Hineinziehen, der mitlaufende Liedtext und in enger Ansicht die Alben
  // der offenen Künstlerseite; die Wahl bleibt gespeichert. Reiter zeigen Symbole, Text nur bei breiter Spalte.
  import { t } from "../../lib/i18n.svelte.js";
  import { musik } from "../../lib/musik/zustand.svelte";
  import ListenLeiste from "./ListenLeiste.svelte";
  import LiedtextAnsicht from "./LiedtextAnsicht.svelte";
  import AlbenRaster from "./AlbenRaster.svelte";
  import AehnlichAnsicht from "./AehnlichAnsicht.svelte";

  let { kuenstlerId = null }: { kuenstlerId?: string | null } = $props();

  const SCHLUESSEL = "radiohub_musik_rechts";
  type Inhalt = "listen" | "liedtext" | "aehnlich" | "alben";
  const REITER: { id: Inhalt; symbol: string; text: string }[] = [
    { id: "listen", symbol: "list-ul", text: "musik.listen" },
    { id: "liedtext", symbol: "microphone-lines", text: "musik.liedtext" },
    { id: "aehnlich", symbol: "circle-nodes", text: "musik.aehnliches" },
    { id: "alben", symbol: "compact-disc", text: "musik.alben" },
  ];
  const gespeichert = localStorage.getItem(SCHLUESSEL);
  let wahl = $state<Inhalt>(REITER.some((r) => r.id === gespeichert) ? (gespeichert as Inhalt) : "listen");
  // ohne Alben der Seite fällt der Reiter weg; die Wahl bleibt für die nächste enge Künstlerseite gespeichert
  const reiter = $derived(REITER.filter((r) => r.id !== "alben" || musik.seitenAlben));
  const inhalt = $derived(wahl === "alben" && !musik.seitenAlben ? "listen" : wahl);
  function waehlen(neu: Inhalt) {
    wahl = neu;
    localStorage.setItem(SCHLUESSEL, neu);
  }
</script>

<div class="mu-rechts">
  <div class="segment mu-rechts-wahl" role="group">
    {#each reiter as r (r.id)}
      <button type="button" class:aktiv={inhalt === r.id} aria-pressed={inhalt === r.id} title={t(r.text)} aria-label={t(r.text)} onclick={() => waehlen(r.id)}>
        <i class="fa-solid fa-{r.symbol}"></i><span class="mu-reitertext">{t(r.text)}</span></button>
    {/each}
  </div>
  {#if inhalt === "listen"}<ListenLeiste />
  {:else if inhalt === "liedtext"}<LiedtextAnsicht />
  {:else if inhalt === "aehnlich"}<AehnlichAnsicht {kuenstlerId} />
  {:else if musik.seitenAlben}
    <section class="mu-rechts-alben" aria-label={t("musik.alben")}><AlbenRaster alben={musik.seitenAlben} /></section>
  {/if}
</div>
