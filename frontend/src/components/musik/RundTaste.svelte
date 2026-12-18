<script lang="ts">
  // Die runde Symboltaste der Musik (RAD-182): eine Stelle für Form, Größe (--mu-taste), Hinweis und Beschriftung für
  // Vorleser, statt dasselbe Markup an jeder Seite nachzubauen. `an` hebt das Symbol hervor (Favorit, läuft),
  // `aktiv` die Fläche (gewählte Ansicht); `gedrueckt` macht sie für Vorleser zum Schalter.
  let { symbol, text, onclick, an = false, aktiv = false, gedrueckt, gesperrt = false, art = "solid", typ = "button" }: {
    /** Name des Symbols ohne "fa-" */
    symbol: string;
    /** Hinweis und Beschriftung (schon übersetzt) */
    text: string;
    onclick?: (e: MouseEvent) => void;
    an?: boolean;
    aktiv?: boolean;
    gedrueckt?: boolean;
    gesperrt?: boolean;
    art?: "solid" | "regular";
    typ?: "button" | "submit";
  } = $props();
</script>

<button type={typ} class="rund" class:an class:aktiv aria-pressed={gedrueckt} title={text} aria-label={text} disabled={gesperrt} {onclick}><i
  class="fa-{art} fa-{symbol}"></i></button>
