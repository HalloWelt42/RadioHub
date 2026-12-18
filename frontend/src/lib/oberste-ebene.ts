// Fenster auf die oberste Ebene (RAD-182, Nutzer 18.12.2026: "fenster verschwindet unter anderem"): ein Fenster, das in
// einer Seite steckt, bleibt in deren Ebene gefangen und liegt unter Kopf und Abspielleiste, egal wie hoch sein z-index ist.
// Diese Aktion hängt den Knoten für die Dauer seines Lebens an das Ende des Dokuments.

export function obersteEbene(knoten: HTMLElement) {
  document.body.appendChild(knoten);
  return {
    destroy() {
      knoten.remove();
    },
  };
}
