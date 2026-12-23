<script lang="ts">
  // Listen (RAD-182): links die offene Liste mit demselben Kopf wie Album und Künstler und denselben Titelzeilen, rechts
  // die Listenleiste an derselben Stelle wie neben der Sammlung (Nutzer 18.12.2026). Titel kommen per Ziehen oder Titelmenü dazu.
  import RundTaste from "./RundTaste.svelte";
  import HerunterladenTaste from "./HerunterladenTaste.svelte";
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type ListeMitTiteln } from "../../lib/musik/quelle";
  import { gestartetAuf, gestarteteFolge, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import TitelListe from "./TitelListe.svelte";
  import ListenLeiste from "./ListenLeiste.svelte";
  import SeitenKopf from "./SeitenKopf.svelte";
  import Collage from "./Collage.svelte";
  import { ausListe } from "../../lib/musik/titelaktionen";
  import { listenName } from "../../lib/musik/listen";

  let { kennung = null }: { kennung?: string | null } = $props();
  let offen = $state<ListeMitTiteln | null>(null);

  $effect(() => {
    void musik.fassung;
    const k = kennung;
    if (!k) { offen = null; return; }
    void musikquelle.liste(k).then((l) => { if (k === kennung) offen = l; }).catch((f: Error) => actions.showToast(f.message, "error"));
  });

  /** Zuletzt gehört, Meistgehört und Nie gehört ändern sich durchs Hören: solange sie laufen, bleibt die Folge vom Start (RAD-205) */
  const DURCHS_HOEREN = ["zuletzt", "meist", "nie"];
  const wieGestartet = $derived(!!offen?.magisch && DURCHS_HOEREN.includes(offen.magisch) && gestartetAuf(`/musik/listen/${offen.id}`));
  const titel = $derived(!offen ? [] : wieGestartet ? gestarteteFolge(offen.titel_liste) : offen.titel_liste);

  /** Cover der Liste: die Alben ihrer Titel in Listenfolge, jedes einmal */
  const alben = $derived([...new Set(titel.map((x) => x.album_id).filter((a): a is string => !!a))]);

  async function wuerfeln() {
    try {
      offen = await musikquelle.wuerfeln();
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  async function loeschen() {
    if (!offen) return;
    try {
      await musikquelle.listeLoeschen(offen.id);
      musik.geaendert();
      actions.navigateTo("/musik/listen");
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
</script>

<div class="mu-gross mu-listen">
  <section class="mu-spalte">
    {#if offen}
      <SeitenKopf art={t("musik.listeArt")} titel={listenName(offen)}>
        {#snippet bild()}<Collage {alben} />{/snippet}
        {#snippet meta()}<span>{t("musik.titelZahl", { n: offen!.titelzahl })}</span>{/snippet}
        {#snippet chips()}{#if offen!.magisch}<span class="mu-chip"><i class="fa-solid fa-wand-magic-sparkles"></i>{t("musik.magischHilfe")}</span>{/if}{/snippet}
        {#snippet tasten()}
          <RundTaste symbol="play" text={t("musik.allesSpielen")} gesperrt={!titel.length} onclick={() => spielen(titel)} />
          <RundTaste symbol="shuffle" text={t("musik.zufaellig")} gesperrt={!titel.length} onclick={() => spielen(titel, undefined, true)} />
          <HerunterladenTaste quelle="liste" id={offen!.id} gesperrt={!titel.length} />
          {#if offen!.magisch === "zufall"}
            <RundTaste symbol="dice" text={t("musik.neuWuerfeln")} onclick={wuerfeln} />
          {:else if !offen!.magisch}
            <HaltenTaste klasse="rund" titel={`${t("musik.langeDruecken")}\n${t("musik.listeLoeschenHinweis")}`} onausgeloest={loeschen}><i class="fa-solid fa-trash-can"></i></HaltenTaste>
          {/if}{/snippet}
      </SeitenKopf>
      {#if !offen.magisch && !offen.titel_liste.length}<div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.listeLeer")}</div>{/if}
      {#key offen.id}<TitelListe {titel} onentfernen={offen.magisch ? undefined : (stelle) => void ausListe(offen!, stelle)} />{/key}
    {:else}
      <div class="mu-hinweis"><i class="fa-solid fa-circle-info"></i>{t("musik.listeWaehlen")}</div>
    {/if}
  </section>
  <section class="mu-spalte"><ListenLeiste aktiv={kennung} neueOeffnen /></section>
</div>
