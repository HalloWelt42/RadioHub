<script lang="ts">
  // Tasten an einer Titelzeile (RAD-182, Nutzer 17.12.2026): Abspielen, bei genug Platz Als Nächstes und Favorit direkt,
  // in einer eigenen Liste das X zum Herausnehmen (der Titel bleibt in der Sammlung), dahinter das Menü mit Listen und Löschen.
  import { t } from "../../lib/i18n.svelte.js";
  import type { Titel } from "../../lib/musik/quelle";
  import { alsNaechstes, laufenderTitel } from "../../lib/musik/spielen.svelte";
  import { favoritUmschalten } from "../../lib/musik/titelaktionen";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { titel: x, onspielen, onentfernen }: { titel: Titel; onspielen: () => void; onentfernen?: () => void } = $props();
  const laeuft = $derived(laufenderTitel() === x.id);
</script>

<span class="mu-akt">
  <button type="button" class="rund" class:an={laeuft} title={t("musik.abspielen")} aria-label={t("musik.abspielen")} onclick={onspielen}><i class="fa-solid fa-{laeuft ? 'stop' : 'play'}"></i></button>
  <button type="button" class="rund mu-breit" title={t("musik.alsNaechstes")} aria-label={t("musik.alsNaechstes")} onclick={() => alsNaechstes(x)}><i class="fa-solid fa-forward"></i></button>
  <button type="button" class="rund mu-breit" class:an={x.favorit} aria-pressed={x.favorit} title={t(x.favorit ? "musik.favoritAus" : "musik.favoritAn")}
    aria-label={t(x.favorit ? "musik.favoritAus" : "musik.favoritAn")} onclick={() => void favoritUmschalten(x)}><i class="fa-{x.favorit ? 'solid' : 'regular'} fa-heart"></i></button>
  {#if onentfernen}
    <button type="button" class="rund" title={t("musik.ausListe")} aria-label={t("musik.ausListe")} onclick={onentfernen}><i class="fa-solid fa-xmark"></i></button>
  {/if}
  <button type="button" class="rund" title={t("musik.mehr")} aria-label={t("musik.mehr")} onclick={(e) => musik.menueOeffnen(x, e, !!onentfernen)}><i class="fa-solid fa-ellipsis"></i></button>
</span>
