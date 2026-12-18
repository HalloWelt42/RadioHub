<script lang="ts">
  // Zusatzmaterial einer Sammlung (RAD-181, Entwurf RAD-181/02): nach Gruppen gegliedert, etwa je Folge ohne Ton;
  // Stücke ohne Gruppe stehen vorn unter "Zur Sammlung". Die Großansicht blättert durch alle Stücke.
  import { obersteEbene } from "../../lib/oberste-ebene";
  import { onMount } from "svelte";
  import { t } from "../../lib/i18n.svelte.js";
  import { podcastquelle, type Abo, type Zusatzstueck } from "../../lib/podcasts";
  import MaterialKacheln from "./MaterialKacheln.svelte";
  import Materialansicht from "./Materialansicht.svelte";

  let { abo, onzu }: { abo: Abo; onzu: () => void } = $props();

  let stuecke = $state<Zusatzstueck[] | null>(null);
  let fehler = $state("");
  let gross = $state<Zusatzstueck | null>(null);

  /** Gruppen in der Reihenfolge ihres ersten Stücks, die ohne Namen zuerst */
  const gruppen = $derived.by(() => {
    const nach = new Map<string, Zusatzstueck[]>();
    for (const s of [...(stuecke ?? [])].sort((a, b) => Number(!!a.gruppe) - Number(!!b.gruppe))) {
      nach.set(s.gruppe, [...(nach.get(s.gruppe) ?? []), s]);
    }
    return [...nach].map(([name, liste]) => ({ name, liste }));
  });
  const reihe = $derived(gruppen.flatMap((g) => g.liste));

  onMount(() => {
    podcastquelle.zusatzmaterial("abo", abo.id).then((s) => (stuecke = s), (f) => {
      fehler = f instanceof Error ? f.message : String(f);
      stuecke = [];
    });
  });
</script>

<svelte:window onkeydown={(e) => { if (e.key === "Escape" && !gross) onzu(); }} />

<div class="rh-geteilt-schleier" use:obersteEbene role="presentation" onpointerdown={(e) => { if (e.target === e.currentTarget) onzu(); }}>
  <div class="rh-geteilt rh-abomaterial" role="dialog" aria-modal="true" aria-label={t("podcastAnsicht.hoerspiel.zusatz")}>
    <p class="rh-geteilt-kopf"><i class="fa-solid fa-paperclip"></i>{abo.titel} · {t("podcastAnsicht.hoerspiel.zusatz")}
      <button class="knopf rh-geteilt-zu" type="button" aria-label={t("radio.schliessen")} title={t("radio.schliessen")} onclick={onzu}><i class="fa-solid fa-xmark"></i></button></p>
    <div class="rh-abomaterial-inhalt">
      {#if stuecke === null}<p class="rh-still">{t("podcastAnsicht.hoerspiel.zusatzLaedt")}</p>
      {:else if fehler}<p class="rh-fehler">{fehler}</p>{/if}
      {#each gruppen as g (g.name)}
        <section class="rh-material">
          <h4>{g.name || t("podcastAnsicht.hoerspiel.zusatzSammlung")}</h4>
          <MaterialKacheln stuecke={g.liste} onzeigen={(s) => (gross = s)} />
        </section>
      {/each}
    </div>
  </div>
</div>
{#if gross}<Materialansicht stuecke={reihe} start={gross} kopf={(s) => s.gruppe || abo.titel} onzu={() => (gross = null)} />{/if}
