<script lang="ts">
  // Künstlerseite (RAD-182, Entwurf 01 Bild 1): Kopf mit Collage, Zahlen und Schreibweisen, links die meistgehörten
  // Titel, rechts die Alben. Beliebtheit ist hier, wie oft du den Titel gehört hast.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, zeit, type KuenstlerSeite, collageWahl } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import Guete from "./Guete.svelte";

  let { kennung }: { kennung: string } = $props();
  let seite = $state<KuenstlerSeite | null>(null);
  let fehler = $state("");

  $effect(() => {
    void musik.fassung;
    const k = kennung;
    musikquelle.kuenstlerSeite(k).then((s) => { if (k === kennung) { seite = s; fehler = ""; } }).catch((f: Error) => (fehler = f.message));
  });

  // vier Cover als 2x2, sonst nur das erste Cover über die ganze Fläche (eines oder zwei in vier Feldern würden gestaucht)
  const collage = $derived(collageWahl((seite?.alben ?? []).filter((a) => a.bild)));
  const meist = $derived(Math.max(1, ...(seite?.top ?? []).map((x) => x.gespielt)));
  const laeuft = $derived(laufenderTitel());

  async function alleSpielen(mischen: boolean) {
    if (!seite) return;
    try {
      spielen(await musikquelle.titel("", 5000, seite.id), undefined, mischen);
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
</script>

{#if fehler}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-triangle-exclamation"></i><b>{fehler}</b></div>
{:else if seite}
  <div class="mu-kopf">
    <div class="mu-collage" class:einzeln={collage.length < 4}>{#each collage.length ? collage : [null] as a, i (a?.id ?? i)}<Cover albumId={a?.id} />{/each}</div>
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
      <button type="button" class="rund" title={t("musik.allesSpielen")} aria-label={t("musik.allesSpielen")} onclick={() => alleSpielen(false)}><i class="fa-solid fa-play"></i></button>
      <button type="button" class="rund" title={t("musik.zufaellig")} aria-label={t("musik.zufaellig")} onclick={() => alleSpielen(true)}><i class="fa-solid fa-shuffle"></i></button>
    </div>
  </div>
  <div class="mu-spalten">
    <section>
      <div class="mu-abschnitt"><h3>{t("musik.topTitel")}</h3><span>{t("musik.nachGehoert")}</span></div>
      {#each seite.top as x, i (x.id)}
        <div class="mu-zeile" class:spielt={laeuft === x.id} class:wird-gezogen={musik.gezogen?.id === x.id} use:titelZiehen={x}>
          <span class="nr">{i + 1}</span><span class="mu-cover"><Cover albumId={x.album_id} /></span>
          <span class="titel"><b>{x.titel}</b>{#if x.favorit}<small><i class="fa-solid fa-heart"></i> {t("musik.favorit")}</small>{/if}</span>
          <span class="mu-beliebt" title={t("musik.gehoertMal", { n: x.gespielt })}><span style:width="{(x.gespielt / meist) * 100}%"></span></span>
          <Guete beste={x.beste} /><span class="laenge">{zeit(x.dauer_s)}</span>
          <span class="mu-akt">
            <button type="button" class="rund" class:an={laeuft === x.id} title={t("musik.abspielen")} aria-label={t("musik.abspielen")} onclick={() => spielen(seite!.top, x)}><i class="fa-solid fa-{laeuft === x.id ? 'stop' : 'play'}"></i></button>
            <button type="button" class="rund" title={t("musik.mehr")} aria-label={t("musik.mehr")} onclick={(e) => musik.menueOeffnen(x, e)}><i class="fa-solid fa-ellipsis"></i></button>
          </span>
        </div>
      {/each}
    </section>
    <section>
      <div class="mu-abschnitt"><h3>{t("musik.alben")}</h3><span>{seite.alben.length}</span></div>
      <div class="mu-alben">
        {#each seite.alben as a (a.id)}
          <button type="button" class="mu-album" onclick={() => actions.navigateTo(`/musik/album/${a.id}`)}>
            <div class="mu-cover"><Cover albumId={a.id} bild={a.bild} /></div><b title={a.titel}>{a.titel}</b>
            <small><span>{a.jahr ?? ""}</span><span>{a.titelzahl}</span></small></button>
        {/each}
      </div>
    </section>
  </div>
{:else}
  <div class="rh-ohne-treffer"><i class="fa-solid fa-spinner fa-spin"></i></div>
{/if}
