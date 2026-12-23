// Rückmeldung zum Weitergeben (RAD-206): nur, was man sonst nicht sähe; das Teilen des Geräts meldet sich selbst.
import { actions } from "../../lib/store.svelte.js";
import { t } from "../../lib/i18n.svelte.js";
import type { Ergebnis } from "../../lib/weitergeben";

export async function melden(arbeit: Promise<Ergebnis>): Promise<void> {
  const e = await arbeit;
  if (e === "kopiert") actions.showToast(t("teilen.kopiertMeldung"), "success");
  else if (e === "fehler") actions.showToast(t("teilen.kopierenFehler"), "error");
}
