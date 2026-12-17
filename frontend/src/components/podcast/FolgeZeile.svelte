<script lang="ts">
  // Zeile einer Folge (Entwurf podcasts.html), dasselbe Raster wie die Senderzeile: Licht, Bild, Titel mit Abo und Datum,
  // Stand, Länge; Speichern (in der Kellerwolke), Herunterladen (als Datei auf dieses Gerät), Gehört, Details. Eine
  // gespeicherte Folge zu löschen fragt vorher und nennt die Datei (Nutzerdatei, kommt in den Papierkorb).
  import { t } from "../../lib/i18n.svelte.js";
  import { ARTEN } from "../../lib/podcasts/arten";
  import { datumKurz, kapitelBei, megabyte, minuten, restAngabe, standVon, stelleText, weiterAb, tageHer, textAus } from "../../lib/podcasts/anzeige";
  import { untrack } from "svelte";
  import { podcastquelle, type Abo, type Folge } from "../../lib/podcasts";
  import { Folgenwerbung } from "../../spieler/folgenwerbung.svelte";
  import AboBild from "./AboBild.svelte";
  import Langtext from "../radio/Langtext.svelte";
  import Werbeteil from "./Werbeteil.svelte";
  import Werbetasten from "./Werbetasten.svelte";
  import Loeschfrage from "./Loeschfrage.svelte";
  import Transkriptteil from "./Transkriptteil.svelte";
  import FolgeMaterial from "./FolgeMaterial.svelte";
  import Schalter from "../bausteine/Schalter.svelte";

  let { folge, abo, spielt, offen, fokus = false, kannTranskript = false, kannSpeichern, dateiAdresse, onspielen, onvorn, onspeichern, onloeschen, ongehoert, ondetails, onabo,
        onanhoeren, onwerbung }: {
    folge: Folge;
    abo: Abo | undefined;
    spielt: boolean;
    offen: boolean;
    /** mit der Tastatur gewählt (Rahmen wie in der Senderliste) */
    fokus?: boolean;
    kannSpeichern: boolean;
    /** Transkript lesen und transkribieren lassen (RAD-22) */
    kannTranskript?: boolean;
    /** Adresse zum Herunterladen aufs Gerät, leer ohne */
    dateiAdresse: string;
    onspielen: () => void;
    onvorn: () => void;
    onspeichern: () => void;
    onloeschen: () => Promise<void>;
    ongehoert: () => void;
    ondetails: () => void;
    onabo: () => void;
    /** ab einer Stelle hören (Werbung anhören) */
    onanhoeren: (von: number) => void;
    /** Zahl und Dauer der Werbestellen haben sich geändert */
    onwerbung: (werbung: { anzahl: number; dauer: number }) => void;
  } = $props();

  const stand = $derived(standVon(folge));
  const kapitel = $derived(kapitelBei(folge));
  // Zeitspalte so breit wie die längste Zeit ("16:49:51" braucht mehr als "4:59"), damit nichts in den Titel läuft (RAD-187)
  const zeitbreite = $derived(Math.max(4, ...folge.kapitel.map((k) => stelleText(k.start).length)));
  /** Eigenschaften der Art des Abos (RAD-181): Hörspiele ohne Werbetasten, Verweis unter ihrem Menüpunkt */
  const art = $derived(ARTEN[abo?.art ?? "podcast"]);
  const gehoert = $derived(stand.art === "gehoert");
  const aboTitel = $derived(abo?.titel ?? folge.aboTitel ?? "");
  const tage = $derived(tageHer(folge.datum));
  const datum = $derived(tage === 0 ? t("podcastAnsicht.heute") : tage === 1 ? t("podcastAnsicht.gestern") : datumKurz(folge.datum));
  const beschreibung = $derived(offen ? textAus(folge.beschreibung) : "");
  const mb = $derived(megabyte(folge.groesse));
  const werbung = new Folgenwerbung(() => folge, () => abo, (w) => onwerbung(w));
  $effect(() => { if (offen && podcastquelle.faehig.werbung) untrack(() => void werbung.laden()); });
  let fragt = $state(false);
  let liest = $state(false);
  let loescht = $state(false);

  function speicherKnopf() {
    if (folge.gespeichert) fragt = true;
    else onspeichern();
  }

  async function loeschen() {
    loescht = true;
    try {
      await onloeschen();
      fragt = false;
    } finally {
      loescht = false;
    }
  }
</script>

<article class="rh-sender rh-folge" class:spielt class:gewaehlt={offen && !spielt} class:offen class:gehoert class:fokus data-folge={folge.id}>
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="rh-sender-kern" onclick={onspielen}>
    <AboBild abo={{ titel: aboTitel, bild: folge.bild }} />
    <div class="name"><b>{folge.titel}</b>
      <div class="meta"><span>{aboTitel}</span><span>{datum}</span>
        {#if kapitel}<span>{t("podcastAnsicht.hoerspiel.kapitel", { n: kapitel.von })}</span>{/if}
        {#if folge.zusatzmaterial && podcastquelle.faehig.zusatzmaterial}<span class="rh-zusatz-zahl" title={t("podcastAnsicht.hoerspiel.zusatz")}><i class="fa-solid fa-paperclip"></i>{folge.zusatzmaterial}</span>{/if}
        {#if folge.gespeichert}<span class="rh-gespeichert" title={t("podcastAnsicht.gespeichertHilfe")}><i class="fa-solid fa-cloud"></i>{t("podcastAnsicht.gespeichert")}</span>{/if}
        {#if folge.werbung.anzahl}<span class="rh-werbemarke-text" title={t(folge.werbung.anzahl === 1 ? "podcastAnsicht.werbung.markeHilfeEins" : "podcastAnsicht.werbung.markeHilfe", { n: folge.werbung.anzahl, zeit: stelleText(folge.werbung.dauer) })}>
          <i class="fa-solid fa-forward"></i>{t("podcastAnsicht.werbung.marke", { n: folge.werbung.anzahl, zeit: stelleText(folge.werbung.dauer) })}</span>{/if}</div></div>
    <div class="stand-zelle">
      {#if stand.art === "gehoert"}<span class="rh-stand fertig"><i class="fa-solid fa-check"></i>{t("podcastAnsicht.gehoert")}</span>
      {:else if stand.art === "neu"}<span class="rh-stand neu">{t("podcastAnsicht.neu")}</span>
      {:else}<span class="rh-stand"><span class="balken"><span style:width="{Math.round(stand.anteil * 100)}%"></span></span>{kapitel
        ? t("podcastAnsicht.hoerspiel.kapitelStand", { k: kapitel.nummer, n: kapitel.von }) : t(restAngabe(folge).schluessel, restAngabe(folge).werte)}</span>{/if}
    </div>
    <div class="laenge">{folge.dauer ? t("podcastAnsicht.minuten", { n: minuten(folge.dauer) }) : ""}</div>
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
    <div class="rh-aktionen rh-folgen-aktionen" onclick={(e) => e.stopPropagation()}>
      {#if kannSpeichern}
        <button class="rund" class:an={folge.gespeichert} type="button" aria-pressed={folge.gespeichert} aria-label={t("podcastAnsicht.speichern")}
                title={folge.gespeichert ? t("podcastAnsicht.gespeichertLoeschen", { mb }) : t("podcastAnsicht.speichern")} onclick={speicherKnopf}>
          <i class="fa-solid {folge.gespeichert ? 'fa-cloud' : 'fa-cloud-arrow-up'}"></i></button>
      {/if}
      {#if dateiAdresse}
        <a class="rund" href={dateiAdresse} download aria-label={t("podcastAnsicht.herunterladen")} title={t("podcastAnsicht.herunterladenHilfe")}>
          <i class="fa-solid fa-download"></i></a>
      {/if}
      <button class="rund" class:an={gehoert} type="button" aria-pressed={gehoert} aria-label={t("podcastAnsicht.alsGehoert")}
              title={gehoert ? t("podcastAnsicht.gehoertZuruecksetzen") : t("podcastAnsicht.alsGehoert")} onclick={ongehoert}>
        <i class="fa-solid fa-check"></i></button>
      <button class="rund" type="button" aria-expanded={offen} aria-label={t("podcastAnsicht.details")} title={t("podcastAnsicht.details")} onclick={ondetails}>
        <i class="fa-solid fa-chevron-down"></i></button>
    </div>
  </div>
  {#if fragt}
    <div class="rh-folge-frage">
      <Loeschfrage {folge} beschaeftigt={loescht} onabbrechen={() => (fragt = false)} onja={() => void loeschen()} />
    </div>
  {/if}
  {#if offen}
    <div class="rh-detail rh-folge-detail">
      {#snippet lesetaste()}<Schalter an={liest} farbe="blau" symbol="fa-closed-captioning" text={t("podcastAnsicht.transkript.titel")} hilfe={t("podcastAnsicht.transkript.hilfe")} onwechsel={(an) => (liest = an)} />{/snippet}
      {#if liest}
        <!-- das Transkript nimmt den ganzen Platz ein, seine Taste bleibt rechts (RAD-138), wie das Mitlesen beim Radio -->
        <Transkriptteil folgeId={folge.id} {spielt} {onanhoeren} schalter={lesetaste} />
      {:else}
        {#if beschreibung}<Langtext text={beschreibung} />{/if}
        <!-- eine Reihe, gleich hoch und gleich breit (RAD-138); Speichern, Herunterladen und Gehört stehen schon oben in der Zeile -->
        <div class="rh-detail-knoepfe rh-folge-tasten">
          <button class="knopf primaer" type="button" onclick={onspielen}><i class="fa-solid fa-play"></i>
            {weiterAb(folge) ? t("podcastAnsicht.weiterAb", { zeit: stelleText(folge.stelle) }) : t("podcastAnsicht.hoeren")}</button>
          {#if weiterAb(folge)}<button class="knopf" type="button" onclick={onvorn}><i class="fa-solid fa-backward-fast"></i>{t("podcastAnsicht.vonVorn")}</button>{/if}
          {#if kannTranskript}{@render lesetaste()}{/if}
          {#if podcastquelle.faehig.werbung && art.werbung}<Werbetasten {werbung} {folge} {abo} {spielt} />{/if}
          {#if aboTitel}<a class="knopf still" href="{art.pfad}/{folge.aboId}" onclick={(e) => { e.preventDefault(); onabo(); }}><i class="fa-solid {art.symbol}"></i>{aboTitel}</a>{/if}
        </div>
        <Werbeteil {werbung} {folge} {onanhoeren} />
        {#if folge.kapitel.length}
          <!-- Kapitel als Sprungmarken (RAD-181): ein Klick hört ab dem Kapitel -->
          <section class="rh-kapitel" aria-label={t("podcastAnsicht.hoerspiel.kapitelListe")}>
            <h4>{t("podcastAnsicht.hoerspiel.kapitelListe")}</h4>
            <ol style:--zeitbreite="{zeitbreite}ch">
              {#each folge.kapitel as k, i (i)}
                <li><button type="button" class:hier={kapitel?.nummer === i + 1 && stand.art === "laeuft"} onclick={() => onanhoeren(k.start)}>
                  <span class="zeit">{stelleText(k.start)}</span><span>{k.titel}</span></button></li>
              {/each}
            </ol>
          </section>
        {/if}
        {#if folge.zusatzmaterial && podcastquelle.faehig.zusatzmaterial}<FolgeMaterial {folge} />{/if}
      {/if}
    </div>
  {/if}
</article>
