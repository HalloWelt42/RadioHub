<script>
  /**
   * Spielerleiste über der Fußleiste (Bild, Titel, Wiedergabe/Pause); antippen öffnet den Spieler als Vollbild:
   * bei Folgen und Aufnahmen Position, Spulen, 15 s zurück und 30 s vor, bei Aufnahmen dazu die Titel (RAD-134); beim Radio voriger und nächster Sender und Stopp. Der große
   * Knopf hält nur an und setzt fort, beendet wird nur über Stopp (Nutzer 20.11.2026, wie an der Kanzel). Hinter dem
   * Vollbild liegt das Logo weichgezeichnet als Farbschein, die Bedienflächen darauf sind aus Glas (RAD-56). Ist ein
   * anderes Gerät desselben Kontos offen, wählt der Umschalter oben, wem die Tasten gehören (RAD-96): im Steuermodus sind
   * sie blau und der Spieler zeigt, was dort läuft.
   */
  import { appState, actions } from '../../lib/store.svelte.js';
  import { t } from '../../lib/i18n.svelte.js';
  import { beschreibung } from '../../lib/telefon/medien.js';
  import Bild from './Bild.svelte';
  import PufferBalken from './PufferBalken.svelte';
  import Transkriptteil from '../podcast/Transkriptteil.svelte';
  import TelefonPuffer from './TelefonPuffer.svelte';
  import { puffer } from '../../spieler/puffer.svelte';
  import { mitlesetaste } from '../../spieler/mitlesetaste.svelte';
  import { mitlesen } from '../../lib/radio/mitlesen.svelte';
  import { titelsichern } from '../../spieler/titelsichern.svelte';
  import { live } from '../../spieler/aktionen';
  import { naechster, vorheriger } from '../../lib/radio/abschnitte';
  import { formatTimeShort } from '../../lib/formatters.js';
  import { lack } from '../../lib/radio/anzeige';
  import { einzelnAusgeblendet } from '../../lib/radio/bedienung.svelte';
  import { podcastquelle } from '../../lib/podcasts';
  import { rasterStellen, STATUS_JE_SCHRIFT } from '../../spieler/rasterbreite';
  import { Auswahl, Geraeteliste } from 'appkern-oberflaeche';
  import { Bitrate } from '../../spieler/bitrate.svelte';
  import { BITRATEN } from '../../spieler/kanzel';
  import { faehigkeiten } from '../../lib/playerEngine.js';
  import { geraete, geraeteTexte, geraeteZeile } from '../../spieler/geraete.svelte';
  import { fern, fernsteuerung } from '../../spieler/fern.svelte';
  import Schalter from '../bausteine/Schalter.svelte';
  import { lauf, laeuft, timerTippen, plan, restUhr } from '../../lib/einschlafen.svelte';
  import LiedtextAnsicht from '../musik/LiedtextAnsicht.svelte';
  import { laufenderTitel } from '../../lib/musik/spielen.svelte';
  import EinschlafWahl from '../../spieler/EinschlafWahl.svelte';
  import TeilenWahl from '../../spieler/TeilenWahl.svelte';
  import { kannTeilen, teilen, umschalten as teilenUmschalten } from '../../spieler/teilen.svelte';

  let { offen = $bindable(false), zeit = 0, dauer = 0, steuerung, bedienung } = $props();

  const lokal = $derived(beschreibung(appState));
  /** spielt (oder pausiert) hier etwas? Ein nur gewählter Sender zählt nicht, sonst verdeckte er, was woanders läuft */
  const hierAktiv = $derived(!!lokal && (appState.isPlaying || appState.isPaused));
  /** spielt hier nichts, zeigt die Leiste, was woanders läuft; antippen steuert dieses Gerät */
  const vorschau = $derived(!fern.aktiv && !hierAktiv ? (geraete.spielenWoanders[0] ?? null) : null);
  const fremd = $derived(fern.aktiv || !!vorschau);
  const dort = $derived(fern.aktiv ? fern.zustand : (vorschau?.zustand ?? null));
  const ruht = $derived(fern.aktiv && !fern.erreichbar);
  const info = $derived(fremd ? fremdeBeschreibung(dort) : lokal);
  const folge = $derived(fremd ? dort?.art === 'folge' : !!appState.currentEpisode);
  const aufnahme = $derived(fremd ? (dort?.art === 'aufnahme' || dort?.art === 'musik') : !folge && !appState.currentStation && !!appState.currentRecording);
  const spulbar = $derived(folge || aufnahme);
  const spielt = $derived(fremd ? !!dort?.laeuft : appState.isPlaying && !appState.isPaused);
  const tasten = $derived(fern.aktiv ? { ...steuerung, ...fernsteuerung } : steuerung);

  /** wie beim eigenen Spieler: beim Sender der laufende Titel mit dem Sender darunter */
  function fremdeBeschreibung(z) {
    if (!z) return { title: fern.name, artist: t(fern.erreichbar ? 'geraete.bereit' : 'telefon.fernWeg', { name: fern.name }), bild: null };
    const titelUnten = z.art === 'sender' && z.untertitel;
    return { title: titelUnten ? z.untertitel : z.titel, artist: titelUnten ? z.titel : (z.art === 'sender' ? '' : z.untertitel), bild: z.bild || null };
  }
  function leisteOeffnen() {
    if (vorschau) fern.waehlen(vorschau.id);
    offen = true;
  }
  function leisteUmschalten() {
    if (vorschau) fern.waehlen(vorschau.id);
    tasten.umschalten();
  }
  function zurListe() {
    if (!fern.aktiv) return steuerung.zurListe();
    steuerung.zurListe({ uuid: dort?.kennung, name: dort?.titel ?? '' });
  }
  /** beim Ziehen gilt der eigene Wert, danach der gemeldete des Geräts */
  let lautZiehen = $state(null);
  let lautSchieber = $state();
  const laut = $derived(lautZiehen ?? dort?.lautstaerke ?? null);
  const bildSrc = $derived(info?.bild || null);
  /** Name der Quelle für die Kachel ohne Logo (Kürzel und Lack wie in der Liste, RAD-100) */
  const quellName = $derived(fremd ? (dort?.titel || fern.name) : (appState.currentStation?.name || appState.currentRecording?.station_name || appState.currentEpisode?.podcast?.title || info?.title || ''));
  /** das Bild, sobald es wirklich geladen ist: nur dann trägt es den Farbschein, sonst der Schein aus dem Akzent (RAD-90) */
  let scheinBild = $state(null);
  $effect(() => {
    const src = bildSrc;
    scheinBild = null;
    if (!src) return;
    const probe = new Image();
    probe.onload = () => { if (probe.naturalWidth >= 4) scheinBild = src; };
    probe.src = src;
    return () => { probe.onload = null; };
  });
  /** Auge und Stern unter dem Sender (RAD-94): derselbe Eintrag wie in der Liste, sonst von der Quelle geholt */
  const senderUuid = $derived(fremd ? (dort?.art === 'sender' && dort.kennung ? dort.kennung : null) : (folge ? null : (appState.currentStation?.uuid ?? null)));
  const eintrag = $derived(bedienung.eintragVon(senderUuid));
  $effect(() => { if (offen) void bedienung.eintragHolen(senderUuid); });
  /** Auge: zum nächsten Sender und den bisherigen ausblenden. Bis gewechselt ist, ruht der Knopf für diesen Sender (RAD-124);
   *  beim nächsten gilt er sofort wieder, auch wenn der noch verbindet */
  let gehtWeg = $state(null);
  async function ausblendenUndWeiter() {
    const e = eintrag;
    if (!e || gehtWeg === e.uuid) return;
    gehtWeg = e.uuid;
    try {
      await Promise.all([tasten.naechster(), bedienung.ausblenden(e)]);
    } finally {
      if (gehtWeg === e.uuid) gehtWeg = null;
    }
  }
  /** Live mitlesen aus dem großen Spieler (RAD-133): das Feld steht in der Radioliste */
  $effect(() => { if (offen) mitlesetaste.pruefen(); });
  function mitlesenOeffnen() {
    const e = eintrag;
    if (!e) return;
    if (!mitlesen.laeuftFuer(e.uuid)) mitlesetaste.schalten(e, true, true, () => void bedienung.spielen(e));
    mitlesetaste.offen = true;
    offen = false;
    if (appState.activeTab !== 'radio') actions.navigateTo('/radio');
  }
  /** Herunterladen der laufenden Folge, nur hier im großen Spieler (RAD-102, Wahl B); in Basic die Datei des Feeds,
   *  die der Browser dann selbst öffnet (fremder Server) */
  const dateiAdresse = $derived(!fremd && folge && podcastquelle.faehig.herunterladen && appState.currentEpisode?.id
    ? podcastquelle.dateiAdresse(appState.currentEpisode.id) : !fremd && aufnahme ? appState.currentRecording?.ladeUrl ?? '' : '');
  const ladeHilfe = $derived(t(aufnahme ? 'aufnahmenAnsicht.laden' : 'podcastAnsicht.herunterladenHilfe'));
  /** Transkript der laufenden Folge anstelle des Bilds (RAD-22) */
  let liest = $state(false);
  /** Liedtext zum laufenden Musiktitel (RAD-182), an derselben Stelle wie das Transkript einer Folge */
  let singt = $state(false);
  const kannSingen = $derived(!fremd && !!laufenderTitel());
  const kannLesen = $derived(!fremd && folge && podcastquelle.faehig.transkript && !!appState.currentEpisode?.id);
  let ziehen = $state(null);
  /** Puffer-Liste über dem Spieler (RAD-46) */
  let pufferOffen = $state(false);
  /** auf dem Balken angetippter Abschnitt: in der Liste aufgeklappt (RAD-132) */
  let pufferZiel = $state(null);
  /** Rasterdisplay der Leiste (RAD-97): Zeichenhöhe des Titels in Grundschriften, Stellen nach der Breite */
  const LEISTE_JE_SCHRIFT = 0.95;
  let titelStellen = $state(24);
  let zusatzStellen = $state(30);
  /** Geräte als Blatt von unten (RAD-18) */
  let geraeteOffen = $state(false);
  const kann = faehigkeiten();
  const SYMBOL = { rechner: 'fa-desktop', telefon: 'fa-mobile-screen', tablet: 'fa-tablet-screen-button' };
  /** Ton des Zeitversatzes (RAD-92): Original, voll umgewandelt oder eine feste Stufe */
  const bitrate = new Bitrate();
  const tonOptionen = [
    { wert: 'original', titel: t('kanzel.bitrateOriginalName'), hinweis: t('telefon.tonOriginalHinweis') },
    { wert: 'voll', titel: t('kanzel.bitrateVollName'), hinweis: t('telefon.tonVollHinweis') },
    ...BITRATEN.map((n) => ({ wert: n, titel: t('kanzel.kbit', { n }) })),
  ];
  const pStelle = $derived(puffer.stelle ?? puffer.ende);
  const pTitel = $derived(puffer.laufend);
  const pName = (a) => puffer.benennen(a);

  function uhr(s) {
    if (!Number.isFinite(s) || s < 0) s = 0;
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sek = Math.floor(s % 60);
    return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(sek).padStart(2, '0')}`;
  }

  // ohne eigene Wiedergabe gibt es den großen Spieler nur im Steuermodus
  $effect(() => {
    if (!fern.aktiv && !lokal) offen = false;
  });
</script>

{#if info}
  <div class="tf-leiste" class:fern={fremd}>
    <button class="leiste-info" onclick={leisteOeffnen} aria-label={t('telefon.spielerOeffnen')}>
      <Bild src={bildSrc} name={quellName} symbol={folge ? 'fa-podcast' : aufnahme ? 'fa-circle-dot' : 'fa-radio'} groesse={44} />
      <!-- Rasterdisplay wie die Anzeige der Kanzel (RAD-97, Wahl A): Titel und Sender als Punktmatrix hinter Glas -->
      <span class="ak-glas rh-display tf-raster">
        <span class="rh-display-zeile rh-display-titel" use:rasterStellen={{ jeSchrift: LEISTE_JE_SCHRIFT, melden: (n) => (titelStellen = n) }}>
          {#key titelStellen}<ak-segmente art="punkt" stellen={titelStellen} lauf="200" farbe="gruen" text={info.title}></ak-segmente>{/key}
        </span>
        <span class="rh-display-zeile" use:rasterStellen={{ jeSchrift: STATUS_JE_SCHRIFT, melden: (n) => (zusatzStellen = n) }}>
          {#key zusatzStellen}<ak-segmente art="punkt" stellen={zusatzStellen} lauf="240" farbe="gruen" text={info.artist || (spulbar ? '' : t('telefon.live'))}></ak-segmente>{/key}
        </span>
      </span>
    </button>
    <button class="knopf primaer tf-rund" disabled={ruht} onclick={leisteUmschalten} aria-label={spielt ? t('telefon.pause') : t('telefon.abspielen')}>
      <i class="fa-solid {spielt ? 'fa-pause' : 'fa-play'}"></i>
    </button>
  </div>
{/if}

{#if offen && info}
  <div class="vollbild" class:fern={fern.aktiv} role="dialog" aria-modal="true" aria-label={info.title}>
    <!-- Farbschein aus dem Logo über die ganze Fläche, Bedienflächen als Glas darauf (RAD-56, Wahl A) -->
    <div class="tf-schein" class:ohne={!scheinBild} aria-hidden="true" style:background-image={scheinBild ? `url("${scheinBild}")` : null}
      style:--lack={scheinBild ? null : lack(quellName)}></div>
    <div class="vollbild-kopf">
      <button class="kopf-knopf" onclick={() => (offen = false)} aria-label={t('telefon.spielerSchliessen')}>
        <i class="fa-solid fa-chevron-down"></i>
      </button>
      {#if !fremd}
        <!-- Einschlaf-Timer (RAD-157): ein Tipp startet mit der vorgewählten Zeit, läuft er, öffnet ein Tipp die Wahl -->
        <button class="knopf tf-schlaftimer rh-schlaftimer" class:an={laeuft()} type="button" disabled={!appState.isPlaying && !laeuft()} onclick={timerTippen}
                aria-expanded={lauf.wahlOffen}
                title={laeuft() ? t('einschlafen.knopfLaeuft', { zeit: restUhr() }) : t('einschlafen.knopfStart', { n: plan.minuten })}>
          <i class="fa-solid fa-stopwatch"></i>{#if laeuft()}<span class="rh-zahl">{restUhr()}</span>{/if}</button>
        <!-- Teilen (RAD-171): öffnet das Blatt mit der Stelle und dem Teilen des Geräts -->
        <span class="tf-kopf-rechts"><button class="knopf tf-schlaftimer rh-teilen" type="button" aria-expanded={teilen.offen} disabled={!kannTeilen()}
                title={t(kannTeilen() ? 'teilen.taste' : 'teilen.nichts')} aria-label={t('teilen.taste')} onclick={teilenUmschalten}>
          <i class="fa-solid fa-arrow-up-from-bracket"></i></button></span>
      {/if}
    </div>
    {#if geraete.andere.length || fern.aktiv}
      <!-- wem die Tasten gehören (RAD-96, Wahl B): dieses Gerät oder ein anderes offenes -->
      <div class="tf-tasten tf-geraetewahl" role="group" aria-label={t('telefon.fernWahl')}>
        <Schalter an={!fern.aktiv} symbol="fa-mobile-screen" text={geraete.ich?.name ?? t('geraete.diesesGeraet')} onwechsel={() => fern.waehlen(null)} />
        {#each geraete.andere as g (g.id)}
          <Schalter an={fern.zielId === g.id} farbe="blau" symbol={SYMBOL[g.art]} text={g.name} onwechsel={() => fern.waehlen(g.id)} />
        {/each}
        {#if ruht}
          <Schalter an={true} farbe="rot" symbol="fa-plug-circle-xmark" text={fern.name} onwechsel={() => {}} />
        {/if}
      </div>
    {/if}
    {#if singt && kannSingen}
      <div class="tf-mitlesen tf-transkript tf-liedtext">
        <div class="tf-transkript-kopf"><b>{t('musik.liedtext')}</b><Schalter an={true} farbe="blau" symbol="fa-microphone-lines" text={t('musik.liedtext')} onwechsel={() => (singt = false)} /></div>
        <LiedtextAnsicht schlicht />
      </div>
    {:else if liest && kannLesen}
      <div class="tf-mitlesen tf-transkript">
        <div class="tf-transkript-kopf"><b>{info.title}</b><Schalter an={true} farbe="blau" symbol="fa-closed-captioning" text={t('podcastAnsicht.transkript.titel')} hilfe={t('podcastAnsicht.transkript.hilfe')} onwechsel={() => (liest = false)} /></div>
        {#key appState.currentEpisode.id}<Transkriptteil folgeId={appState.currentEpisode.id} {spielt} onanhoeren={(von) => steuerung.springen(von)} />{/key}
      </div>
    {:else}
    <div class="buehne">
      <span class="tf-cover"><Bild src={bildSrc} name={quellName} symbol={folge ? 'fa-podcast' : aufnahme ? 'fa-circle-dot' : 'fa-radio'} groesse="min(100cqi, 100cqb)" /></span>
      {#if !fremd && !folge && puffer.aktiv && pTitel}
        <!-- zeigt der Zeitversatz den Titel unten im Kasten, steht oben nur der Sender, nichts doppelt (RAD-90) -->
        <h2>{info.artist || info.title}</h2>
      {:else}
        <h2>{info.title}</h2>
        <p class="zusatz">{info.artist || (spulbar ? '' : t('telefon.live'))}</p>
      {/if}
      {#if dateiAdresse || kannLesen || kannSingen}
        <!-- Transkript und Herunterladen unter dem Titel, rund wie die Tasten (RAD-22, RAD-102) -->
        <div class="tf-sender-aktionen">
          {#if kannLesen}<button class="rund tf-rund" type="button" onclick={() => (liest = true)}
             aria-label={t('podcastAnsicht.transkript.titel')} title={t('podcastAnsicht.transkript.hilfe')}><i class="fa-solid fa-closed-captioning"></i></button>{/if}
          {#if kannSingen}<button class="rund tf-rund" type="button" onclick={() => (singt = true)}
             aria-label={t('musik.liedtext')} title={t('musik.liedtext')}><i class="fa-solid fa-microphone-lines"></i></button>{/if}
          {#if dateiAdresse}
          <a class="rund tf-rund" href={dateiAdresse} download target="_blank" rel="noopener"
             aria-label={ladeHilfe} title={ladeHilfe}><i class="fa-solid fa-download"></i></a>{/if}
        </div>
      {/if}
      {#if eintrag}
        <!-- Auge und Stern wie in der Zeile der Liste, rund wie die Tasten (RAD-94); während einer Aufnahme bleibt der Sender -->
        <div class="tf-sender-aktionen">
          {#if einzelnAusgeblendet(eintrag)}
            <button class="rund tf-rund" type="button" onclick={() => void bedienung.einblenden(eintrag)}
                    aria-label={t('radio.einblendenVon', { name: eintrag.name })} title={t('radio.einblendenHilfe')}><i class="fa-solid fa-eye"></i></button>
          {:else}
            <button class="rund tf-rund" type="button" disabled={ruht || (!fremd && appState.isRecording) || gehtWeg === senderUuid} onclick={ausblendenUndWeiter}
                    aria-label={t('radio.ausblendenVon', { name: eintrag.name })} title={t('telefon.ausblendenWeiter')}><i class="fa-solid fa-eye-slash"></i></button>
          {/if}
          {#if !fremd && mitlesetaste.kann}
            <button class="rund tf-rund" class:liest={mitlesen.laeuftFuer(eintrag.uuid)} type="button" aria-pressed={mitlesen.laeuftFuer(eintrag.uuid)} onclick={mitlesenOeffnen}
                    aria-label={t('radio.mitlesen.titel')} title={t('radio.mitlesen.hilfe')}><i class="fa-solid fa-closed-captioning"></i></button>
          {/if}
          <button class="rund tf-rund" class:favorit={eintrag.favorit} type="button" aria-pressed={eintrag.favorit}
                  aria-label={eintrag.favorit ? t('telefon.favoritAus') : t('telefon.favoritAn')} title={eintrag.favorit ? t('telefon.favoritAus') : t('telefon.favoritAn')}
                  onclick={() => void bedienung.favorit(eintrag)}><i class="fa-{eintrag.favorit ? 'solid' : 'regular'} fa-star"></i></button>
        </div>
      {/if}
    </div>
    {/if}

    {#if spulbar}
      {#if !fremd}
      <div class="position">
        <input name="position" type="range" min="0" max={Math.max(1, Math.floor(dauer))} step="1"
          value={ziehen ?? Math.floor(zeit)} aria-label={t('telefon.abspielen')}
          oninput={(e) => (ziehen = Number(e.currentTarget.value))}
          onchange={(e) => { steuerung.springen(Number(e.currentTarget.value)); ziehen = null; }} />
        <div class="zeiten"><span>{uhr(ziehen ?? zeit)}</span><span>-{uhr(Math.max(0, dauer - (ziehen ?? zeit)))}</span></div>
      </div>
      {/if}
      <div class="knoepfe">
        {#if aufnahme}<button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.voriger()} aria-label={t('puffer.titelZurueckHilfe')} title={t('puffer.titelZurueckHilfe')}>
          <i class="fa-solid fa-backward-step"></i></button>{/if}
        <button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.zurueck(15)} aria-label={t('telefon.zurueck15')} title={t('telefon.zurueck15')}>
          <i class="fa-solid fa-rotate-left"></i><span class="tf-zahl">15</span>
        </button>
        <button class="knopf primaer tf-rund tf-gross" disabled={ruht} onclick={() => tasten.umschalten()} aria-label={spielt ? t('telefon.pause') : t('telefon.abspielen')}>
          <i class="fa-solid {spielt ? 'fa-pause' : 'fa-play'}"></i>
        </button>
        <button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.vor(30)} aria-label={t('telefon.vor30')} title={t('telefon.vor30')}>
          <i class="fa-solid fa-rotate-right"></i><span class="tf-zahl">30</span>
        </button>
        {#if aufnahme}<button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.naechster()} aria-label={t('puffer.titelVorHilfe')} title={t('puffer.titelVorHilfe')}>
          <i class="fa-solid fa-forward-step"></i></button>{/if}
      </div>
    {:else}
      <div class="knoepfe">
        <button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.voriger()} aria-label={t('telefon.voriger')} title={t('telefon.voriger')}>
          <i class="fa-solid fa-backward-step"></i>
        </button>
        <button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.stoppen()} aria-label={t('telefon.stopp')} title={t('telefon.stopp')}>
          <i class="fa-solid fa-stop"></i>
        </button>
        <button class="knopf primaer tf-rund tf-gross" disabled={ruht} onclick={() => tasten.umschalten()} aria-label={spielt ? t('telefon.pause') : t('telefon.abspielen')}>
          <i class="fa-solid {spielt ? 'fa-pause' : 'fa-play'}"></i>
        </button>
        <button class="rund tf-rund mittel" disabled={ruht} onclick={() => tasten.naechster()} aria-label={t('telefon.naechster')} title={t('telefon.naechster')}>
          <i class="fa-solid fa-forward-step"></i>
        </button>
      </div>
      {#if !fremd && puffer.aktiv}
        <!-- Zeitversatz mit Titeln und Werbung (RAD-46, Entwurf puffer.html Zustand 6) -->
        <div class="tf-versatz">
          <div class="tf-versatz-kopf">
            <span class="tf-etikett">{t('puffer.zeitversatz')}</span>
            <!-- Ton des Zeitversatzes auch am Telefon wählbar (RAD-92): manches Telefon spielt das Original nicht -->
            <Auswahl wert={bitrate.vorgabe} optionen={tonOptionen} symbol="fa-wave-square" titel={t('kanzel.bitrateName')}
                     onwahl={(w) => { bitrate.vormerken(w); void bitrate.anwenden(); }} />
          </div>
          <PufferBalken stelle={pStelle} links={t('puffer.vorLive', { zeit: formatTimeShort(puffer.hinter) })}
            mitte={t('puffer.laengeVonMax', { laenge: formatTimeShort(puffer.ende - puffer.anfang), max: formatTimeShort(puffer.groesste) })}
            onwahl={(a) => { pufferZiel = a; pufferOffen = true; }} />
          <div class="tf-versatz-titel" class:mit-sichern={pTitel?.komplett}>
            {#if pTitel?.komplett}<button class="rund tf-rund tf-sichern" type="button" title={titelsichern.hilfe(pTitel)} aria-label={titelsichern.hilfe(pTitel)}
              disabled={!titelsichern.geht(pTitel)} onclick={() => void titelsichern.tun(pTitel)}><i class={titelsichern.symbol(pTitel)}></i></button>{/if}
            {#if pTitel}<b>{pName(pTitel)}</b><span>{t('puffer.vonLaenge', { a: formatTimeShort(Math.max(0, pStelle - pTitel.von)), b: formatTimeShort(pTitel.bis - pTitel.von) })}</span>
            {:else}<span>{t('puffer.ohneTitel')}</span>{/if}
          </div>
          <div class="tf-versatz-knoepfe">
            <button type="button" class="knopf" aria-label={t('puffer.titelZurueckHilfe')} disabled={vorheriger(puffer.abschnitte, pStelle) === null} onclick={() => puffer.vorher()}>
              <i class="fa-solid fa-backward-step"></i>{t('puffer.titelZurueck')}</button>
            <button type="button" class="knopf" aria-label={t('puffer.titelVorHilfe')} disabled={naechster(puffer.abschnitte, pStelle) === null} onclick={() => puffer.weiter()}>
              {t('puffer.titelVor')}<i class="fa-solid fa-forward-step"></i></button>
            <button type="button" class="knopf" aria-label={t('player.goLive')} disabled={!!appState.isLive} onclick={live}><i class="fa-solid fa-tower-broadcast"></i>{t('kanzel.live')}</button>
            <button type="button" class="knopf primaer" onclick={() => { pufferZiel = null; pufferOffen = true; }}><i class="fa-solid fa-list-ul"></i>{t('puffer.puffer')}</button>
          </div>
        </div>
      {/if}
    {/if}
    {#if fern.aktiv && laut !== null}
      <div class="tf-laut"><i class="fa-solid fa-volume-high" aria-hidden="true"></i>
        <ak-schieber bind:this={lautSchieber} art="balken" leuchte="blau" segmente="20" name={t('kanzel.lautstaerke')} hilfe="{t('kanzel.lautstaerke')}: {fern.name}"
          min="0" max="100" schritt="1" einheit="%" wert={laut} gesperrt={ruht || undefined}
          oninput={() => { const w = lautSchieber?.wert; if (typeof w !== 'number' || w === dort?.lautstaerke) return; lautZiehen = w; fern.lautstaerke(w); }}
          onchange={() => { setTimeout(() => (lautZiehen = null), 600); }}></ak-schieber>
      </div>
    {/if}
    <!-- unten nebeneinander (RAD-90): den Sender in der Liste wiederfinden (Nutzer 20.11.2026) und Geräte (RAD-18, blinkt
         ruhig, solange woanders etwas spielt) -->
    {#if !folge || kann.uebergabe}
      <div class="tf-fuss">
        {#if !folge && (!fremd || senderUuid) && !(aufnahme && !fremd && !appState.currentRecording?.session_id)}
          <button class="knopf tf-zur-liste" onclick={zurListe} title={t('telefon.inListeZeigen')} aria-label={t('telefon.inListeZeigen')}><i class="fa-solid fa-location-crosshairs"></i>{t('telefon.fokus')}</button>
        {/if}
        {#if kann.uebergabe}
          <button class="knopf tf-zur-liste tf-geraete" class:blinkt={geraete.spielenWoanders.length > 0} onclick={() => (geraeteOffen = true)}
            title={geraete.spielenWoanders.length ? t('geraete.telefonKnopfSpielt', { n: geraete.spielenWoanders.length }) : t('geraete.telefonKnopf')}>
            <i class="fa-solid fa-tower-broadcast"></i>{t('geraete.telefonKnopf')}
          </button>
        {/if}
      </div>
    {/if}
    {#if lauf.wahlOffen && !fremd}<EinschlafWahl blatt />{/if}
    {#if teilen.offen && !fremd}<TeilenWahl blatt />{/if}
  </div>
{/if}

{#if geraeteOffen && offen}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div class="tf-blatt-grund" onclick={() => (geraeteOffen = false)}></div>
  <div class="tf-blatt">
    <Geraeteliste uebergabe={geraete} zeile={geraeteZeile} texte={geraeteTexte()} telefon
                  hierSpielt={appState.isPlaying || appState.isPaused} onzu={() => (geraeteOffen = false)} />
  </div>
{/if}

{#if pufferOffen && offen}
  <TelefonPuffer ziel={pufferZiel} onzu={() => (pufferOffen = false)} />
{/if}

<style>
  .tf-versatz { display: grid; gap: 8px; margin: 12px 0 4px; padding: 10px 12px; border-radius: 14px; background: var(--t-flaeche); }
  .tf-versatz-kopf { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .tf-etikett { font-size: var(--marke); font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--t-text-2); }
  .tf-versatz-titel { display: grid; text-align: center; }
  .tf-versatz-titel { position: relative; }
  .tf-versatz-titel.mit-sichern { padding-inline: 52px; }
  .tf-sichern { position: absolute; right: 0; top: 50%; translate: 0 -50%; inline-size: 44px; block-size: 44px; }
  .tf-versatz-titel b { font-size: var(--gross); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .tf-versatz-titel span { font-size: var(--klein); color: var(--t-text-2); font-variant-numeric: tabular-nums; }
  .tf-versatz-knoepfe { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
  .tf-versatz-knoepfe .knopf { justify-content: center; gap: 6px; min-height: 44px; padding: 0 4px; font-size: var(--klein); }
  .tf-geraete.blinkt > i { color: var(--t-akzent); animation: tf-blinken 1.4s steps(1, end) infinite; }
  @keyframes tf-blinken { 50% { opacity: .25; } }
  @media (prefers-reduced-motion: reduce) { .tf-geraete.blinkt > i { animation: none; } }
  .tf-blatt-grund { position: fixed; inset: 0; z-index: 30; background: rgb(0 0 0 / .35); }
  .tf-blatt { position: fixed; inset: auto 0 0; z-index: 31; box-shadow: 0 -12px 30px rgb(0 0 0 / .4); }
  /* eine Zeile, kurze Wörter (RAD-127): der Satz dazu steht im Hinweis */
  .tf-fuss { display: flex; justify-content: center; gap: 8px; margin-top: 6px; }
  .tf-zur-liste { gap: 8px; min-width: 0; min-height: 40px; padding: 0 16px; border-radius: 20px; font-size: 15px; white-space: nowrap; }
  /* Spielerleiste als kleines Gerät aus dem Material der Kanzel (RAD-97, Wahl A) */
  .tf-leiste {
    flex: none;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 10px 8px 12px;
    background-color: var(--rh-geraet);
    background-image: var(--rh-geraet-bild);
    color: var(--rh-geraet-tinte);
    box-shadow: var(--rh-kanzel-schatten);
  }
  /* das Rasterdisplay füllt den Platz zwischen Bild und Knopf; jede Zeile misst ihre eigene Breite */
  .tf-raster { flex: 1; min-width: 0; padding: 6px 8px; gap: 2px; }
  .tf-raster .rh-display-zeile { container-type: inline-size; }
  .leiste-info {
    flex: 1;
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 12px;
    border: none;
    background: transparent;
    color: var(--t-text);
    text-align: left;
    font: inherit;
    padding: 0;
  }
  .zusatz { font-size: 15px; color: var(--t-text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* Knöpfe des Appkerns (rund, knopf, primaer; RAD-97): hier nur Form und Größe, Material und Farben kommen aus der
     Vorlage (HiFi oder Klassisch) */
  .tf-rund {
    position: relative;
    width: 52px;
    height: 52px;
    flex: none;
    padding: 0;
    border-radius: 50%;
    justify-content: center;
    font-size: 20px;
  }
  .tf-rund.mittel { width: clamp(46px, 13.5vw, 54px); height: clamp(46px, 13.5vw, 54px); font-size: 20px; }
  .tf-rund.tf-gross { width: clamp(58px, 17vw, 68px); height: clamp(58px, 17vw, 68px); font-size: 26px; }
  .tf-sender-aktionen .tf-rund { width: 44px; height: 44px; font-size: 17px; }
  .tf-zahl { position: absolute; left: 0; right: 0; bottom: 6px; font-size: 15px; font-weight: 700; }

  .vollbild {
    position: fixed;
    inset: 0;
    z-index: 20;
    isolation: isolate;
    display: flex;
    flex-direction: column;
    padding: var(--rahmen-sicher-oben) var(--rahmen-rand) 24px;
    background: var(--t-grund);
    color: var(--t-text);
    overflow-y: auto;
    overflow-x: hidden;
  }
  .vollbild > :not(.tf-schein) { position: relative; z-index: 1; }
  /* Farbschein: das Logo stark weichgezeichnet und gesättigt über die ganze Fläche, darüber der Grund halb deckend,
     damit Schrift in hell und dunkel lesbar bleibt; ohne Logo ein Schein aus dem Akzent */
  .tf-schein { position: fixed; inset: -20%; z-index: 0; pointer-events: none; background-size: cover; background-position: center;
    filter: blur(60px) saturate(1.8); transform: translateZ(0); }
  /* ohne Logo der Schein aus der Lackfarbe der Kachel (RAD-100) */
  .tf-schein.ohne { background-image: radial-gradient(circle at 50% 30%, var(--lack, var(--t-akzent)), transparent 70%); }
  .tf-schein::after { content: ""; position: absolute; inset: 0; background: color-mix(in srgb, var(--t-grund) 55%, transparent); }
  /* Glas auf dem Schein */
  /* Glas nur für den Kasten des Zeitversatzes; die Knöpfe darauf sind Knöpfe des Appkerns (RAD-97) */
  .vollbild .tf-versatz {
    background: color-mix(in srgb, var(--t-flaeche-2) 70%, transparent); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); }
  /* das Bild nimmt, was übrig ist: höchstens wie bisher, auf kleinen Telefonen und bei großer Schrift kleiner (RAD-125) */
  .tf-cover { flex: 1 0 0; min-height: 76px; max-height: min(72vw, 320px, 26svh); inline-size: 100%; container-type: size; display: grid; place-items: center; }
  .tf-cover :global(.tf-bild) { border-radius: 22px; box-shadow: 0 18px 40px -12px rgb(0 0 0 / .55); }
  .vollbild-kopf { display: flex; align-items: center; justify-content: space-between; }
  .vollbild-kopf .rh-schlaftimer { margin-inline-start: auto; }
  .tf-kopf-rechts { margin-inline-start: 8px; display: inline-flex; }
  .kopf-knopf { width: 48px; height: 48px; border: none; border-radius: 12px; background: transparent; color: var(--t-text); font-size: 22px; }
  /* nie kleiner als ihr Inhalt: reicht der Platz nicht, rollt die Ansicht, statt dass Titel und Tasten sich überdecken (RAD-125) */
  .buehne { flex: 1 0 auto; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; text-align: center; }
  .buehne > :not(.tf-cover) { flex-shrink: 0; }   /* Titel und Sender werden nie zusammengedrückt; das Bild richtet sich nach der Höhe */
  /* Titel höchstens zwei Zeilen, Sender oder Abo eine (RAD-90): nichts rutscht unter die Tasten */
  .buehne h2 { margin: 12px 0 0; font-size: 22px; font-weight: 700; overflow-wrap: anywhere; line-height: 1.25;
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
  .tf-sender-aktionen { display: flex; gap: 14px; justify-content: center; margin-top: 4px; }
  .buehne .zusatz { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-inline-size: 100%; }
  .position { margin: 16px 0 4px; }
  .position input { width: 100%; height: 32px; accent-color: var(--t-akzent); }
  .zeiten { display: flex; justify-content: space-between; font-size: 15px; color: var(--t-text-2); font-variant-numeric: tabular-nums; }
  /* Steuermodus (RAD-96, RAD-127): dieselben Bauteile wie überall (Taster mit Lampe, Schieber der Anlage, Knöpfe der Vorlage);
     nur das Licht der Tasten, die auf dem anderen Gerät wirken, ist blau statt bernstein */
  .tf-tasten { display: flex; flex-wrap: wrap; gap: 6px; flex: none; }
  .tf-tasten :global(ak-taster) { flex: 1 1 0; min-width: fit-content; }
  .tf-tasten :global(ak-taster .ak-taster-knopf) { inline-size: 100%; min-inline-size: 0; }
  .tf-tasten :global(ak-taster .ak-taster-beschriftung) { white-space: nowrap; }
  .tf-geraetewahl { flex-wrap: nowrap; overflow-x: auto; margin-bottom: 10px; }   /* immer eine Zeile */
  .vollbild.fern .knoepfe, .tf-leiste.fern { --akzent-flaeche: var(--t-fern); --auf-akzent: var(--t-auf-fern); --hifi-primaer-hover: var(--t-fern); }
  .vollbild.fern .knoepfe .tf-rund:not(.tf-gross):not(:disabled) { color: var(--t-fern-hell); }
  /* Lautstärke schmal: Symbol und Balken, ohne Überschrift und Zahl (RAD-127) */
  .tf-laut { display: flex; align-items: center; gap: 12px; flex: none; margin: 4px 6px; color: var(--t-text-2); }
  .tf-laut :global(ak-schieber) { --ak-zelle: 100%; flex: 1; min-width: 0; display: block; }
  .tf-laut :global(ak-schieber .ak-schieber-kopf) { position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden; clip-path: inset(50%); }
  .knoepfe { display: flex; align-items: center; justify-content: center; gap: clamp(10px, 4vw, 24px); margin: 16px 0 8px; }
</style>
