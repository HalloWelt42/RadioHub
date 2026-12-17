<script lang="ts">
  // Titel als Liste (Suche, Listen): Cover, Titel mit Künstler, Güte, Länge, Abspielen und Menü
  import { actions } from "../../lib/store.svelte.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { zeit, type Titel } from "../../lib/musik/quelle";
  import { laufenderTitel, spielen } from "../../lib/musik/spielen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";
  import { titelZiehen } from "../../lib/musik/ziehen";
  import Cover from "./Cover.svelte";
  import Guete from "./Guete.svelte";

  let { titel }: { titel: Titel[] } = $props();
  const laeuft = $derived(laufenderTitel());
</script>

{#each titel as x, i (x.id)}
  <div class="mu-zeile" class:spielt={laeuft === x.id} class:wird-gezogen={musik.gezogen?.id === x.id} use:titelZiehen={x} style="grid-template-columns: 22px 40px minmax(0, 1fr) 100px 44px auto">
    <span class="nr">{i + 1}</span><span class="mu-cover"><Cover albumId={x.album_id} /></span>
    <span class="titel"><b>{x.titel}</b><small><button type="button" class="mu-chip link mu-kopf-zurueck" style="padding:0;background:none"
      onclick={() => actions.navigateTo(`/musik/kuenstler/${x.kuenstler_id}`)}>{x.kuenstler}</button></small></span>
    <Guete beste={x.beste} /><span class="laenge">{zeit(x.dauer_s)}</span>
    <span class="mu-akt">
      <button type="button" class="rund" class:an={laeuft === x.id} title={t("musik.abspielen")} aria-label={t("musik.abspielen")} onclick={() => spielen(titel, x)}><i class="fa-solid fa-{laeuft === x.id ? 'stop' : 'play'}"></i></button>
      <button type="button" class="rund" title={t("musik.mehr")} aria-label={t("musik.mehr")} onclick={(e) => musik.menueOeffnen(x, e)}><i class="fa-solid fa-ellipsis"></i></button>
    </span>
  </div>
{/each}
