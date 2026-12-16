<script lang="ts">
  // Zusatzmaterial einer Folge im aufgeklappten Teil (RAD-181): lädt beim Aufklappen, Kacheln und Großansicht
  import { t } from "../../lib/i18n.svelte.js";
  import { podcastquelle, type Folge, type Zusatzstueck } from "../../lib/podcasts";
  import MaterialKacheln from "./MaterialKacheln.svelte";
  import Materialansicht from "./Materialansicht.svelte";

  let { folge }: { folge: Folge } = $props();

  let stuecke = $state<Zusatzstueck[]>([]);
  let gross = $state<Zusatzstueck | null>(null);

  $effect(() => {
    const id = folge.id;
    void podcastquelle.zusatzmaterial("folge", id).then((s) => { if (folge.id === id) stuecke = s; }, () => (stuecke = []));
  });
</script>

{#if stuecke.length}
  <section class="rh-material" aria-label={t("podcastAnsicht.hoerspiel.zusatz")}>
    <h4><i class="fa-solid fa-paperclip"></i>{t("podcastAnsicht.hoerspiel.zusatz")}</h4>
    <MaterialKacheln {stuecke} onzeigen={(s) => (gross = s)} />
  </section>
{/if}
{#if gross}<Materialansicht {stuecke} start={gross} kopf={() => folge.titel} onzu={() => (gross = null)} />{/if}
