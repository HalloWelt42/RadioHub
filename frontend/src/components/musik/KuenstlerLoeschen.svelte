<script lang="ts">
  // Alles von diesem Künstler löschen (RAD-197, Nutzer 21.12.2026: "mit fehlt die möglichkeit in radio unter musik alles von
  // einem künstler zu löschen"). Erst die Folgen als Zahlen: Titel, Dateien, Alben, die verschwinden oder Titel verlieren,
  // Listen und Favoriten; keine Aufzählung einzelner Titel, Alben oder Pfade, bei hunderten Titeln ergibt das keinen Sinn
  // (Nutzer 21.12.2026). Gelöscht wird erst nach dem Haken unter den Folgen und langem Drücken; das
  // Backend nimmt nur genau die gezeigten Titel und weist ab, wenn sich der Bestand seither geändert hat.
  import { onMount } from "svelte";
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { groesse } from "../../lib/aufnahmen/anzeige";
  import { musikquelle, type KuenstlerLoeschung } from "../../lib/musik/quelle";
  import { ausReiheNehmen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { kennung, onzu }: { kennung: string; onzu: () => void } = $props();

  let v = $state<KuenstlerLoeschung | null>(null);
  let fehler = $state("");
  /** warum das Löschen eben nicht ging (etwa geänderter Bestand); steht im Dialog, die Meldung läge hinter dem Schleier */
  let abgewiesen = $state("");
  let gelesen = $state(false);
  let bildDa = $state(true);

  async function laden() {
    fehler = "";
    gelesen = false;
    try {
      v = await musikquelle.kuenstlerLoeschvorschau(kennung);
    } catch (f) {
      fehler = (f as Error).message || t("common.fehler");
    }
  }

  async function loeschen() {
    if (!v || !gelesen) return;
    const ids = v.titel.map((x) => x.id);
    try {
      const erg = await musikquelle.kuenstlerLoeschen(kennung, ids);
      ids.forEach(ausReiheNehmen);
      if (erg.fehlgeschlagen.length) {
        actions.showToast(t("musik.kuenstlerLoeschenTeils", { n: erg.fehlgeschlagen.length }), "error");
      } else {
        actions.showToast(t("musik.kuenstlerGeloescht", { name: v.name, n: erg.titelzahl, m: erg.pfade.length }), "success");
      }
      musik.geaendert();
      onzu();
      actions.navigateTo("/musik");
    } catch (f) {
      const grund = (f as Error).message || t("common.fehler");
      actions.showToast(grund, "error");
      await laden();
      abgewiesen = grund;   // etwa weil sich der Bestand geändert hat: die Folgen neu zeigen, der Haken ist wieder offen
    }
  }

  onMount(laden);
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt mu-bearbeiten ohne-quellen mu-kl" role="dialog" aria-modal="true" aria-label={t("musik.kuenstlerLoeschen")}>
    <div class="mu-be-kopf">
      <span class="mu-be-bild">{#if bildDa}<img src={musikquelle.kuenstlerBild(kennung)} alt="" onerror={() => (bildDa = false)} />{:else}<i class="fa-solid fa-user"></i>{/if}</span>
      <span><b>{t("musik.kuenstlerLoeschen")}</b>
        {#if v}<small>{v.name} · {t("musik.titelZahl", { n: v.titel.length })} · {t("musik.dateienZahl", { n: v.dateizahl })} · {groesse(v.groesse)}</small>{/if}</span>
      <button class="rund" type="button" aria-label={t("common.schliessen")} title={t("common.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button>
    </div>

    {#if fehler}
      <p class="mu-be-leise mu-kl-innen"><i class="fa-solid fa-triangle-exclamation"></i> {fehler}</p>
    {:else if v}
      <div class="mu-kl-rollt">
        <section class="mu-kl-folgen">
          <h4>{t("musik.folgen")}</h4>
          {#if abgewiesen}<p class="mu-kl-abgewiesen"><i class="fa-solid fa-triangle-exclamation"></i>{abgewiesen}</p>{/if}
          <ul>
            <li><i class="fa-solid fa-music"></i>{t("musik.folgeTitelWeg", { n: v.titel.length })}</li>
            <li><i class="fa-solid fa-trash-can"></i>{t("musik.folgeDateienPapierkorb", { n: v.dateizahl, groesse: groesse(v.groesse) })}</li>
            <li><i class="fa-solid fa-user-slash"></i>{t("musik.folgeKuenstlerWeg", { name: v.name })}</li>
            {#if v.alben_weg.length}<li><i class="fa-solid fa-compact-disc"></i>{t("musik.folgeAlbenWeg", { n: v.alben_weg.length })}</li>{/if}
            {#if v.alben_kuerzer.length}<li><i class="fa-solid fa-scissors"></i>{t("musik.folgeAlbenKuerzer", { n: v.alben_kuerzer.length })}</li>{/if}
            {#if v.listen.length}<li><i class="fa-solid fa-list-ul"></i>{t("musik.folgeListen", { n: v.listen.length })}</li>{/if}
            {#if v.favoriten}<li><i class="fa-solid fa-heart"></i>{t("musik.folgeFavoriten", { n: v.favoriten })}</li>{/if}
            <li class="mu-be-leise"><i class="fa-solid fa-circle-info"></i>{t("musik.folgeOhneSperre")}</li>
          </ul>
        </section>
      </div>

      <div class="mu-be-fuss">
        <label class="mu-kl-haken"><input type="checkbox" bind:checked={gelesen} />
          {t("musik.kuenstlerLoeschenHaken", { n: v.titel.length, m: v.dateizahl })}</label>
        <button class="knopf" type="button" onclick={onzu}>{t("musik.abbrechen")}</button>
        <HaltenTaste klasse="knopf" gesperrt={!gelesen} onausgeloest={loeschen}
                     titel={`${t("common.halten", { was: t("musik.kuenstlerLoeschen") })}\n${t("musik.folgeDateienPapierkorb", { n: v.dateizahl, groesse: groesse(v.groesse) })}`}>
          <i class="fa-solid fa-trash-can rh-loeschen"></i>{t("musik.alleLoeschenHalten")}</HaltenTaste>
      </div>
    {:else}
      <p class="mu-be-leise mu-kl-innen"><i class="fa-solid fa-spinner fa-spin"></i></p>
    {/if}
  </div>
</div>
