// Bauziel Webversion: Ereignisse im Speicher des Browsers (RAD-198).
import { BrowserEreignisablage, type Ereignisablage } from "../../lib/ereignisse/ablage";
import { browserSpeicher } from "../../lib/radio/statisch";

const ablage = { getItem: (k: string) => localStorage.getItem(k), setItem: (k: string, w: string) => localStorage.setItem(k, w) };

export const ereignisablage: Ereignisablage = new BrowserEreignisablage(browserSpeicher(ablage));
