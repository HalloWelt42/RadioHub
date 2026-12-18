<script lang="ts">
  // Musik am Telefon (RAD-182, Entwurf 02, Nummer 9): hören und schnell aufräumen. Oben Suche, Zählwerk und Zufall,
  // darunter die Wahl Künstler, Alben, Listen, beide auch über Künstlerseite, Album und Liste. Die Adresse ist dieselbe wie am Rechner (/musik/kuenstler/<id>,
  // /musik/album/<id>, /musik/listen/<id>); Zuordnung und Aufräumen gibt es nur am Rechner.
  import { appState, actions } from "../../../lib/store.svelte.js";
  import { t } from "../../../lib/i18n.svelte.js";
  import { zahl } from "../../../lib/radio/anzeige";
  import { Suchverlauf } from "../../../lib/radio/suchverlauf";
  import { musikquelle, type Album, type Kuenstler, type KuenstlerSeite, type Liste, type ListeMitTiteln, type AlbumMitTiteln, type Stand,
    type Titel, collageWahl } from "../../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../../lib/musik/spielen.svelte";
  import { musik } from "../../../lib/musik/zustand.svelte";
  import Suchfeld from "../../radio/Suchfeld.svelte";
  import { eigene, listenName, listenSymbol } from "../../../lib/musik/listen";
  import Cover from "../../musik/Cover.svelte";
  import KuenstlerBild from "../../musik/KuenstlerBild.svelte";
  import TMusikTitel from "./TMusikTitel.svelte";
  import TMusikBlatt from "./TMusikBlatt.svelte";
  import CoverGross from "../../musik/CoverGross.svelte";
  import TitelBearbeiten from "../../musik/TitelBearbeiten.svelte";

  type Wahl = "kuenstler" | "alben" | "listen";
  const verlauf = new Suchverlauf("radiohub_musik_suche");

  const teile = $derived((appState.routeSegments ?? []) as string[]);
  const kuenstlerId = $derived(teile[0] === "kuenstler" ? teile[1] ?? null : null);
  const albumId = $derived(teile[0] === "album" ? teile[1] ?? null : null);
  const listeId = $derived(teile[0] === "listen" ? teile[1] ?? null : null);
  let wahl = $state<Wahl>("kuenstler");
  // die Wahl folgt der Seite: Künstlerseite unter Künstler, Album unter Alben, Liste unter Listen
  $effect(() => {
    if (teile[0] === "listen") wahl = "listen";
    else if (teile[0] === "album") wahl = "alben";
    else if (teile[0] === "kuenstler") wahl = "kuenstler";
  });

  let suche = $state("");
  let stand = $state<Stand | null>(null);
  let treffer = $state<Titel[] | null>(null);
  let kuenstler = $state<Kuenstler[]>([]);
  let alben = $state<Album[]>([]);
  let listen = $state<Liste[]>([]);
  let seite = $state<KuenstlerSeite | null>(null);
  let album = $state<AlbumMitTiteln | null>(null);
  let liste = $state<ListeMitTiteln | null>(null);
  let blatt = $state<Titel | null>(null);
  const spielt = $derived(laufenderTitel());

  const fehler = (f: unknown) => actions.showToast((f as Error).message || t("common.fehler"), "error");

  $effect(() => {
    void musik.fassung;
    void musikquelle.stand().then((s) => (stand = s)).catch(() => {});
  });

  // Übersicht der gewählten Art
  $effect(() => {
    void musik.fassung;
    if (wahl === "kuenstler") void musikquelle.kuenstler().then((k) => (kuenstler = k)).catch(fehler);
    else if (wahl === "alben") void musikquelle.alben().then((a) => (alben = a)).catch(fehler);
    else void musikquelle.listen().then((l) => (listen = l)).catch(fehler);
  });

  // Seite der Adresse
  $effect(() => {
    void musik.fassung;
    if (kuenstlerId) void musikquelle.kuenstlerSeite(kuenstlerId).then((s) => (seite = s)).catch(fehler);
    if (albumId) void musikquelle.album(albumId).then((a) => (album = a)).catch(fehler);
    if (listeId) void musikquelle.liste(listeId).then((l) => (liste = l)).catch(fehler);
  });

  $effect(() => {
    void musik.fassung;
    const s = suche.trim();
    if (!s) { treffer = null; return; }
    const uhr = setTimeout(() => void musikquelle.titel(s, 200).then((x) => (treffer = x)).catch(fehler), 200);
    return () => clearTimeout(uhr);
  });

  const zaehler = $derived(treffer ? treffer.length : stand?.titel ?? null);

  async function zufall() {
    try {
      spielen((await musikquelle.wuerfeln()).titel_liste);   // 50 neue in die magische Liste Zufall
      musik.geaendert();
    } catch (f) {
      fehler(f);
    }
  }

  async function allesVon(id: string, mischen = false) {
    try {
      spielen(await musikquelle.titel("", 5000, id), undefined, mischen);
    } catch (f) {
      fehler(f);
    }
  }

  function waehlen(w: Wahl) {
    wahl = w;
    suche = "";
    actions.navigateTo(w === "listen" ? "/musik/listen" : "/musik");
  }

  const WAHLEN: [Wahl, string][] = [["kuenstler", "musik.kuenstler"], ["alben", "musik.alben"], ["listen", "musik.listen"]];
</script>

{#snippet titelreihe(reihe: Titel[], mitKuenstler: boolean)}
  {#each reihe as x (x.id)}
    <TMusikTitel titel={x} spielt={spielt === x.id} {mitKuenstler} onspielen={() => spielen(reihe, x)} onmehr={() => (blatt = x)} />
  {/each}
{/snippet}

<div class="tf-radio mt-musik">
    <div class="t-suche tp-suche">
      <Suchfeld wert={suche} gedaechtnis={verlauf} name="musik-suche" platzhalter={t("musik.telefonSuchen")}
                beschriftung={t("musik.telefonSuchen")} hilfe={t("musik.suchen")} onsuche={(s) => (suche = s)} />
      <span class="t-treffer" title={t("musik.zaehlerHilfe")}>
        <ak-segmente art="7" stellen="5" farbe="gruen" text={zaehler === null ? "-----" : zahl(zaehler)}></ak-segmente>
        <span class="tp-treffer-wort">{t("musik.titel")}</span></span>
      <button class="rund" type="button" aria-label={t("musik.zufall")} title={t("musik.zufallHilfe")} onclick={() => zufall()} disabled={!stand?.titel}><i class="fa-solid fa-shuffle"></i></button>
    </div>
    <div class="tp-wahl"><div class="segment" role="group" aria-label={t("schale.musik")}>
        {#each WAHLEN as [w, text] (w)}<button type="button" class:aktiv={wahl === w} aria-pressed={wahl === w} onclick={() => waehlen(w)}>{t(text)}</button>{/each}
    </div></div>
  {#if treffer}
    <div class="tf-liste">{@render titelreihe(treffer, true)}</div>
  {:else if kuenstlerId && seite}
    <div class="tf-liste">
      <div class="mt-kopf">
        {#if seite.bild}<div class="mu-collage einzeln"><KuenstlerBild kuenstler={seite} /></div>
        {:else}<div class="mu-collage" class:einzeln={seite.alben.filter((a) => a.bild).length < 4}>{#each collageWahl(seite.alben.filter((a) => a.bild)) as a (a.id)}<img alt="" src={musikquelle.albumBild(a.id)} />{/each}</div>{/if}
        <div><h2>{seite.name}</h2><small>{t("musik.titelZahl", { n: zahl(seite.titelzahl) })} · {t("musik.albenZahl", { n: zahl(seite.albenzahl) })}</small>
          <div class="mu-akt">
            <button class="rund" type="button" aria-label={t("musik.allesSpielen")} title={t("musik.allesSpielen")} onclick={() => allesVon(seite!.id)}><i class="fa-solid fa-play"></i></button>
            <button class="rund" type="button" aria-label={t("musik.zufaellig")} title={t("musik.zufaellig")} onclick={() => allesVon(seite!.id, true)}><i class="fa-solid fa-shuffle"></i></button>
          </div></div>
      </div>
      {#if seite.alben.length}
        <div class="mt-abschnitt"><span>{t("musik.alben")}</span><span>{seite.alben.length}</span></div>
        <div class="mt-alben">
          {#each seite.alben as a (a.id)}
            <button type="button" onclick={() => actions.navigateTo(`/musik/album/${a.id}`)}><span class="mu-cover"><Cover albumId={a.id} bild={a.bild} /></span><small>{a.titel}</small></button>
          {/each}
        </div>
      {/if}
      <div class="mt-abschnitt"><span>{t("musik.topTitel")}</span><span>{seite.top.length}</span></div>
      {@render titelreihe(seite.top, false)}
    </div>
  {:else if albumId && album}
    <div class="tf-liste">
      <div class="mt-kopf">
        <span class="mu-cover mt-albumbild"><Cover albumId={album.id} bild={album.bild} gross /></span>
        <div><h2>{album.titel}</h2>
          <small>{#if album.kuenstler_id}<button type="button" class="mt-verweis" onclick={() => actions.navigateTo(`/musik/kuenstler/${album!.kuenstler_id}`)}>{album.kuenstler}</button>{:else}{t("musik.sampler")}{/if}
            · {album.jahr ? `${album.jahr} · ` : ""}{t("musik.titelZahl", { n: album.titel_liste.length })}</small>
          <div class="mu-akt">
            <button class="rund" type="button" aria-label={t("musik.albumSpielen")} title={t("musik.albumSpielen")} onclick={() => spielen(album!.titel_liste)}><i class="fa-solid fa-play"></i></button>
            <button class="rund" type="button" aria-label={t("musik.zufaellig")} title={t("musik.zufaellig")} onclick={() => spielen(album!.titel_liste, undefined, true)}><i class="fa-solid fa-shuffle"></i></button>
          </div></div>
      </div>
      {@render titelreihe(album.titel_liste, !album.kuenstler)}
    </div>
  {:else if listeId && liste}
    <div class="tf-liste">
      <div class="mt-kopf">
        <span class="mu-cover mt-albumbild"><span class="mu-ohne"><i class="fa-solid fa-list-ul"></i></span></span>
        <div><h2>{liste.name}</h2><small>{t("musik.titelZahl", { n: liste.titel_liste.length })}</small>
          {#if liste.titel_liste.length}<div class="mu-akt">
            <button class="rund" type="button" aria-label={t("musik.allesSpielen")} title={t("musik.allesSpielen")} onclick={() => spielen(liste!.titel_liste)}><i class="fa-solid fa-play"></i></button>
            <button class="rund" type="button" aria-label={t("musik.zufaellig")} title={t("musik.zufaellig")} onclick={() => spielen(liste!.titel_liste, undefined, true)}><i class="fa-solid fa-shuffle"></i></button>
          </div>{/if}</div>
      </div>
      {#if liste.titel_liste.length}{@render titelreihe(liste.titel_liste, true)}
      {:else}<p class="rh-still mt-leer">{t("musik.listeLeer")}</p>{/if}
    </div>
  {:else}
    <div class="tf-liste">
      {#if wahl === "kuenstler"}
        {#if !kuenstler.length && stand?.titel === 0}<p class="rh-still mt-leer">{t("musik.leer")}</p>{/if}
        {#each kuenstler as k (k.id)}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
          <div class="tf-sender mt-zeile" onclick={() => actions.navigateTo(`/musik/kuenstler/${k.id}`)}>
            <span class="rh-logo-bild mit-bild mu-cover"><KuenstlerBild kuenstler={k} /></span>
            <div><b>{k.name}</b><div class="tf-meta"><span>{t("musik.titelZahl", { n: zahl(k.titelzahl) })}</span><span>{t("musik.albenZahl", { n: zahl(k.albenzahl) })}</span></div></div>
            <span class="tf-aktionen"><i class="fa-solid fa-chevron-right rh-still"></i></span>
          </div>
        {/each}
      {:else if wahl === "alben"}
        {#each alben as a (a.id)}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
          <div class="tf-sender mt-zeile" onclick={() => actions.navigateTo(`/musik/album/${a.id}`)}>
            <span class="rh-logo-bild mit-bild mu-cover"><Cover albumId={a.id} bild={a.bild} /></span>
            <div><b>{a.titel}</b><div class="tf-meta"><span>{a.kuenstler ?? t("musik.sampler")}</span>{#if a.jahr}<span>{a.jahr}</span>{/if}<span>{t("musik.titelZahl", { n: a.titelzahl })}</span></div></div>
            <span class="tf-aktionen"><i class="fa-solid fa-chevron-right rh-still"></i></span>
          </div>
        {/each}
      {:else}
        {#if !eigene(listen).length}<p class="rh-still mt-leer">{t("musik.keineListen")}</p>{/if}
        {#each listen as l (l.id)}
          <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
          <div class="tf-sender mt-zeile" onclick={() => actions.navigateTo(`/musik/listen/${l.id}`)}>
            <span class="rh-logo-bild mit-bild mu-cover" class:mt-magisch={!!l.magisch}><span class="mu-ohne"><i class="fa-solid fa-{listenSymbol(l)}"></i></span></span>
            <div><b>{listenName(l)}</b><div class="tf-meta"><span>{t("musik.titelZahl", { n: l.titelzahl })}</span></div></div>
            <span class="tf-aktionen"><i class="fa-solid fa-chevron-right rh-still"></i></span>
          </div>
        {/each}
      {/if}
    </div>
  {/if}
</div>

{#if blatt}<TMusikBlatt titel={blatt} onzu={() => (blatt = null)} />{/if}
<CoverGross />
{#if musik.bearbeiten}{#key musik.bearbeiten.titelId}<TitelBearbeiten titelId={musik.bearbeiten.titelId} albumId={musik.bearbeiten.albumId} />{/key}{/if}
