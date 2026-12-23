// Feuerwerk auf einer Leinwand (RAD-198): Raketen steigen, platzen in Kugeln, Weiden und Ringe und verglühen mit Schweif.
// Läuft nur, solange gefeiert wird; bei gewünschter reduzierter Bewegung gar nicht.

interface Funke { x: number; y: number; vx: number; vy: number; ton: number; hell: number; leben: number; dauer: number; schwer: number; glitzert: boolean }
interface Rakete { x: number; y: number; vy: number; ziel: number; ton: number }

const HOECHSTENS = 2600;
const zufall = (von: number, bis: number) => von + Math.random() * (bis - von);

export function feuerwerk(leinwand: HTMLCanvasElement): { destroy(): void } {
  const stift = leinwand.getContext("2d");
  if (!stift || matchMedia("(prefers-reduced-motion: reduce)").matches) return { destroy() { /* nichts läuft */ } };
  const funken: Funke[] = [], raketen: Rakete[] = [];
  let rahmen = 0, zuletzt = performance.now(), naechste = 0, zeit = 0, seitBlende = 0;

  function groesse() {
    const d = Math.min(devicePixelRatio || 1, 2);
    leinwand.width = Math.round(leinwand.clientWidth * d);
    leinwand.height = Math.round(leinwand.clientHeight * d);
  }
  const waechter = new ResizeObserver(groesse);
  waechter.observe(leinwand);
  groesse();

  function platzen(r: Rakete, h: number) {
    const art = Math.random(), zahl = Math.round(zufall(90, 170)), kraft = h * zufall(.2, .36), zweiter = (r.ton + zufall(40, 180)) % 360;
    for (let i = 0; i < zahl && funken.length < HOECHSTENS; i++) {
      const w = Math.random() * Math.PI * 2;
      const v = art < .25 ? kraft * zufall(.92, 1) : kraft * Math.sqrt(Math.random());          // Ring oder gefüllte Kugel
      const weide = art > .75;
      funken.push({ x: r.x, y: r.y, vx: Math.cos(w) * v, vy: Math.sin(w) * v, ton: weide ? 42 : i % 3 ? r.ton : zweiter, hell: zufall(60, 78),
        leben: 0, dauer: weide ? zufall(1.8, 2.8) : zufall(1, 1.8), schwer: h * (weide ? .16 : .1), glitzert: Math.random() < .3 });
    }
  }

  function bild(jetzt: number) {
    rahmen = requestAnimationFrame(bild);
    const dt = Math.min(.05, (jetzt - zuletzt) / 1000), b = leinwand.width, h = leinwand.height;
    zuletzt = jetzt;
    zeit += dt;
    if (!b || !h) return;
    if (zeit > naechste) {
      naechste = zeit + zufall(.18, .75);
      const ziel = h * zufall(.12, .45);
      raketen.push({ x: b * zufall(.1, .9), y: h, vy: -Math.sqrt(2 * h * .55 * (h - ziel)), ziel, ton: zufall(0, 360) });
    }
    // Schweif: das vorige Bild verblasst, statt gelöscht zu werden; in kräftigen Schritten, denn mit ganzen Farbstufen
    // bliebe bei schwachen sonst ein Rest stehen
    seitBlende += dt;
    if (seitBlende > .04) {
      stift!.globalCompositeOperation = "destination-out";
      stift!.fillStyle = `rgba(0,0,0,${1 - Math.exp(-seitBlende * 7)})`;
      stift!.fillRect(0, 0, b, h);
      seitBlende = 0;
    }
    stift!.globalCompositeOperation = "lighter";
    stift!.lineCap = "round";
    const punkt = Math.max(1.4, h / 620);
    for (let i = raketen.length - 1; i >= 0; i--) {
      const r = raketen[i];
      r.vy += h * .55 * dt;
      const vorher = r.y;
      r.y += r.vy * dt;
      stift!.fillStyle = `hsl(42 100% 78%)`;
      stift!.fillRect(r.x - punkt * .8, r.y, punkt * 1.6, vorher - r.y + punkt);
      if (r.y <= r.ziel || r.vy > -h * .04) { platzen(r, h); raketen.splice(i, 1); }
    }
    for (let i = funken.length - 1; i >= 0; i--) {
      const f = funken[i];
      f.leben += dt;
      if (f.leben >= f.dauer) { funken[i] = funken[funken.length - 1]; funken.pop(); continue; }
      const bremse = Math.exp(-dt * 1.9);
      f.vx *= bremse;
      f.vy = f.vy * bremse + f.schwer * dt;
      const x = f.x, y = f.y;
      f.x += f.vx * dt;
      f.y += f.vy * dt;
      const rest = 1 - f.leben / f.dauer;
      if (f.glitzert && rest < .55 && Math.random() < .45) continue;
      const g = punkt * (1 + rest);
      stift!.strokeStyle = `hsl(${f.ton} 100% ${f.hell + (1 - rest) * -18}% / ${Math.min(1, rest * 1.6)})`;
      stift!.lineWidth = g;
      stift!.beginPath();
      stift!.moveTo(x, y);
      stift!.lineTo(f.x, f.y + .1);
      stift!.stroke();
    }
  }
  rahmen = requestAnimationFrame(bild);
  return { destroy() { cancelAnimationFrame(rahmen); waechter.disconnect(); } };
}
