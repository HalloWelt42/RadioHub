<script lang="ts">
  // Aufklappendes Menü an einer Taste (RAD-182): rechtsbündig darunter, passt es unten nicht, darüber, nie aus dem Fenster;
  // ein Klick daneben oder Escape schließt es. Titelmenü und Herunterladen nutzen dasselbe Feld.
  import type { Snippet } from "svelte";

  let { anker, onzu, children }: { anker: DOMRect; onzu: () => void; children: Snippet } = $props();

  /** Abstand zum Knopf und zum Fensterrand */
  const LUFT = 4;
  let feld: HTMLElement | undefined = $state();
  let lage = $state({ links: 0, oben: 0 });

  // nach der echten Größe ausrichten, neu bei jeder Größenänderung (Inhalte kommen nach)
  function ausrichten() {
    if (!feld) return;
    const b = feld.offsetWidth, h = feld.offsetHeight;
    const links = Math.max(LUFT, Math.min(anker.right - b, innerWidth - b - LUFT));
    const unten = anker.bottom + LUFT;
    const oben = unten + h <= innerHeight - LUFT ? unten : Math.max(LUFT, anker.top - LUFT - h);
    lage = { links, oben };
  }

  $effect(() => {
    if (!feld) return;
    const beobachter = new ResizeObserver(ausrichten);
    beobachter.observe(feld);
    return () => beobachter.disconnect();
  });
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && onzu()} />
<div class="mu-schleier" role="presentation" onclick={onzu}></div>
<div class="mu-menue" role="menu" bind:this={feld} style:left="{lage.links}px" style:top="{lage.oben}px">
  {@render children()}
</div>
