<script lang="ts">
  // Karte zum Weitergeben einer Seite (RAD-206, RAD-207): QR-Code zum Abscannen, Adresse, Teilen und Link kopieren. Das
  // Ergebnis steht kurz an der Kopiertaste, so braucht die Karte keine Meldung der App; die Silvesterseite nutzt sie auch.
  import { t } from "../../lib/i18n.svelte.js";
  import { kurz, linkKopieren, seiteTeilen, type Ergebnis, type Seite } from "../../lib/weitergeben";
  import Karte from "../einstellungen/Karte.svelte";
  import QrBild from "./QrBild.svelte";

  let { seite }: { seite: Seite } = $props();

  const ZEIGEN_MS = 2500;
  const ANZEIGE = {
    frei: { symbol: "fa-copy", text: "teilen.kopieren" },
    kopiert: { symbol: "fa-check", text: "teilen.kopiert" },
    fehler: { symbol: "fa-xmark", text: "teilen.kopierenFehler" },
  } as const;
  let stand = $state<keyof typeof ANZEIGE>("frei");
  let uhr: ReturnType<typeof setTimeout> | undefined;
  $effect(() => () => clearTimeout(uhr));

  async function los(arbeit: Promise<Ergebnis>) {
    const e = await arbeit;
    if (e !== "kopiert" && e !== "fehler") return;
    stand = e;
    clearTimeout(uhr);
    uhr = setTimeout(() => (stand = "frei"), ZEIGEN_MS);
  }
</script>

<Karte titel={t("teilen.seite", { name: seite.name })} symbol="fa-qrcode">
  <div class="rh-weitergeben">
    <QrBild text={seite.adresse} name="QR-Code {kurz(seite)}" />
    <b>{kurz(seite)}</b>
    <div class="rh-weitergeben-tasten">
      <button class="knopf" type="button" onclick={() => los(seiteTeilen(seite))}><i class="fa-solid fa-share-nodes"></i>{t("teilen.taste")}</button>
      <button class="knopf" type="button" aria-live="polite" onclick={() => los(linkKopieren(seite))}><i class="fa-solid {ANZEIGE[stand].symbol}"></i>{t(ANZEIGE[stand].text)}</button>
    </div>
  </div>
</Karte>
