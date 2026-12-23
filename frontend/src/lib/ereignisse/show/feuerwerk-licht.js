// Feuerwerk auf dem Lichtkern des Partymodus (RAD-198): Nachthimmel mit Rauch, Skyline und Wasser, darüber die Salven des
// Drehbuchs. Jeder Funke fliegt nach einer geschlossenen Bahnformel (Schwerkraft, Luftwiderstand) aus Nummer und Alter;
// die Grafikkarte rechnet ihn samt Leuchtspur, ohne Zustand zwischen den Bildern.
import { ART } from "./regie";

export const PLAETZE = 72;                                  // gleichzeitige Salven
const JE_PLATZ = 8192;                                      // Nummernraum der Funken eines Platzes
export const PUNKTE = 4096, TAFELN = 4;                     // Punkte einer Schrift, gleichzeitige Schriften
const LICHTER = 10, GLIEDER = 5;                            // Glieder der Leuchtspur

const GEMEINSAM = /* wgsl */`
struct Salve { o: vec4f, f1: vec4f, f2: vec4f, w: vec4f };  // Ort+Alter, Farbe+Art, Farbe+Kraft, Teilchen+Dauer+Saat+Tafel
@group(1) @binding(0) var<storage, read> salven: array<Salve>;
@group(1) @binding(1) var<storage, read> punkte: array<vec2f>;
@group(1) @binding(2) var<storage, read> lichter: array<vec4f>;
const F = 1.5; const H = -.6; const AUGE = 2.;              // Brennweite, Uferlinie im Bild, Augenhöhe
const GOLDEN = 2.3999632;
fn wackel() -> vec2f { return u.p[0].xy; }
fn hausreihe(x: f32, breit: f32, k: f32) -> vec2f { let i = floor(x / breit); let h = h11(i * 1.7 + k); return vec2f(h * h, i); }
fn stadt(x: f32) -> f32 {                                   // Höhe der Dächer über dem Ufer
  let huelle = .3 + .95 * exp(-x * x * .9) + .35 * exp(-pow((abs(x) - 1.3) * 2.2, 2.));
  let a = (.035 + .16 * hausreihe(x, .062, 3.).x) * huelle; let b = (.02 + .11 * hausreihe(x + .02, .037, 11.).x) * huelle; var h = max(a, b);
  let t = abs(x - .52); h = max(h, select(0., .33, t < .0032)); h = max(h, select(0., .27, t < .0055)); let kopf = .017 * .017 - t * t; if (kopf > 0.) { h = max(h, .235 + sqrt(kopf)); }
  let i = floor(x / .062); let m = abs(x - (i + .5) * .062); if (h11(i * 3.3) > .72 && m < .0014) { h += .035; } return h;
}`;

const FUNKEN = GEMEINSAM + /* wgsl */`
fn strahl(i: f32, n: f32) -> vec3f { let y = 1. - 2. * (i + .5) / n; let r = sqrt(max(1. - y * y, 0.)); return vec3f(cos(i * GOLDEN) * r, y, sin(i * GOLDEN) * r); }
fn flug(v: vec3f, k: f32, g: f32, t: f32) -> vec3f { let e = (1. - exp(-k * t)) / k; return v * e - vec3f(0., g * (t - e) / k, 0.); }
// Ringe und Spiralen nur leicht aus der Bildebene gekippt, sonst wirken sie wie verzerrt
fn kippen(p: vec3f, s: f32) -> vec3f { let a = s * 6.283; let b = 1.18 + .39 * h11(s * 91.); var q = vec3f(p.x, p.y * cos(b) - p.z * sin(b), p.y * sin(b) + p.z * cos(b)); return vec3f(q.x * cos(a) - q.y * sin(a), q.x * sin(a) + q.y * cos(a), q.z); }
fn auslauf(x: f32) -> f32 { return 1. - (1. - x) * (1. - x); }
struct Los { ab: f32, leben: f32 };                         // wann dieser Funke entsteht, wie lange er glüht
fn los(s: Salve, i: f32, h: vec3f) -> Los {
  let d = s.w.y; switch (i32(s.f1.w)) {
    case ${ART.rakete}, ${ART.heuler}: { if (i < 6.) { return Los(0., s.f2.w); } return Los(s.f2.w * h.x, .28 + .5 * h.y); }
    case ${ART.faecher}: { let e = max(d - 1.7, .1); return Los(e * h.x, 1.1 + .6 * h.y); }
    case ${ART.wasserfall}: { return Los((d - 2.4) * h.x, 1.5 + .9 * h.y); }
    case ${ART.schrift}: { return Los(0., d * (.86 + .14 * h.y)); }
    default: { return Los(0., d * (.68 + .32 * h.y)); } }
}
fn bahn(s: Salve, i: f32, h: vec3f, h2: vec3f, ab: f32, t: f32) -> vec3f {
  let n = s.w.x; let k = s.f2.w; let saat = s.w.z / 4096.; let o = s.o.xyz; let streu = .93 + .1 * h.x;
  switch (i32(s.f1.w)) {
    case ${ART.rakete}: {
      let x = clamp((ab + select(0., t, i < 6.)) / k, 0., 1.); let q = vec3f(o.x * (.93 + .07 * auslauf(x)) + .5 * sin(x * 9. + saat * 40.) * (1. - x), o.y * auslauf(x), o.z); if (i < 6.) { return q - vec3f(0., .12 * i, 0.); }
      return q + flug((h2 - .5) * vec3f(2.4, 3., 2.4), 1.2, 6., t); }
    case ${ART.heuler}: {                                   // schraubt sich hoch, die Windung wird weiter und schneller
      let x = clamp((ab + select(0., t, i < 6.)) / k, 0., 1.); let w = 9. * x + 30. * x * x + saat * 40.; let r = .35 + 1.5 * x; let q = vec3f(o.x * (.94 + .06 * x) + r * cos(w), o.y * auslauf(x), o.z + r * sin(w)); if (i < 6.) { return q - vec3f(0., .1 * i, 0.); }
      return q + flug((h2 - .5) * vec3f(3.4, 3.4, 3.4), 1.6, 5., t); }
    case ${ART.knaller}: { return o + flug(strahl(i, n) * k * (.35 + .75 * h.x), 3.4, 4., t); }
    case ${ART.doppel}: { let kern = select(1., .46, h.z < .36); return o + flug(strahl(i, n) * k * kern * streu, 1.65, 3., t); }
    case ${ART.pfingstrose}: { return o + flug(strahl(i, n) * k * streu, 1.75, 3.2, t); }
    case ${ART.chrysantheme}: { return o + flug(strahl(i, n) * k * (.97 + .05 * h.x), 1.55, 3., t); }
    case ${ART.ring}: { if (h.z < .3) { return o + flug(strahl(i, n) * k * .42, 1.7, 3., t); } let a = i * GOLDEN; return o + flug(kippen(vec3f(cos(a), sin(a) * .0, sin(a)), saat) * k * (.97 + .05 * h.x), 1.55, 2.6, t); }
    case ${ART.weide}: { return o + flug(strahl(i, n) * k * (.55 + .5 * h.x), .95, 4.6, t); }
    case ${ART.palme}: { let arm = floor(h.z * 13.); let a = arm * GOLDEN; let r = normalize(vec3f(cos(a) * .9, .55 + .5 * h11(arm + saat), sin(a) * .9) + (h2 - .5) * .13); return o + flug(r * k * (.45 + .62 * h.x), 1.05, 6.4, t); }
    case ${ART.kreuzer}: { let j = floor(i / 24.); let m = ceil(n / 24.); let v = strahl(j, m) * k; let tk = .62 + .12 * h11(j + saat); let a = flug(v, 1.5, 3., min(t, tk)); if (t < tk) { return o + a - v * .012 * h.x * t; }
      let w = floor((i - j * 24.) / 6.) * 1.5708 + h11(j * 3.) * 3.; let q = normalize(cross(v, vec3f(.3, 1., .2))); let r = cross(normalize(v), q); return o + a + flug((q * cos(w) + r * sin(w)) * 11.5 * (.35 + .65 * h.x) + v * .16, 1.9, 3.4, t - tk); }
    case ${ART.blinker}: { return o + flug(strahl(i, n) * k * pow(h.x, .4), 1.7, 2.4, t); }
    case ${ART.herz}: { let a = i * GOLDEN; let q = vec2f(16. * pow(sin(a), 3.), 13. * cos(a) - 5. * cos(2. * a) - 2. * cos(3. * a) - cos(4. * a)) / 17.; let m = select(1., .35 + .5 * h.y, h.z < .22); let v = vec3f(q.x, q.y + .12, .1 * (h2.z - .5)) * k * m * (.98 + .03 * h.x); return o + flug(v, 1.5, 2.2, t); }
    case ${ART.spirale}: { let r = .12 + .9 * sqrt(h.x); let a = floor(h.z * 4.) * 1.5708 + r * 4.6 + (h.y - .5) * .28 + t * .7; return o + flug(kippen(vec3f(cos(a), .05 * (h2.x - .5), sin(a)) * r, saat) * k, 1.5, 1.8, t); }
    case ${ART.faecher}: { let arm = floor(h.z * 7.) - 3.; let v = normalize(vec3f(arm * .17 + (h2.x - .5) * .035, 1., (h2.y - .5) * .1)) * k * (.8 + .28 * h2.z); return o + flug(v, .62, 9., t); }
    case ${ART.wasserfall}: { let x = (h2.x - .5) * k * 2.; return o + vec3f(x, -.0012 * x * x, 0.) + flug(vec3f((h.x - .5) * 1.4, -1.2 * h.z, h2.y - .5), .9, 6.5, t); }
    default: {                                              // Schrift: aus der Mitte an ihren Platz, funkeln, dann abfallen
      let z = punkte[u32(s.w.w) * ${PUNKTE}u + u32(i)]; let da = 1. - pow(1. - clamp(t / (.16 + .16 * h.x), 0., 1.), 3.); let halt = s.w.y * .62; let q = vec3f(z, 0.) * da + (h2 - .5) * .16;
      let ruhe = o + q + vec3f(0., .1 * sin(u.zeit * 3. + h.x * 40.), 0.) * da; if (t < halt) { return ruhe; } let v = select(vec3f((h2.x - .5) * 3., 1.5 * h2.y, 0.), normalize(vec3f(z, 0.) + (h2 - .5) * 6.) * (10. + 16. * h.y), s.w.y < 3.); return ruhe + flug(v, 1.3, 5.5, t - halt); }
  }
}
struct Aus { @builtin(position) pos: vec4f, @location(0) uv: vec2f, @location(1) f: vec3f, @location(2) @interpolate(flat) spiegel: f32, @location(3) @interpolate(flat) vorn: f32 };
// Nur die Mitte der Salve sitzt perspektivisch, der Funke misst von dort aus: so bleiben Kugeln bis zum Bildrand rund
fn bild(p: vec3f, m: vec3f, spiegel: bool) -> vec2f { var s = ((m.xy - vec2f(0., AUGE)) / m.z + (p.xy - m.xy) / p.z) * F; s.y += H; if (spiegel) { let t = (s.y - H) * .36; s = vec2f(s.x + (.004 + t * .05) * rau(vec3f(s.x * 3., t * 34., u.zeit * .9)).r, H - t); } return s + wackel(); }
@vertex fn vs(@builtin(vertex_index) n: u32, @builtin(instance_index) k: u32) -> Aus {
  let platz = k / ${JE_PLATZ}u; let spiegel = platz >= ${PLAETZE}u; let s = salven[platz % ${PLAETZE}u]; let i = f32(k % ${JE_PLATZ}u); let art = i32(s.f1.w);
  var a: Aus; a.pos = vec4f(0., 0., -5., 1.); let h = h33(vec3f(i, s.w.z, 1.)); let h2 = h33(vec3f(i, s.w.z, 7.)); let l = los(s, i, h); let t = s.o.w - l.ab; if (t <= 0. || t >= l.leben) { return a; }
  let x = t / l.leben; var zug = array<f32, 16>(.16, .13, .62, .16, 1.15, .62, .24, .05, .15, .2, .1, .2, .22, .09, .12, .2)[art] * (.45 + .55 * smoothstep(0., .4, t)); if (spiegel) { zug *= .6; }
  let g = f32(n / 2u) / ${GLIEDER}.; let seite = f32(n & 1u) * 2. - 1.; let t0 = max(t - zug * g, 0.); let t1 = max(t0 - .012, 0.);
  let P = bahn(s, i, h, h2, l.ab, t0); if (P.z < 1.) { return a; } let A = bild(P, s.o.xyz, spiegel); let E = bild(bahn(s, i, h, h2, l.ab, t1) - vec3f(0., .004, 0.), s.o.xyz, spiegel); let d = A - E; let r = d / max(length(d), 1e-6); let q = vec2f(-r.y, r.x);
  let soll = .1 * F / P.z * select(1., 1.6, (art == ${ART.rakete} || art == ${ART.heuler}) && i < 6.) * select(1., 1.7, art == ${ART.knaller}) * select(1., 1.5, art == ${ART.palme} || art == ${ART.faecher}); let br = max(soll, 1.25 / u.res.y);
  let pos = A + q * br * seite * (1. - .65 * g) + r * br * select(0., 1., g == 0.); a.pos = vec4f((pos + vec2f(u.zx, -u.zy) * 2. / u.res.y) * vec2f(u.res.y / u.res.x, 1.), .5, 1.); a.uv = vec2f(g, seite); a.spiegel = select(0., 1., spiegel); a.vorn = select(0., 1., art == ${ART.faecher});
  let heiss = exp(-t * 7.); var f = mix(s.f1.rgb, s.f2.rgb, smoothstep(.35, .7, x)); f = f * (1. + 1.2 * heiss) + vec3f(1., .9, .75) * heiss * 1.1; var hell = pow(1. - x, .75) * smoothstep(1., .82, x);
  let takt = h11(i * 1.37 + floor(u.zeit * 26. + h.x * 9.)); let glitzer = step(.62, takt);
  switch (art) {
    case ${ART.blinker}: { hell = select(.1 + .5 * exp(-t * 3.), step(.86, takt) * 5. * smoothstep(1., .75, x), t > .35 + .5 * h.y); f = mix(f, vec3f(1., .97, .9), .55); }
    case ${ART.weide}: { f = glut(mix(2.5, 1.35, x)) * mix(vec3f(1.), s.f1.rgb, .35) * 1.5; hell = pow(1. - x, .6) * mix(1., .35 + 1.8 * glitzer, smoothstep(.25, .8, x)) * .8; }
    case ${ART.wasserfall}, ${ART.palme}: { f = mix(f, glut(mix(2.7, 1.5, x)) * 1.4, .5); hell *= .55 + .9 * glitzer; }
    case ${ART.schrift}: { hell = (1.3 + 1.6 * glitzer) * smoothstep(0., .05, t) * smoothstep(1., .72, x); f = mix(s.f1.rgb, s.f2.rgb, .08 + .4 * h.z); }
    case ${ART.rakete}: { f = glut(mix(2.6, 1.4, x)); hell = select(.8 * (1. - x), 2.4, i < 6.); }
    case ${ART.heuler}: { f = mix(s.f1.rgb, vec3f(1., .95, .85), .45); hell = select((.35 + 1.5 * glitzer) * (1. - x), 3., i < 6.); }
    case ${ART.knaller}: { f = mix(vec3f(1., .96, .9), s.f2.rgb, smoothstep(.2, .8, x)); hell = 5.5 * exp(-t * 9.) + 1.1 * glitzer * (1. - x); }
    case ${ART.doppel}: { if (h.z < .36) { f = s.f2.rgb * (1. + heiss); hell *= 1.35; } else { f = s.f1.rgb * (1. + 1.2 * heiss) + vec3f(1., .9, .75) * heiss; } }
    case ${ART.faecher}: { f = mix(f, vec3f(1., .8, .5), .2); hell = pow(1. - x, .7) * (.6 + .7 * glitzer); }
    case ${ART.chrysantheme}: { hell *= mix(1., .4 + 1.3 * glitzer, smoothstep(.5, .8, x)); }
    default: { } }
  a.f = f * hell * 2.3 * (1. - .82 * g) * soll / br * select(1., .3, spiegel); return a;
}
@fragment fn fs(a: Aus) -> @location(0) vec4f {
  let uv = sehfeld(a.pos.xy) - wackel(); var m = 1.; if (a.spiegel > .5) { m = smoothstep(H, H - .012, uv.y); } else if (a.vorn < .5) { m = smoothstep(0., .004, uv.y - H - stadt(uv.x)); }
  return vec4f(a.f * (1. - a.uv.y * a.uv.y) * m, 0.);
}`;

const GRUND = GEMEINSAM + /* wgsl */`
fn schein(q: vec2f, dicht: f32) -> vec3f {                  // Salven erleuchten Dunst und Rauch
  var c = vec3f(0.); for (var i = 0; i < ${LICHTER}; i++) { let l = lichter[i * 2]; let f = lichter[i * 2 + 1].rgb; if (f.r + f.g + f.b <= 0.) { continue; } let d = q - l.xy; let e = dot(d, d); c += f * (.03 / (e + .05) + .95 * dicht * exp(-e / (l.z * l.z))); } return c;
}
fn himmel(q: vec2f, sterne: f32) -> vec3f {
  let y = q.y - H; var c = mix(vec3f(.0075, .009, .021), vec3f(.0014, .0022, .0075), smoothstep(0., 1.1, y)) + vec3f(.03, .016, .009) * exp(-y * 5.5);
  let g = q * 46.; let i = floor(g); let h = h33(vec3f(i, 3.)); c += glut(4. + 6. * h.y) * pow(h.x, 34.) * smoothstep(.13, .0, length(fract(g) - .5 - (h.yz - .5) * .6)) * (.7 + .4 * sin(u.zeit * (1. + 3. * h.z) + h.y * 60.)) * sterne * smoothstep(.1, .5, y) * 2.4;
  let w = vec3f(q * vec2f(1.1, 1.6) + vec2f(u.zeit * .025, -u.zeit * .008), u.zeit * .02); let r = max(fbm(w * 1.6) + .55 * fbm(w * 4.3) + .28, 0.); return c + schein(q, r * u.p[0].z) * (.26 + .8 * r);
}
fn haeuser(q: vec2f) -> vec3f {                             // Fassaden: dunkel, Fenster warm, vom Feuerwerk angestrahlt
  let i = floor(q.x / .0088); let j = floor((q.y - H) / .0125); let z = vec2f(fract(q.x / .0088), fract((q.y - H) / .0125)); let h = h33(vec3f(i, j, 5.)); let an = step(.66, h.x) * step(.2, h11(floor(q.x / .062) * 1.7 + 3.) + .25);
  var c = vec3f(.0035, .004, .007) + vec3f(.02, .012, .006) * exp(-(q.y - H) * 22.); c += an * smoothstep(.12, .25, z.x) * smoothstep(.88, .75, z.x) * smoothstep(.15, .3, z.y) * smoothstep(.85, .7, z.y) * glut(2.3 + 2.4 * h.y * h.y) * (.05 + .16 * h.z);
  let kante = smoothstep(.012, 0., stadt(q.x) - (q.y - H)); c += schein(q + vec2f(0., .1), .1) * (.09 + .5 * kante);
  let t = length(q - vec2f(.52, H + .33)); c += vec3f(1., .05, .02) * (.4 + .6 * step(.5, fract(u.zeit * .6))) * smoothstep(.0045, .001, t) * 5.; return c;
}
fn welt(q: vec2f, sterne: f32) -> vec3f { let k = smoothstep(-.0012, .0012, stadt(q.x) - (q.y - H)); if (k > 0.) { return mix(himmel(q, 0.), haeuser(q), k); } return himmel(q, sterne); }
@fragment fn grund(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let q = sehfeld(pos.xy) - wackel(); var c: vec3f;
  if (q.y > H) { c = welt(q, 1.); } else {
    let t = H - q.y; let w = rau(vec3f(q.x * 2.2 / (.12 + t), 1.5 / (.03 + t), u.zeit * .55)); let f = rau(vec3f(q.x * 7. / (.1 + t), 4. / (.03 + t), u.zeit * .9)); let n = w.r + .5 * f.r;
    let s = vec2f(q.x + n * (.006 + t * .06), H + t / .36 + abs(n) * t * .9); c = welt(s, 0.) * (.5 + .3 * w.g) * mix(.95, .55, smoothstep(0., .4, t)) + vec3f(.0006, .0011, .0022);
    c += schein(vec2f(s.x, H + .35), 0.) * .12 * smoothstep(.12, .42, n) * (1. + t * 2.); c *= .45 + .55 * smoothstep(0., .006, t);
  }
  return vec4f(c, 1.);
}`;

/** @typedef {{ salve: import("./regie").Salve, alter: number, x: number, y: number, kraft: number, tafel: number }} Aktiv */

export const feuerwerk = {
  id: "feuerwerk", glaettung: .5, glanz: .2, belichtung: 1.05, vignette: .3, korn: .008,
  async bauen(k) {
    const z = { salven: k.puffer(PLAETZE * 64), punkte: k.puffer(PUNKTE * TAFELN * 8), lichter: k.puffer(LICHTER * 32), werteS: new Float32Array(PLAETZE * 16), werteL: new Float32Array(LICHTER * 8), aktiv: [], dichte: 1, wackel: [0, 0], rauch: 0 };
    z.g = k.gruppe1([{ puffer: z.salven }, { puffer: z.punkte }, { puffer: z.lichter }]);
    const [mf, mg] = await Promise.all([k.modul(FUNKEN, "feuerwerk"), k.modul(GRUND, "feuerwerk-grund")]);
    [z.f, z.h] = await Promise.all([k.zeichner(mf, { vs: "vs", l1: z.g.lage, plus: true, art: "triangle-strip" }), k.zeichner(mg, { fs: "grund", l1: z.g.lage })]);
    return z;
  },
  werte(k, z, p) {
    p.set([...z.wackel, z.rauch, 0]);
    const s = z.werteS, l = z.werteL, hell = [];
    z.aktiv.forEach(({ salve: a, alter, x, y, kraft, tafel }, i) => {
      s.set([x, y, a.z, alter, ...a.farbe, ART[a.art], ...a.spaeter, kraft, a.teilchen, a.dauer, a.saat, tafel], i * 16);
      if (a.art === "rakete" || a.art === "heuler" || alter > 3) return;
      // ein Knaller blitzt nur kurz, dafür hell
      const kurz = a.art === "knaller" ? 5 * Math.exp(-alter * 16) : a.art === "schrift" ? .35 * Math.max(0, 1 - alter / Math.min(a.dauer, 3)) : Math.exp(-alter * 2.2) + .5 * Math.exp(-alter * 14), staerke = kurz * a.teilchen / 900 * (60 / a.z) * (a.art === "faecher" ? .3 : 1);
      hell.push({ staerke, werte: [x / a.z * 1.5, (y - 2) / a.z * 1.5 - .6, .34 + alter * .1, 0, ...a.farbe.map((f) => f * staerke * .55), 0] });
    });
    hell.sort((a, b) => b.staerke - a.staerke); l.fill(0); hell.slice(0, LICHTER).forEach((h, i) => l.set(h.werte, i * 8));
    k.g.queue.writeBuffer(z.salven, 0, s); k.g.queue.writeBuffer(z.lichter, 0, l);
  },
  zeichnen(k, z, enc) {
    k.malen(enc, k.szene, true, (p) => {
      p.setBindGroup(1, z.g.gruppe); p.setPipeline(z.h); p.draw(3); p.setPipeline(z.f);
      z.aktiv.forEach(({ salve: a }, i) => {
        const n = a.art === "schrift" ? a.teilchen : Math.ceil(a.teilchen * z.dichte), ecken = (GLIEDER + 1) * 2;
        p.draw(ecken, n, 0, i * JE_PLATZ); p.draw(ecken, Math.ceil(n * .6), 0, (i + PLAETZE) * JE_PLATZ);
      });
    });
  },
};
