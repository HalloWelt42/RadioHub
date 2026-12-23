<script lang="ts">
  // Einstellungen > Allgemein > Teilen (nur Webversion): RadioHub (RAD-206) und die Silvesterseite (RAD-207)
  import { COUNTDOWN, RADIOHUB } from "../../lib/weitergeben";
  import Weitergabe from "./Weitergabe.svelte";
</script>

<div class="rh-weitergeben-karten">
  <Weitergabe seite={RADIOHUB} />
  <Weitergabe seite={COUNTDOWN} />
</div>
