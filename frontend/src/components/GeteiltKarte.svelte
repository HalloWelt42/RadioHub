<script lang="ts">
  // Mit dir geteilt (RAD-171): was der Empfänger eines geteilten Links in der Basic zuerst sieht. Browser spielen Ton erst
  // nach einem Tipp, darum steht die Quelle bereit und der große Knopf startet sie (eine Folge ab der Stelle). Danach hört
  // er weiter wie mit einem vorübergehenden Abo: nichts wird angelegt, Abonnieren ist ein eigener Knopf. Unten die
  // Brücke zu PRO. Gelesen wird die Adresse einmal beim Start; Schließen nimmt die Felder des Teilens aus der Adresse.
  import { obersteEbene } from "../lib/oberste-ebene";
  import { onMount } from "svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { actions } from "../lib/store.svelte.js";
  import { appPfad } from "../lib/router.js";
  import { PRO_QUELLCODE } from "../lib/ausgabe";
  import { stellenzeit, teilEntfernen, teilLesen } from "../lib/teilen";
  import { haltstelle, haltstelleStarten } from "../spieler/haltstelle.svelte";
  import type { GeteilteFolge, Teilempfang } from "../lib/podcasts/quelle";
  import type { Podcastquelle } from "../lib/podcasts/quelle";
  import type { Senderquelle } from "../lib/radio/quelle";
  import type { SenderEintrag } from "../lib/radio/typen";

  let { senderquelle, podcastquelle, teilempfang }: {
    senderquelle: Senderquelle;
    podcastquelle: Podcastquelle;
    teilempfang: Teilempfang | null;
  } = $props();

  // die Adresse beim Start: ein geteilter Link, der hier empfangen werden kann (Folgen nur, wo es einen Teilempfang gibt)
  const ziel = teilLesen(appPfad(), location.search);
  let offen = $state(false);
  let sender = $state<SenderEintrag | null>(null);
  let folge = $state<GeteilteFolge | null>(null);
  let fehler = $state("");
  let favorit = $state(false);
  let abonniert = $state(false);
  let arbeitet = $state(false);

  onMount(() => {
    // der geteilte Bereich hält bei Bis an (RAD-173); gesetzt wird der Halt nur hier, darum wacht er von hier aus
    haltstelleStarten(() => actions.pause());
    if (ziel?.art === "sender") {
      offen = true;
      senderquelle.sender(ziel.uuid).then((s) => { sender = s; favorit = !!s?.favorit; if (!s) fehler = t("teilen.fehltSender"); })
        .catch(() => (fehler = t("teilen.fehltSender")));
    } else if (ziel?.art === "stelle" && teilempfang) {
      offen = true;
      teilempfang.geteilteFolge(ziel.feed, ziel.guid).then((f) => (folge = f))
        .catch((f) => (fehler = (f as { status?: number }).status === 404 ? t("teilen.fehltFolge") : (f as Error).message));
      podcastquelle.abos().then((a) => (abonniert = a.some((x) => x.feed === ziel.feed))).catch(() => {});
    }
  });

  const ab = ziel?.art === "stelle" ? ziel.ab : null;
  const bis = ziel?.art === "stelle" ? ziel.bis : null;
  const titel = $derived(sender?.name ?? folge?.titel ?? "");
  const unter = $derived(sender ? [sender.land_name, sender.region].filter(Boolean).join(" · ") : folge?.podcast ?? "");
  const bild = $derived(sender?.logo || folge?.bild || "");
  const dauer = $derived(folge?.dauer ?? 0);

  function schliessen() {
    offen = false;
    history.replaceState(history.state, "", location.pathname + teilEntfernen(location.search));
  }

  async function sicher(arbeit: () => Promise<void>) {
    arbeitet = true;
    try {
      await arbeit();
    } catch (f) {
      actions.showToast((f as Error).message || t("common.fehler"), "error");
    } finally {
      arbeitet = false;
    }
  }

  const hoeren = (vonVorn = false) => sicher(async () => {
    if (sender) await actions.playStation(await senderquelle.wiedergabe(sender));
    else if (folge) {
      // der geteilte Bereich endet bei Bis (RAD-173); von vorn hört man die ganze Folge
      if (!vonVorn && bis !== null) haltstelle.setzen(folge.wiedergabe.folge.id, bis);
      else haltstelle.aufheben();
      actions.playEpisode({ ...folge.wiedergabe.folge, resume_position: vonVorn ? 0 : ab ?? 0 }, folge.wiedergabe.abo);
    }
    schliessen();
  });

  const favoritSchalten = () => sicher(async () => {
    if (!sender) return;
    await senderquelle.favorit(sender, !favorit);
    favorit = !favorit;
  });

  const abonnieren = () => sicher(async () => {
    if (ziel?.art !== "stelle") return;
    await podcastquelle.abonnieren(ziel.feed);
    abonniert = true;
  });

  function aehnliche() {
    const genre = sender?.genres[0];
    schliessen();
    if (genre) actions.navigateTo(`/radio/search/${encodeURIComponent(genre)}`);
  }
</script>

{#if offen}
  <div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) schliessen(); }}>
    <div class="rh-geteilt" role="dialog" aria-modal="true" aria-label={t("teilen.geteilt")}>
      <p class="rh-geteilt-kopf"><i class="fa-solid fa-share-nodes"></i>{t("teilen.geteilt")}
        <button class="knopf rh-geteilt-zu" type="button" aria-label={t("teilen.schliessen")} title={t("teilen.schliessen")} onclick={schliessen}><i class="fa-solid fa-xmark"></i></button></p>

      <div class="rh-geteilt-quelle">
        {#if bild}<img src={bild} alt="" />{:else}<span class="rh-geteilt-platz"><i class="fa-solid {ziel?.art === 'sender' ? 'fa-tower-broadcast' : 'fa-podcast'}"></i></span>{/if}
        <span><b>{titel || (fehler ? "" : t("teilen.laedt"))}</b><small>{unter}</small>
          {#if sender?.genres?.length}<small class="rh-geteilt-genres">{sender.genres.slice(0, 4).join(", ")}</small>{/if}
          {#if dauer}<small>{t("teilen.gesamt", { zeit: stellenzeit(dauer) })}</small>{/if}
        </span>
      </div>

      {#if dauer && ab !== null}
        <div class="rh-geteilt-stelle">
          <div class="rh-teilen-band"><span class="rh-teilen-strecke" style:left="{ab / dauer * 100}%" style:width="{((bis ?? dauer) - ab) / dauer * 100}%"></span></div>
          <div class="rh-geteilt-marken"><span>{stellenzeit(ab)}</span><span>{bis !== null ? stellenzeit(bis) : t("teilen.ende")}</span></div>
        </div>
      {/if}

      {#if fehler}<p class="rh-geteilt-fehler"><i class="fa-solid fa-triangle-exclamation"></i><span>{fehler}</span></p>{/if}

      <button class="knopf primaer rh-geteilt-hoeren" type="button" disabled={!titel || arbeitet} onclick={() => hoeren()}>
        <i class="fa-solid fa-play"></i>{ab ? t("teilen.abHoeren", { zeit: stellenzeit(ab) }) : t("teilen.hoeren")}</button>
      <div class="rh-geteilt-weiter">
        {#if ziel?.art === "stelle"}
          <button class="knopf" type="button" disabled={!folge || arbeitet} onclick={() => hoeren(true)}><i class="fa-solid fa-backward-fast"></i>{t("teilen.vonVorn")}</button>
          <button class="knopf" class:aktiv={abonniert} type="button" disabled={!folge || abonniert || arbeitet} onclick={abonnieren}>
            <i class="fa-solid {abonniert ? 'fa-check' : 'fa-plus'}"></i>{t(abonniert ? "teilen.abonniert" : "teilen.abonnieren")}</button>
        {:else}
          <button class="knopf" class:aktiv={favorit} type="button" disabled={!sender || arbeitet} aria-pressed={favorit} onclick={favoritSchalten}>
            <i class="{favorit ? 'fa-solid' : 'fa-regular'} fa-star"></i>{t("teilen.favorit")}</button>
          <button class="knopf" type="button" disabled={!sender?.genres?.length} onclick={aehnliche}><i class="fa-solid fa-magnifying-glass"></i>{t("teilen.aehnliche")}</button>
        {/if}
      </div>

      <a class="rh-geteilt-pro" href={PRO_QUELLCODE} target="_blank" rel="noopener">
        <span class="rh-geteilt-marke">PRO</span><span>{t("teilen.pro")}</span><i class="fa-solid fa-arrow-up-right-from-square"></i></a>
    </div>
  </div>
{/if}
