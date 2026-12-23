<script lang="ts">
  // Titel als Liste (Suche, Listen): Cover, Titel mit Künstler, Güte, Länge und die Tasten der Zeile. Lange Listen ("nie
  // gehört" mit der ganzen Sammlung) zeigen erst STUECK Zeilen und legen beim Rollen ans Ende das nächste Stück nach.
  import { untrack } from "svelte";
  import { actions, appState } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import type { Titel } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { ausschnittMit, springt } from "../../lib/musik/herkunft";
  import TitelZeile from "./TitelZeile.svelte";
  import TitelKopfzeile from "./TitelKopfzeile.svelte";

  /** onentfernen: in einer eigenen Liste den Titel an Stelle i herausnehmen */
  let { titel, onentfernen }: { titel: Titel[]; onentfernen?: (stelle: number) => void } = $props();
  const spalten = $derived({ nr: true, cover: true, guete: true, laenge: true, tasten: onentfernen ? 4 : 3 } as const);

  const STUECK = 200;
  let von = $state(0);
  let bis = $state(STUECK);
  const ab = $derived(von < titel.length ? von : 0);   // die Liste kann kürzer geworden sein
  // der Fokus sucht die laufende Zeile: liegt sie außerhalb, rückt der Ausschnitt dorthin (RAD-205)
  $effect(() => {
    if (!springt(appState.sourceJumpRequest)) return;
    const id = untrack(laufenderTitel);
    ({ von, bis } = ausschnittMit(titel.findIndex((x) => x.id === id), untrack(() => von), untrack(() => bis), STUECK));
  });
  const sichtbar = $derived(titel.length > STUECK ? titel.slice(ab, bis) : titel);

  /** am Ende der gezeigten Zeilen: kommt es ins Bild, folgt das nächste Stück */
  function nachlegen(el: HTMLElement) {
    const beobachter = new IntersectionObserver((e) => { if (e[0]?.isIntersecting) bis += STUECK; }, { rootMargin: "600px" });
    beobachter.observe(el);
    return { destroy: () => beobachter.disconnect() };
  }
</script>

{#if titel.length}<TitelKopfzeile {spalten} />{/if}
{#if ab}<button type="button" class="mu-chip link mu-davor" onclick={() => (von = Math.max(0, ab - STUECK))}><i class="fa-solid fa-chevron-up"></i>{t("musik.titelZahl", { n: ab })}</button>{/if}
{#each sichtbar as x, i (`${x.id}-${ab + i}`)}
  <TitelZeile titel={x} {spalten} nr={ab + i + 1} onspielen={() => spielen(titel, x)} onentfernen={onentfernen && (() => onentfernen(ab + i))}>
    {#snippet unterzeile()}<button type="button" class="mu-chip link mu-kopf-zurueck" style="padding:0;background:none"
      onclick={() => actions.navigateTo(`/musik/kuenstler/${x.kuenstler_id}`)}>{x.kuenstler}</button>{#if x.gaeste} {t("musik.mitGaesten", { namen: x.gaeste })}{/if}{/snippet}
  </TitelZeile>
{/each}
{#if titel.length > bis}<div class="mu-hinweis" use:nachlegen>{t("musik.titelZahl", { n: titel.length - bis })}</div>{/if}
