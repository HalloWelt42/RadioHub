<script lang="ts">
  // Teilen (RAD-171), der Tipp auf die Taste mit dem Teilen-Symbol: am Rechner über der Taste, am Telefon als Blatt von
  // unten (wie die Einschlafwahl). Sender: nur der Link. Folge: ab der Stelle (vorgewählt die laufende), wahlweise bis;
  // nichts wird geschnitten. Am Telefon steht das Teilen des Geräts vorn, am Rechner das Kopieren (mit Meldung).
  // Klick daneben oder Escape schließt.
  import { t } from "../lib/i18n.svelte.js";
  import { actions } from "../lib/store.svelte.js";
  import { BASIC_ADRESSE } from "../lib/ausgabe";
  import { stellenzeit } from "../lib/teilen";
  import { app } from "./app";
  import { abSetzen, abschnitt, artWaehlen, bereichWaehlen, ausschnitt, ausschnittBytes, ausschnittErstellen, ausschnittLaenge, ausschnittVerwerfen, bisSetzen,
           dateiLaden, dateiTeilen, istFolge, kannDateiTeilen, kannSystemblatt, kopieren, link, probeSchalten, schalten, SCHRITT_S, systemblatt,
           teilen } from "./teilen.svelte";
  import { PRO_QUELLCODE } from "../lib/ausgabe";
  import { AUSSCHNITT_HOECHSTENS_S } from "../lib/podcasts/ausschnitt/quelle";
  import { onDestroy } from "svelte";

  let { blatt = false }: {
    /** als Blatt von unten (Telefon) statt über der Taste */
    blatt?: boolean;
  } = $props();

  const folge = $derived(istFolge());
  const titel = $derived(folge ? app.currentEpisode?.title ?? "" : app.currentStation?.name ?? "");
  const unter = $derived(folge ? app.currentEpisode?.podcast?.title ?? "" : app.streamTitle || t("teilen.radiosender"));
  // in der Mitte gekürzt: vorn die Adresse, hinten die Stelle (ab, bis) oder das Merkmal bleibt lesbar
  const ohne = $derived(link().replace(/^https:\/\//, ""));
  const ende = $derived(ohne.match(/(&ab=.*|\?geteilt)$/)?.[0] ?? "");
  const anfang = $derived(ohne.slice(0, ohne.length - ende.length));
  const lage = $derived(abschnitt());
  const geraetTeilt = $derived(blatt && kannSystemblatt());
  // Ausschnitt als Audiodatei (RAD-172)
  const audio = $derived(folge && ausschnitt.art === "audio");
  const mb = (bytes: number) => (bytes / 1048576).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const grenzeText = $derived(ausschnitt.grenze ? t(ausschnitt.grenze === "server" ? "teilen.grenzeServer" : "teilen.grenzeFormat", { pro: "\u0000" }).split("\u0000") : []);
  async function erstellen() {
    if (!(await ausschnittErstellen()) && ausschnitt.stand === "fehler") actions.showToast(t("teilen.fehlerAusschnitt", { grund: ausschnitt.fehler }), "error");
  }
  async function dateiWeitergeben() {
    try {
      await dateiTeilen(titel);
    } catch (f) {
      actions.showToast(t("teilen.fehlerTeilen", { grund: (f as Error).message || String(f) }), "error");
    }
  }
  onDestroy(ausschnittVerwerfen);
  const hinweis = $derived(t("teilen.hinweis", { basic: "\u0000" }).split("\u0000"));

  async function kopiertMelden() {
    if (await kopieren()) actions.showToast(t("teilen.kopiertMeldung"), "success");
    else actions.showToast(t("teilen.kopierenFehler"), "error");
  }

  let wurzel = $state<HTMLElement>();
  function draussen(e: PointerEvent) {
    const ziel = e.target as HTMLElement;
    if (wurzel && !wurzel.contains(ziel) && !ziel.closest(".rh-teilen")) teilen.offen = false;
  }
</script>

<svelte:window onpointerdown={draussen} onkeydown={(e) => { if (e.key === "Escape") teilen.offen = false; }} />

{#snippet zeitzeile(was: "ab" | "bis", an: boolean, wert: number, setzen: (s: number | "jetzt") => void)}
  <button class="knopf rh-teilen-schalter" class:aktiv={an} type="button" disabled={(was === "bis" && !teilen.mitAb) || (was === "bis" && ausschnitt.art === "audio")} aria-pressed={an} onclick={() => schalten(was)}>
    <i class="fa-solid {an ? 'fa-square-check' : 'fa-square'}"></i>{t(`teilen.${was}`)}</button>
  <div class="rh-teilen-zeit" class:aus={!an}>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.frueher")} title={t("teilen.frueher")} onclick={() => setzen(wert - SCHRITT_S)}><i class="fa-solid fa-minus"></i></button>
    <span class="rh-teilen-uhr">{stellenzeit(wert)}</span>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.spaeter")} title={t("teilen.spaeter")} onclick={() => setzen(wert + SCHRITT_S)}><i class="fa-solid fa-plus"></i></button>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.jetzt")} title={t("teilen.jetzt")} onclick={() => setzen("jetzt")}><i class="fa-solid fa-location-crosshairs"></i></button>
  </div>
{/snippet}

<div class="rh-teilen-wahl" class:blatt bind:this={wurzel} role="dialog" aria-label={t(folge ? "teilen.stelle" : "teilen.sender")}>
  <p class="rh-teilen-kopf"><i class="fa-solid fa-share-nodes"></i>{t(folge ? "teilen.stelle" : "teilen.sender")}</p>
  <div class="rh-teilen-quelle">
    <i class="fa-solid {folge ? 'fa-podcast' : 'fa-tower-broadcast'}"></i>
    <span><b>{titel}</b><small>{unter}</small></span>
  </div>

  {#if folge}
    <!-- Link auf die Stelle oder der Ausschnitt als Audiodatei (RAD-172); gesperrt, wo die Quelle nicht schneiden kann -->
    <div class="segment rh-teilen-art" role="group" aria-label={t("teilen.wasTeilen")}>
      <button class:aktiv={!audio} type="button" aria-pressed={!audio} onclick={() => artWaehlen("link")}><i class="fa-solid fa-link"></i>{t("teilen.link")}</button>
      <button class:aktiv={audio} type="button" aria-pressed={audio} disabled={!!ausschnitt.grenze} title={t("teilen.audiodateiHilfe")}
          onclick={() => artWaehlen("audio")}><i class="fa-solid fa-file-audio"></i>{t("teilen.audiodatei")}</button>
    </div>
    {#if ausschnitt.grenze}
      <p class="rh-teilen-grenze"><i class="fa-solid fa-lock"></i><span>{grenzeText[0]}<a href={PRO_QUELLCODE} target="_blank" rel="noopener">RadioHub PRO</a>{grenzeText[1] ?? ""}</span></p>
      <!-- stattdessen der Bereich als Link: der Empfänger hört genau Ab bis Bis (RAD-174) -->
      {#if !(teilen.mitAb && teilen.mitBis)}
        <button class="knopf rh-teilen-bereich" type="button" title={t("teilen.bereichHilfe")} onclick={bereichWaehlen}>
          <i class="fa-solid fa-arrows-left-right-to-line"></i>{t("teilen.bereichLink")}</button>
      {/if}
    {/if}
    <div class="rh-teilen-stellen">
      {@render zeitzeile("ab", teilen.mitAb, teilen.ab, abSetzen)}
      {@render zeitzeile("bis", teilen.mitAb && teilen.mitBis, teilen.bis, bisSetzen)}
    </div>
    {#if lage}
      <!-- Lage des Abschnitts in der Folge -->
      <div class="rh-teilen-band" aria-hidden="true"><span class="rh-teilen-strecke" style:left="{lage.von * 100}%" style:width="{(lage.bis - lage.von) * 100}%"></span></div>
    {/if}
  {/if}

  {#if audio}
    <!-- Länge, Größe und Stand des Ausschnitts; fertig mit Name und Probehören -->
    <div class="rh-teilen-datei">
      <i class="fa-solid {ausschnitt.stand === 'fertig' ? 'fa-file-audio' : 'fa-scissors'}"></i>
      <span><b>{ausschnitt.datei?.name ?? t("teilen.ausschnitt", { zeit: stellenzeit(ausschnittLaenge()) })}</b>
        <small>{#if ausschnitt.stand === "laeuft"}{ausschnitt.geladen ? t("teilen.laedtMb", { von: mb(ausschnittBytes() * ausschnitt.geladen), gesamt: mb(ausschnittBytes()) }) : t("teilen.schneidet")}
          {:else if ausschnitt.datei}{mb(ausschnitt.datei.size)} MB
          {:else}{t("teilen.umfang", { mb: mb(ausschnittBytes()), min: AUSSCHNITT_HOECHSTENS_S / 60 })}{/if}</small></span>
      {#if ausschnitt.stand === "fertig"}
        <button class="knopf" class:aktiv={ausschnitt.probe} type="button" aria-pressed={ausschnitt.probe} aria-label={t(ausschnitt.probe ? "teilen.probeStopp" : "teilen.probe")}
            title={t(ausschnitt.probe ? "teilen.probeStopp" : "teilen.probe")} onclick={probeSchalten}><i class="fa-solid {ausschnitt.probe ? 'fa-stop' : 'fa-play'}"></i></button>
      {/if}
    </div>
    {#if ausschnitt.stand === "laeuft"}
      <div class="rh-teilen-band" aria-hidden="true"><span class="rh-teilen-strecke" style:left="0" style:width="{ausschnitt.geladen * 100}%"></span></div>
    {/if}
    <div class="rh-teilen-tasten">
      {#if ausschnitt.stand === "fertig"}
        <button class="knopf" class:primaer={!(blatt && kannDateiTeilen())} type="button" onclick={dateiLaden}><i class="fa-solid fa-download"></i>{t("teilen.dateiLaden")}</button>
        {#if kannDateiTeilen()}
          <button class="knopf" class:primaer={blatt} type="button" onclick={dateiWeitergeben}><i class="fa-solid fa-arrow-up-from-bracket"></i>{t("teilen.systemblatt")}</button>
        {/if}
      {:else}
        <button class="knopf primaer" type="button" disabled={ausschnitt.stand === "laeuft" || ausschnittLaenge() < 1} onclick={erstellen}>
          <i class="fa-solid {ausschnitt.stand === 'laeuft' ? 'fa-spinner fa-spin' : 'fa-scissors'}"></i>{t("teilen.erstellen")}</button>
      {/if}
    </div>
    <p class="rh-teilen-hinweis"><i class="fa-solid fa-circle-info"></i><span>{t("teilen.entsteht")}</span></p>
  {:else}
    <div class="rh-teilen-link" title={link()}><i class="fa-solid fa-link"></i><span>{anfang}</span><em>{ende}</em></div>

    <div class="rh-teilen-tasten">
      <button class="knopf" class:primaer={!geraetTeilt} type="button" onclick={kopiertMelden}>
        <i class="fa-solid {teilen.kopiert ? 'fa-check' : 'fa-copy'}"></i>{t(teilen.kopiert ? "teilen.kopiert" : "teilen.kopieren")}</button>
      {#if kannSystemblatt()}
        <button class="knopf" class:primaer={geraetTeilt} type="button" onclick={() => systemblatt(titel)}><i class="fa-solid fa-arrow-up-from-bracket"></i>{t("teilen.systemblatt")}</button>
      {/if}
    </div>
  <p class="rh-teilen-hinweis"><i class="fa-solid fa-globe"></i><span>{hinweis[0]}<a href={BASIC_ADRESSE} target="_blank" rel="noopener">RadioHub Basic</a>{hinweis[1] ?? ""}</span></p>
  {/if}
</div>
