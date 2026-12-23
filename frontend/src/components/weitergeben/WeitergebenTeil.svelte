<script lang="ts">
  // Einstellungen > Allgemein > Teilen (RAD-206, nur Webversion): QR-Code der Seite zum Abscannen, dazu Teilen und Link kopieren
  import { t } from "../../lib/i18n.svelte.js";
  import { linkKopieren, SEITE, SEITE_KURZ, seiteTeilen } from "../../lib/weitergeben";
  import Karte from "../einstellungen/Karte.svelte";
  import QrBild from "./QrBild.svelte";
  import { melden } from "./melden";
</script>

<Karte titel={t("teilen.radiohub")} symbol="fa-qrcode">
  <div class="rh-weitergeben">
    <QrBild text={SEITE} name="QR-Code {SEITE_KURZ}" />
    <b>{SEITE_KURZ}</b>
    <div class="rh-weitergeben-tasten">
      <button class="knopf" type="button" onclick={() => melden(seiteTeilen())}><i class="fa-solid fa-share-nodes"></i>{t("teilen.taste")}</button>
      <button class="knopf" type="button" onclick={() => melden(linkKopieren())}><i class="fa-solid fa-copy"></i>{t("teilen.kopieren")}</button>
    </div>
  </div>
</Karte>
