<script lang="ts">
  // Linke Leiste der Sammlung (RAD-182, Entwurf 01): Künstler oder Alben von A bis Z (zuletzt gehört ist eine magische Liste)
  import { amEnde, Nachladen } from "../../lib/musik/nachladen.svelte";
  import { albumZiehen } from "../../lib/musik/ziehen";
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { musikquelle, type Album, type Kuenstler, type Ordnung } from "../../lib/musik/quelle";
  import { musik } from "../../lib/musik/zustand.svelte";
  import Cover from "./Cover.svelte";
  import KuenstlerBild from "./KuenstlerBild.svelte";

  let { gewaehlt = null, suche = "" }: { gewaehlt?: string | null; suche?: string } = $props();
  let art = $state<"kuenstler" | "alben">("kuenstler");

  // zweite feste Zeile (Nutzer 18.12.2026): Ordnung je Art, gespeichert; der Würfel mischt bei jedem Druck neu
  const ORDNUNGEN: { id: Ordnung; symbol: string; text: string }[] = [
    { id: "name", symbol: "arrow-down-a-z", text: "musik.ordnungName" },
    { id: "titel", symbol: "arrow-down-wide-short", text: "musik.ordnungTitel" },
    { id: "gehoert", symbol: "fire", text: "musik.ordnungGehoert" },
    { id: "zuletzt", symbol: "clock-rotate-left", text: "musik.ordnungZuletzt" },
    { id: "neu", symbol: "seedling", text: "musik.ordnungNeu" },
    { id: "jahr", symbol: "calendar", text: "musik.ordnungJahr" },
  ];
  const SCHLUESSEL = "radiohub_musik_ordnung_";
  const gemerkt = (a: string): Ordnung => (localStorage.getItem(SCHLUESSEL + a) as Ordnung | null) ?? "name";
  let ordnung = $state<{ kuenstler: Ordnung; alben: Ordnung }>({ kuenstler: gemerkt("kuenstler"), alben: gemerkt("alben") });
  // Startwert der Zufallsordnung: jeder Druck auf den Würfel mischt neu, das Nachladen setzt dieselbe Folge fort
  const neueSaat = () => Math.floor(Math.random() * 2 ** 31);
  let saat = $state(neueSaat());
  function ordnen(o: Ordnung) {
    ordnung[art] = o;
    localStorage.setItem(SCHLUESSEL + art, o);
    if (o === "zufall") saat = neueSaat();
  }

  // seitenweise vom Server (Nutzer 18.12.2026: "die liste sollte eher dynamisch nachladen"); der Kopf zählt die ganze Liste
  let suchwort = "";
  const kuenstler = new Nachladen<Kuenstler>((ab, n) => musikquelle.kuenstler(suchwort, n, ordnung.kuenstler, ab, saat),
                                             () => musikquelle.kuenstlerZahl(suchwort));
  const alben = new Nachladen<Album>((ab, n) => musikquelle.alben(suchwort, n, ordnung.alben, ab, saat),
                                     () => musikquelle.albenZahl(suchwort));
  const liste = $derived(art === "kuenstler" ? kuenstler : alben);

  // nur das Tippen wartet kurz auf die nächste Taste; Ordnung, Würfel und Wechsel laden sofort (Nutzer 18.12.2026: träge)
  let letzteSuche: string | null = null;
  $effect(() => {
    void musik.fassung;
    void saat;
    const s = suche, l = liste;
    void ordnung[art];
    const warten = letzteSuche !== null && s !== letzteSuche ? 200 : 0;
    letzteSuche = s;
    const uhr = setTimeout(() => { suchwort = s; l.neu(); }, warten);
    return () => clearTimeout(uhr);
  });
</script>

<aside class="rh-filter rh-podcast-leiste" aria-label={t("musik.leiste")}>
  <div class="rh-filter-oben rh-folgen-wahl mu-leiste-oben"><div class="segment" role="group">
    <button type="button" class:aktiv={art === "kuenstler"} aria-pressed={art === "kuenstler"} onclick={() => (art = "kuenstler")}>{t("musik.kuenstler")}</button>
    <button type="button" class:aktiv={art === "alben"} aria-pressed={art === "alben"} onclick={() => (art = "alben")}>{t("musik.alben")}</button>
  </div>
    <div class="segment mu-ordnung" role="group" aria-label={t("musik.ordnung")}>
      {#each ORDNUNGEN as o (o.id)}
        <button type="button" class:aktiv={ordnung[art] === o.id} aria-pressed={ordnung[art] === o.id} title={t(o.text)} aria-label={t(o.text)}
          onclick={() => ordnen(o.id)}><i class="fa-solid fa-{o.symbol}"></i></button>
      {/each}
      <button type="button" class:aktiv={ordnung[art] === "zufall"} aria-pressed={ordnung[art] === "zufall"} title={t("musik.ordnungZufall")}
        aria-label={t("musik.ordnungZufall")} onclick={() => ordnen("zufall")}><i class="fa-solid fa-dice"></i></button>
    </div>
  </div>
  <!-- Kopf außerhalb des Rollbereichs: er bleibt stehen, nur die Liste rollt (Nutzer 18.12.2026) -->
  <div class="rh-gruppe-kopf mu-leistenkopf"><h3>{t(art === "kuenstler" ? "musik.kuenstler" : "musik.alben")}</h3>
    <span style="color:var(--text-3)">{liste.gesamt?.toLocaleString() ?? ""}</span></div>
  <div class="rh-filter-rollt">
    <section class="rh-gruppe mu-leistenliste">
      <div class="rh-facetten rh-abos">
        {#if art === "kuenstler"}
          {#each kuenstler.eintraege as k (k.id)}
            <div role="button" tabindex="0" class="rh-facette rh-abo" class:aktiv={k.id === gewaehlt} aria-pressed={k.id === gewaehlt}
                 onclick={() => actions.navigateTo(`/musik/kuenstler/${k.id}`)} onkeydown={(e) => e.key === "Enter" && actions.navigateTo(`/musik/kuenstler/${k.id}`)}>
              <span class="rh-logo-bild klein mit-bild"><KuenstlerBild kuenstler={k} /></span>
              <span class="rh-abo-name">{k.name}</span><span class="rh-abo-ende"><span class="rh-zahl">{k.titelzahl}</span></span></div>
          {/each}
        {:else}
          {#each alben.eintraege as a (a.id)}
            <div role="button" tabindex="0" class="rh-facette rh-abo" class:aktiv={a.id === gewaehlt} aria-pressed={a.id === gewaehlt} use:albumZiehen={a}
                 onclick={() => actions.navigateTo(`/musik/album/${a.id}`)} onkeydown={(e) => e.key === "Enter" && actions.navigateTo(`/musik/album/${a.id}`)}>
              <span class="rh-logo-bild klein mit-bild"><Cover albumId={a.id} bild={a.bild} /></span>
              <span class="rh-abo-name">{a.titel}<small style="display:block;color:var(--text-3)">{a.kuenstler ?? t("musik.sampler")}</small></span>
              <span class="rh-abo-ende"><span class="rh-zahl">{a.titelzahl}</span></span></div>
          {/each}
        {/if}
        <!-- Ende der Liste: in Sicht lädt die nächste Seite; neu gesetzt je Seite, damit ein kurzer Rest weiterlädt -->
        {#key liste.eintraege.length}<div aria-hidden="true" use:amEnde={() => liste.mehr()}></div>{/key}
      </div></section>
  </div>
</aside>
