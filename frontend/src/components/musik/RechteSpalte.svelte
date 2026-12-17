<script lang="ts">
  // Rechte Spalte der Sammlung (RAD-182): Listen zum Hineinziehen oder der mitlaufende Liedtext; die Wahl bleibt gespeichert.
  import { t } from "../../lib/i18n.svelte.js";
  import ListenLeiste from "./ListenLeiste.svelte";
  import LiedtextAnsicht from "./LiedtextAnsicht.svelte";

  const SCHLUESSEL = "radiohub_musik_rechts";
  type Inhalt = "listen" | "liedtext";
  let inhalt = $state<Inhalt>(localStorage.getItem(SCHLUESSEL) === "liedtext" ? "liedtext" : "listen");
  function waehlen(neu: Inhalt) {
    inhalt = neu;
    localStorage.setItem(SCHLUESSEL, neu);
  }
</script>

<div class="mu-rechts">
  <div class="segment mu-rechts-wahl" role="group">
    <button type="button" class:aktiv={inhalt === "listen"} aria-pressed={inhalt === "listen"} onclick={() => waehlen("listen")}>
      <i class="fa-solid fa-list-ul"></i>{t("musik.listen")}</button>
    <button type="button" class:aktiv={inhalt === "liedtext"} aria-pressed={inhalt === "liedtext"} onclick={() => waehlen("liedtext")}>
      <i class="fa-solid fa-microphone-lines"></i>{t("musik.liedtext")}</button>
  </div>
  {#if inhalt === "listen"}<ListenLeiste />{:else}<LiedtextAnsicht />{/if}
</div>
