<script lang="ts">
  // Cover aus dem Netz für ein Abo (RAD-181, Entwurf RAD-181/01): sucht nach dem Titel des Abos (änderbar); ein Klick
  // übernimmt das Bild als eigenes Cover des Abos. Die Wahl selbst ist der gemeinsame Baustein BildSuche.
  import { t } from "../../lib/i18n.svelte.js";
  import { aboliste, podcastquelle, type Abo } from "../../lib/podcasts";
  import BildSuche from "../bausteine/BildSuche.svelte";

  let { abo, onzu, onfertig }: { abo: Abo; onzu: () => void; onfertig: (text: string) => void } = $props();
  const k = "podcastAnsicht.hoerspiel.";
</script>

<BildSuche anfang={abo.titel} {onzu}
  texte={{ kopf: t(`${k}coverSuchen`), feld: t(`${k}coverSuche`), laedt: t(`${k}coverLaedt`), keine: t(`${k}coverKeine`) }}
  suchen={(suche) => podcastquelle.coverVorschlaege(abo.id, suche)}
  uebernehmen={async (v) => { await aboliste.coverUebernehmen(abo.id, v.bild); onfertig(t(`${k}coverUebernommen`)); }} />
