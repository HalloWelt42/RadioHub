// Bauziel volle App: Neuigkeiten und Versionen aus dem eigenen Backend (RAD-199).
import type { Neuesablage } from "../../lib/neues/ablage";
import { BackendNeuesablage } from "../../lib/neues/ablage-backend";

export const AUSGABE = "pro" as const;
export const neuesablage: Neuesablage = new BackendNeuesablage();
