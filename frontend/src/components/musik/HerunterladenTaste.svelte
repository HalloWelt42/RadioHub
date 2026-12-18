<script lang="ts">
  // Taste zum Herunterladen eines Albums oder einer Liste (RAD-182): öffnet die Wahl; läuft ein Export, dreht sich das Symbol.
  import RundTaste from "./RundTaste.svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import type { ExportQuelle } from "../../lib/musik/quelle";
  import { herunterladen } from "../../lib/musik/herunterladen.svelte";
  import { musik } from "../../lib/musik/zustand.svelte";

  let { quelle, id, gesperrt = false }: { quelle: ExportQuelle; id: string; gesperrt?: boolean } = $props();
  const laeuft = $derived(herunterladen.laeuft(quelle, id));
</script>

<RundTaste symbol={laeuft ? "spinner fa-spin" : "download"} an={laeuft} text={t("musik.herunterladen")} {gesperrt}
  onclick={(e) => (musik.herunterladen = { quelle, id, anker: (e.currentTarget as HTMLElement).getBoundingClientRect() })} />
