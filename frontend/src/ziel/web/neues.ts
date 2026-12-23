// Bauziel Webversion: Bestätigung im Browser, Sterne aus der eigenen Seite (RAD-199).
import { BrowserNeuesablage, type Neuesablage } from "../../lib/neues/ablage";
import { browserSpeicher } from "../../lib/radio/statisch";

const ablage = { getItem: (k: string) => localStorage.getItem(k), setItem: (k: string, w: string) => localStorage.setItem(k, w) };

/** wer zum ersten Mal da ist, für den ist nichts neu; gefragt beim Laden, bevor die App selbst etwas ablegt */
const schonDa = Object.keys(localStorage).some((k) => k.startsWith("radiohub"));

export const AUSGABE = "basic" as const;
export const neuesablage: Neuesablage = new BrowserNeuesablage(browserSpeicher(ablage), __APP_FASSUNG__, `${import.meta.env.BASE_URL}daten/sterne.json`, schonDa);
