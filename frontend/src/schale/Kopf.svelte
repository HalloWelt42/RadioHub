<script lang="ts">
  // Kopf am Rechner wie im Entwurf (mockups/radio-filter/rechner.html): Schriftzug RadioHub mit dem Zeichen der
  // Ausgabe, Pillen-Navigation mit Tastenlicht, die in den Inhalt ragt, und rechts
  // die Bedienung (Thema, Schrift, Sprache, Abmelden; KopfBedienung, RAD-71). Das Tastenlicht zeigt, welcher Bereich gerade spielt (blau) oder aufnimmt (rot). Neben dem
  // Schriftzug das Zeichen der Ausgabe (Nutzer 20.11.2026): PRO in Gold; die Basic-Webversion (RAD-4) zeigt BASIC in Silber,
  // das selbst zum Quellcode der PRO führt, ohne Konto.
  import { appState, actions } from "../lib/store.svelte.js";
  import { t } from "../lib/i18n.svelte.js";
  import KopfBedienung from "./KopfBedienung.svelte";
  import { PRO_QUELLCODE, type Ausgabe } from "../lib/ausgabe";
  import { ARTEN } from "../lib/podcasts/arten";
  import { seiteTeilen } from "../lib/weitergeben";
  import { melden } from "../components/weitergeben/melden";
  import { neues } from "../lib/neues/stand.svelte";

  type Bereich = "radio" | "recordings" | "podcasts" | "hoerspiele" | "musik" | "settings";
  let { bereiche = ["radio", "recordings", "podcasts", "hoerspiele", "settings"], ausgabe = "pro" }: {
    /** angebotene Bereiche in der Navigation */
    bereiche?: Bereich[];
    /** PRO mit Backend (Konto), Basic als Webversion ohne */
    ausgabe?: Ausgabe;
  } = $props();
  const backend = $derived(ausgabe === "pro");

  // Einstellungen nur als Symbol, damit die Leiste mit Hörspielen (und später Musik) nicht zu eng wird (RAD-181)
  const ALLE = [
    { id: "radio", text: "schale.radio", symbol: "fa-radio", nurSymbol: false },
    { id: "recordings", text: "schale.aufnahmen", symbol: "fa-circle-dot", nurSymbol: false },
    { id: "podcasts", text: ARTEN.podcast.text, symbol: ARTEN.podcast.symbol, nurSymbol: false },
    { id: "hoerspiele", text: ARTEN.hoerspiel.text, symbol: ARTEN.hoerspiel.symbol, nurSymbol: false },
    { id: "musik", text: "schale.musik", symbol: "fa-music", nurSymbol: false },
    { id: "settings", text: "schale.einstellungen", symbol: "fa-sliders", nurSymbol: true },
  ] as const;
  const BEREICHE = $derived(ALLE.filter((b) => bereiche.includes(b.id)));

  // welcher Bereich die laufende Wiedergabe trägt
  const spielt = $derived(
    !appState.isPlaying && !appState.isPaused ? null
      : appState.playerMode === "podcast" ? ARTEN[artDerFolge()].bereich
      : appState.playerMode === "recording" ? ((appState.currentRecording as { source?: string } | null)?.source === "musik" ? "musik" : "recordings")
      : appState.playerMode === "hls" || appState.playerMode === "direct" ? "radio" : null,
  );

  /** Art des Abos der laufenden Folge: das Licht steht bei Podcasts oder Hörspielen */
  function artDerFolge() {
    const art = (appState.podcastPlaylistPodcast as { art?: string } | null)?.art;
    return art === "hoerspiel" ? "hoerspiel" : "podcast";
  }

  function licht(id: string): { farbe: "rot" | "blau" | "gruen"; zustand: "an" | "aus" | "blinkt" } {
    if (id === "radio" && appState.isRecording) return { farbe: "rot", zustand: "blinkt" };
    if (spielt === id) return { farbe: "blau", zustand: "an" };
    return { farbe: "gruen", zustand: "aus" };
  }

  const aktiv = (id: string) => appState.activeTab === id || (id === "radio" && appState.activeTab === "wecker");
</script>

<header class="rh-kopf">
  <div class="rh-marke">
    <span class="rh-marke-zeile"><a class="rh-logo" href="/radio" aria-label="RadioHub" onclick={(e) => { e.preventDefault(); actions.navigateTo("/radio"); }}><!--
        Buchstaben einzeln für den Glanzlauf (RAD-71) -->{#each "RadioHub".split("") as zeichen, i (i)}<span class="rh-logo-zeichen" style:--i={i} aria-hidden="true">{zeichen}</span>{/each}</a>
      {#if backend}<span class="rh-pro" title={t("schale.proTitel")}>PRO</span>
      {:else}<a class="rh-basic" href={PRO_QUELLCODE} target="_blank" rel="noopener" title={t("schale.basicVerweis")} aria-label={t("schale.basicVerweis")}>BASIC</a>{/if}</span>
    <span class="rh-unterzeile">{t("app.digitalAudioSystem")}</span>
  </div>
  <nav class="rh-nav" aria-label={t("schale.bereiche")}><div class="rh-nav-schiene">
    {#each BEREICHE as b, i (b.id)}
      {@const l = licht(b.id)}
      <button class="rh-nav-knopf" class:nur-symbol={b.nurSymbol} type="button" aria-current={aktiv(b.id) ? "page" : undefined}
              title="{t(b.text)} ({i + 1})" aria-label={b.nurSymbol ? t(b.text) : undefined}
              onclick={() => { actions.setTab(b.id); }}>
        <ak-led art="schlitz" farbe={l.farbe} zustand={l.zustand}></ak-led><i class="fa-solid {b.symbol}"></i>{#if !b.nurSymbol}<span>{t(b.text)}</span>{/if}
        {#if b.id === "settings" && neues.wartet}<span class="nu-marke" title={t("neues.verfuegbar", { version: neues.wartet })}><i class="fa-solid fa-arrow-up"></i></span>{/if}
      </button>
    {/each}
    {#if !backend}
      <!-- die Seite weitergeben, direkt neben den Einstellungen (RAD-206); eine Aktion, kein Bereich: ohne Tastenlicht -->
      <button class="rh-nav-knopf nur-symbol" type="button" title={t("teilen.radiohub")} aria-label={t("teilen.radiohub")}
              onclick={() => melden(seiteTeilen())}><i class="fa-solid fa-share-nodes"></i></button>
    {/if}
  </div></nav>
  <div class="rh-kopf-rechts">
    <KopfBedienung konto={backend} />
  </div>
</header>
