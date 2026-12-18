<script lang="ts">
  // Album (RAD-182, Entwurf 01 Bild 2): Cover, Angaben, Titel in Reihenfolge mit Güte und den anderen Alben, in denen
  // derselbe Titel steht (verknüpft, keine Kopie). Ein eigenes Cover lässt sich wählen.
  import RundTaste from "./RundTaste.svelte";
  import HerunterladenTaste from "./HerunterladenTaste.svelte";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { api } from "../../lib/api.js";
  import { kopf } from "../../lib/sitzung";
  import { guetenArt, musikquelle, type AlbumMitTiteln } from "../../lib/musik/quelle";
  import { spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Cover from "./Cover.svelte";
  import SeitenKopf from "./SeitenKopf.svelte";
  import TitelZeile, { type Spalten } from "./TitelZeile.svelte";
  import TitelKopfzeile from "./TitelKopfzeile.svelte";
  import BildSuche from "../bausteine/BildSuche.svelte";
  import AlbumBearbeiten from "./AlbumBearbeiten.svelte";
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
  let bearbeiten = $state(false);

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
  /** Kopfzeile und Zeilen teilen ein Raster, damit die Spalten fluchten */
  const SPALTEN: Spalten = { nr: true, zusatz: "minmax(0, .9fr)", guete: true, laenge: true };

  async function coverWaehlen(e: Event) {
    const datei = (e.currentTarget as HTMLInputElement).files?.[0];
    if (!datei || !album) return;
    const antwort = await fetch(`${api.baseUrl}/api/musik/alben/${album.id}/bild`, { method: "PUT", body: datei, headers: kopf({}) });
    if (!antwort.ok) actions.showToast((await antwort.json().catch(() => ({}))).detail || t("common.fehler"), "error");
    else { album.bild = true; bildStand++; }
    (e.currentTarget as HTMLInputElement).value = "";
  }
</script>

{#if fehler}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-triangle-exclamation"></i><b>{fehler}</b></div>
{:else if album}
 <div class="mu-seite mu-seite-album">
  <SeitenKopf art={`${album.kuenstler_id ? t("musik.album") : t("musik.sampler")}${album.jahr ? ` · ${album.jahr}` : ""}`} titel={album.titel}>
    {#snippet bild()}<div class="mu-cover">{#key bildStand}<Cover albumId={album!.id} bild={album!.bild} gross />{/key}</div>{/snippet}
    {#snippet meta()}
      {#if album!.kuenstler_id}<button type="button" class="mu-chip link mu-kopf-zurueck" onclick={() => actions.navigateTo(`/musik/kuenstler/${album!.kuenstler_id}`)}>{album!.kuenstler}</button>{/if}
      <span>{t("musik.titelUndMinuten", { n: titel.length, min: dauer })}</span>{/snippet}
    {#snippet chips()}<span class="mu-chip"><i class="fa-solid fa-circle-check"></i>{t("musik.verlustfreiVon", { n: verlustfrei, von: titel.length })}</span>{/snippet}
    {#snippet tasten()}
      <RundTaste symbol="play" text={t("musik.albumSpielen")} onclick={() => spielen(titel)} />
      <RundTaste symbol="shuffle" text={t("musik.zufaellig")} onclick={() => spielen(titel, undefined, true)} />
      <HerunterladenTaste quelle="album" id={kennung} />
      <RundTaste symbol="image" text={t("musik.coverWaehlen")} onclick={() => wahl?.click()} />
      <RundTaste symbol="magnifying-glass" text={t("musik.bildSuchen")} onclick={() => (imNetz = true)} />
      <RundTaste symbol="pen" text={t("musik.albumBearbeiten")} onclick={() => (bearbeiten = true)} />
      <input bind:this={wahl} type="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden onchange={coverWaehlen} />{/snippet}
  </SeitenKopf>
  <TitelKopfzeile spalten={SPALTEN} zusatz={t("musik.auchIn")} />
  <div class="mu-rollt">
  {#each zeilen.zeilen as x (x.id)}
    <TitelZeile titel={x} spalten={SPALTEN} nr={x.nummer || ""} onspielen={() => spielen(titel, x)}>
      {#snippet unterzeile()}{x.kuenstler_id !== album!.kuenstler_id ? x.kuenstler : ""}{x.kuenstler_id !== album!.kuenstler_id && x.gaeste ? " " : ""}{x.gaeste ? t("musik.mitGaesten", { namen: x.gaeste }) : ""}{/snippet}
      {#snippet zusatz()}{#if x.auch_in.length}<i class="fa-solid fa-link"></i>{#each x.auch_in as b, n (b.id)}{#if n} · {/if}<a
          class="mu-auch-link" href="/musik/album/{b.id}" draggable="false" title={b.titel}
          onclick={(e) => { e.preventDefault(); e.stopPropagation(); actions.navigateTo(`/musik/album/${b.id}`); }}>{b.titel}</a>{/each}{/if}{/snippet}
    </TitelZeile>
  {/each}
  </div>
 </div>
{:else}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-spinner fa-spin"></i></div>
{/if}
{#if bearbeiten}
  <AlbumBearbeiten kennung={kennung} onzu={() => (bearbeiten = false)} />
{/if}
{#if imNetz && album}
  <BildSuche anfang={`${album.kuenstler ?? ""} ${album.titel}`.trim()} symbol="compact-disc" texte={{ kopf: t("musik.bildSuchen"), feld: t("musik.bildFeld"), laedt: t("musik.bildLaedt"), keine: t("musik.bildKeine"), passt: t("musik.bildPasst") }} onzu={() => (imNetz = false)}
    suchen={(suche) => musikquelle.bildVorschlaege("alben", album!.id, suche)} uebernehmen={(v) => ausNetz(v.bild)} />
{/if}
