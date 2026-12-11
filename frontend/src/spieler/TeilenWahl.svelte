<script lang="ts">
  // Teilen (RAD-171), der Tipp auf die Taste mit dem Teilen-Symbol: am Rechner über der Taste, am Telefon als Blatt von
  // unten (wie die Einschlafwahl). Sender: nur der Link. Folge: ab der Stelle (vorgewählt die laufende), wahlweise bis;
  // nichts wird geschnitten. Am Telefon steht das Teilen des Geräts vorn, am Rechner das Kopieren (mit Meldung).
  // Klick daneben oder Escape schließt.
  import { t } from "../lib/i18n.svelte.js";
  import { actions } from "../lib/store.svelte.js";
  import { BASIC_ADRESSE } from "../lib/ausgabe";
  import { stellenzeit } from "../lib/teilen";
  import { app } from "./app";
  import { abSetzen, abschnitt, bisSetzen, istFolge, kannSystemblatt, kopieren, link, schalten, SCHRITT_S, systemblatt, teilen } from "./teilen.svelte";

  let { blatt = false }: {
    /** als Blatt von unten (Telefon) statt über der Taste */
    blatt?: boolean;
  } = $props();

  const folge = $derived(istFolge());
  const titel = $derived(folge ? app.currentEpisode?.title ?? "" : app.currentStation?.name ?? "");
  const unter = $derived(folge ? app.currentEpisode?.podcast?.title ?? "" : app.streamTitle || t("teilen.radiosender"));
  // in der Mitte gekürzt: vorn die Adresse, hinten die Stelle (ab, bis) oder das Merkmal bleibt lesbar
  const ohne = $derived(link().replace(/^https:\/\//, ""));
  const ende = $derived(ohne.match(/(&ab=.*|\?geteilt)$/)?.[0] ?? "");
  const anfang = $derived(ohne.slice(0, ohne.length - ende.length));
  const lage = $derived(abschnitt());
  const geraetTeilt = $derived(blatt && kannSystemblatt());
  const hinweis = $derived(t("teilen.hinweis", { basic: "\u0000" }).split("\u0000"));

  async function kopiertMelden() {
    if (await kopieren()) actions.showToast(t("teilen.kopiertMeldung"), "success");
    else actions.showToast(t("teilen.kopierenFehler"), "error");
  }

  let wurzel = $state<HTMLElement>();
  function draussen(e: PointerEvent) {
    const ziel = e.target as HTMLElement;
    if (wurzel && !wurzel.contains(ziel) && !ziel.closest(".rh-teilen")) teilen.offen = false;
  }
</script>

<svelte:window onpointerdown={draussen} onkeydown={(e) => { if (e.key === "Escape") teilen.offen = false; }} />

{#snippet zeitzeile(was: "ab" | "bis", an: boolean, wert: number, setzen: (s: number | "jetzt") => void)}
  <button class="knopf rh-teilen-schalter" class:aktiv={an} type="button" disabled={was === "bis" && !teilen.mitAb} aria-pressed={an} onclick={() => schalten(was)}>
    <i class="fa-solid {an ? 'fa-square-check' : 'fa-square'}"></i>{t(`teilen.${was}`)}</button>
  <div class="rh-teilen-zeit" class:aus={!an}>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.frueher")} title={t("teilen.frueher")} onclick={() => setzen(wert - SCHRITT_S)}><i class="fa-solid fa-minus"></i></button>
    <span class="rh-teilen-uhr">{stellenzeit(wert)}</span>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.spaeter")} title={t("teilen.spaeter")} onclick={() => setzen(wert + SCHRITT_S)}><i class="fa-solid fa-plus"></i></button>
    <button class="knopf" type="button" disabled={!an} aria-label={t("teilen.jetzt")} title={t("teilen.jetzt")} onclick={() => setzen("jetzt")}><i class="fa-solid fa-location-crosshairs"></i></button>
  </div>
{/snippet}

<div class="rh-teilen-wahl" class:blatt bind:this={wurzel} role="dialog" aria-label={t(folge ? "teilen.stelle" : "teilen.sender")}>
  <p class="rh-teilen-kopf"><i class="fa-solid fa-share-nodes"></i>{t(folge ? "teilen.stelle" : "teilen.sender")}</p>
  <div class="rh-teilen-quelle">
    <i class="fa-solid {folge ? 'fa-podcast' : 'fa-tower-broadcast'}"></i>
    <span><b>{titel}</b><small>{unter}</small></span>
  </div>

  {#if folge}
    <div class="rh-teilen-stellen">
      {@render zeitzeile("ab", teilen.mitAb, teilen.ab, abSetzen)}
      {@render zeitzeile("bis", teilen.mitAb && teilen.mitBis, teilen.bis, bisSetzen)}
    </div>
    {#if lage}
      <!-- Lage des Abschnitts in der Folge -->
      <div class="rh-teilen-band" aria-hidden="true"><span class="rh-teilen-strecke" style:left="{lage.von * 100}%" style:width="{(lage.bis - lage.von) * 100}%"></span></div>
    {/if}
  {/if}

  <div class="rh-teilen-link" title={link()}><i class="fa-solid fa-link"></i><span>{anfang}</span><em>{ende}</em></div>

  <div class="rh-teilen-tasten">
    <button class="knopf" class:primaer={!geraetTeilt} type="button" onclick={kopiertMelden}>
      <i class="fa-solid {teilen.kopiert ? 'fa-check' : 'fa-copy'}"></i>{t(teilen.kopiert ? "teilen.kopiert" : "teilen.kopieren")}</button>
    {#if kannSystemblatt()}
      <button class="knopf" class:primaer={geraetTeilt} type="button" onclick={() => systemblatt(titel)}><i class="fa-solid fa-arrow-up-from-bracket"></i>{t("teilen.systemblatt")}</button>
    {/if}
  </div>
  <p class="rh-teilen-hinweis"><i class="fa-solid fa-globe"></i><span>{hinweis[0]}<a href={BASIC_ADRESSE} target="_blank" rel="noopener">RadioHub Basic</a>{hinweis[1] ?? ""}</span></p>
</div>
