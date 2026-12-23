<script lang="ts">
  // Version, Aktualisieren und GitHub mit Sternen (RAD-199): derselbe Baustein im Fenster "Was ist neu" und in den
  // Einstellungen. Ohne Helfer auf dem Server steht statt der Taste der eine Befehl, der ihn einrichtet.
  import { t } from "../../lib/i18n.svelte.js";
  import { PRO_QUELLCODE } from "../../lib/ausgabe";
  import { AUSGABE } from "$ziel/neues";
  import { neues } from "../../lib/neues/stand.svelte";

  /** in den Einstellungen: der Befehl für den Helfer steht da, solange er fehlt, auch ohne neue Version */
  let { einrichten = false }: { einrichten?: boolean } = $props();

  const BEFEHL = "tools/aktualisieren.sh --einrichten";
  const l = $derived(neues.lage);
</script>

<div class="nu-version">
  {#if l?.zustand === "laeuft"}
    <p class="nu-lage" role="status"><i class="fa-solid fa-rotate fa-spin"></i><span>{t("neues.laeuft")}</span></p>
  {:else if l?.neu}
    <p class="nu-lage"><i class="fa-solid fa-circle-up"></i><span><b>{t("neues.verfuegbar", { version: l.neueste })}</b><small>{t("neues.sicher")}</small></span>
      {#if l.helfer}<button class="knopf primaer" type="button" onclick={() => neues.aktualisieren()}><i class="fa-solid fa-rotate"></i>{t("neues.aktualisieren")}</button>{/if}</p>
  {/if}
  {#if AUSGABE === "pro" && l && !l.helfer && !l.ausgerollt && (l.neu || einrichten)}<p class="nu-befehl">{t("neues.helfer")}<code>{BEFEHL}</code></p>{/if}
  {#if neues.fehler || l?.zustand === "fehler"}<p class="nu-fehler" role="alert"><i class="fa-solid fa-circle-exclamation"></i>{neues.fehler || `${t("neues.fehlgeschlagen")}: ${l?.meldung}`}</p>{/if}
  <a class="nu-github" href={PRO_QUELLCODE} target="_blank" rel="noopener">
    <i class="fa-brands fa-github"></i><span>{t("neues.stern")}</span>
    <b class="nu-sterne" title={t("neues.sterne")}><i class="fa-solid fa-star"></i>{l?.sterne ?? ""}</b></a>
</div>
