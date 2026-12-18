<script lang="ts">
  // Künstler bearbeiten (RAD-182, Nutzer 18.12.2026: "baue bitte bearbeitung ein, es gibt künstler 04 nicht"): neuer Name;
  // trägt ihn schon ein anderer Künstler, zeigt das Fenster vorher, dass beide eins werden und wie viele Titel wandern.
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Umbenennung } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { kennung, name, onzu }: { kennung: string; name: string; onzu: () => void } = $props();
  // svelte-ignore state_referenced_locally
  let neu = $state(name);
  let folge = $state<Umbenennung | null>(null);
  let speichert = $state(false);

  // Folgenvorschau je Eingabe, kurz nach der letzten Taste
  $effect(() => {
    const n = neu.trim();
    folge = null;
    if (!n || n === name) return;
    const uhr = setTimeout(() => {
      musikquelle.umbenennenVorschau(kennung, n).then((f) => { if (neu.trim() === n) folge = f; }).catch(() => {});
    }, 250);
    return () => clearTimeout(uhr);
  });

  async function speichern() {
    speichert = true;
    try {
      const f = await musikquelle.umbenennen(kennung, neu.trim());
      musik.geaendert();
      onzu();
      if (f.ziel_id) actions.navigateTo(`/musik/kuenstler/${f.ziel_id}`);
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
    } finally {
      speichert = false;
    }
  }
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape") onzu(); }} />

<div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt" role="dialog" aria-modal="true" aria-label={t("musik.kuenstlerBearbeiten")}>
  <form class="mu-kb-form" onsubmit={(e) => { e.preventDefault(); if (folge && !speichert) void speichern(); }}>
    <p class="rh-geteilt-kopf"><i class="fa-solid fa-user-pen"></i>{t("musik.kuenstlerBearbeiten")}
      <button class="knopf rh-geteilt-zu" type="button" aria-label={t("musik.abbrechen")} title={t("musik.abbrechen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button></p>
    <!-- svelte-ignore a11y_autofocus -->
    <input class="feld" type="text" bind:value={neu} autofocus aria-label={t("musik.kuenstlerName")} placeholder={t("musik.kuenstlerName")} />
    {#if folge}
      <p class="mu-be-leise"><i class="fa-solid fa-{folge.ziel_id ? 'code-merge' : 'pen'}"></i>
        {folge.ziel_id ? t("musik.umbenennenZusammen", { name: folge.neu, n: folge.titelzahl, m: folge.ziel_titel }) : t("musik.umbenennenNur", { alt: folge.alt, neu: folge.neu })}</p>
    {/if}
    <div class="mu-be-fuss">
      <button class="knopf" type="button" onclick={onzu}>{t("musik.abbrechen")}</button>
      <button class="knopf primaer" type="submit" disabled={!folge || speichert}>{t("musik.speichern")}</button>
    </div>
  </form>
  </div>
</div>
