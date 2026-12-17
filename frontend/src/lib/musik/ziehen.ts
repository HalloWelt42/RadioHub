// Titel ziehen (RAD-182): jede Titelzeile am Rechner lässt sich auf eine Liste der Listenleiste ziehen. Der gezogene Titel
// steht im gemeinsamen Zustand, damit die Leiste ihre Ablageziele zeigen kann.
import type { Action } from "svelte/action";
import type { Album, Titel } from "./quelle";
import { musik } from "./zustand.svelte";

export const TITEL_TYP = "application/x-radiohub-titel";
export const ALBUM_TYP = "application/x-radiohub-album";

export const titelZiehen: Action<HTMLElement, Titel> = (knoten, titel) => {
  let x = titel;
  knoten.draggable = true;
  const start = (e: DragEvent) => {
    musik.gezogen = x;
    e.dataTransfer?.setData(TITEL_TYP, x.id);
    e.dataTransfer?.setData("text/plain", `${x.kuenstler} - ${x.titel}`);
    if (e.dataTransfer) e.dataTransfer.effectAllowed = "copy";
  };
  const ende = () => (musik.gezogen = null);
  knoten.addEventListener("dragstart", start);
  knoten.addEventListener("dragend", ende);
  return {
    update: (neu: Titel) => (x = neu),
    destroy: () => {
      knoten.removeEventListener("dragstart", start);
      knoten.removeEventListener("dragend", ende);
    },
  };
};

/** ganze Alben ziehen (Nutzer 17.12.2026): auf einer Liste kommen alle Titel des Albums hinten an */
export const albumZiehen: Action<HTMLElement, Album> = (knoten, album) => {
  let a = album;
  knoten.draggable = true;
  const start = (e: DragEvent) => {
    musik.gezogenesAlbum = a;
    e.dataTransfer?.setData(ALBUM_TYP, a.id);
    e.dataTransfer?.setData("text/plain", a.titel);
    if (e.dataTransfer) e.dataTransfer.effectAllowed = "copy";
  };
  const ende = () => (musik.gezogenesAlbum = null);
  knoten.addEventListener("dragstart", start);
  knoten.addEventListener("dragend", ende);
  return {
    update: (neu: Album) => (a = neu),
    destroy: () => {
      knoten.removeEventListener("dragstart", start);
      knoten.removeEventListener("dragend", ende);
    },
  };
};
