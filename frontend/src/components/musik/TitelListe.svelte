<script lang="ts">
  // Titel als Liste (Suche, Listen): Cover, Titel mit Künstler, Güte, Länge und die Tasten der Zeile. Lange Listen ("nie
  // gehört" mit der ganzen Sammlung) zeigen erst STUECK Zeilen und legen beim Rollen ans Ende das nächste Stück nach.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { zeit, type Titel } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import Guete from "./Guete.svelte";
  import TitelTasten from "./TitelTasten.svelte";

  /** onentfernen: in einer eigenen Liste den Titel an Stelle i herausnehmen */
  let { titel, onentfernen }: { titel: Titel[]; onentfernen?: (stelle: number) => void } = $props();
  const laeuft = $derived(laufenderTitel());

  const STUECK = 200;
  let gezeigt = $state(STUECK);
  $effect(() => { void titel; gezeigt = STUECK; });
  const sichtbar = $derived(titel.length > gezeigt ? titel.slice(0, gezeigt) : titel);

  /** am Ende der gezeigten Zeilen: kommt es ins Bild, folgt das nächste Stück */
  function nachlegen(el: HTMLElement) {
    const beobachter = new IntersectionObserver((e) => { if (e[0]?.isIntersecting) gezeigt += STUECK; }, { rootMargin: "600px" });
    beobachter.observe(el);
    return { destroy: () => beobachter.disconnect() };
  }
</script>

{#each sichtbar as x, i (`${x.id}-${i}`)}
  <div class="mu-zeile" class:spielt={laeuft === x.id} class:wird-gezogen={musik.gezogen?.id === x.id} use:titelZiehen={x} style="grid-template-columns: 22px 40px minmax(0, 1fr) 100px 44px auto">
    <span class="nr">{i + 1}</span><span class="mu-cover"><Cover albumId={x.album_id} gross /></span>
    <span class="titel"><b>{x.titel}</b><small><button type="button" class="mu-chip link mu-kopf-zurueck" style="padding:0;background:none"
      onclick={() => actions.navigateTo(`/musik/kuenstler/${x.kuenstler_id}`)}>{x.kuenstler}</button>{#if x.gaeste} {t("musik.mitGaesten", { namen: x.gaeste })}{/if}</small></span>
    <Guete beste={x.beste} /><span class="laenge">{zeit(x.dauer_s)}</span>
    <TitelTasten titel={x} onspielen={() => spielen(titel, x)} onentfernen={onentfernen && (() => onentfernen(i))} />
  </div>
{/each}
{#if titel.length > gezeigt}<div class="mu-hinweis" use:nachlegen>{t("musik.titelZahl", { n: titel.length - gezeigt })}</div>{/if}
