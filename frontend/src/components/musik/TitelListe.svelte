<script lang="ts">
  // Titel als Liste (Suche, Listen): Cover, Titel mit Künstler, Güte, Länge und die Tasten der Zeile. Lange Listen ("nie
  // gehört" mit der ganzen Sammlung) zeigen erst STUECK Zeilen und legen beim Rollen ans Ende das nächste Stück nach.
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import type { Titel } from "../../lib/musik/quelle";
  import { spielen } from "../../lib/musik/spielen.svelte";
  import TitelZeile from "./TitelZeile.svelte";
  import TitelKopfzeile from "./TitelKopfzeile.svelte";

  /** onentfernen: in einer eigenen Liste den Titel an Stelle i herausnehmen */
  let { titel, onentfernen }: { titel: Titel[]; onentfernen?: (stelle: number) => void } = $props();
  const spalten = $derived({ nr: true, cover: true, guete: true, laenge: true, tasten: onentfernen ? 4 : 3 } as const);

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

{#if titel.length}<TitelKopfzeile {spalten} />{/if}
{#each sichtbar as x, i (`${x.id}-${i}`)}
  <TitelZeile titel={x} {spalten} nr={i + 1} onspielen={() => spielen(titel, x)} onentfernen={onentfernen && (() => onentfernen(i))}>
    {#snippet unterzeile()}<button type="button" class="mu-chip link mu-kopf-zurueck" style="padding:0;background:none"
      onclick={() => actions.navigateTo(`/musik/kuenstler/${x.kuenstler_id}`)}>{x.kuenstler}</button>{#if x.gaeste} {t("musik.mitGaesten", { namen: x.gaeste })}{/if}{/snippet}
  </TitelZeile>
{/each}
{#if titel.length > gezeigt}<div class="mu-hinweis" use:nachlegen>{t("musik.titelZahl", { n: titel.length - gezeigt })}</div>{/if}
