<script lang="ts">
  // Album (RAD-182, Entwurf 01 Bild 2): Cover, Angaben, Titel in Reihenfolge mit Güte und den anderen Alben, in denen
  // derselbe Titel steht (verknüpft, keine Kopie). Ein eigenes Cover lässt sich wählen.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { api } from "../../lib/api.js";
  import { kopf } from "../../lib/sitzung";
  import { guetenArt, musikquelle, zeit, type AlbumMitTiteln } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import Guete from "./Guete.svelte";
  import TitelTasten from "./TitelTasten.svelte";
  import BildSuche from "../bausteine/BildSuche.svelte";
  import { Stueckweise } from "../../lib/musik/stueckweise.svelte";

  let { kennung }: { kennung: string } = $props();
  let album = $state<AlbumMitTiteln | null>(null);
  // Stimmung der Fläche: das Cover, sonst Farbe aus dem Namen
  $effect(() => { if (album) musik.stimmung = { bild: album.bild ? `${musikquelle.albumBild(album.id)}?v=${bildStand}` : null, name: album.titel }; });
  $effect(() => () => { musik.stimmung = null; });
  let fehler = $state("");
  let bildStand = $state(0);
  let wahl: HTMLInputElement | undefined = $state();
  let imNetz = $state(false);

  async function ausNetz(adresse: string) {
    if (!album) return;
    await musikquelle.bildAusNetz("alben", album.id, adresse);
    album.bild = true;
    bildStand++;
    imNetz = false;
    actions.showToast(t("musik.bildUebernommen"), "success");
  }

  $effect(() => {
    void musik.fassung;
    const k = kennung;
    musikquelle.album(k).then((a) => { if (k === kennung) { album = a; fehler = ""; } }).catch((f: Error) => (fehler = f.message));
  });

  const titel = $derived(album?.titel_liste ?? []);
  const zeilen = new Stueckweise(() => titel, () => kennung);
  const dauer = $derived(Math.round(titel.reduce((s, x) => s + x.dauer_s, 0) / 60));
  const verlustfrei = $derived(titel.filter((x) => guetenArt(x.beste) === "flac").length);
  const laeuft = $derived(laufenderTitel());

  async function coverWaehlen(e: Event) {
    const datei = (e.currentTarget as HTMLInputElement).files?.[0];
    if (!datei || !album) return;
    const antwort = await fetch(`${api.baseUrl}/api/musik/alben/${album.id}/bild`, { method: "PUT", body: datei, headers: kopf({}) });
    if (!antwort.ok) actions.showToast((await antwort.json().catch(() => ({}))).detail || t("common.fehler"), "error");
    else { album.bild = true; bildStand++; }
    (e.currentTarget as HTMLInputElement).value = "";
  }
  /** Höhe des Textblocks im Kopf: das Cover ist genau so hoch (und breit), oben bündig */
  let kopfHoehe = $state(0);
</script>

{#if fehler}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-triangle-exclamation"></i><b>{fehler}</b></div>
{:else if album}
 <div class="mu-seite mu-seite-album">
  <div class="mu-albumkopf" style:--mu-coverkante="{Math.max(150, kopfHoehe)}px">
    <div class="mu-cover">{#key bildStand}<Cover albumId={album.id} bild={album.bild} gross />{/key}</div>
    <div bind:clientHeight={kopfHoehe}><span class="art">{album.kuenstler_id ? t("musik.album") : t("musik.sampler")}{album.jahr ? ` · ${album.jahr}` : ""}</span><h2>{album.titel}</h2>
      <div class="mu-meta">
        {#if album.kuenstler_id}<button type="button" class="mu-chip link mu-kopf-zurueck" onclick={() => actions.navigateTo(`/musik/kuenstler/${album!.kuenstler_id}`)}>{album.kuenstler}</button>{/if}
        <span>{t("musik.titelUndMinuten", { n: titel.length, min: dauer })}</span></div>
      <div class="mu-chips"><span class="mu-chip"><i class="fa-solid fa-circle-check"></i>{t("musik.verlustfreiVon", { n: verlustfrei, von: titel.length })}</span></div>
      <div class="mu-akt" style="gap:8px;margin-top:10px">
        <button type="button" class="rund" title={t("musik.albumSpielen")} aria-label={t("musik.albumSpielen")} onclick={() => spielen(titel)}><i class="fa-solid fa-play"></i></button>
        <button type="button" class="rund" title={t("musik.zufaellig")} aria-label={t("musik.zufaellig")} onclick={() => spielen(titel, undefined, true)}><i class="fa-solid fa-shuffle"></i></button>
        <button type="button" class="rund" title={t("musik.coverWaehlen")} aria-label={t("musik.coverWaehlen")} onclick={() => wahl?.click()}><i class="fa-solid fa-image"></i></button>
        <button type="button" class="rund" title={t("musik.bildSuchen")} aria-label={t("musik.bildSuchen")} onclick={() => (imNetz = true)}><i class="fa-solid fa-magnifying-glass"></i></button>
        <input bind:this={wahl} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onchange={coverWaehlen} />
      </div>
    </div>
  </div>
  <div class="mu-kopfzeile mu-albumspalten">
    <span>{t("musik.nr")}</span><span>{t("musik.titel")}</span><span>{t("musik.auchIn")}</span><span>{t("musik.guete")}</span><span>{t("musik.laenge")}</span><span></span></div>
  <div class="mu-rollt">
  {#each zeilen.zeilen as x (x.id)}
    <div class="mu-titelzeile" class:spielt={laeuft === x.id} class:wird-gezogen={musik.gezogen?.id === x.id} use:titelZiehen={x}>
      <span class="nr">{x.nummer || ""}</span><span><b>{x.titel}</b>{#if x.kuenstler_id !== album.kuenstler_id || x.gaeste}<small style="display:block;color:var(--text-3)">{x.kuenstler_id !== album.kuenstler_id ? x.kuenstler : ""}{x.kuenstler_id !== album.kuenstler_id && x.gaeste ? " " : ""}{x.gaeste ? t("musik.mitGaesten", { namen: x.gaeste }) : ""}</small>{/if}</span>
      <span class="auch">{#if x.auch_in.length}<i class="fa-solid fa-link"></i>{#each x.auch_in as b, n (b.id)}{#if n} · {/if}<button
          type="button" class="mu-auch-link" draggable="false" title={b.titel}
          onclick={(e) => { e.stopPropagation(); actions.navigateTo(`/musik/album/${b.id}`); }}>{b.titel}</button>{/each}{/if}</span>
      <Guete beste={x.beste} /><span class="laenge" style="text-align:right;color:var(--text-2)">{zeit(x.dauer_s)}</span>
      <TitelTasten titel={x} onspielen={() => spielen(titel, x)} />
    </div>
  {/each}
  </div>
 </div>
{:else}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-spinner fa-spin"></i></div>
{/if}
{#if imNetz && album}
  <BildSuche anfang={`${album.kuenstler ?? ""} ${album.titel}`.trim()} symbol="compact-disc" texte={{ kopf: t("musik.bildSuchen"), feld: t("musik.bildFeld"), laedt: t("musik.bildLaedt"), keine: t("musik.bildKeine"), passt: t("musik.bildPasst") }} onzu={() => (imNetz = false)}
    suchen={(suche) => musikquelle.bildVorschlaege("alben", album!.id, suche)} uebernehmen={(v) => ausNetz(v.bild)} />
{/if}
