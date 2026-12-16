<script lang="ts">
  // Großansicht des Zusatzmaterials (RAD-181, Entwurf RAD-181/02): ein Stück groß, Blättern mit Pfeilen und Tasten,
  // die Leiste unten zeigt alle Stücke; Herunterladen gibt die Datei so, wie sie abgelegt ist.
  import { t } from "../../lib/i18n.svelte.js";
  import type { Zusatzstueck } from "../../lib/podcasts";

  let { stuecke, start, kopf, onzu }: {
    stuecke: Zusatzstueck[];
    start: Zusatzstueck;
    /** wozu das Stück gehört, etwa die Folge; der Titel des Stücks folgt */
    kopf: (stueck: Zusatzstueck) => string;
    onzu: () => void;
  } = $props();

  let stelle = $state(Math.max(0, stuecke.findIndex((s) => s.id === start.id)));
  const stueck = $derived(stuecke[stelle]);
  let text = $state("");

  function blaettern(schritt: number) {
    stelle = (stelle + schritt + stuecke.length) % stuecke.length;
  }

  $effect(() => {
    text = "";
    if (stueck.art !== "text") return;
    const adresse = stueck.adresse;
    void fetch(adresse).then((a) => (a.ok ? a.text() : "")).then((inhalt) => { if (stueck.adresse === adresse) text = inhalt; });
  });

  function taste(e: KeyboardEvent) {
    if (e.key === "Escape") onzu();
    else if (e.key === "ArrowLeft") blaettern(-1);
    else if (e.key === "ArrowRight") blaettern(1);
    else return;
    e.preventDefault();
  }
</script>

<svelte:window onkeydown={taste} />

<div class="rh-materialansicht" role="dialog" aria-modal="true" aria-label={t("podcastAnsicht.hoerspiel.zusatz")}>
  <header>
    <i class="fa-solid fa-paperclip"></i>
    <b>{kopf(stueck)}{kopf(stueck) ? " · " : ""}{stueck.titel}</b>
    {#if stuecke.length > 1}<span class="stelle">{t("podcastAnsicht.hoerspiel.zusatzStelle", { k: stelle + 1, n: stuecke.length })}</span>{/if}
    <a class="knopf still" href={stueck.adresse} download={stueck.titel}><i class="fa-solid fa-download"></i>{t("podcastAnsicht.hoerspiel.zusatzLaden")}</a>
    <button class="knopf" type="button" aria-label={t("radio.schliessen")} title={t("radio.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button>
  </header>
  <div class="buehne" role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
    {#if stuecke.length > 1}<button class="knopf" type="button" aria-label={t("podcastAnsicht.hoerspiel.zusatzZurueck")} title={t("podcastAnsicht.hoerspiel.zusatzZurueck")} onclick={() => blaettern(-1)}><i class="fa-solid fa-chevron-left"></i></button>{/if}
    {#if stueck.art === "bild"}<img src={stueck.adresse} alt={stueck.titel} />
    {:else if stueck.art === "pdf"}<iframe src={stueck.adresse} title={stueck.titel}></iframe>
    {:else}<pre>{text || t("podcastAnsicht.hoerspiel.zusatzLaedt")}</pre>{/if}
    {#if stuecke.length > 1}<button class="knopf" type="button" aria-label={t("podcastAnsicht.hoerspiel.zusatzVor")} title={t("podcastAnsicht.hoerspiel.zusatzVor")} onclick={() => blaettern(1)}><i class="fa-solid fa-chevron-right"></i></button>{/if}
  </div>
  {#if stuecke.length > 1}
    <ul class="leiste">
      {#each stuecke as s, i (s.id)}
        <li><button type="button" class:an={i === stelle} aria-current={i === stelle} title={s.titel} onclick={() => (stelle = i)}>
          {#if s.art === "bild"}<img src={s.adresse} alt="" loading="lazy" />{:else}<i class="fa-solid {s.art === 'pdf' ? 'fa-file-pdf' : 'fa-file-lines'}"></i>{/if}</button></li>
      {/each}
    </ul>
  {/if}
</div>
