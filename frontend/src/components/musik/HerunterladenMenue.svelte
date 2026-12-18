<script lang="ts">
  // Herunterladen (RAD-182): was mitkommt (Titel, Größe), im Original oder verlustfreie Titel als MP3. Mehrere Titel kommen
  // als ein ZIP mit Wiedergabeliste. Läuft schon ein Export, zeigt das Menü seinen Stand und bricht ihn auf Wunsch ab.
  import AufklappFeld from "./AufklappFeld.svelte";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type ExportFormat, type ExportVorschau } from "../../lib/musik/quelle";
  import { herunterladen } from "../../lib/musik/herunterladen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { groesse } from "../../lib/aufnahmen/anzeige";

  const w = $derived(musik.herunterladen!);
  let vorschau = $state<ExportVorschau | null>(null);
  const auftrag = $derived(herunterladen.von(w.quelle, w.id));
  const laeuft = $derived(herunterladen.laeuft(w.quelle, w.id));
  const zu = () => (musik.herunterladen = null);

  $effect(() => {
    const { quelle, id } = w;
    void musikquelle.exportVorschau(quelle, id).then((v) => (vorschau = v)).catch((f: Error) => { actions.showToast(f.message, "error"); zu(); });
  });

  function waehlen(format: ExportFormat) {
    zu();
    void herunterladen.starten(w.quelle, w.id, format);
  }
</script>

<AufklappFeld anker={w.anker} onzu={zu}>
  <div class="unter">{t("musik.herunterladen")}</div>
  {#if laeuft && auftrag}
    <div class="mu-menue-stand"><i class="fa-solid fa-spinner fa-spin"></i><span>{auftrag.schritt || t("musik.exportWartet")}{#if auftrag.fortschritt !== null}<small class="mu-menue-hinweis">{Math.round(auftrag.fortschritt * 100)} %</small>{/if}</span></div>
    <button type="button" role="menuitem" class="gefahr" onclick={() => { void herunterladen.abbrechen(w.quelle, w.id); zu(); }}>
      <i class="fa-solid fa-xmark"></i>{t("musik.exportAbbrechen")}</button>
  {:else if vorschau}
    <button type="button" role="menuitem" disabled={!vorschau.titel} onclick={() => waehlen("original")}>
      <i class="fa-solid fa-file-audio"></i><span>{t("musik.exportOriginal")}<small class="mu-menue-hinweis">{t("musik.titelZahl", { n: vorschau.titel })} · {groesse(vorschau.groesse)}{vorschau.titel > 1 ? " · ZIP" : ""}</small></span></button>
    {#if vorschau.verlustfrei}
      <button type="button" role="menuitem" onclick={() => waehlen("mp3")}>
        <i class="fa-solid fa-compress"></i><span>{t("musik.exportMp3", { kbit: vorschau.kbit })}<small class="mu-menue-hinweis">{t("musik.exportUmwandeln", { n: vorschau.verlustfrei })} · ~{groesse(vorschau.groesse_mp3)}</small></span></button>
    {/if}
    {#if vorschau.ohne_datei}<div class="mu-menue-stand"><i class="fa-solid fa-circle-info"></i><span>{t("musik.exportOhneDatei", { n: vorschau.ohne_datei })}</span></div>{/if}
  {:else}
    <div class="mu-menue-stand"><i class="fa-solid fa-spinner fa-spin"></i><span>{t("musik.exportRechnet")}</span></div>
  {/if}
</AufklappFeld>
