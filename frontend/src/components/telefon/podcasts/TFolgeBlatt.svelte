<script lang="ts">
  // Blatt einer Folge am Telefon (Entwurf telefon-podcasts.html, Zustände 4 und 5): Abo, Datum, Länge, Größe in der
  // Kellerwolke, Stand, Beschreibung (drei Zeilen, Rest aufklappbar). Weiter ab der Stelle oder hören, von vorn,
  // speichern (gespeichert: löschen durch 1 Sekunde Halten, Dateien und Größe stehen auf der Taste), herunterladen aufs Telefon, gehört.
  import HaltenTaste from "../../bausteine/HaltenTaste.svelte";
  import { loeschvorschau } from "../../../lib/podcasts/loeschvorschau";
  import { t } from "../../../lib/i18n.svelte.js";
  import { datumKurz, megabyte, minuten, restAngabe, standVon, weiterAb, stelleText, textAus } from "../../../lib/podcasts/anzeige";
  import { untrack } from "svelte";
  import { podcastquelle, type Abo, type Folge } from "../../../lib/podcasts";
  import { Folgenwerbung } from "../../../spieler/folgenwerbung.svelte";
  import Langtext from "../../radio/Langtext.svelte";
  import Schalter from "../../bausteine/Schalter.svelte";
  import Werbeteil from "../../podcast/Werbeteil.svelte";
  import Werbetasten from "../../podcast/Werbetasten.svelte";

  let { folge: f, abo, spielt, kannSpeichern, dateiAdresse, onhoeren, onvorn, onspeichern, onloeschen, ongehoert, onzu, onanhoeren, onwerbung }: {
    folge: Folge;
    abo: Abo | undefined;
    kannSpeichern: boolean;
    dateiAdresse: string;
    onhoeren: () => void;
    onvorn: () => void;
    onspeichern: () => void;
    onloeschen: () => Promise<void>;
    ongehoert: () => void;
    onzu: () => void;
    spielt: boolean;
    onanhoeren: (von: number) => void;
    onwerbung: (werbung: { anzahl: number; dauer: number }) => void;
  } = $props();

  const werbung = new Folgenwerbung(() => f, () => abo, (w) => onwerbung(w));
  $effect(() => { void f.id; if (podcastquelle.faehig.werbung) untrack(() => void werbung.laden()); });
  let dateien = $state("");
  $effect(() => { dateien = ""; if (f.gespeichert) void loeschvorschau(f).then((v) => (dateien = v)).catch((e: Error) => (dateien = e.message)); });
  const stand = $derived(standVon(f));
  const weiter = $derived(weiterAb(f));

</script>

<button class="t-schleier" type="button" aria-label={t("podcastAnsicht.telefon.schliessen")} onclick={onzu}></button>
<div class="t-blatt tp-blatt" role="dialog" aria-label={f.titel}>
  <div class="t-blatt-kopf"><h2>{f.titel}</h2>
    <button class="rund" type="button" aria-label={t("podcastAnsicht.telefon.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button></div>
  <div class="t-blatt-rollt">
    <div class="tf-meta"><span>{abo?.titel ?? f.aboTitel ?? ""}</span><span>{datumKurz(f.datum)}</span>{#if f.dauer}<span>{t("podcastAnsicht.minuten", { n: minuten(f.dauer) })}</span>{/if}
      {#if f.gespeichert && f.groesse}<span>{t("podcastAnsicht.telefon.mbWolke", { mb: megabyte(f.groesse) })}</span>{/if}</div>
    <div class="tp-stand-zeile">
      {#if stand.art === "gehoert"}<span class="rh-stand fertig"><i class="fa-solid fa-check"></i>{t("podcastAnsicht.gehoert")}</span>
      {:else if stand.art === "neu"}<span class="rh-stand neu">{t("podcastAnsicht.neu")}</span>
      {:else}<span class="rh-stand tp-stand"><span class="balken"><span style:width="{Math.round(stand.anteil * 100)}%"></span></span>{t(restAngabe(f).schluessel, restAngabe(f).werte)}</span>{/if}
    </div>
    {#if f.beschreibung}<Langtext text={textAus(f.beschreibung)} klasse="tp-text" />{/if}
      <div class="tp-aktionen">
        <button class="knopf primaer" type="button" onclick={onhoeren}><i class="fa-solid {weiter ? 'fa-forward' : 'fa-play'}"></i>
          {weiter ? t("podcastAnsicht.telefon.weiterAb", { zeit: stelleText(f.stelle) }) : t("podcastAnsicht.telefon.hoeren")}</button>
        {#if weiter}<button class="knopf" type="button" onclick={onvorn}><i class="fa-solid fa-backward-step"></i>{t("podcastAnsicht.telefon.vonVorn")}</button>{/if}
        {#if kannSpeichern && !f.gespeichert}
          <Schalter an={false} farbe="blau" text={t("podcastAnsicht.telefon.speichern")} hilfe={t("podcastAnsicht.speichern")} onwechsel={() => onspeichern()} />
        {/if}
        {#if dateiAdresse}<a class="knopf" href={dateiAdresse} download><i class="fa-solid fa-download"></i>{t("podcastAnsicht.telefon.herunterladen")}</a>{/if}
        <Schalter an={stand.art === "gehoert"} text={t("podcastAnsicht.telefon.gehoert")} onwechsel={ongehoert} />
        {#if podcastquelle.faehig.werbung}<Werbetasten {werbung} folge={f} {abo} {spielt} />{/if}
      </div>
      <Werbeteil {werbung} folge={f} schmal {onanhoeren} />
      {#if kannSpeichern && f.gespeichert}
        <HaltenTaste klasse="mt-loeschen" onausgeloest={onloeschen} titel={t("common.halten", { was: t("podcastAnsicht.gespeichertLoeschen", { mb: megabyte(f.groesse) }) })}>
          <i class="fa-solid fa-trash-can"></i>
          <span><b>{t("common.halten", { was: t("podcastAnsicht.gespeichertLoeschen", { mb: megabyte(f.groesse) }) })}</b><small>{dateien}</small></span>
        </HaltenTaste>
      {/if}
  </div>
</div>
