<script lang="ts">
  // Künstlerseite (RAD-182, Entwurf 01 Bild 1): Kopf mit Collage, Zahlen und Schreibweisen, links die meistgehörten
  // Titel, rechts die Alben. Beliebtheit ist hier, wie oft du den Titel gehört hast.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, zeit, type Folge, type KuenstlerSeite, collageWahl } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import KuenstlerBild from "./KuenstlerBild.svelte";
  import BildSuche from "../bausteine/BildSuche.svelte";
  import Guete from "./Guete.svelte";
  import TitelTasten from "./TitelTasten.svelte";
  import AlbenRaster from "./AlbenRaster.svelte";
  import { Stueckweise } from "../../lib/musik/stueckweise.svelte";

  let { kennung }: { kennung: string } = $props();
  let seite = $state<KuenstlerSeite | null>(null);
  let fehler = $state("");

  // Reihenfolge der Titel (Nutzer 17.12.2026), gilt für alle Künstler und bleibt gespeichert; "eigene" ordnet man per Ziehen
  const FOLGE_SCHLUESSEL = "radiohub_musik_kuenstlerfolge";
  const FOLGEN: { id: Folge; symbol: string; text: string }[] = [
    { id: "gehoert", symbol: "fire", text: "musik.nachGehoert" },
    { id: "original", symbol: "compact-disc", text: "musik.folgeOriginal" },
    { id: "name", symbol: "arrow-down-a-z", text: "musik.folgeName" },
    { id: "eigene", symbol: "grip-lines", text: "musik.folgeEigene" },
  ];
  let folge = $state<Folge>((FOLGEN.find((f) => f.id === localStorage.getItem(FOLGE_SCHLUESSEL))?.id) ?? "gehoert");
  function folgeWaehlen(f: Folge) {
    folge = f;
    localStorage.setItem(FOLGE_SCHLUESSEL, f);
  }
  const zeilen = new Stueckweise(() => seite?.top ?? [], () => `${kennung}|${folge}`);

  $effect(() => {
    void musik.fassung;
    const k = kennung, f = folge;
    musikquelle.kuenstlerSeite(k, f).then((s) => { if (k === kennung) { seite = s; fehler = ""; } }).catch((f: Error) => (fehler = f.message));
  });

  // vier Cover als 2x2, sonst nur das erste Cover über die ganze Fläche (eines oder zwei in vier Feldern würden gestaucht)
  const collage = $derived(collageWahl((seite?.alben ?? []).filter((a) => a.bild)));
  // Stimmung der Fläche: Künstlerbild, sonst das Cover des neuesten Albums, sonst Farbe aus dem Namen
  $effect(() => {
    if (!seite) return;
    const bild = seite.bild ? musikquelle.kuenstlerBild(seite.id, String(musik.bilder))
      : seite.bild_album_id ? musikquelle.albumBild(seite.bild_album_id) : null;
    musik.stimmung = { bild, name: seite.name };
  });
  $effect(() => () => { musik.stimmung = null; });
  let imNetz = $state(false);

  async function ausNetz(adresse: string) {
    if (!seite) return;
    await musikquelle.bildAusNetz("kuenstler", seite.id, adresse);
    seite.bild = true;
    musik.bilder++;
    imNetz = false;
    actions.showToast(t("musik.bildUebernommen"), "success");
  }
  const meist = $derived(Math.max(1, ...(seite?.top ?? []).map((x) => x.gespielt)));
  const laeuft = $derived(laufenderTitel());

  /** spielt die Titel in der gezeigten Folge */
  function alleSpielen(mischen: boolean) {
    if (seite) spielen(seite.top, undefined, mischen);
  }

  // Eigene Folge: eine Titelzeile auf eine andere ziehen setzt sie davor (obere Hälfte) oder dahinter (untere Hälfte)
  let marke = $state<{ id: string; danach: boolean } | null>(null);
  function ueber(e: DragEvent, ziel: string) {
    if (folge !== "eigene" || !musik.gezogen || musik.gezogen.id === ziel) return;
    e.preventDefault();
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    marke = { id: ziel, danach: e.clientY > r.top + r.height / 2 };
  }
  async function umsetzen(e: DragEvent) {
    e.preventDefault();
    const m = marke, x = musik.gezogen;
    marke = null;
    if (!seite || !m || !x) return;
    const ohne = seite.top.filter((t) => t.id !== x.id);
    ohne.splice(ohne.findIndex((t) => t.id === m.id) + (m.danach ? 1 : 0), 0, x);
    seite = { ...seite, top: ohne };
    try {
      await musikquelle.folgeSetzen(seite.id, ohne.map((t) => t.id));
    } catch (f) {
      actions.showToast((f as Error).message, "error");
      musik.geaendert();
    }
  }

  // Enge Ansicht (Nutzer 18.12.2026): reicht die Breite nicht für Titel und Alben nebeneinander, wandern die Alben als
  // Reiter in die rechte Spalte; nur ohne rechte Spalte (schmales Fenster) stehen sie unter den Titeln.
  const KOMPAKT_PX = 780;
  let breite = $state(0);
  let rechtsDa = $state(false);
  $effect(() => {
    const m = matchMedia("(min-width: 1001px)");
    const stellen = () => (rechtsDa = m.matches);
    stellen();
    m.addEventListener("change", stellen);
    return () => m.removeEventListener("change", stellen);
  });
  const kompakt = $derived(rechtsDa && breite > 0 && breite <= KOMPAKT_PX);
  $effect(() => {
    musik.seitenAlben = kompakt && seite ? seite.alben : null;
    return () => (musik.seitenAlben = null);
  });
</script>

{#if fehler}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-triangle-exclamation"></i><b>{fehler}</b></div>
{:else if seite}
 <!-- Kopf steht, die Spalten rollen je für sich; schmal untereinander rollt nur die eine Liste (Nutzer 18.12.2026) -->
 <div class="mu-seite" class:kompakt bind:clientWidth={breite}>
  <div class="mu-kopf">
    {#if seite.bild}<div class="mu-collage einzeln"><KuenstlerBild kuenstler={seite} /></div>
    {:else}<div class="mu-collage" class:einzeln={collage.length < 4}>{#each collage.length ? collage : [null] as a, i (a?.id ?? i)}<Cover albumId={a?.id} />{/each}</div>{/if}
    <div><h2>{seite.name}</h2>
      <div class="mu-meta"><span>{t("musik.titelZahl", { n: seite.titelzahl })}</span><span>{t("musik.albenZahl", { n: seite.albenzahl })}</span></div>
      {#if seite.schreibweisen.length > 1}
        <div class="mu-chips">
          <button type="button" class="mu-chip link mu-kopf-zurueck" title={t("musik.zuordnungOeffnen")} onclick={() => actions.navigateTo("/musik/zuordnung")}>
            <i class="fa-solid fa-right-left"></i>{t("musik.schreibweisenZusammen", { n: seite.schreibweisen.length })}</button>
        </div>
      {/if}
    </div>
    <div class="mu-akt" style="gap:8px">
      <div class="segment mu-folge" role="group" aria-label={t("musik.folge")}>
        {#each FOLGEN as f (f.id)}
          <button type="button" class:aktiv={folge === f.id} aria-pressed={folge === f.id} title={t(f.text)} aria-label={t(f.text)} onclick={() => folgeWaehlen(f.id)}><i class="fa-solid fa-{f.symbol}"></i></button>
        {/each}
      </div>
      <button type="button" class="rund" title={t("musik.allesSpielen")} aria-label={t("musik.allesSpielen")} onclick={() => alleSpielen(false)}><i class="fa-solid fa-play"></i></button>
      <button type="button" class="rund" title={t("musik.zufaellig")} aria-label={t("musik.zufaellig")} onclick={() => alleSpielen(true)}><i class="fa-solid fa-shuffle"></i></button>
      <button type="button" class="rund" title={t("musik.kuenstlerbildSuchen")} aria-label={t("musik.kuenstlerbildSuchen")} onclick={() => (imNetz = true)}><i class="fa-solid fa-image-portrait"></i></button>
    </div>
  </div>
  <div class="mu-spalten">
    <section>
      <div class="mu-abschnitt"><h3>{t(folge === "gehoert" ? "musik.topTitel" : "musik.titel")}</h3><span>{t(FOLGEN.find((f) => f.id === folge)!.text)}</span></div>
      <div class="mu-rollt">
      {#each zeilen.zeilen as x, i (x.id)}
        <div class="mu-zeile" class:spielt={laeuft === x.id} class:wird-gezogen={musik.gezogen?.id === x.id} use:titelZiehen={x}
             class:davor={marke?.id === x.id && !marke.danach} class:danach={marke?.id === x.id && marke.danach} role="listitem"
             ondragover={(e) => ueber(e, x.id)} ondragleave={() => marke?.id === x.id && (marke = null)} ondrop={umsetzen}>
          <span class="nr">{i + 1}</span><span class="mu-cover"><Cover albumId={x.album_id} gross /></span>
          <span class="titel"><b>{x.titel}</b>{#if x.favorit}<small><i class="fa-solid fa-heart"></i> {t("musik.favorit")}</small>{/if}</span>
          <span class="mu-beliebt" title={t("musik.gehoertMal", { n: x.gespielt })}><span style:width="{(x.gespielt / meist) * 100}%"></span></span>
          <Guete beste={x.beste} /><span class="laenge">{zeit(x.dauer_s)}</span>
          <TitelTasten titel={x} onspielen={() => spielen(seite!.top, x)} />
        </div>
      {/each}
      </div>
    </section>
    {#if !kompakt}
      <section>
        <div class="mu-abschnitt"><h3>{t("musik.alben")}</h3><span>{seite.alben.length}</span></div>
        <div class="mu-rollt"><AlbenRaster alben={seite.alben} /></div>
      </section>
    {/if}
  </div>
 </div>
{:else}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-spinner fa-spin"></i></div>
{/if}
{#if imNetz && seite}
  <BildSuche anfang={seite.name} symbol="image-portrait" texte={{ kopf: t("musik.kuenstlerbildSuchen"), feld: t("musik.bildFeld"), laedt: t("musik.bildLaedt"), keine: t("musik.bildKeine"), passt: t("musik.bildPasst") }} onzu={() => (imNetz = false)}
    suchen={(suche) => musikquelle.bildVorschlaege("kuenstler", seite!.id, suche)} uebernehmen={(v) => ausNetz(v.bild)} />
{/if}
