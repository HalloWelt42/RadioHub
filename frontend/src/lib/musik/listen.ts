// Darstellung der Listen (RAD-182): magische Listen füllen sich selbst (zuletzt gehört, meistgehört, Favoriten, Zufall),
// tragen ihren Namen aus den Texten und ein eigenes Symbol; eigene Listen ihren Namen und das Listensymbol.
import { t } from "../i18n.svelte.js";
import type { Liste, Magisch } from "./quelle";

const MAGISCH: Record<Magisch, { text: string; symbol: string }> = {
  zuletzt: { text: "musik.zuletztGehoert", symbol: "clock-rotate-left" },
  meist: { text: "musik.magischMeist", symbol: "fire" },
  favoriten: { text: "musik.magischFavoriten", symbol: "heart" },
  zufall: { text: "musik.zufall", symbol: "dice" },
  nie: { text: "musik.magischNie", symbol: "ear-deaf" },
};

export const listenName = (l: Liste): string => (l.magisch ? t(MAGISCH[l.magisch].text) : l.name);
export const listenSymbol = (l: Liste): string => (l.magisch ? MAGISCH[l.magisch].symbol : "list-ul");
/** nur eigene Listen nehmen Titel von Hand auf */
export const eigene = (listen: Liste[] | null): Liste[] => (listen ?? []).filter((l) => !l.magisch);
