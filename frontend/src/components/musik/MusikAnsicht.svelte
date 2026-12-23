<script lang="ts">
  // Musik am Rechner (RAD-182, Entwürfe 01 und 02): Werkzeugzeile mit Zähler, Suche, Zufall und Übernehmen, darunter die
  // Unterseiten Sammlung, Listen, Zuordnung und Aufräumen. Die Adresse sagt, was offen ist:
  //   /musik                  Sammlung, neueste Titel oder Treffer der Suche
  //   /musik/kuenstler/<id>   Künstlerseite        /musik/album/<id>   Album
  //   /musik/listen[/<id>]    Listen               /musik/zuordnung, /musik/aufraeumen   Großansichten
  // MIDI gehört nicht hierher (Nutzer 17.12.2026).
  import { onDestroy, tick, untrack } from "svelte";
  import { appState, actions } from "../../lib/store.svelte.js";
  import Suchfeld from "../radio/Suchfeld.svelte";
  import { musikSuchverlauf } from "../../lib/radio/suchverlauf";
  import { t } from "../../lib/i18n.svelte.js";
  import { api } from "../../lib/api.js";
  import { kopf } from "../../lib/sitzung";
  import { musikquelle, type Stand, type Titel } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen, startzahl } from "../../lib/musik/spielen.svelte";
  import { fokus } from "../../spieler/fokus.svelte";
  import { zumLaufenden } from "../../spieler/aktionen";
  import { folgt, LAUFENDE_ZEILE, springt, SPRUNG_GILT_MS } from "../../lib/musik/herkunft";
  import type { Spieleintrag } from "../../lib/aufnahmen/spielreihe";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Aufraeumen from "./Aufraeumen.svelte";
  import AlbumSeite from "./AlbumSeite.svelte";
  import KuenstlerSeite from "./KuenstlerSeite.svelte";
  import Listen from "./Listen.svelte";
  import RechteSpalte from "./RechteSpalte.svelte";
  import MusikLeiste from "./MusikLeiste.svelte";
  import TitelListe from "./TitelListe.svelte";
  import TitelMenue from "./TitelMenue.svelte";
  import HerunterladenMenue from "./HerunterladenMenue.svelte";
  import CoverGross from "./CoverGross.svelte";
  import TitelBearbeiten from "./TitelBearbeiten.svelte";
  import Stimmung from "./Stimmung.svelte";
  import Zuordnung from "./Zuordnung.svelte";

  const teile = $derived((appState.routeSegments ?? []) as string[]);
  const unterseite = $derived(["listen", "zuordnung", "aufraeumen"].includes(teile[0]) ? teile[0] : "sammlung");
  const kuenstlerId = $derived(teile[0] === "kuenstler" ? teile[1] ?? null : null);
  const albumId = $derived(teile[0] === "album" ? teile[1] ?? null : null);

  let stand = $state<Stand | null>(null);
  let offenZahl = $state(0);
  let treffer = $state<Titel[]>([]);
  let wahl: HTMLInputElement | undefined = $state();
  let uebernahme = $state<{ fertig: number; gesamt: number } | null>(null);

  $effect(() => {
    void musik.fassung;
    void musikquelle.stand().then((s) => (stand = s)).catch(() => {});
    void musikquelle.offen().then((o) => (offenZahl = o.length)).catch(() => {});
  });

  $effect(() => {
    void musik.fassung;
    const s = musik.suche.trim();
    if (unterseite !== "sammlung" || kuenstlerId || albumId) return;
    const uhr = setTimeout(() => void musikquelle.titel(s, 200).then((x) => (treffer = x)).catch(() => {}), 200);
    return () => clearTimeout(uhr);
  });

  onDestroy(() => { musik.suche = ""; });

  const UNTER = [
    { id: "sammlung", symbol: "compact-disc", text: "musik.sammlung", pfad: "/musik" },
    { id: "listen", symbol: "list-ul", text: "musik.listen", pfad: "/musik/listen" },
    { id: "zuordnung", symbol: "right-left", text: "musik.zuordnung", pfad: "/musik/zuordnung" },
    { id: "aufraeumen", symbol: "broom", text: "musik.aufraeumen", pfad: "/musik/aufraeumen" },
  ] as const;

  const zahl = (n: number) => n.toLocaleString("de-DE");

  // Zweiteilung der Sammlung: rechts die Listenleiste, ihre Breite zieht man am Teiler (bleibt gespeichert)
  const BREITE_SCHLUESSEL = "radiohub_musik_listenbreite";
  const BREITE = { min: 220, max: 560, vorgabe: 300, schritt: 16 };
  const begrenzt = (b: number) => Math.round(Math.min(BREITE.max, Math.max(BREITE.min, b)));
  let listenBreite = $state(begrenzt(Number(localStorage.getItem(BREITE_SCHLUESSEL)) || BREITE.vorgabe));
  let teilung: HTMLDivElement | undefined = $state();
  let zieht = $state(false);
  /** Breite unter dem Zeiger während des Ziehens: nur eine Führungslinie wandert mit, die Seite ordnet sich erst beim
   *  Loslassen einmal neu (Nutzer 18.12.2026: jede Zwischenbreite ließ die ganze Oberfläche stocken) */
  let vorschau = $state<number | null>(null);

  function breiteSpeichern() {
    localStorage.setItem(BREITE_SCHLUESSEL, String(listenBreite));
  }
  function teilerGreifen(e: PointerEvent) {
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    zieht = true;
    vorschau = listenBreite;
  }
  function teilerZiehen(e: PointerEvent) {
    if (zieht && teilung) vorschau = begrenzt(teilung.getBoundingClientRect().right - e.clientX);
  }
  /** jedes Ende des Zeigers beendet das Ziehen (Loslassen, Abbruch, verlorener Fang), sonst bliebe der Zeiger hängen */
  function teilerLoslassen() {
    if (!zieht) return;
    zieht = false;
    if (vorschau !== null) listenBreite = vorschau;
    vorschau = null;
    breiteSpeichern();
  }
  function teilerTaste(e: KeyboardEvent) {
    const neu = { ArrowLeft: listenBreite + BREITE.schritt, ArrowRight: listenBreite - BREITE.schritt, Home: BREITE.max, End: BREITE.min }[e.key];
    if (neu === undefined) return;
    e.preventDefault();
    listenBreite = begrenzt(neu);
    breiteSpeichern();
  }

  async function zufall() {
    try {
      const liste = await musikquelle.wuerfeln();
      spielen(liste.titel_liste, undefined, false, `/musik/listen/${liste.id}`);   // 50 neue in die magische Liste Zufall
      musik.geaendert();
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }

  /** Dateien vom Gerät nacheinander in die Sammlung nehmen; am Ende sagt eine Meldung, was daraus wurde */
  async function uebernehmen(e: Event) {
    const feld = e.currentTarget as HTMLInputElement;
    const dateien = [...(feld.files ?? [])];
    feld.value = "";
    if (!dateien.length) return;
    const zaehler: Record<string, number> = { neu: 0, fassung: 0, schon_da: 0, abgelehnt: 0, fehler: 0 };
    uebernahme = { fertig: 0, gesamt: dateien.length };
    for (const datei of dateien) {
      try {
        const antwort = await fetch(`${api.baseUrl}/api/musik/dateien`, { method: "POST", body: datei,
          headers: kopf({ "X-Dateiname": encodeURIComponent(datei.name) }) });
        if (!antwort.ok) throw new Error(String(antwort.status));
        zaehler[(await antwort.json()).art]++;
      } catch {
        zaehler.fehler++;
      }
      uebernahme = { fertig: uebernahme.fertig + 1, gesamt: dateien.length };
    }
    uebernahme = null;
    musik.geaendert();
    actions.showToast(t("musik.uebernommen", zaehler), zaehler.fehler ? "error" : "success");
  }

  // Fokus (Nutzer 18.12.2026: kontextabhängig): der Sprung führt auf die Seite, wo die Reihe begann; dort rollt die
  // laufende Zeile in die Mitte, sobald sie gezeichnet ist. Ist der Fokus an, rollt die Seite der Reihe mit jedem Titel mit.
  $effect(() => {
    const sprung = appState.sourceJumpRequest as { type: string; ts: number } | null;
    if (!sprung || !springt(sprung)) return;
    // eine Reihe aus den Treffern: dasselbe Suchwort wie beim Start, damit die Zeile wieder dasteht
    const woher = untrack(() => appState.currentRecording) as Spieleintrag | null;
    if (woher?.quelleSuche !== undefined && location.pathname === woher.quellePfad) musik.suche = woher.quelleSuche;
    const bis = sprung.ts + SPRUNG_GILT_MS;
    let uhr: ReturnType<typeof setTimeout> | undefined;
    const suchen = () => {
      const zeile = document.querySelector<HTMLElement>(LAUFENDE_ZEILE);
      if (zeile) zeile.scrollIntoView({ block: "center", behavior: "smooth" });
      else if (Date.now() < bis) uhr = setTimeout(suchen, 150);
    };
    suchen();
    return () => clearTimeout(uhr);
  });
  // was beim Öffnen der Musik schon läuft, zieht die Ansicht nicht weg (RAD-205); erst der nächste Titel tut es
  let gefolgt: string | null = laufenderTitel();
  let gesehen = startzahl();
  $effect(() => {
    const id = laufenderTitel();
    if (!id || id === gefolgt) return;
    gefolgt = id;
    const neu = startzahl() !== gesehen;
    gesehen = startzahl();
    const seite = (untrack(() => appState.currentRecording) as Spieleintrag | null)?.quellePfad;
    if (fokus.an && folgt(neu, location.pathname, seite)) void tick().then(zumLaufenden);
  });
</script>

<div class="rh-musik">
  <MusikLeiste gewaehlt={kuenstlerId ?? albumId} suche={musik.suche} />
  <main class="rh-haupt">
    {#if kuenstlerId || albumId}<Stimmung />{/if}
    <div class="rh-werkzeug">
      <div class="rh-werkzeug-zeile">
        <div class="rh-zaehler" title={t("musik.zaehlerHilfe")}>
          <ak-segmente art="7" stellen="5" farbe="gruen" text={zahl(unterseite === "zuordnung" ? offenZahl : stand?.titel ?? 0)} role="img"
            aria-label={String(stand?.titel ?? 0)}></ak-segmente>
          <span class="ak-etikett">{t(unterseite === "zuordnung" ? "musik.offen" : "musik.titel")}</span>
          <span class="rh-breit">{t("musik.kuenstlerZahl", { n: zahl(stand?.kuenstler ?? 0) })}</span></div>
        <Suchfeld wert={musik.suche} gedaechtnis={musikSuchverlauf} name="musik-suche" platzhalter={t("musik.suchen")} beschriftung={t("musik.suchen")}
                  hilfe={t("musik.suchen")} onsuche={(s) => (musik.suche = s)} onfokus={() => { if (unterseite !== "sammlung") actions.navigateTo("/musik"); }} />
        <button class="knopf" type="button" class:aktiv={musik.party} aria-pressed={musik.party} title={t("musik.partyHilfe")}
                onclick={() => musik.partyUmschalten()}><i class="fa-solid fa-champagne-glasses"></i><span class="rh-breit">{t("musik.party")}</span></button>
        <button class="knopf" type="button" title={t("musik.zufallHilfe")} onclick={zufall} disabled={!stand?.titel}><i class="fa-solid fa-shuffle"></i><span class="rh-breit">{t("musik.zufall")}</span></button>
        <button class="knopf" type="button" title={t("musik.uebernehmenHilfe")} onclick={() => wahl?.click()} disabled={!!uebernahme}>
          <i class="fa-solid fa-{uebernahme ? 'spinner fa-spin' : 'cloud-arrow-up'}"></i><span class="rh-breit">{uebernahme ? `${uebernahme.fertig} / ${uebernahme.gesamt}` : t("musik.uebernehmen")}</span></button>
        <input bind:this={wahl} type="file" multiple accept="audio/*,.flac,.m4a,.ogg,.opus,.wma" hidden onchange={uebernehmen} />
      </div>
      <div class="rh-werkzeug-zeile mu-unter">
        <div class="segment" role="group" aria-label={t("schale.musik")}>
          {#each UNTER as u (u.id)}
            <button type="button" class:aktiv={unterseite === u.id} aria-pressed={unterseite === u.id} onclick={() => actions.navigateTo(u.pfad)}>
              <i class="fa-solid fa-{u.symbol}"></i>{t(u.text)}{#if u.id === "zuordnung" && offenZahl} ({offenZahl}){/if}</button>
          {/each}
        </div>
        {#if kuenstlerId || albumId}
          <button type="button" class="mu-chip link mu-kopf-zurueck" onclick={() => history.back()}><i class="fa-solid fa-chevron-left"></i>{t("musik.zurueck")}</button>
        {/if}
      </div>
    </div>
    {#if unterseite === "sammlung"}
      <div class="mu-teilung" class:zieht bind:this={teilung} style:--mu-listenbreite="{listenBreite}px">
        {#if vorschau !== null}<div class="mu-teiler-geist" style:right="{vorschau + 5}px" aria-hidden="true"></div>{/if}
        <div class="mu-flaeche">
          {#if kuenstlerId}
            {#key kuenstlerId}<KuenstlerSeite kennung={kuenstlerId} />{/key}
          {:else if albumId}
            {#key albumId}<AlbumSeite kennung={albumId} />{/key}
          {:else if stand && !stand.titel}
            <div class="rh-ohne-treffer"><i class="fa-solid fa-compact-disc"></i><b>{t("musik.leer")}</b><span>{t("musik.leerHilfe")}</span></div>
          {:else}
            <div class="mu-abschnitt"><h3>{t(musik.suche.trim() ? "musik.treffer" : "musik.neueste")}</h3><span>{treffer.length}</span></div>
            <TitelListe titel={treffer} />
          {/if}
        </div>
        <!-- fokussierbarer Fenstersplitter nach ARIA (separator mit Wert), die Prüfung kennt diese Rolle nur als statisch -->
        <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
        <div class="mu-teiler" role="separator" tabindex="0" aria-orientation="vertical" aria-label={t("musik.listenBreite")} title={t("musik.listenBreite")}
             aria-valuemin={BREITE.min} aria-valuemax={BREITE.max} aria-valuenow={listenBreite}
             onpointerdown={teilerGreifen} onpointermove={teilerZiehen} onpointerup={teilerLoslassen} onpointercancel={teilerLoslassen}
             onlostpointercapture={teilerLoslassen}
             onkeydown={teilerTaste} ondblclick={() => { listenBreite = BREITE.vorgabe; breiteSpeichern(); }}></div>
        <RechteSpalte {kuenstlerId} />
      </div>
    {:else}
      <div class="mu-flaeche">
        {#if unterseite === "zuordnung"}
          <Zuordnung onzahl={(n) => (offenZahl = n)} />
        {:else if unterseite === "aufraeumen"}
          <Aufraeumen />
        {:else}
          <Listen kennung={teile[1] ?? null} />
        {/if}
      </div>
    {/if}
  </main>
</div>
{#if musik.menue}<TitelMenue />{/if}
{#if musik.herunterladen}<HerunterladenMenue />{/if}
<CoverGross />
{#if musik.bearbeiten}{#key musik.bearbeiten.titelId}<TitelBearbeiten titelId={musik.bearbeiten.titelId} albumId={musik.bearbeiten.albumId} />{/key}{/if}
