<script lang="ts">
  // Cover aus dem Netz (RAD-181, Entwurf RAD-181/01): sucht nach dem Titel des Abos (änderbar) und zeigt die Vorschläge
  // der Quellen (Katalog, Wikipedia) zur Wahl; ein Klick übernimmt das Bild als eigenes Cover des Abos.
  import { onMount } from "svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import { aboliste, podcastquelle, type Abo, type Covervorschlag } from "../../lib/podcasts";

  let { abo, onzu, onfertig }: { abo: Abo; onzu: () => void; onfertig: (text: string) => void } = $props();

  let suche = $state("");
  let funde = $state<Covervorschlag[]>([]);
  let sucht = $state(false);
  let fehler = $state("");
  let uebernimmt = $state("");

  async function suchen() {
    sucht = true;
    fehler = "";
    try {
      funde = await podcastquelle.coverVorschlaege(abo.id, suche.trim() || undefined);
    } catch (f) {
      fehler = f instanceof Error ? f.message : String(f);
      funde = [];
    } finally {
      sucht = false;
    }
  }

  async function uebernehmen(v: Covervorschlag) {
    uebernimmt = v.bild;
    fehler = "";
    try {
      await aboliste.coverUebernehmen(abo.id, v.bild);
      onfertig(t("podcastAnsicht.hoerspiel.coverUebernommen"));
    } catch (f) {
      fehler = f instanceof Error ? f.message : String(f);
    } finally {
      uebernimmt = "";
    }
  }

  onMount(() => {
    suche = abo.titel;
    void suchen();
  });
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt rh-coversuche" role="dialog" aria-modal="true" aria-label={t("podcastAnsicht.hoerspiel.coverSuchen")}>
    <p class="rh-geteilt-kopf"><i class="fa-solid fa-image"></i>{t("podcastAnsicht.hoerspiel.coverSuchen")}
      <button class="knopf rh-geteilt-zu" type="button" aria-label={t("radio.schliessen")} title={t("radio.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button></p>
    <form class="rh-coversuche-feld" onsubmit={(e) => { e.preventDefault(); void suchen(); }}>
      <input type="search" bind:value={suche} maxlength="200" placeholder={t("podcastAnsicht.hoerspiel.coverSuche")} aria-label={t("podcastAnsicht.hoerspiel.coverSuche")} />
      <button class="knopf" type="submit" disabled={sucht} aria-label={t("podcastAnsicht.hoerspiel.coverSuchen")} title={t("podcastAnsicht.hoerspiel.coverSuchen")}><i class="fa-solid fa-magnifying-glass" class:fa-beat-fade={sucht}></i></button>
    </form>
    {#if sucht}
      <p class="rh-still">{t("podcastAnsicht.hoerspiel.coverLaedt")}</p>
    {:else if fehler}
      <p class="rh-still rh-fehler">{fehler}</p>
    {:else if !funde.length}
      <p class="rh-still">{t("podcastAnsicht.hoerspiel.coverKeine")}</p>
    {/if}
    {#if funde.length}
      <div class="rh-coversuche-funde">
        {#each funde as v (v.bild)}
          <button type="button" class="rh-coversuche-fund" disabled={!!uebernimmt} title="{v.titel} ({v.quelle})" onclick={() => void uebernehmen(v)}>
            <img src={v.vorschau} alt={v.titel} loading="lazy" />
            <small>{v.quelle}</small>
            {#if uebernimmt === v.bild}<i class="fa-solid fa-spinner fa-spin" aria-hidden="true"></i>{/if}
          </button>
        {/each}
      </div>
    {/if}
  </div>
</div>
