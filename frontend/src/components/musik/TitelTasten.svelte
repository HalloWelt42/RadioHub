<script lang="ts">
  // Tasten an einer Titelzeile (RAD-182, Nutzer 17.12.2026): Abspielen, Favorit,
  // in einer eigenen Liste das X zum Herausnehmen (der Titel bleibt in der Sammlung), dahinter das Menü mit Listen und Löschen.
  import RundTaste from "./RundTaste.svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import type { Titel } from "../../lib/musik/quelle";
  import { laufenderTitel } from "../../lib/musik/spielen.svelte";
  import { favoritUmschalten } from "../../lib/musik/titelaktionen";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { titel: x, onspielen, onentfernen }: { titel: Titel; onspielen: () => void; onentfernen?: () => void } = $props();
  const laeuft = $derived(laufenderTitel() === x.id);
</script>

<span class="mu-akt">
  <RundTaste symbol={`${laeuft ? 'stop' : 'play'}`} text={t("musik.abspielen")} an={laeuft} onclick={onspielen} />
  <RundTaste symbol="heart" art={x.favorit ? "solid" : "regular"} an={x.favorit} gedrueckt={x.favorit}
    text={t(x.favorit ? "musik.favoritAus" : "musik.favoritAn")} onclick={() => void favoritUmschalten(x)} />
  {#if onentfernen}
    <RundTaste symbol="xmark" text={t("musik.ausListe")} onclick={onentfernen} />
  {/if}
  <RundTaste symbol="ellipsis" text={t("musik.mehr")} onclick={(e) => musik.menueOeffnen(x, e)} />
</span>
