<script lang="ts">
  // Partymodus (RAD-182): eine Ebene über der ganzen App. Die Regie (lib/party/regie.ts) hört über den Abgriff
  // (lib/party/klangabgriff.ts) auf das, was der Player spielt, die Bühne (lib/party/buehne.ts) malt, was sie sagt;
  // hier sitzen Leiste, Titelkarte und Tastatur.
  // Zwei Modi: Chill (ruhige Bilder) und Effekt (Bühnenlicht). Wahlweise wählt das
  // Tempo den Modus, der dann bis zum nächsten Titel gilt; einzelne Effekte lassen sich jederzeit gezielt wählen.
  import { alsCss } from "../../lib/party/ersatzcover";
  import { onMount, tick } from "svelte";
  import { appState, actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { taste } from "../../spieler/taste";
  import { tonelement } from "../../spieler/tonelement";
  import { zeichnerLaden, type Zeichner } from "../../lib/party/buehne";
  import { buehnenwahl } from "../../lib/party/buehnenwahl.svelte";
  import { Regie } from "../../lib/party/regie";
  import { EFFEKTE, GRUPPEN, PALETTEN, STAERKE } from "../../lib/party/verzeichnis";
  import { abgreifen, type Abgriff } from "../../lib/party/klangabgriff";
  import { wahlLaden, wahlPruefen, wahlSpeichern, type PartyWahl } from "../../lib/party/wahl";

  let leinwand = $state<HTMLCanvasElement>();
  let ebene: HTMLDivElement;
  let schlagLed = $state<HTMLSpanElement>();
  let tempoAnzeige = $state<HTMLSpanElement>();

  /* Regie und Wahl sind bewusst nicht reaktiv: sie ändern sich in jedem Bild. Die Leiste liest eine Momentaufnahme,
     die bei jeder Änderung der Wahl (stand) neu entsteht */
  let regie = $state.raw<Regie | null>(null);
  let zeichner: Zeichner | null = null;
  let art = $state<Zeichner["art"]>(buehnenwahl.wert === "klassisch" ? "flach" : "licht");
  /** zählt hoch, wenn die Grafikkarte weg war: neue Leinwand, neue Bühne */
  let aufbau = $state(0);
  let wahl: PartyWahl | null = null;
  let stand = $state(0);
  const sicht = $derived.by(() => {
    void stand;
    if (!regie || !wahl) return null;
    return { gruppe: wahl.gruppe, effekt: wahl.effekt, palette: wahl.palette, staerke: wahl.staerke, blitz: wahl.blitz, automatik: wahl.automatik,
             taktwahl: wahl.taktwahl, effekte: GRUPPEN[wahl.gruppe], aktuell: EFFEKTE[wahl.effekt],
             paletteId: PALETTEN[wahl.palette].id, staerkeId: STAERKE[wahl.staerke].id };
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

  /** Kurzbeschreibung eines Effekts; sieht er auf der klassischen Bühne anders aus, hat er dort eine eigene */
  function hilfe(id: string): string {
    const klassisch = `party.e_${id}_klassisch`, eigene = art === "flach" ? t(klassisch) : klassisch;
    return eigene === klassisch ? t(`party.e_${id}_hilfe`) : eigene;
  }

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

  /* Cover: nur Bilder vom eigenen Server (fremde sperren das Auslesen der Farben); fehlt es oder lädt es
     nicht, das Ersatzcover. Kommt inzwischen der nächste Titel, zählt ein spätes Bild nicht mehr */
  let bildFehlt = $state("");
  function coverLaden(adresse: string | null, schluessel: string) {
    if (!regie) return;
    if (!adresse) { regie.coverSetzen(null, schluessel); return; }
    const b = new Image(), setzen = (bild: HTMLImageElement | null) => { if (letzterSchluessel === schluessel) regie?.coverSetzen(bild, schluessel); };
    b.onload = () => setzen(b);
    b.onerror = () => setzen(null);
    b.src = adresse;
  }

  let letzterSchluessel = "";
  $effect(() => {
    const j = jetzt;
    void stand;
    if (!regie || j.schluessel === letzterSchluessel) return;
    const erster = letzterSchluessel === "";
    letzterSchluessel = j.schluessel;
    coverLaden(j.bild, j.schluessel);
    if (!erster) { regie.neuerTitel(); karteZeigen(); }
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
  function farbenWeiter() { if (wahl) { wahl.palette = (wahl.palette + 1) % PALETTEN.length; geaendert(); } }
  function staerkeWeiter() { if (wahl) { wahl.staerke = (wahl.staerke + 1) % STAERKE.length; geaendert(); } }
  function blitzSchalten() { if (wahl) { wahl.blitz = !wahl.blitz; geaendert(); } }
  function automatikSchalten() { if (wahl) { wahl.automatik = !wahl.automatik; geaendert(); } }
  function taktwahlSchalten() { if (wahl) { wahl.taktwahl = !wahl.taktwahl; regie?.taktNeuEntscheiden(); geaendert(); } }

  /* Tastatur: solange die Ebene offen ist, gehören ihr diese Tasten (vor der Tastatur der App) */
  function tasteGedrueckt(e: KeyboardEvent) {
    if (!regie || !wahl || e.metaKey || e.ctrlKey || e.altKey) return;
    const g = GRUPPEN[wahl.gruppe];
    let erledigt = true;
    if (e.key === "Escape") beenden();
    else if (e.key === " ") actions.togglePause();
    else if (/^[1-9]$/.test(e.key) && g[+e.key - 1] !== undefined) regie.effektWaehlen(g[+e.key - 1]);
    else if (e.key === "ArrowRight") regie.effektSchritt(1);
    else if (e.key === "ArrowLeft") regie.effektSchritt(-1);
    else if (e.key === "g") regie.gruppeWechseln(true);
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
    if (wischStart === null || !regie) return;
    const dx = e.clientX - wischStart; wischStart = null;
    if (Math.abs(dx) > 60) regie.effektSchritt(dx < 0 ? 1 : -1);
  };

  onMount(() => {
    const el = tonelement();
    /** Stelle im Titel, 0 bis 1; beim Radio gibt es keine */
    const stelle = () => (el.duration > 0 && isFinite(el.duration) ? Math.min(1, el.currentTime / el.duration) : 0);
    abgriff = abgreifen(el, { umleitenErlaubt: true });
    abgriff.wecken();
    const w = wahlLaden();
    wahlPruefen(w, EFFEKTE.map((e) => e.gruppe), PALETTEN.length);
    wahl = w;
    const r = new Regie(abgriff, w, geaendert);
    regie = r;
    const quelle = abgriff;
    let offen = true;
    async function buehneBauen() {
      const alt = zeichner; zeichner = null; alt?.frei();
      await tick();
      if (!offen || !leinwand) return;
      const neu = await zeichnerLaden(leinwand, r, quelle, { stelle, beiVerlust: verloren, beiFehler: effektFehlt }, buehnenwahl.wert === "klassisch" || aufbau > 1);
      if (!offen) { neu.frei(); return; }
      zeichner = neu; art = neu.art;
    }
    /* Grafikkarte weg (Ruhezustand, Treiber): einmal frisch aufbauen, beim zweiten Mal flach weitermalen */
    function verloren() { aufbau++; void buehneBauen().catch(buehneFehlt); }
    const buehneFehlt = (fehler: unknown) => { console.error("Partymodus:", fehler); actions.showToast(t("party.fehler"), "error"); };
    const effektFehlt = (id: string, fehler: unknown) => { console.error(`Partymodus, ${id}:`, fehler); actions.showToast(t("party.effektFehler", { name: t(`party.e_${id}`) }), "error"); };
    void buehneBauen().catch(buehneFehlt);
    letzterSchluessel = "";
    stand++;
    karteZeigen();
    wach();

    let vorher = performance.now(), lauf = 0;
    const bild = (ms: number) => {
      const vergangen = Math.max(0, (ms - vorher) / 1000), dt = Math.min(.05, vergangen); vorher = ms;
      r.schritt(ms / 1000, Math.min(.25, vergangen));   // das Gehör braucht die echte Zeit, sonst stimmt das Tempo nicht
      zeichner?.zeichnen(ms / 1000, dt);
      const v = r.ohr.pulse;
      if (schlagLed && tempoAnzeige) {
      schlagLed.style.background = `color-mix(in srgb, var(--led-bernstein) ${Math.round(14 + v * 86)}%, var(--rh-licht-aus))`;
      schlagLed.style.boxShadow = v > .3 ? `0 0 ${Math.round(v * 12)}px var(--led-bernstein)` : "none";
      const bpm = r.ohr.bpm;
      tempoAnzeige.textContent = bpm && abgriff?.laeuft ? String(Math.round(bpm)) : "---";
      }
      lauf = requestAnimationFrame(bild);
    };
    lauf = requestAnimationFrame(bild);
    const groesse = () => zeichner?.groesse();
    const vb = () => (vollbild = !!document.fullscreenElement);
    addEventListener("resize", groesse);
    document.addEventListener("fullscreenchange", vb);
    document.documentElement.addEventListener("mouseleave", raus);
    return () => {
      offen = false; zeichner?.frei(); zeichner = null;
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
  {#key aufbau}
    <canvas class="pa-leinwand" bind:this={leinwand} onpointerdown={wischAn} onpointerup={wischAus}></canvas>
  {/key}

  {#if karteDa}
    <div class="pa-karte">
      {#if jetzt.bild && bildFehlt !== jetzt.schluessel}<img src={jetzt.bild} alt="" onerror={() => (bildFehlt = jetzt.schluessel)} />{:else}<span class="pa-karte-bild" style:background={alsCss(jetzt.schluessel)}><i class="fa-solid fa-music"></i></span>{/if}
      <div class="pa-karte-text"><b>{jetzt.titel}</b>{#if jetzt.zeile}<span>{jetzt.zeile}</span>{/if}</div>
    </div>
  {/if}

  <div class="pa-unten">
    {#if sicht}
      <p class="pa-name">
        <b>{t(`party.e_${sicht.aktuell.id}`)}</b><span class="pa-hilfe">{" · "}{hilfe(sicht.aktuell.id)}</span>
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
                use:taste={{ an: true, licht: "an", hilfe: t(effektModus ? "party.modusEffekt" : "party.modusChill"), beiDruck: () => regie?.gruppeWechseln(true) }}></ak-taster>
              {#each sicht.effekte as nr, j (nr)}
                {@const e = EFFEKTE[nr]}
                <ak-taster art="glas" symbol={`fa-${e.symbol}`} farbe="weiss" licht="bernstein"
                  use:taste={{ an: sicht.effekt === nr, licht: sicht.effekt === nr ? "an" : "aus",
                               hilfe: `${j + 1} · ${t(`party.e_${e.id}`)}: ${hilfe(e.id)}`, beiDruck: () => regie?.effektWaehlen(nr) }}></ak-taster>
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
                                   display: grid; place-items: center; color: rgba(255, 255, 255, .85); }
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
