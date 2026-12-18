<script lang="ts">
  // Einstellungen > Radio > Kategorien (RAD-11, neues Aussehen): eigene Sammlungen von Sendern anlegen, umbenennen und
  // löschen. Löschen per 1 Sekunde Halten, die Erklärung nennt, wie viele Zuordnungen mitgehen; die Sender selbst bleiben.
  import HaltenTaste from "../bausteine/HaltenTaste.svelte";
  import { api } from "../../lib/api.js";
  import { t } from "../../lib/i18n.svelte.js";
  import { actions } from "../../lib/store.svelte.js";
  import Karte from "./Karte.svelte";
  import NeuZeile from "./NeuZeile.svelte";

  interface Kategorie { id: number; name: string; station_count?: number }

  let liste = $state<Kategorie[]>([]);
  let bearbeitet = $state<number | null>(null);
  let neuerName = $state("");

  async function laden() {
    try {
      const r = await api.getCategories("radio");
      liste = Array.isArray(r) ? r : r?.categories ?? [];
    } catch (f) {
      actions.showToast((f as Error).message, "error");
    }
  }
  $effect(() => { void laden(); });

  async function anlegen(name: string) {
    await api.createCategory(name, liste.length, "radio");
    await laden();
  }

  async function umbenennen(k: Kategorie) {
    const name = neuerName.trim();
    bearbeitet = null;
    if (!name || name === k.name) return;
    await api.updateCategory(k.id, { name });
    await laden();
  }

  async function loeschen(k: Kategorie) {
    await api.deleteCategory(k.id);
    actions.showToast(t("einstellungen.kategorien.geloescht", { name: k.name }), "success");
    await laden();
  }

  function fokus(el: HTMLInputElement) { el.focus(); el.select(); }
</script>

<Karte titel={t("einstellungen.kategorien.titel")} symbol="fa-folder" still={t("einstellungen.kategorien.hilfe")}>
  <div class="rh-regeln rh-feste" style="--aktion: calc(var(--gross) * 8.5); --weg: calc(var(--gross) * 7)">
    {#each liste as k (k.id)}
      {@const n = k.station_count ?? 0}
      <div class="rh-regel">
        <span class="rh-regel-art"><i class="fa-solid fa-folder"></i></span>
        <span class="rh-regel-text">
          {#if bearbeitet === k.id}
            <span class="rh-ordner-eingabe"><input type="text" bind:value={neuerName} maxlength="80" aria-label={t("einstellungen.kategorien.umbenennen")} use:fokus
                   onkeydown={(e) => { if (e.key === "Enter") void umbenennen(k); if (e.key === "Escape") bearbeitet = null; }} onblur={() => void umbenennen(k)} /></span>
          {:else}<b>{k.name}</b>{/if}
          <span>{n ? `${n} ${t("einstellungen.kategorien.sender")}` : t("einstellungen.kategorien.leer")}</span></span>
        <span class="rh-regel-zahl"><b>{n}</b>{t("einstellungen.kategorien.sender")}</span>
        <button class="knopf rh-regel-aktion" type="button" onclick={() => { neuerName = k.name; bearbeitet = k.id; }}><i class="fa-solid fa-pen"></i>{t("einstellungen.kategorien.umbenennen")}</button>
        <HaltenTaste klasse="knopf rh-regel-weg" onausgeloest={() => loeschen(k)}
                     titel={`${t("common.halten", { was: t("einstellungen.kategorien.loeschen") })}\n${n ? t("einstellungen.kategorien.loeschenFrage", { name: k.name, n }) : t("einstellungen.kategorien.loeschenLeer", { name: k.name })}`}><i class="fa-solid fa-trash-can rh-loeschen"></i>{t("einstellungen.kategorien.loeschen")}</HaltenTaste>
      </div>
    {/each}
  </div>
  <NeuZeile platzhalter={t("einstellungen.kategorien.neu")} knopf={t("einstellungen.kategorien.anlegen")} symbol="fa-folder-plus" onanlegen={anlegen} />
</Karte>
