<script lang="ts" module>
  /** so lange hält man eine Taste, die etwas Endgültiges auslöst (Löschen); kürzer losgelassen geschieht nichts */
  export const HALTEN_MS = 1000;
</script>

<script lang="ts">
  // Taste für Endgültiges (RAD-182, Nutzer 18.12.2026: "nicht 2 mal fragen, lieber länger drücken", dann 1 Sekunde): statt einer
  // Rückfrage hält man sie HALTEN_MS lang, mit Zeiger oder Eingabe- und Leertaste; die Fläche füllt sich dabei, und erst
  // wenn sie voll ist, geschieht es. Was betroffen ist, nennt der Aufrufer sichtbar daneben oder in der Erklärung.
  import { onDestroy, type Snippet } from "svelte";

  let { onausgeloest, titel, klasse = "", rolle, gesperrt = false, dauer = HALTEN_MS, children }: {
    onausgeloest: () => unknown;
    /** Erklärung (title und aria-label) */
    titel: string;
    klasse?: string;
    rolle?: "menuitem";
    gesperrt?: boolean;
    dauer?: number;
    children: Snippet;
  } = $props();

  let anteil = $state(0);
  let rahmen = 0;
  let laeuft = $state(false);

  function beginnen() {
    if (gesperrt || laeuft || rahmen) return;
    const start = performance.now();
    const schritt = (jetzt: number) => {
      anteil = Math.min(1, (jetzt - start) / dauer);
      if (anteil < 1) { rahmen = requestAnimationFrame(schritt); return; }
      rahmen = 0;
      void ausloesen();
    };
    rahmen = requestAnimationFrame(schritt);
  }

  function ende() {
    if (rahmen) cancelAnimationFrame(rahmen);
    rahmen = 0;
    if (!laeuft) anteil = 0;
  }

  async function ausloesen() {
    laeuft = true;
    try {
      await onausgeloest();
    } finally {
      laeuft = false;
      anteil = 0;
    }
  }

  onDestroy(ende);
</script>

<button type="button" class="halten {klasse}" role={rolle} title={titel} aria-label={titel} disabled={gesperrt || laeuft}
        onpointerdown={beginnen} onpointerup={ende} onpointerleave={ende} onpointercancel={ende}
        onkeydown={(e) => { if ((e.key === "Enter" || e.key === " ") && !e.repeat) { e.preventDefault(); beginnen(); } }}
        onkeyup={ende} onclick={(e) => e.preventDefault()} oncontextmenu={(e) => e.preventDefault()}>
  {@render children()}
  <span class="halten-fuellung" style:width="{anteil * 100}%" aria-hidden="true"></span>
</button>
