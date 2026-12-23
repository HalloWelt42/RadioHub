<script lang="ts">
  // RadioHub nach der Anmeldung: am Rechner Kopf, Bereich und Abspielleiste (Kanzel), am Telefon die eigene Ansicht
  // (quer die Weckeransicht). Radio ist neu gebaut (RAD-7), die Kanzel ebenso (RAD-8, wächst über die Marken der
  // Schriftstufen), Podcasts, Aufnahmen mit Schnitt (RAD-17) und Einstellungen (RAD-11) auch; alle lesen die Marken
  // direkt.
  import Kanzel from "./spieler/Kanzel.svelte";
  import { tasteDerApp } from "./schale/tastatur";
  import RadioAnsicht from "./components/radio/RadioAnsicht.svelte";
  import AufnahmenAnsicht from "./components/aufnahmen/AufnahmenAnsicht.svelte";
  import PodcastAnsicht from "./components/podcast/PodcastAnsicht.svelte";
  import SettingsTab from "./components/SettingsTab.svelte";
  import Telefon from "./components/telefon/Telefon.svelte";
  import MusikAnsicht from "./components/musik/MusikAnsicht.svelte";
  import CountdownEbene from "./components/ereignisse/CountdownEbene.svelte";
  import NeuesEbene from "./components/neues/NeuesEbene.svelte";
  import { ereignisse } from "./lib/ereignisse/stand.svelte";
  import PartyEbene from "./components/party/PartyEbene.svelte";
  import { musik } from "./lib/musik/zustand.svelte";
  import { musikZaehlen } from "./lib/musik/spielen.svelte";
  import { musikstandFuehren, musikFortsetzen } from "./lib/musik/musikstand.svelte";
  import { tonelement, beimOeffnenFortsetzen } from "./spieler/tonelement";
  import Kopf from "./schale/Kopf.svelte";
  import Meldung from "./schale/Meldung.svelte";
  import { appState, actions } from "./lib/store.svelte.js";
  import { t } from "./lib/i18n.svelte.js";
  import { api } from "./lib/api.js";
  import * as router from "./lib/router.js";
  import { geraet } from "./lib/geraet.svelte.js";
  import { starten as aktualisierungStarten } from "./lib/aktualisierung.svelte.js";
  import { werbesprungStarten } from "./spieler/werbesprung.svelte";
  import { radiowerbungStarten } from "./spieler/radiowerbung.svelte";
  import { pufferStarten } from "./spieler/puffer.svelte";
  import { messungStarten } from "./spieler/messung.svelte";
  import { einschlafenBinden } from "./lib/einschlafen.svelte";


  // Adresse und Bereich (Zurück und Vor im Browser; alte #-Adressen und die Wurzel leitet der Router um)
  $effect(() => {
    const anfang = router.init((info: { tab: string; segments: string[] }) => {
      appState.activeTab = info.tab;
      appState.routeSegments = info.segments;
    });
    appState.activeTab = anfang.tab;
    appState.routeSegments = anfang.segments;
  });

  // Dienst erreichbar, dann die Einstellungen des Radios; ist er nicht erreichbar, sagt es eine Meldung
  $effect(() => {
    api.health().then(() => actions.initConfig()).catch(() => actions.showToast(t("toast.backendOffline"), "error"));
  });

  // Werbung in Folgen überspringen (RAD-32), am Rechner und am Telefon, nur in PRO
  werbesprungStarten();
  radiowerbungStarten();
  pufferStarten();
  messungStarten();
  einschlafenBinden();
  musikZaehlen();
  musikstandFuehren(tonelement());
  beimOeffnenFortsetzen(musikFortsetzen);

  // Neue Fassung erkennen; neu geladen wird nur auf Wunsch über den Hinweis (RAD-20)
  $effect(() => {
    aktualisierungStarten(appState);
  });

  // Interne Links in Texten (Rechtstexte) ohne Neuladen öffnen
  function internerLink(e: MouseEvent) {
    const a = (e.target as Element | null)?.closest?.("a.md-link-internal");
    if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    actions.navigateTo(a.getAttribute("href"));
  }

  // Tastatur am Rechner (lib/tastatur.ts): die Ziffern wählen die Bereiche in der Reihenfolge der Navigation
  const BEREICHE = ["radio", "recordings", "podcasts", "hoerspiele", "musik", "settings"] as const;
  function taste(e: KeyboardEvent) {
    if (!geraet.telefon) tasteDerApp(e, BEREICHE);
  }
</script>

<svelte:window onkeydown={taste} onclick={internerLink} />

{#if geraet.telefon}
  <Telefon />
{:else}
  <div class="rh-app">
    <Kopf bereiche={[...BEREICHE]} />
    <main class="rh-mitte">
      {#if appState.activeTab === "radio" || appState.activeTab === "wecker"}
        <RadioAnsicht />
      {:else if appState.activeTab === "recordings"}
        <AufnahmenAnsicht />
      {:else if appState.activeTab === "podcasts" || appState.activeTab === "hoerspiele"}
        <!-- Podcasts und Hörspiele sind dieselbe Seite, nach der Art der Abos gefiltert (RAD-181) -->
        {#key appState.activeTab}<PodcastAnsicht />{/key}
      {:else if appState.activeTab === "musik"}
        <MusikAnsicht />
      {:else if appState.activeTab === "settings"}
        <SettingsTab bereichszahl={BEREICHE.length} />
      {/if}
    </main>
    <Kanzel />
  </div>
  <!-- Partymodus (RAD-182): Ebene über allem, Esc oder Kreuz beendet -->
  {#if musik.party}<PartyEbene />{/if}
  <CountdownEbene />
  <NeuesEbene ruhig={musik.party || ereignisse.offen || ereignisse.draengt} />
  <Meldung />
{/if}
