<script lang="ts">
  // Radio am Telefon (Entwurf mockups/radio-filter/telefon.html, RAD-7) im Rahmen des Appkerns: Suche und Knopf Filter,
  // Trefferzähler mit den aktiven Filtern als Chips, die Liste seitenweise mit Logo, Land, Qualität, Varianten und
  // Favorit; die Filter als Blatt von unten mit denselben Facetten wie am Rechner. Dieselbe Senderquelle und dieselben
  // Schnellfilter in der Adresse wie am Rechner; der kleine und der große Spieler bleiben die bisherigen (Etappe 4).
  import { onMount, untrack } from "svelte";
  import { laufenderSender } from "../../spieler/app";
  import { Nachladen } from "appkern-oberflaeche";
  import { t } from "../../lib/i18n.svelte.js";
  import { appState, senderfolgeSetzen } from "../../lib/store.svelte.js";
  import { appPfad } from "../../lib/router.js";
  import { filterzustand } from "../../lib/radio";
  import { fern } from "../../spieler/fern.svelte";
  import { einzelnAusgeblendet } from "../../lib/radio/bedienung.svelte";
  import { bewertungName, format, landName, qualitaetName, sterneVon, zahl } from "../../lib/radio/anzeige";
  import type { Radiobedienung } from "../../lib/radio/bedienung.svelte";
  import { aktive, ohne, umschalten, zuAbfrage, zurueckgesetzt, type Chip, type Schnellfilter } from "../../lib/radio/schnellfilter";
  import type { Bewertung, Facette, Qualitaet, SenderEintrag } from "../../lib/radio/typen";
  import Guete from "../radio/Guete.svelte";
  import Logo from "../radio/Logo.svelte";
  import Schnellwahl from "../radio/Schnellwahl.svelte";
  import BitrateWahl from "../radio/BitrateWahl.svelte";
  import Sterne from "../radio/Sterne.svelte";
  import Suchfeld from "../radio/Suchfeld.svelte";
  import Varianten from "../radio/Varianten.svelte";
  import Mitlesefeld from "../radio/Mitlesefeld.svelte";
  import Schalter from "../bausteine/Schalter.svelte";
  import { mitlesen } from "../../lib/radio/mitlesen.svelte";
  import { mitlesetaste } from "../../spieler/mitlesetaste.svelte";

  /** gemeinsam mit dem großen Spieler (Auge und Stern dort, RAD-94); das Rückgängig-Band zeigt das Telefon */
  let { bedienung }: { bedienung: Radiobedienung } = $props();
  const liste = $derived(bedienung.liste);
  let blatt = $state(false);
  /** Sender, dessen Varianten unter der Zeile aufgeklappt sind (Nutzer 20.11.2026: Varianten erreichbar, auch nach Fehlern) */
  let offeneVarianten = $state<string | null>(null);

  const filter = $derived(filterzustand.filter);
  const chips = $derived(aktive(filter));
  // im Steuermodus zeigt die Liste, was auf dem gesteuerten Gerät läuft (RAD-96)
  const spielend = $derived(fern.aktiv ? (fern.zustand?.kennung || null) : laufenderSender());
  const aendern = (arbeit: (f: Schnellfilter) => Schnellfilter) => filterzustand.aendern(arbeit);

  $effect(() => {
    const abfrage = zuAbfrage(filterzustand.filter);
    untrack(() => void liste.laden(abfrage));
  });
  onMount(() => {
    filterzustand.ansicht();
    void bedienung.bestandLaden();
    const zurueck = () => { if (appPfad().startsWith("/radio")) filterzustand.ausAdresse(); };
    window.addEventListener("popstate", zurueck);
    return () => window.removeEventListener("popstate", zurueck);
  });
  // Vor und Zurück (auch am Sperrbildschirm) folgen der sichtbaren Liste (Vorgabe 7)
  $effect(() => {
    (appState as { stations: unknown[] }).stations = bedienung.fuerWiedergabe();
    senderfolgeSetzen((uuid: string, schritt: -1 | 1) => bedienung.nachbar(uuid, schritt));
  });
  $effect(() => {
    const uuid = spielend;
    void liste.eintraege.length;
    untrack(() => bedienung.nachbarnVorbereiten(uuid));
  });

  // Live mitlesen (RAD-133): steht an der Stelle der Liste; Kopf, Suche und Fußleiste bleiben. Zurück zur Liste läuft es weiter.
  $effect(() => mitlesetaste.pruefen());
  const gelesen = $derived(mitlesetaste.offen && mitlesen.uuid ? mitlesen.uuid : "");
  const leser = $derived(gelesen ? bedienung.eintragVon(gelesen) : null);
  $effect(() => { if (gelesen) void bedienung.eintragHolen(gelesen); });
  $effect(() => { if (!mitlesen.uuid) mitlesetaste.offen = false; });
  function mitlesenOeffnen(e: SenderEintrag) {
    if (!mitlesen.laeuftFuer(e.uuid)) mitlesetaste.schalten(e, true, spielend === e.uuid, () => void bedienung.spielen(e));
    mitlesetaste.offen = true;
  }
  async function mitlesenWeiter() {
    const e = leser;
    if (e) await mitlesetaste.weiter(e, spielend === e.uuid, () => void bedienung.spielen(e));
  }

  function chipText(c: Chip): string {
    switch (c.art) {
      case "land": return landName(c.wert);
      case "qualitaet": return `${t("radio.qualitaetTitel")} ${qualitaetName(c.wert as Qualitaet)}`;
      case "bewertung": return bewertungName(c.wert);
      case "kategorie": return liste.facetten?.kategorien.find((k) => k.wert === c.wert)?.name ?? c.wert;
      case "favoriten": return t("radio.nurFavoriten");
      case "erreichbar": return t("radio.auchNichtErreichbare");
      case "stimmen": return `${t("radio.stimmen")} ${t("radio.abZahl", { n: zahl(Number(c.wert)) })}`;
      case "bitrate": return t("radio.abKbps", { n: c.wert });
      case "codec": return c.wert === "unbekannt" ? t("radio.unbekannt") : c.wert;
      default: return c.wert;
    }
  }

  type Gruppe = "laender" | "genres" | "qualitaet" | "codecs" | "bewertungen" | "kategorien";
  const an = (g: Gruppe, w: string) => (g === "kategorien" ? filter.kategorien.includes(Number(w)) : (filter[g] as string[]).includes(w));
  function waehlen(g: Gruppe, w: string) {
    aendern((f) => {
      if (g === "kategorien") return { ...f, kategorien: umschalten(f.kategorien, Number(w)) };
      if (g === "qualitaet") return { ...f, qualitaet: umschalten(f.qualitaet, w as Qualitaet) };
      if (g === "bewertungen") return { ...f, bewertungen: umschalten(f.bewertungen, w as Bewertung) };
      return { ...f, [g]: umschalten(f[g], w) };
    });
  }
</script>

{#snippet chipwahl(g: Gruppe, werte: Facette[])}
  <div class="t-chipwahl">
    {#each werte as f (f.wert)}
      <button type="button" class="chip wahl" class:an={an(g, f.wert)} aria-pressed={an(g, f.wert)} onclick={() => waehlen(g, f.wert)}>
        {#if g === "qualitaet"}<Guete stufe={f.wert as Qualitaet} />{qualitaetName(f.wert as Qualitaet)}
        {:else if g === "bewertungen"}{#if sterneVon(f.wert)}<Sterne n={sterneVon(f.wert)} />{:else if f.wert === "werbung"}<i class="fa-solid fa-rectangle-ad"></i>{/if}{bewertungName(f.wert)}
        {:else if g === "laender"}{landName(f.wert, f.name)}
        {:else if g === "codecs" && f.wert === "unbekannt"}{t("radio.unbekannt")}
        {:else}{f.name}{/if}<span class="rh-zahl">{zahl(f.anzahl)}</span></button>
    {/each}
  </div>
{/snippet}

<div class="tf-radio">
  <div class="t-suche">
    <Suchfeld wert={filter.suche} platzhalter={t("telefon.senderSuchen")} onsuche={(s) => aendern((f) => ({ ...f, suche: s }))} />
    <button class="knopf" type="button" aria-expanded={blatt} onclick={() => (blatt = true)}><i class="fa-solid fa-sliders"></i>{t("radio.filter")}{#if chips.length}<span class="pille">{chips.length}</span>{/if}</button>
  </div>
  {#if gelesen}
    <div class="tf-mitlesen">
      <Mitlesefeld onweiter={mitlesenWeiter}>
        {#snippet schalter()}
          <span class="rh-detail-schalter">
            <Schalter an={true} farbe="blau" symbol="fa-closed-captioning" text={t("radio.mitlesen.titel")} hilfe={t("radio.mitlesen.hilfe")} onwechsel={() => void mitlesen.beenden()} />
            <button class="rund" type="button" title={t("radio.mitlesen.zurListe")} aria-label={t("radio.mitlesen.zurListe")} onclick={() => (mitlesetaste.offen = false)}><i class="fa-solid fa-xmark"></i></button>
          </span>
        {/snippet}
      </Mitlesefeld>
    </div>
  {:else}
  <div class="t-chips">
    <span class="t-treffer" title={t("radio.trefferHilfe")}><ak-segmente art="7" stellen="5" farbe="gruen" text={liste.gesamt === null ? "-----" : zahl(liste.gesamt)}></ak-segmente>{t("radio.treffer")}</span>
    {#each chips as c (`${c.art}:${c.wert}`)}
      <span class="chip">{chipText(c)}<button type="button" aria-label={t("radio.filterEntfernen")} onclick={() => aendern((f) => ohne(f, c))}><i class="fa-solid fa-xmark"></i></button></span>
    {/each}
  </div>
  <div class="tf-liste">
    {#if bedienung.bestand?.ausgeblendet}
      <p class="rh-hinweis t-hinweis"><span><b>{zahl(bedienung.bestand.ausgeblendet)}</b> {t("radio.telefon.durchRegelnAus")}</span></p>
    {/if}
    {#if !liste.geladen}
      <p class="tf-hinweis">{t("telefon.laden")}</p>
    {:else if liste.fehler && !liste.eintraege.length}
      <p class="tf-hinweis">{t("telefon.fehler")}</p>
    {:else if !liste.eintraege.length}
      <p class="tf-hinweis">{filter.nurFavoriten && chips.length === 1 ? t("telefon.keineFavoriten") : t("telefon.keineTreffer")}</p>
      {#if chips.length}<button class="knopf" type="button" onclick={() => aendern(zurueckgesetzt)}>{t("radio.alleZuruecksetzen")}</button>{/if}
    {:else}
      {#each liste.eintraege as e (e.uuid)}
        {@const spielt = spielend === e.uuid}
        <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
        <div class="tf-sender" class:spielt class:rh-ausgeblendet={einzelnAusgeblendet(e)} onclick={() => void bedienung.spielen(e)}>
          <Logo uuid={e.uuid} name={e.name} logo={e.logo} />
          <div><b title={e.name}>{e.name}</b>
            <div class="tf-meta">{#if e.land}<span class="rh-kennung">{e.land}</span>{/if}<Guete stufe={e.qualitaet} /><span>{format(e)}</span>
              {#if e.varianten > 1}<button class="t-var" type="button" aria-expanded={offeneVarianten === e.uuid} aria-pressed={offeneVarianten === e.uuid}
                onclick={(ev) => { ev.stopPropagation(); offeneVarianten = offeneVarianten === e.uuid ? null : e.uuid; }}><i class="fa-solid fa-layer-group"></i>{t("radio.variantenZahl", { n: e.varianten })}<i class="fa-solid fa-chevron-{offeneVarianten === e.uuid ? 'up' : 'down'}"></i></button>{/if}</div>
            {#if spielt}<div class="t-titel"><i class="fa-solid fa-volume-high"></i>{appState.streamTitle || t("radio.spielt")}</div>{/if}
          </div>
          <span class="tf-aktionen">
            {#if spielt && !fern.aktiv && mitlesetaste.kann}
              <button class="rund" class:liest={mitlesen.laeuftFuer(e.uuid)} type="button" aria-pressed={mitlesen.laeuftFuer(e.uuid)} aria-label={t("radio.mitlesen.titel")} title={t("radio.mitlesen.hilfe")}
                      onclick={(ev) => { ev.stopPropagation(); mitlesenOeffnen(e); }}><i class="fa-solid fa-closed-captioning"></i></button>
            {/if}
            <!-- Das durchgestrichene Auge blendet den Sender sofort aus (Rückgängig im Band); blieb er als Favorit sichtbar, blendet das Auge ihn wieder ein -->
            {#if einzelnAusgeblendet(e)}
              <button class="rund" type="button" aria-label={t("radio.einblendenVon", { name: e.name })} title={t("radio.einblendenHilfe")}
                      onclick={(ev) => { ev.stopPropagation(); void bedienung.einblenden(e); }}><i class="fa-solid fa-eye"></i></button>
            {:else}
              <button class="rund" type="button" aria-label={t("radio.ausblendenVon", { name: e.name })} title={t("radio.ausblendenHilfe")}
                      onclick={(ev) => { ev.stopPropagation(); void bedienung.ausblenden(e); }}><i class="fa-solid fa-eye-slash"></i></button>
            {/if}
            <button class="rund" class:favorit={e.favorit} type="button" aria-pressed={e.favorit} aria-label={e.favorit ? t("telefon.favoritAus") : t("telefon.favoritAn")}
                    title={e.favorit ? t("telefon.favoritAus") : t("telefon.favoritAn")} onclick={(ev) => { ev.stopPropagation(); void bedienung.favorit(e); }}>
              <i class="fa-{e.favorit ? 'solid' : 'regular'} fa-star"></i></button>
          </span>
        </div>
        {#if offeneVarianten === e.uuid}
          <div class="tf-varianten"><Varianten eintrag={e} spielt={spielend} onspielen={(v) => void bedienung.spielen(v, e)} /></div>
        {/if}
      {/each}
      <Nachladen geladen={liste.eintraege.length} gesamt={liste.gesamt} laedt={liste.laedtMehr} fehler={liste.fehler} onmehr={() => void liste.mehr()} einheit={t("radio.geladen")} />
    {/if}
  </div>
  {/if}
</div>

{#if blatt}
  <button class="t-schleier" type="button" aria-label={t("radio.filterSchliessen")} onclick={() => (blatt = false)}></button>
  <div class="t-blatt" role="dialog" aria-label={t("radio.filter")}>
    <div class="t-blatt-kopf"><h2>{t("radio.filter")}</h2>
      <button class="knopf still" type="button" disabled={!chips.length} onclick={() => aendern(zurueckgesetzt)}>{t("radio.telefon.zuruecksetzen")}</button>
      <button class="rund" type="button" aria-label={t("radio.schliessen")} onclick={() => (blatt = false)}><i class="fa-solid fa-xmark"></i></button></div>
    <div class="t-blatt-rollt">
      <Schnellwahl {filter} onaendern={aendern} />
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.laender")}</h3></div>{@render chipwahl("laender", liste.facetten?.laender ?? [])}</section>
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.genres")}</h3></div>{@render chipwahl("genres", liste.facetten?.genres ?? [])}</section>
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.qualitaetTitel")}</h3><span class="rh-still">{t("radio.gemessen")}</span></div>{@render chipwahl("qualitaet", liste.facetten?.qualitaet ?? [])}</section>
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.codecUndBitrate")}</h3></div>{@render chipwahl("codecs", liste.facetten?.codecs ?? [])}
        <BitrateWahl {filter} onaendern={aendern} /></section>
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.eigeneBewertung")}</h3></div>
        {#if liste.facetten?.bewertungen.length}{@render chipwahl("bewertungen", liste.facetten.bewertungen)}{:else}<p class="rh-leer-facette">{t("radio.keineBewertungenTelefon")}</p>{/if}</section>
      <section class="rh-gruppe"><div class="rh-gruppe-kopf"><h3>{t("radio.eigeneKategorien")}</h3></div>
        {#if liste.facetten?.kategorien.length}{@render chipwahl("kategorien", liste.facetten.kategorien)}{:else}<p class="rh-leer-facette">{t("radio.keineKategorien")}</p>{/if}</section>
    </div>
    <div class="t-blatt-fuss"><button class="knopf primaer" type="button" onclick={() => (blatt = false)}><i class="fa-solid fa-check"></i>
      {t("radio.telefon.zeigen", { n: liste.gesamt === null ? "-" : zahl(liste.gesamt) })}</button></div>
  </div>
{/if}
