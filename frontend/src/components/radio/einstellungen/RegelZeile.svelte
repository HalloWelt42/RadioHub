<script lang="ts">
  // Eine Ausschlussregel (Entwurf regeln.html): Leuchte an oder aus, Art, Titel und Erklärung, betroffene Sender und davon
  // Favoriten, Schalter, Entfernen. Entfernen geht durch 1 Sekunde Halten; die Folgenvorschau (so viele Sender werden
  // wieder sichtbar, Beispiele) lädt die Taste beim Darüberfahren in ihre Erklärung (Vorgabe 9).
  import HaltenTaste from "../../bausteine/HaltenTaste.svelte";
  import Schalter from "../../bausteine/Schalter.svelte";
  import { t } from "../../../lib/i18n.svelte.js";
  import { actions } from "../../../lib/store.svelte.js";
  import { senderquelle } from "../../../lib/radio";
  import { REGEL_SYMBOL, zahl } from "../../../lib/radio/anzeige";
  import type { Regel, RegelFolgen } from "../../../lib/radio/typen";

  let { regel, neu = false, onschalten, onentfernt }: {
    regel: Regel;
    neu?: boolean;
    onschalten: (r: Regel) => void;
    onentfernt: (r: Regel, wiederSichtbar: number) => void;
  } = $props();

  let fehler = $state("");

  async function entfernen() {
    fehler = "";
    try {
      const a = await senderquelle.entfernen(regel.id);
      onentfernt(regel, a.wieder_sichtbar);
    } catch (f) {
      fehler = (f as Error).message;
    }
  }

  const hinweis = (folgen: RegelFolgen) =>
    (regel.an ? t("radio.einst.folgenSichtbar", { n: zahl(folgen.wieder_sichtbar) }) : t("radio.einst.folgenAus"))
      + (folgen.beispiele.length ? ` ${t("radio.einst.etwa", { namen: folgen.beispiele.slice(0, 3).map((b) => b.name.trim()).join(", ") })}` : "")
      + ` ${t("radio.einst.folgenNeue")}`;
</script>

<div class="rh-regel" class:aus={!regel.an} class:neu>
  <span class="rh-regel-art" title={t(`radio.einst.art.${regel.art}`)}><i class="fa-solid {REGEL_SYMBOL[regel.art]}"></i></span>
  <span class="rh-regel-text"><b>{regel.titel}</b><span>{t(`radio.einst.art.${regel.art}`)}: {regel.erklaerung}{#if neu}{` · ${t("radio.einst.geradeAngelegt")}`}{/if}</span></span>
  <span class="rh-regel-zahl"><b>{zahl(regel.betroffen)}</b>{t("radio.einst.senderFavoriten", { n: zahl(regel.favoriten) })}</span>
  <Schalter an={regel.an} text={regel.an ? t("einstellungen.an") : t("einstellungen.aus")}
            hilfe={regel.an ? t("radio.einst.ausschaltenHilfe", { n: zahl(regel.nur_diese) }) : t("radio.einst.einschalten")}
            onwechsel={() => onschalten(regel)} />
  {#if regel.art === "einzeln"}
    <!-- einzeln ausgeblendete Sender sind keine Regel zum Entfernen: freigegeben wird je Sender (RAD-28) -->
    <a class="knopf" href="/einstellungen/radio/ausgeblendet" title={t("radio.einst.einzelnHilfe")}
       onclick={(e) => { e.preventDefault(); actions.navigateTo("/einstellungen/radio/ausgeblendet"); }}><i class="fa-solid fa-eye"></i>{t("radio.einst.einzelnFreigeben")}</a>
  {:else}
    <HaltenTaste klasse="knopf rh-regel-weg" onausgeloest={entfernen} titel={t("common.halten", { was: t("radio.entfernen") })}
                 vorschau={async () => hinweis(await senderquelle.folgen(regel.id))}><i class="fa-solid fa-trash-can rh-loeschen"></i>{t("radio.entfernen")}</HaltenTaste>
  {/if}
  {#if fehler}<p class="rh-still">{fehler}</p>{/if}
</div>
