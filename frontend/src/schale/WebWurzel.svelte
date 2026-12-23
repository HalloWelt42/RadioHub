<script lang="ts">
  // Wurzel der Webversion (RAD-4, Entscheidung 27): Radio und Podcasts (RAD-102, alles im Browser), ohne Backend und
  // ohne Anmeldung. Am Rechner Kopf mit
  // Radio und Einstellungen, die Radio-Ansicht oder die Einstellungen und die Kanzel; am Telefon die Telefonansicht
  // mit Radio und Wecker (Weckansicht quer, Wecker im Speicher des Browsers, RAD-15). Dieselben Bausteine wie die volle App; was fehlt, blenden sie über die Fähigkeiten der Senderquelle
  // und des Wiedergabewegs selbst aus.
  import Kanzel from "../spieler/Kanzel.svelte";
  import RadioAnsicht from "../components/radio/RadioAnsicht.svelte";
  import PodcastAnsicht from "../components/podcast/PodcastAnsicht.svelte";
  import EinstellungenSeite from "../components/einstellungen/EinstellungenSeite.svelte";
  import Telefon from "../components/telefon/Telefon.svelte";
  import Kopf from "./Kopf.svelte";
  import Meldung from "./Meldung.svelte";
  import GeteiltKarte from "../components/GeteiltKarte.svelte";
  import CountdownEbene from "../components/ereignisse/CountdownEbene.svelte";
  import NeuesEbene from "../components/neues/NeuesEbene.svelte";
  import { ereignisse } from "../lib/ereignisse/stand.svelte";
  import { senderquelle } from "$ziel/quelle";
  import { podcastquelle, teilempfang } from "$ziel/podcasts";
  import { appState, actions } from "../lib/store.svelte.js";
  import * as router from "../lib/router.js";
  import { geraet } from "../lib/geraet.svelte.js";
  import { tasteDerApp } from "./tastatur";
  import { starten as aktualisierungStarten } from "../lib/aktualisierung.svelte.js";
  import { geraetespracheAnwenden } from "../lib/sprache";

  const BEREICHE = ["radio", "podcasts", "hoerspiele", "settings"] as const;
  // ohne Server: Sprache dieses Geräts (RAD-28)
  geraetespracheAnwenden();
  const TELEFON = { podcasts: true, aufnahmen: false, wecker: true, backend: false };

  // Adresse und Bereich (Zurück und Vor im Browser); es gibt Radio, Podcasts, die Einstellungen (ohne Server: Allgemein,
  // Darstellung, Radio, Wecker und Zeitansage, RAD-11) und am Telefon den Wecker
  $effect(() => {
    const anfang = router.init((info: { tab: string; segments: string[] }) => {
      appState.activeTab = info.tab;
      appState.routeSegments = info.segments;
    });
    appState.activeTab = anfang.tab;
    appState.routeSegments = anfang.segments;
  });
  $effect(() => {
    const tab = appState.activeTab as string;
    const wecker = tab === "wecker" && geraet.telefon && TELEFON.wecker;
    if (!(BEREICHE as readonly string[]).includes(tab) && !wecker) actions.navigateTo("/radio", { replace: true });
  });

  // Neue Fassung erkennen; neu geladen wird nur auf Wunsch über den Hinweis (RAD-20)
  $effect(() => { aktualisierungStarten(appState); });

  function taste(e: KeyboardEvent) {
    if (!geraet.telefon) tasteDerApp(e, BEREICHE);
  }
</script>

<svelte:window onkeydown={taste} />

<!-- Mit dir geteilt (RAD-171): alle geteilten Links führen auf die Basic -->
<GeteiltKarte {senderquelle} {podcastquelle} {teilempfang} />

{#if geraet.telefon}
  <Telefon angebot={TELEFON} />
{:else}
  <div class="rh-app">
    <Kopf bereiche={[...BEREICHE]} ausgabe="basic" />
    <main class="rh-mitte">
      {#if appState.activeTab === "settings"}
        <EinstellungenSeite bereichszahl={BEREICHE.length} />
      {:else if appState.activeTab === "podcasts" || appState.activeTab === "hoerspiele"}
        {#key appState.activeTab}<PodcastAnsicht />{/key}
      {:else}
        <RadioAnsicht />
      {/if}
    </main>
    <Kanzel />
  </div>
  <Meldung />
  <CountdownEbene />
  <NeuesEbene ruhig={ereignisse.offen || ereignisse.draengt} />
{/if}
