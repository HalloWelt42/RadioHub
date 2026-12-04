#!/usr/bin/env python3
"""RadioHub: leitet aus den Quellen in frontend/public den Symbolsatz für Browser-Tab, Startbildschirm und PWA ab.

Quellen (RAD-169, Entwurf "Kofferradio", Herkunft 00_Private/Entwürfe/App-Symbole/RadioHub 2026-12-04):
  app-symbol.svg               Grund und Motiv randlos (Startbildschirm, installierte App, Verbund)
  app-symbol-maskierbar.svg    dasselbe, Motiv in der sicheren Zone (purpose maskable)
  symbol-frei.svg              das App-Symbol freigestellt, für die Symbolauswahl von Favoriten
  favicon.svg                  das bisherige Mini-Symbol (Funkwellen) für den Browser-Tab, bleibt
Erzeugt in OEFFENTLICH:
  favicon.ico (16, 32, 48), favicon-32.png      aus favicon.svg, Durchsichtiges bleibt
  icon-192.png, icon-512.png                    aus app-symbol.svg (purpose any)
  icon-maskable-192.png, icon-maskable-512.png  aus app-symbol-maskierbar.svg (purpose maskable)
  icon-frei-512.png                             aus symbol-frei.svg, durchsichtig, mittig auf Quadrat
  apple-touch-icon.png                          180, aus app-symbol.svg, ohne Durchsichtigkeit

Die Bilder liegen im Repo und werden nie zur Laufzeit erzeugt. Nach einer Änderung an einer Quelle neu erzeugen:
  /opt/homebrew/bin/python3.13 tools/symbole.py      (braucht cairosvg und Pillow)
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import cairosvg
from PIL import Image

WURZEL = Path(__file__).resolve().parent.parent
OEFFENTLICH = WURZEL / "frontend" / "public"   # Ordner, den der Server der App als Wurzel ausliefert
SYMBOL = OEFFENTLICH / "app-symbol.svg"
MASKIERBAR = OEFFENTLICH / "app-symbol-maskierbar.svg"
FREI = OEFFENTLICH / "symbol-frei.svg"
TAB = OEFFENTLICH / "favicon.svg"


def rastern(svg: bytes, groesse: int, hoehe: int | None = None) -> Image.Image:
    png = cairosvg.svg2png(bytestring=svg, output_width=groesse, output_height=hoehe or groesse)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def speichern(bild: Image.Image, name: str) -> None:
    bild.save(OEFFENTLICH / name, optimize=True)


def quadratisch(svg: bytes, groesse: int) -> Image.Image:
    """Freigestelltes Bild in seinem Seitenverhältnis mittig auf eine durchsichtige quadratische Fläche."""
    probe = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg)))   # natürliche Größe aus width und height
    massstab = groesse / max(probe.size)
    bild = rastern(svg, round(probe.width * massstab), round(probe.height * massstab))
    flaeche = Image.new("RGBA", (groesse, groesse), (0, 0, 0, 0))
    flaeche.alpha_composite(bild, ((groesse - bild.width) // 2, (groesse - bild.height) // 2))
    return flaeche


def main() -> None:
    symbol, maskierbar, tab = SYMBOL.read_bytes(), MASKIERBAR.read_bytes(), TAB.read_bytes()

    ico = [rastern(tab, g) for g in (48, 32, 16)]
    ico[0].save(OEFFENTLICH / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=ico[1:])
    speichern(ico[1], "favicon-32.png")
    for groesse in (192, 512):
        speichern(rastern(symbol, groesse).convert("RGB"), f"icon-{groesse}.png")
        speichern(rastern(maskierbar, groesse).convert("RGB"), f"icon-maskable-{groesse}.png")
    speichern(quadratisch(FREI.read_bytes(), 512), "icon-frei-512.png")
    speichern(rastern(symbol, 180).convert("RGB"), "apple-touch-icon.png")   # iOS füllt Durchsichtiges sonst schwarz

    print(f"Symbolsatz erzeugt in {OEFFENTLICH}")


if __name__ == "__main__":
    sys.exit(main())
