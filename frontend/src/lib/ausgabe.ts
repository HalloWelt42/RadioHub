// Ausgaben des RadioHub (Nutzer 20.11.2026): PRO ist die volle Version mit Frontend und Backend, Basic die Webversion
// mit Radio und Podcasts im Browser (RAD-102). Die Basic verweist auf den Quellcode der PRO.
export type Ausgabe = "pro" | "basic";

/** Quellcode der PRO (volle Version mit Frontend und Backend) */
export const PRO_QUELLCODE = "https://github.com/HalloWelt42/RadioHub";

/** Adresse der Basic (GitHub Pages); geteilte Links führen immer hierher, auch aus PRO, weil Empfänger das Heimnetz
 *  nicht erreichen (RAD-171). Die Basis des Baus (/RadioHub/) steht in vite.config.ts. */
export const BASIC_ADRESSE = "https://hallowelt42.github.io/RadioHub";
