<script lang="ts">
  // Zeile eines Titels am Telefon (Entwurf 02, Nummer 9): Cover, Titel, darunter Künstler, Länge und Güte; ein Tipp
  // spielt, "Mehr" öffnet das Blatt des Titels.
  import { t } from "../../../lib/i18n.svelte.js";
  import { zeit, type Titel } from "../../../lib/musik/quelle";
  import Cover from "../../musik/Cover.svelte";
  import Guete from "../../musik/Guete.svelte";

  let { titel: x, spielt, mitKuenstler = true, onspielen, onmehr }: {
    titel: Titel; spielt: boolean; mitKuenstler?: boolean; onspielen: () => void; onmehr: () => void;
  } = $props();
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="tf-sender mt-zeile" class:spielt onclick={onspielen}>
  <span class="rh-logo-bild mit-bild mu-cover"><Cover albumId={x.album_id} /></span>
  <div>
    <b>{#if spielt}<i class="fa-solid fa-volume-high mt-spielt"></i> {/if}{x.titel}</b>
    <div class="tf-meta">{#if mitKuenstler}<span>{x.kuenstler}{#if x.gaeste} {t("musik.mitGaesten", { namen: x.gaeste })}{/if}</span>{/if}<span>{zeit(x.dauer_s)}</span><Guete beste={x.beste} />
      {#if x.favorit}<i class="fa-solid fa-heart mt-favorit" title={t("musik.favorit")}></i>{/if}</div>
  </div>
  <span class="tf-aktionen">
    <button class="rund" type="button" aria-label={t("musik.mehr")} title={t("musik.mehr")}
            onclick={(e) => { e.stopPropagation(); onmehr(); }}><i class="fa-solid fa-ellipsis"></i></button>
  </span>
</div>
