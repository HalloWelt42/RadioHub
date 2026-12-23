<script lang="ts">
  // Einstellungen > Allgemein > Teilen (nur Webversion): RadioHub (RAD-206) und die Silvesterseite (RAD-207),
  // darunter die Fußzeile aller öffentlichen Seiten (HELF-571): Baustein des Appkerns, den der Ablauf für GitHub Pages dazulegt
  import { COUNTDOWN, RADIOHUB } from "../../lib/weitergeben";
  import Weitergabe from "./Weitergabe.svelte";
</script>

<div class="rh-weitergeben-karten">
  <Weitergabe seite={RADIOHUB} />
  <Weitergabe seite={COUNTDOWN} />
</div>
<seiten-fuss class="rh-seiten-fuss"></seiten-fuss>
