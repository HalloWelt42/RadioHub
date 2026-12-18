<script lang="ts">
  // Partymodus (RAD-182): eine Ebene über der ganzen App. Die Bühne (lib/party/buehne.js) zeichnet und hört über den
  // Abgriff (lib/party/klangabgriff.ts) auf das, was der Player spielt; hier sitzen Leiste, Titelkarte und Tastatur.
  // Zwei Modi: Chill (ruhige Bilder) und Effekt (Bühnenlicht). Wahlweise wählt das
  // Tempo den Modus, der dann bis zum nächsten Titel gilt; einzelne Effekte lassen sich jederzeit gezielt wählen.
  import { onMount } from "svelte";
  import { appState, actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { taste } from "../../spieler/taste";
  import { tonelement } from "../../spieler/tonelement";
  import { buehneErzeugen } from "../../lib/party/buehne.js";
  import { abgreifen, type Abgriff } from "../../lib/party/klangabgriff";
  import { wahlLaden, wahlPruefen, wahlSpeichern, type PartyWahl } from "../../lib/party/wahl";

  let leinwand: HTMLCanvasElement;
  let ebene: HTMLDivElement;
  let schlagLed = $state<HTMLSpanElement>();
  let tempoAnzeige = $state<HTMLSpanElement>();

  type Buehne = ReturnType<typeof buehneErzeugen>;
  /* Bühne und Wahl sind bewusst nicht reaktiv: die Bühne ändert ihren Zustand in jedem Bild. Die Leiste liest eine
     Momentaufnahme, die bei jeder Änderung der Wahl (stand) neu entsteht */
  let buehne = $state.raw<Buehne | null>(null);
  let wahl: PartyWahl | null = null;
  let stand = $state(0);
  const sicht = $derived.by(() => {
    void stand;
    if (!buehne || !wahl) return null;
    return { gruppe: wahl.gruppe, effekt: wahl.effekt, palette: wahl.palette, staerke: wahl.staerke, blitz: wahl.blitz, automatik: wahl.automatik,
             taktwahl: wahl.taktwahl, effekte: buehne.GRUPPEN[wahl.gruppe] as number[], aktuell: buehne.EFFEKTE[wahl.effekt] as { id: string; eigeneFarben?: boolean },
             paletteId: buehne.PALETTEN[wahl.palette].id as string, staerkeId: buehne.STAERKE[wahl.staerke].id as string };
  });
  let still = $state(false);
  let vollbild = $state(false);
  let karteDa = $state(false);
  let abgriff = $state.raw<Abgriff | null>(null);

  /** Was gerade läuft: Musik, Folge oder Sender; der Schlüssel wechselt mit jedem Titel (beim Radio mit dem Stücktitel) */
  const jetzt = $derived.by(() => {
    const r = appState.currentRecording as { path: string; name: string; station_name?: string; bild?: string | null } | null;
    if (appState.playerMode === "recording" && r) return { schluessel: r.path, titel: r.name, zeile: r.station_name ?? "", bild: r.bild ?? null };
    const e = appState.currentEpisode as { id: number; title: string } | null;
    const p = appState.podcastPlaylistPodcast as { title?: string } | null;
    if (appState.playerMode === "podcast" && e) return { schluessel: `folge:${e.id}`, titel: e.title, zeile: p?.title ?? "", bild: null };
    const s = appState.currentStation as { uuid: string; name: string } | null;
    if (s) return { schluessel: `sender:${s.uuid}:${appState.streamTitle ?? ""}`, titel: appState.streamTitle || s.name, zeile: appState.streamTitle ? s.name : "", bild: null };
    return { schluessel: "", titel: t("party.nichts"), zeile: "", bild: null };
  });

  const effektModus = $derived(sicht?.gruppe === "effekt");

  function geaendert() {
    stand++;
    if (wahl) wahlSpeichern(wahl);
  }

  /* Titelkarte: beim Öffnen und bei jedem neuen Titel einige Sekunden */
  let karteUhr: ReturnType<typeof setTimeout> | undefined;
  function karteZeigen() {
    clearTimeout(karteUhr);
    karteDa = true;
    karteUhr = setTimeout(() => (karteDa = false), 6000);
  }

  /* Cover: nur Bilder vom eigenen Server (fremde sperren das Auslesen der Farben); sonst ein ruhiges Muster */
  function coverLaden(adresse: string | null) {
    if (!buehne) return;
    if (!adresse) { buehne.coverSetzen(null); return; }
    const b = new Image();
    b.onload = () => buehne?.coverSetzen(b);
    b.onerror = () => buehne?.coverSetzen(null);
    b.src = adresse;
  }

  let letzterSchluessel = "";
  $effect(() => {
    const j = jetzt;
    void stand;
    if (!buehne || j.schluessel === letzterSchluessel) return;
    const erster = letzterSchluessel === "";
    letzterSchluessel = j.schluessel;
    coverLaden(j.bild);
    if (!erster) { buehne.neuerTitel(); karteZeigen(); }
  });

  /* Ruhe: nach acht Sekunden ohne Bewegung blenden Leiste und Zeiger langsam aus, auch wenn die Maus auf der Leiste ruht;
     verlässt sie das Fenster, nach zwei Sekunden. Jede Bewegung, jeder Klick und jede Taste holt die Leiste zurück */
  const RUHE_MS = 8000, RAUS_MS = 2000;
  let ruheUhr: ReturnType<typeof setTimeout> | undefined;
  function wach() {
    still = false;
    clearTimeout(ruheUhr);
    ruheUhr = setTimeout(ruhen, RUHE_MS);
  }
  function ruhen() {
    clearTimeout(ruheUhr);
    still = true;
  }
  function raus() {
    clearTimeout(ruheUhr);
    ruheUhr = setTimeout(ruhen, RAUS_MS);
  }

  function beenden() {
    if (document.fullscreenElement) void document.exitFullscreen();
    musik.partyBeenden();
  }
  function vollbildSchalten() {
    if (document.fullscreenElement) void document.exitFullscreen(); else void document.documentElement.requestFullscreen?.();
  }
  function farbenWeiter() { if (wahl && buehne) { wahl.palette = (wahl.palette + 1) % buehne.PALETTEN.length; geaendert(); } }
  function staerkeWeiter() { if (wahl) { wahl.staerke = (wahl.staerke + 1) % 3; geaendert(); } }
  function blitzSchalten() { if (wahl) { wahl.blitz = !wahl.blitz; geaendert(); } }
  function automatikSchalten() { if (wahl) { wahl.automatik = !wahl.automatik; geaendert(); } }
  function taktwahlSchalten() { if (wahl && buehne) { wahl.taktwahl = !wahl.taktwahl; buehne.zustand.taktEntschieden = false; geaendert(); } }

  /* Tastatur: solange die Ebene offen ist, gehören ihr diese Tasten (vor der Tastatur der App) */
  function tasteGedrueckt(e: KeyboardEvent) {
    if (!buehne || !wahl || e.metaKey || e.ctrlKey || e.altKey) return;
    const g = buehne.GRUPPEN[wahl.gruppe] as number[];
    let erledigt = true;
    if (e.key === "Escape") beenden();
    else if (e.key === " ") actions.togglePause();
    else if (/^[1-9]$/.test(e.key) && g[+e.key - 1] !== undefined) buehne.effektWaehlen(g[+e.key - 1]);
    else if (e.key === "ArrowRight") buehne.effektSchritt(1);
    else if (e.key === "ArrowLeft") buehne.effektSchritt(-1);
    else if (e.key === "g") buehne.gruppeWechseln(true);
    else if (e.key === "f") vollbildSchalten();
    else if (e.key === "a") automatikSchalten();
    else if (e.key === "m") taktwahlSchalten();
    else if (e.key === "b") blitzSchalten();
    else erledigt = false;
    if (erledigt) { e.preventDefault(); e.stopPropagation(); wach(); }
  }

  /* Wischen am Bild wechselt den Effekt, über die Grenze der Modi hinweg */
  let wischStart: number | null = null;
  const wischAn = (e: PointerEvent) => { wischStart = e.clientX; };
  const wischAus = (e: PointerEvent) => {
    if (wischStart === null || !buehne) return;
    const dx = e.clientX - wischStart; wischStart = null;
    if (Math.abs(dx) > 60) buehne.effektSchritt(dx < 0 ? 1 : -1);
  };

  onMount(() => {
    const el = tonelement();
    abgriff = abgreifen(el, { umleitenErlaubt: true });
    abgriff.wecken();
    const w = wahlLaden();
    wahl = w;
    buehne = buehneErzeugen(leinwand, abgriff, w, { beiAenderung: geaendert });
    wahlPruefen(w, buehne.EFFEKTE.map((e) => e.gruppe), buehne.PALETTEN.length);
    letzterSchluessel = "";
    stand++;
    karteZeigen();
    wach();

    let vorher = performance.now(), lauf = 0;
    const bild = (ms: number) => {
      const dt = Math.max(0, Math.min(.05, (ms - vorher) / 1000)); vorher = ms;
      buehne!.zeichnen(ms / 1000, dt);
      const v = buehne!.hoeren.pulse;
      if (schlagLed && tempoAnzeige) {
      schlagLed.style.background = `color-mix(in srgb, var(--led-bernstein) ${Math.round(14 + v * 86)}%, var(--rh-licht-aus))`;
      schlagLed.style.boxShadow = v > .3 ? `0 0 ${Math.round(v * 12)}px var(--led-bernstein)` : "none";
      const bpm = buehne!.hoeren.bpm;
      tempoAnzeige.textContent = bpm && abgriff?.laeuft ? String(Math.round(bpm)) : "---";
      }
      lauf = requestAnimationFrame(bild);
    };
    lauf = requestAnimationFrame(bild);
    const groesse = () => buehne?.groesse();
    const vb = () => (vollbild = !!document.fullscreenElement);
    addEventListener("resize", groesse);
    document.addEventListener("fullscreenchange", vb);
    document.documentElement.addEventListener("mouseleave", raus);
    return () => {
      cancelAnimationFrame(lauf);
      clearTimeout(ruheUhr); clearTimeout(karteUhr);
      removeEventListener("resize", groesse);
      document.removeEventListener("fullscreenchange", vb);
      document.documentElement.removeEventListener("mouseleave", raus);
      abgriff?.frei(); abgriff = null;
    };
  });
</script>

<svelte:window onkeydowncapture={tasteGedrueckt} />

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="pa-ebene" data-theme="dunkel" class:still bind:this={ebene} role="dialog" tabindex="-1" aria-modal="true" aria-label={t("party.titel")}
     onpointermove={wach} onpointerdown={wach}>
  <canvas class="pa-leinwand" bind:this={leinwand} onpointerdown={wischAn} onpointerup={wischAus}></canvas>

  {#if karteDa}
    <div class="pa-karte">
      {#if jetzt.bild}<img src={jetzt.bild} alt="" />{:else}<span class="pa-karte-bild"><i class="fa-solid fa-music"></i></span>{/if}
      <div class="pa-karte-text"><b>{jetzt.titel}</b>{#if jetzt.zeile}<span>{jetzt.zeile}</span>{/if}</div>
    </div>
  {/if}

  <div class="pa-unten">
    {#if sicht}
      <p class="pa-name">
        <b>{t(`party.e_${sicht.aktuell.id}`)}</b><span class="pa-hilfe">{" · "}{t(`party.e_${sicht.aktuell.id}_hilfe`)}</span>
        {#if abgriff?.weg === "keiner"}<span class="pa-hinweis">{" · "}{t("party.ohneAbgriff")}</span>{/if}
      </p>
    {/if}
    {#if sicht}
      <div class="pa-leiste rh-tastenfeld">
        <section class="pa-gruppe">
          <div class="ak-tastenreihe">
            <span class="pa-schlag" title={t("party.tempoHilfe")}><span class="pa-led" bind:this={schlagLed}></span><span class="pa-bpm"><span bind:this={tempoAnzeige}>---</span><small>BPM</small></span></span>
            <ak-taster art="glas" symbol="fa-backward-step" farbe="weiss" licht="bernstein" modus="tasten"
              use:taste={{ hilfe: t("party.zurueck"), beiDruck: () => actions.navigatePrev() }}></ak-taster>
            <ak-taster class="rh-t-gruen" art="glas" symbol="fa-play" farbe="gruen" licht="gruen"
              use:taste={{ an: appState.isPlaying, licht: appState.isPlaying ? "an" : "aus", symbol: appState.isPlaying ? "fa-pause" : "fa-play",
                           hilfe: t(appState.isPlaying ? "party.pause" : "party.spielen"), beiDruck: () => actions.togglePause() }}></ak-taster>
            <ak-taster art="glas" symbol="fa-forward-step" farbe="weiss" licht="bernstein" modus="tasten"
              use:taste={{ hilfe: t("party.weiter"), beiDruck: () => actions.navigateNext() }}></ak-taster>
          </div>
          <span class="ak-etikett">{t("party.gruppeTitel")}</span>
        </section>
        <section class="pa-gruppe">
          <div class="ak-tastenreihe">
            {#key sicht.gruppe}
              <ak-taster art="glas" symbol={effektModus ? "fa-champagne-glasses" : "fa-moon"} farbe="weiss" licht={effektModus ? "violett" : "cyan"}
                use:taste={{ an: true, licht: "an", hilfe: t(effektModus ? "party.modusEffekt" : "party.modusChill"), beiDruck: () => buehne?.gruppeWechseln(true) }}></ak-taster>
              {#each sicht.effekte as nr, j (nr)}
                {@const e = buehne!.EFFEKTE[nr] as { id: string; symbol: string }}
                <ak-taster art="glas" symbol={`fa-${e.symbol}`} farbe="weiss" licht="bernstein"
                  use:taste={{ an: sicht.effekt === nr, licht: sicht.effekt === nr ? "an" : "aus",
                               hilfe: `${j + 1} · ${t(`party.e_${e.id}`)}: ${t(`party.e_${e.id}_hilfe`)}`, beiDruck: () => buehne?.effektWaehlen(nr) }}></ak-taster>
              {/each}
            {/key}
          </div>
          <span class="ak-etikett">{t("party.gruppeEffekt")}</span>
        </section>
        <section class="pa-gruppe">
          <div class="ak-tastenreihe">
            <ak-taster art="glas" symbol="fa-palette" farbe="weiss" licht="bernstein" modus="tasten"
              use:taste={{ gesperrt: !!sicht.aktuell.eigeneFarben,
                           hilfe: sicht.aktuell.eigeneFarben ? t("party.farbenEigene") : t("party.farben", { name: t(`party.p_${sicht.paletteId}`) }),
                           beiDruck: farbenWeiter }}></ak-taster>
            <ak-taster art="glas" symbol="fa-sun" farbe="weiss" licht="bernstein" modus="tasten"
              use:taste={{ hilfe: t("party.staerke", { name: t(`party.s_${sicht.staerkeId}`) }), beiDruck: staerkeWeiter }}></ak-taster>
            <ak-taster art="glas" symbol="fa-bolt" farbe="weiss" licht="rot"
              use:taste={{ an: sicht.blitz, licht: sicht.blitz ? "an" : "aus", hilfe: t("party.blitz"), beiDruck: blitzSchalten }}></ak-taster>
            <ak-taster art="glas" symbol="fa-gauge-high" farbe="weiss" licht="violett"
              use:taste={{ an: sicht.taktwahl, licht: sicht.taktwahl ? "an" : "aus", hilfe: t(sicht.taktwahl ? "party.taktwahlAn" : "party.taktwahlAus"), beiDruck: taktwahlSchalten }}></ak-taster>
            <ak-taster art="glas" symbol="fa-arrows-rotate" farbe="weiss" licht="cyan"
              use:taste={{ an: sicht.automatik, licht: sicht.automatik ? "an" : "aus", hilfe: t("party.automatik"), beiDruck: automatikSchalten }}></ak-taster>
          </div>
          <span class="ak-etikett">{t("party.gruppeLicht")} · {t(`party.p_${sicht.paletteId}`)} · {t(`party.s_${sicht.staerkeId}`)}</span>
        </section>
        <section class="pa-gruppe pa-ende">
          <div class="ak-tastenreihe">
            <ak-taster art="glas" symbol="fa-expand" farbe="weiss" licht="bernstein"
              use:taste={{ an: vollbild, licht: vollbild ? "an" : "aus", symbol: vollbild ? "fa-compress" : "fa-expand", hilfe: t("party.vollbild"), beiDruck: vollbildSchalten }}></ak-taster>
            <ak-taster art="glas" symbol="fa-xmark" farbe="weiss" licht="rot" modus="tasten"
              use:taste={{ hilfe: t("party.beenden"), beiDruck: beenden }}></ak-taster>
          </div>
          <span class="ak-etikett">{t("party.gruppeEnde")}</span>
        </section>
      </div>
    {/if}
  </div>
</div>

<style>
  /* Die Bühne ist immer dunkel (data-theme="dunkel" an der Ebene), sonst gingen die Lichter unter; Farben und Schrift
     kommen aus den Marken der App, die Leiste trägt das Gehäuse der Abspielleiste */
  .pa-ebene { position: fixed; inset: 0; z-index: 900; --pa-schatten: color-mix(in srgb, var(--rh-licht-aus) 88%, transparent);
              background: radial-gradient(ellipse at 50% 40%, color-mix(in srgb, var(--rh-licht-aus) 86%, transparent), color-mix(in srgb, var(--rh-licht-aus) 96%, transparent)); }
  .pa-ebene.still { cursor: none; }
  .pa-leinwand { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: pan-y; }
  .pa-karte { position: absolute; left: 24px; bottom: 150px; display: flex; gap: 14px; align-items: center; max-width: min(640px, 70vw);
              text-shadow: 0 1px 12px var(--pa-schatten); pointer-events: none; animation: pa-ein .6s ease; }
  .pa-karte img, .pa-karte-bild { width: 64px; height: 64px; border-radius: 4px; object-fit: cover; flex: none; background: var(--flaeche);
                                   display: grid; place-items: center; color: var(--text-3); }
  .pa-karte-text { display: flex; flex-direction: column; min-width: 0; }
  .pa-karte-text b { font-size: var(--titel); color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .pa-karte-text span { color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .pa-unten { position: absolute; left: 0; right: 0; bottom: 0; display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 0 12px 14px;
              transition: opacity .25s ease; }
  .still .pa-unten { opacity: 0; pointer-events: none; transition: opacity 1.6s ease; }
  .pa-name { margin: 0; color: var(--text); text-shadow: 0 1px 10px var(--pa-schatten); text-align: center; max-width: 100%; }
  .pa-hilfe, .pa-hinweis { color: var(--text-2); }
  .pa-leiste { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px 18px; padding: 10px 14px; border-radius: 6px; max-width: 100%;
               color: var(--rh-geraet-tinte); background-color: var(--rh-geraet); background-image: var(--rh-geraet-bild); box-shadow: var(--rh-kanzel-schatten); }
  .pa-gruppe { display: flex; flex-direction: column; align-items: center; gap: 4px; }
  .pa-gruppe .ak-tastenreihe { flex-wrap: nowrap; align-items: center; gap: 8px; --ak-tastenreihe-h: var(--rh-taste); }
  .pa-schlag { display: inline-flex; align-items: center; gap: 8px; padding: 0 10px; height: 100%; min-height: var(--rh-taste); border-radius: 4px; background: var(--rh-licht-aus); }
  .pa-led { width: 10px; height: 10px; border-radius: 50%; background: color-mix(in srgb, var(--led-bernstein) 14%, var(--rh-licht-aus)); }
  .pa-bpm { display: inline-flex; align-items: baseline; gap: 4px; font-family: var(--schrift-zahl); font-variant-numeric: tabular-nums; color: var(--led-bernstein); font-size: var(--gross); min-width: 5.5ch; }
  .pa-bpm small { font-size: var(--klein); color: color-mix(in srgb, var(--led-bernstein) 55%, var(--rh-licht-aus)); }
  @keyframes pa-ein { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
</style>
