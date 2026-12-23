// Bauziel volle App: Ereignisse aus dem eigenen Backend, für alle Geräte (RAD-198).
import type { Ereignisablage } from "../../lib/ereignisse/ablage";
import { BackendEreignisablage } from "../../lib/ereignisse/ablage-backend";

export const ereignisablage: Ereignisablage = new BackendEreignisablage();
