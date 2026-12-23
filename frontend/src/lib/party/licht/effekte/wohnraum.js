// Chill-Modus, Teil 2: Lavalampen, Plattenspieler mit Cover, Farbnebel als Strömung.

const LAMPEN = 3, BLASEN = 9;
class Wachs {                                             // Wachs wird unten warm und leicht, steigt, kühlt oben ab und sinkt
  constructor() {
    this.b = [];
    for (let l = 0; l < LAMPEN; l++) for (let i = 0; i < BLASEN; i++) {
      const z = (n) => { const x = Math.sin((l * 31 + i * 7 + n) * 127.1) * 43758.5453; return x - Math.floor(x); };
      this.b.push({ l, x: (z(1) - .5) * .3, y: .1 + z(2) * 1.6, z: (z(3) - .5) * .3, vx: 0, vy: 0, vz: 0, r: .062 + .12 * z(4) * z(4) + (i < 2 ? .05 : 0), w: z(5) });
    }
    this.daten = new Float32Array(LAMPEN * BLASEN * 4);
  }
  schritt(dt, klang) {
    const n = Math.max(1, Math.min(6, Math.ceil(dt / .017))), d = Math.min(dt, .1) / n; this.n = (this.n || 0) + n;
    for (let s = 0; s < n; s++) for (const a of this.b) {
      const heiz = .16 + .42 * klang.traege + .1 * klang.bass, h = a.y / 1.75;
      a.w += d * ((h < .14 ? heiz * 1.5 : 0) - (h > .3 ? .09 + .16 * h : .03) * (.4 + a.w)) * (.16 / a.r);
      a.w = Math.max(-.6, Math.min(1.2, a.w));
      let fx = Math.sin(a.y * 3 + a.r * 90 + this.n * .0021) * .1 - a.x * .15, fy = (a.w - .28) * .62, fz = Math.cos(a.y * 2.6 + a.r * 70 + this.n * .0017) * .1 - a.z * .15;
      for (const b of this.b) if (b !== a && b.l === a.l) {
        const x = a.x - b.x, y = a.y - b.y, z = a.z - b.z, q = Math.hypot(x, y, z) + 1e-4, m = (a.r + b.r) * 1.12;
        if (q < m) { const k = (m - q) / q * 2.6 * (b.r / a.r); fx += x * k; fy += y * k; fz += z * k; }
      }
      const zaeh = Math.exp(-d * 2.6); a.vx = (a.vx + fx * d) * zaeh; a.vy = (a.vy + fy * d) * zaeh; a.vz = (a.vz + fz * d) * zaeh;
      a.x += a.vx * d; a.y += a.vy * d; a.z += a.vz * d;
      const R = Math.max(.02, .385 - .118 * Math.max(0, a.y) - a.r * .82), q = Math.hypot(a.x, a.z); if (q > R) { a.x *= R / q; a.z *= R / q; }
      if (a.y < .02) { a.y = .02; a.vy = Math.max(0, a.vy); } const o = 1.78 - a.r; if (a.y > o) { a.y = o; a.vy = Math.min(0, a.vy); }
    }
    this.b.forEach((a, i) => this.daten.set([a.x, a.y, a.z, a.r], i * 4));
  }
}
export const lavalampen = {
  id: "lavalampen", glaettung: .14, glanz: .15,
  async bauen(k) {
    const wachs = new Wachs(); for (let i = 0; i < 2600; i++) wachs.schritt(.017, { traege: .4, bass: .4 }); const b = k.puffer(wachs.daten), g1 = k.gruppe1([{ puffer: b }]); const m = await k.modul(/* wgsl */`
@group(1) @binding(0) var<storage, read> blase: array<vec4f, ${LAMPEN * BLASEN}>;
const FUSS = .92;                                      // Höhe, in der das Glas beginnt
fn ort(i: i32) -> vec3f { return array<vec3f, 3>(vec3f(-1.75, 0., .3), vec3f(0., 0., -.25), vec3f(1.75, 0., .3))[i]; }
fn groesse(i: i32) -> f32 { return array<f32, 3>(.84, 1., .84)[i]; }
fn wfarbe(i: i32) -> vec3f { return u.farbe[array<i32, 3>(0, 2, 1)[i]].rgb; }
fn ffarbe(i: i32) -> vec3f { return mix(u.farbe[array<i32, 3>(3, 0, 3)[i]].rgb, wfarbe(i), .25); }
fn profil(y: f32) -> f32 {                             // Umriss der ganzen Lampe: Fuß, Glas, Kappe
  if (y < .5) { return mix(.56, .27, smoothstep(0., .5, y)); } if (y < FUSS) { return mix(.27, .43, smoothstep(.5, FUSS, y)); }
  if (y < 2.72) { return .43 - .118 * (y - FUSS); } return mix(.215, .13, (y - 2.72) / .4);
}
fn huelle(p: vec3f) -> f32 { let r = length(p.xz); let y = clamp(p.y, 0., 3.12); let a = (r - profil(y)) * .86; let b = max(p.y - 3.12, -p.y); return select(max(a, b), length(max(vec2f(a, b), vec2f(0.))), a > 0. && b > 0.); }
struct Tref { t: f32, i: i32 };
fn lauf(ro: vec3f, rd: vec3f, bis: f32) -> Tref {
  var o: Tref; o.t = bis; o.i = -1;
  for (var i = 0; i < 3; i++) {
    let g = groesse(i); let q = (ro - ort(i)) / g; let h = quader(q - vec3f(0., 1.56, 0.), rd, vec3f(.58, 1.6, .58)); if (h.y < max(h.x, 0.) || h.x * g > o.t) { continue; }
    var t = max(h.x, 0.); for (var s = 0; s < 70; s++) { let d = huelle(q + rd * t); if (d < .0006) { if (t * g < o.t) { o.t = t * g; o.i = i; } break; } t += d; if (t > h.y) { break; } }
  }
  return o;
}
fn hn(p: vec3f) -> vec3f { let e = vec2f(.002, 0.); return normalize(vec3f(huelle(p + e.xyy) - huelle(p - e.xyy), huelle(p + e.yxy) - huelle(p - e.yxy), huelle(p + e.yyx) - huelle(p - e.yyx))); }
fn wachsAb(p: vec3f, l: i32) -> f32 {
  var d = p.y + .02 + .02 * sin(p.x * 9. + u.uhr * .4); d = max(d, -.4); for (var i = 0; i < ${BLASEN}; i++) { let b = blase[l * ${BLASEN} + i]; d = smin(d, length((p - b.xyz) * vec3f(1., .92, 1.)) - b.w, .085); } return d;
}
fn wn(p: vec3f, l: i32) -> vec3f { let e = vec2f(.006, 0.); return normalize(vec3f(wachsAb(p + e.xyy, l) - wachsAb(p - e.xyy, l), wachsAb(p + e.yxy, l) - wachsAb(p - e.yxy, l), wachsAb(p + e.yyx, l) - wachsAb(p - e.yyx, l))); }
fn puls(i: i32) -> f32 { return .75 + .55 * u.traege + .3 * band(.06 + f32(i) * .16); }
fn raumlicht(p: vec3f, n: vec3f) -> vec3f {            // was die drei Lampen auf Tisch und Wand werfen
  var c = vec3f(0.); for (var i = 0; i < 3; i++) { for (var k = 0; k < 3; k++) { let l = ort(i) + vec3f(0., (1.25 + f32(k) * .6) * groesse(i), 0.) - p; let d2 = dot(l, l) + .06; c += mix(wfarbe(i), ffarbe(i), f32(k) * .4) * puls(i) * max(dot(n, l) / sqrt(d2), 0.) / d2 * .62; } } return c;
}
fn umwelt(rd: vec3f) -> vec3f {                        // zwei weiche Fensterflächen geben Glas und Metall ihre Kanten
  let a = atan2(rd.x, -rd.z); let f1 = smoothstep(.09, .06, abs(a + 1.05)) * smoothstep(.75, .55, abs(rd.y - .25)); let f2 = smoothstep(.05, .03, abs(a - .95)) * smoothstep(.65, .5, abs(rd.y - .2));
  return vec3f(.85, .92, 1.) * f1 * .9 + vec3f(1., .8, .62) * f2 * .55 + vec3f(.006, .006, .01) + farb(rd.x * .2 + .4) * .02 * max(rd.y + .3, 0.);
}
fn hinten(ro: vec3f, rd: vec3f) -> vec3f {             // Wand hinter dem Tisch
  let t = (3.4 - ro.z) / rd.z; if (t < 0. || rd.z <= 0.) { return umwelt(rd) * .3; } let p = ro + rd * t; let la = abs(fract(p.x * 1.6) - .5); let n = normalize(vec3f(smoothstep(.44, .5, la) * sign(fract(p.x * 1.6) - .5) * -1.4, 0., -1.));
  return raumlicht(p, n) * vec3f(.34, .31, .33) * (.85 + .2 * rau(p * vec3f(6., .8, 1.)).a) * mix(1., .25, smoothstep(.47, .495, la)) + vec3f(.0015, .0013, .002);
}
fn lampe(p0: vec3f, rd: vec3f, i: i32) -> vec3f {
  let g = groesse(i); let p = (p0 - ort(i)) / g; let n = hn(p); let fr = .04 + .96 * pow(1. - max(dot(-rd, n), 0.), 5.); let r = reflect(rd, n);
  if (p.y < FUSS || p.y > 2.72) {                      // gebürstetes Metall
    let br = rau(vec3f(atan2(p.z, p.x) * .3, p.y * 34., 0.)).a; let m = umwelt(normalize(r + vec3f(0., br * .1, 0.))) * 1.5 + raumlicht(p0 + n * .05, n) * .5; let nahe = select(smoothstep(2.95, 2.72, p.y), smoothstep(.62, FUSS, p.y), p.y < 1.5);
    let loch = select(0., smoothstep(.035, .02, length(vec2f(fract((atan2(p.z, p.x) / (2. * PI)) * 22.) - .5, 0.) * vec2f(.1, 1.) + vec2f(0., p.y - .3))), p.y < .5); return m * vec3f(.72, .68, .66) + wfarbe(i) * nahe * nahe * .16 * puls(i) + wfarbe(i) * loch * 2.5 * puls(i);
  }
  // Flüssigkeit im Glas wirkt wie eine Linse: einmal brechen, dann geradeaus durch das Wachs
  let d = refract(rd, n, .75); var q = p + d * .004; q.y -= FUSS; var t = 0.; var hit = false; var glut0 = 0.; let tb = 1.8;
  for (var s = 0; s < 56; s++) { let x = q + d * t; if (length(x.xz) > .43 - .118 * x.y || x.y > 1.8 || x.y < -.03) { break; } let w = wachsAb(x, i); if (w < .0015) { hit = true; break; } let sl = max(w * .8, .006); glut0 += exp(-max(w, 0.) * 9.) * sl * 1.3; t += sl; }
  let x = q + d * t; let fl = ffarbe(i); let wa = wfarbe(i); let unten = exp(-max(x.y, 0.) * .85); let wt = exp(-t * (vec3f(1.) - fl * .75) * 1.15);
  var c = fl * (.05 + .2 * exp(-(q.y) * 1.1)) * t * 1.6 * puls(i);
  if (hit) {
    let m = wn(x, i); let von = max(-m.y * .5 + .5, 0.); let kante = pow(1. - max(dot(-d, m), 0.), 2.2); let dick = clamp(wachsAb(x + d * .1, i) * -9., 0., 1.);
    let w = wa * (.16 + 1.15 * von * von * unten + .62 * kante * (.3 + unten) + .3 * (1. - dick)) * puls(i) + mix(wa, vec3f(1., .92, .75), .5) * pow(von, 3.) * exp(-max(x.y, 0.) * 2.6) * 1.7 * puls(i); c = w * wt * 1.25 + c * .4 + pow(max(dot(reflect(d, m), normalize(vec3f(-.6, .7, -.6))), 0.), 40.) * .35;
  } else { let h = p0 + d * .8; c += fl * hinten(h, d) * 1.4 * wt; }
  c += wa * glut0 * .2 * unten * puls(i); let spiegel = smoothstep(1.8, 1.72, q.y); return c * mix(.3, 1., spiegel) * (1. - fr) + umwelt(r) * (fr * 1.4 + .035);
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let a = sin(u.uhr * .04) * .3; let ro = vec3f(sin(a) * 6.4, 2.15, -cos(a) * 6.4); let rd = kamera(uv, ro, vec3f(0., 1.53, 0.), 2.5); let tb = select(1e3, -ro.y / rd.y, rd.y < 0.); let h = lauf(ro, rd, min(tb, 30.)); var c: vec3f;
  if (h.i >= 0) { c = lampe(ro + rd * h.t, rd, h.i); }
  else if (tb < 40. && (ro.z + rd.z * tb) < 3.4) {
    let p = ro + rd * tb; let ma = rau(vec3f(p.x * .5, p.z * 5.5 + .35 * rau(vec3f(p.xz * .4, 1.)).a * 6., 0.)).a; let holz = mix(vec3f(.115, .05, .024), vec3f(.05, .021, .011), smoothstep(-.2, .35, ma)); let n = normalize(vec3f(ma * .012, 1., rau(p * 9.).r * .008)); var sch = 1.; for (var i = 0; i < 3; i++) { sch *= mix(.12, 1., smoothstep(.42, .8, length(p.xz - ort(i).xz) / groesse(i))); }
    let r = reflect(rd, n); let s = lauf(p, r, 20.); let sp = select(hinten(p, r), lampe(p + r * s.t, r, max(s.i, 0)), s.i >= 0); let fr = .045 + .8 * pow(1. - max(-rd.y, 0.), 5.); c = holz * raumlicht(p + vec3f(0., .02, 0.), vec3f(0., 1., 0.)) * 3.4 * sch + sp * fr * 1.7;
  } else { c = hinten(ro, rd); }
  for (var i = 0; i < 3; i++) { let m = ort(i) + vec3f(0., 1.85 * groesse(i), 0.) - ro; let d = length(m - rd * dot(m, rd)); c += mix(wfarbe(i), ffarbe(i), .5) * .011 * exp(-d * d * .9) * puls(i); }      // Schimmer in der Raumluft
  return vec4f(c, 1.);
}`, this.id);
    return { p: await k.zeichner(m, { l1: g1.lage }), g1, wachs, b };
  },
  werte(k, z, p, klang, zeit, dt) { z.wachs.schritt(dt, klang); k.g.queue.writeBuffer(z.b, 0, z.wachs.daten); },
};

export const cover = {
  id: "cover", glaettung: .16, glanz: .13,
  async bauen(k) {
    const g1 = k.gruppe1([{ textur: k.cover }]), m = await k.modul(/* wgsl */`
@group(1) @binding(0) var bild: texture_2d<f32>;
fn cov(v: vec2f) -> vec3f { return textureSampleLevel(bild, klemm, v, 0.).rgb; }
const M = vec3f(-.95, 0., 0.); const HB = vec3f(1.02, 1.02, .025);        // Mitte der Platte, halbe Maße der Hülle
fn huellenOrt(p: vec3f) -> vec3f { var q = p - vec3f(1.62, .98, .85); let a = dreh(-.42) * q.xz; q = vec3f(a.x, q.y, a.y); let b = dreh(.13) * vec2f(q.z, q.y); return vec3f(q.x, b.y, b.x); }
fn arm(p: vec3f) -> f32 {
  let s = clamp(u.p[0].x, 0., 1.); let w = mix(-.2, .2, s); let a = vec3f(.55, .2, .95); let l = 1.52; let r = vec3f(-sin(w + .55), 0., -cos(w + .55)); let e = a + r * l - vec3f(0., .1, 0.);
  var d = sdStab(p, a - r * .28, e, .019); d = min(d, sdStab(p, a - r * .3, a - r * .42, .06)); d = min(d, max(length(p.xz - a.xz) - .1, abs(p.y - .09) - .12)); let q = p - e; return min(d, sdStab(p, e, e + r * .12 - vec3f(0., .035, 0.), .032));
}
struct T { t: f32, m: i32 };
fn karte(p: vec3f) -> vec2f {
  var o = vec2f(p.y + .22, 0.); let g = sdQuader(p - vec3f(-.72, -.12, .05), vec3f(1.62, .08, 1.36)) - .02; if (g < o.x) { o = vec2f(g, 1.); }
  let q = p - M; let r = length(q.xz); let te = max(r - 1.17, abs(q.y + .015) - .02); if (te < o.x) { o = vec2f(te, 2.); } let pl = max(r - 1.13, abs(q.y - .012) - .006); if (pl < o.x) { o = vec2f(pl, 3.); }
  let st = max(r - .022, abs(q.y - .03) - .05); if (st < o.x) { o = vec2f(st, 4.); } let h = sdQuader(huellenOrt(p), HB) - .004; if (h < o.x) { o = vec2f(h, 5.); } let a = arm(p); if (a < o.x) { o = vec2f(a, 4.); } return o;
}
fn norm(p: vec3f) -> vec3f { let e = vec2f(.0012, 0.); return normalize(vec3f(karte(p + e.xyy).x - karte(p - e.xyy).x, karte(p + e.yxy).x - karte(p - e.yxy).x, karte(p + e.yyx).x - karte(p - e.yyx).x)); }
fn leuchte(i: i32) -> vec3f { let a = f32(i) * 1.5708 + .6 + u.uhr * .045; return vec3f(cos(a) * 3.6, 2.5 + .4 * sin(a * 2.), sin(a) * 3.6 + .3); }
fn schatten(p: vec3f, l: vec3f, bis: f32) -> f32 { var s = .03; var o = 1.; for (var i = 0; i < 22; i++) { let d = karte(p + l * s).x; o = min(o, 9. * d / s); s += clamp(d, .03, .35); if (o < .02 || s > bis) { break; } } return clamp(o, 0., 1.); }
fn licht(p: vec3f, n: vec3f, v: vec3f, al: vec3f, rauh: f32, gl: f32) -> vec3f {
  var c = vec3f(0.); for (var i = 0; i < 4; i++) { let l0 = leuchte(i) - p; let d2 = dot(l0, l0); let l = l0 / sqrt(d2); let h = normalize(l + v); let f = mix(u.farbe[i].rgb, vec3f(1.), .35) * (.7 + .7 * u.traege); let s = select(1., schatten(p + n * .01, l, 3.5), i < 2 || true); c += f * s * (al * max(dot(n, l), 0.) + gl * pow(max(dot(n, h), 0.), 2. / (rauh * rauh)) * (.3 / rauh)) * 7.5 * 1.9 / (d2 + 1.); }
  return c + al * vec3f(.03, .032, .045);
}
fn vinyl(p: vec3f, v: vec3f, spieg: bool) -> vec3f {
  let q = p - M; let r = length(q.xz); let ra = vec3f(q.x, 0., q.z) / r; let ta = vec3f(-ra.z, 0., ra.x); let dr = u.takt * 0. + u.zeit * 3.49;
  if (r < .39) { let z = dreh(dr) * q.xz; let uv = z / .78 + .5; let al = cov(vec2f(uv.x, 1. - uv.y)); return licht(p, vec3f(0., 1., 0.), v, al * smoothstep(.02, .03, r), .35, .1) * 1.15; }
  let x = (r - .43) / .67; let rille = rau(vec3f(r * 260., 1.5, 2.)).r; let luecke = smoothstep(.0, .5, abs(rau(vec3f(r * 21., 7., 3.)).r) * 6.); let s = band(.03 + clamp(1. - x, 0., 1.) * .8); let s0 = bandZeit(.03 + clamp(1. - x, 0., 1.) * .8, fract(atan2(q.z, q.x) / (2. * PI) + dr / (2. * PI)) * .5);
  var c = vec3f(.0035); let spielt = step(0., x) * step(x, 1.);
  for (var i = 0; i < 4; i++) {                        // Rillen glänzen quer: das ergibt die typischen Lichtfächer der Schallplatte
    let l0 = leuchte(i) - p; let l = normalize(l0); let h = normalize(l + v); let ht = dot(h, ta); let hn = max(h.y, 0.); let schmal = .035 + .03 * s; let g = exp(-ht * ht / (schmal * schmal)) * (.25 + .75 * pow(hn, 2.)); let f = mix(u.farbe[i].rgb, vec3f(1.), .18);
    let bunt = .75 + .35 * cos(6.2832 * (vec3f(0., .33, .67) + dot(h, ra) * 5.)); c += f * g * bunt * (.16 + spielt * 4.2 * s * s) * (.62 + .55 * rille) * mix(.45, 1., luecke) * 1.7;
    c += f * exp(-ht * ht / .16) * .022;
  }
  c += farb(x * .8) * spielt * pow(s0, 3.) * .16 * (.5 + .5 * rille); return c;
}
fn boden(p: vec3f, v: vec3f) -> vec3f { let n = normalize(vec3f(rau(p * 3.).r * .02, 1., rau(p * 3. + 5.).r * .02)); return licht(p, n, v, vec3f(.018, .017, .02), .3, .035); }
fn farbe(p: vec3f, rd: vec3f, m: f32) -> vec3f {
  let n = norm(p); let v = -rd; if (m < .5) { return boden(p, v); }
  if (m < 1.5) { let ma = rau(vec3f(p.x * .7, p.y * 3., p.z * 7.)).a; return licht(p, n, v, mix(vec3f(.16, .07, .032), vec3f(.07, .028, .014), smoothstep(-.2, .35, ma)), .22, .16); }
  if (m < 2.5) { return licht(p, n, v, vec3f(.09), .2, .5); } if (m < 3.5) { return select(licht(p, n, v, vec3f(.004), .2, .3), vinyl(p, v, false), n.y > .7); }
  if (m < 4.5) { return licht(p, n, v, vec3f(.32, .33, .36), .14, .9); }
  let q = huellenOrt(p); if (q.z < -HB.z * .8 && abs(q.x) < HB.x && abs(q.y) < HB.y) { return licht(p, n, v, cov(q.xy / HB.xy * vec2f(.5, -.5) + .5), .26, .1) * 1.25; } return licht(p, n, v, vec3f(.16), .5, .02);
}
fn himmel(rd: vec3f) -> vec3f { return farb(atan2(rd.x, rd.z) * .16 + u.uhr * .01) * .03 * exp(-abs(rd.y - .1) * 2.2) * (.5 + u.traege) + vec3f(.0015, .0015, .003); }
fn lauf(ro: vec3f, rd: vec3f, bis: f32, n: i32) -> vec2f { var t = .02; for (var i = 0; i < n; i++) { let h = karte(ro + rd * t); if (h.x < .0007 * (1. + t)) { return vec2f(t, h.y); } t += h.x * .92; if (t > bis) { break; } } return vec2f(-1.); }
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let a = sin(u.uhr * .045) * .28 - .06; let ro = vec3f(sin(a) * 3.95, 2.6 + .2 * sin(u.uhr * .06), -cos(a) * 3.95); let rd = kamera(uv, ro, vec3f(.22, .3, .15), 2.05); let h = lauf(ro, rd, 24., 120); var c = himmel(rd);
  if (h.x > 0.) { let p = ro + rd * h.x; c = mix(himmel(rd), farbe(p, rd, h.y), exp(-max(h.x - 5., 0.) * .13)); if (h.y < 3.5) { let n = select(vec3f(0., 1., 0.), norm(p), h.y > .5 && h.y < 2.5); let r = reflect(rd, n); let s = lauf(p + n * .012, r, 7., 44); let fr = (.035 + .7 * pow(1. - max(dot(-rd, n), 0.), 5.)) * select(1., .9, h.y > 2.5); var sp = himmel(r) * 2.; if (s.x > 0.) { sp = farbe(p + n * .012 + r * s.x, r, s.y); } c += sp * fr * 1.6; } }
  for (var i = 0; i < 4; i++) { let l = leuchte(i); let q = l - ro; let t = dot(q, rd); if (t > 0. && (h.x < 0. || t < h.x)) { let d = length(q - rd * t); c += mix(u.farbe[i].rgb, vec3f(1.), .3) * (smoothstep(.05, .035, d) * 3. + .0018 / (d * d + .006)); } }
  return vec4f(c, 1.);
}`, this.id);
    return { p: await k.zeichner(m, { l1: g1.lage }), g1 };
  },
  werte(k, z, p, klang) { p[0] = k.titelStand; },
};

/* Farbnebel: echte Strömung (Geschwindigkeit, Druck, Wirbel) auf einem Gitter, Farbe schwimmt darin mit */
const GB = 512, GH = 288, FB = 1536, FH = 864;
const STROM = /* wgsl */`
@group(1) @binding(0) var a: texture_2d<f32>;
@group(1) @binding(1) var b: texture_2d<f32>;
@group(1) @binding(2) var aus: texture_storage_2d<rgba16float, write>;
fn hol(p: vec2i) -> vec4f { return textureLoad(a, clamp(p, vec2i(0), vec2i(textureDimensions(a)) - 1), 0); }
fn holb(p: vec2i) -> vec4f { return textureLoad(b, clamp(p, vec2i(0), vec2i(textureDimensions(b)) - 1), 0); }
const EMITTER = 6;
fn em(i: i32, t: f32) -> vec2f { let k = f32(i); return vec2f(.5 + .4 * sin(t * (.21 + k * .037) + k * 2.1), .5 + .36 * sin(t * (.17 + k * .043) + k * 1.3 + 1.)); }
@compute @workgroup_size(8, 8) fn treiben(@builtin(global_invocation_id) g: vec3u) {      // Geschwindigkeit weitertragen, Quellen und Wirbel dazu; a = Strömung, b = Farbe
  let z = vec2f(textureDimensions(a)); if (g.x >= u32(z.x) || g.y >= u32(z.y)) { return; } let i = vec2i(g.xy); let q = (vec2f(g.xy) + .5) / z; let dt = min(u.dt, .033); let v0 = hol(i).xy;
  var v = textureSampleLevel(a, klemm, q - v0 * dt / vec2f(1.7778, 1.), 0.).xy * exp(-dt * .22);
  let wl = abs(hol(i + vec2i(-1, 0)).z); let wr = abs(hol(i + vec2i(1, 0)).z); let wo = abs(hol(i + vec2i(0, 1)).z); let wu = abs(hol(i + vec2i(0, -1)).z); let gr = vec2f(wr - wl, wo - wu); let nn = gr / (length(gr) + 1e-3); v += vec2f(nn.y, -nn.x) * hol(i).z * dt * .16;
  let asp = vec2f(1.7778, 1.);
  for (var k = 0; k < EMITTER; k++) { let p = em(k, u.uhr); let r = (em(k, u.uhr + .05) - em(k, u.uhr - .05)) * asp * 10.; let d = (q - p) * asp; let s = band(.04 + f32(k) * .14); let w = exp(-dot(d, d) * 130.); v += (r * (.8 + 4.4 * s) * 3.4 + vec2f(-d.y, d.x) * 34. * (s + .15) * select(-1., 1., k % 2 == 0)) * w * dt * 4.; v += d * w * 16. * u.schlag * s * dt * 6.; }
  // feine Unruhe aus wanderndem Rauschen, damit sich Schleier und Fäden bilden
  let nz = vec3f(q * vec2f(11., 6.2), u.uhr * .16); let e = .06; let n0 = fbm(nz); v += vec2f(fbm(nz + vec3f(0., e, 0.)) - n0, n0 - fbm(nz + vec3f(e, 0., 0.))) / e * dt * (.16 + .3 * u.traege);
  let rand = smoothstep(0., .04, q.x) * smoothstep(1., .96, q.x) * smoothstep(0., .05, q.y) * smoothstep(1., .95, q.y); textureStore(aus, i, vec4f(clamp(v, vec2f(-3.), vec2f(3.)) * rand, 0., 0.));
}
@compute @workgroup_size(8, 8) fn teilen(@builtin(global_invocation_id) g: vec3u) {       // Quellstärke (x) und alter Druck (y) als Startwert
  let i = vec2i(g.xy); let l = hol(i - vec2i(1, 0)); let r = hol(i + vec2i(1, 0)); let o = hol(i + vec2i(0, 1)); let w = hol(i - vec2i(0, 1)); textureStore(aus, i, vec4f((r.x - l.x + o.y - w.y) * .5, holb(i).y * .8, 0., 0.));
}
@compute @workgroup_size(8, 8) fn druck(@builtin(global_invocation_id) g: vec3u) {
  let i = vec2i(g.xy); let c = hol(i); textureStore(aus, i, vec4f(c.x, (hol(i - vec2i(1, 0)).y + hol(i + vec2i(1, 0)).y + hol(i + vec2i(0, 1)).y + hol(i - vec2i(0, 1)).y - c.x) * .25, 0., 0.));
}
@compute @workgroup_size(8, 8) fn glaetten(@builtin(global_invocation_id) g: vec3u) {     // a = Druck, b = Strömung; Ergebnis quellfrei, z = Wirbelstärke
  let i = vec2i(g.xy); let v = holb(i).xy - vec2f(hol(i + vec2i(1, 0)).y - hol(i - vec2i(1, 0)).y, hol(i + vec2i(0, 1)).y - hol(i - vec2i(0, 1)).y) * .5;
  let w = (holb(i + vec2i(1, 0)).y - holb(i - vec2i(1, 0)).y - holb(i + vec2i(0, 1)).x + holb(i - vec2i(0, 1)).x) * 12.; textureStore(aus, i, vec4f(v, w, 0.));
}
@compute @workgroup_size(8, 8) fn faerben(@builtin(global_invocation_id) g: vec3u) {      // a = Farbe, b = Strömung
  let z = vec2f(textureDimensions(a)); let i = vec2i(g.xy); let q = (vec2f(g.xy) + .5) / z; let dt = min(u.dt, .033); let asp = vec2f(1.7778, 1.); let v1 = textureSampleLevel(b, klemm, q, 0.).xy; let v = textureSampleLevel(b, klemm, q - v1 * dt * .5 / asp, 0.).xy;
  var c = textureSampleLevel(a, klemm, q - v * dt / asp, 0.) * exp(-dt * vec4f(.34));
  for (var k = 0; k < EMITTER; k++) { let d = (q - em(k, u.uhr)) * asp; let s = band(.04 + f32(k) * .14); let w = exp(-dot(d, d) * 900.) * (.15 + 1.1 * s * s) * dt * 3.4; c += vec4f(farb(f32(k) * .1667 + u.uhr * .009), 1.) * w; }
  textureStore(aus, i, min(c, vec4f(6.)));
}`;
const NEBEL = /* wgsl */`
@group(1) @binding(0) var farbe: texture_2d<f32>;
@group(1) @binding(1) var strom: texture_2d<f32>;
fn d(q: vec2f) -> f32 { let x = textureSampleLevel(farbe, klemm, q, 0.).a; return x / (.55 + x); }
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let s = sehfeld(pos.xy); let q0 = vec2f(s.x * u.res.y / u.res.x * .5 + .5, s.y * .5 + .5) * .92 + .04; var c = vec3f(0.); var tr = 1.; let j = streu(pos.xy);
  // Nebel als Körper: mehrere Tiefenlagen mit Versatz, jede wirft Schatten auf die nächste
  let bl = vec2f(sin(u.uhr * .07), cos(u.uhr * .09)) * .012; let N = 14; let li = normalize(vec2f(.5, .8));
  for (var i = 0; i < N; i++) {
    let x = (f32(i) + j) / f32(N); let q = q0 + (q0 - .5) * (x - .5) * -.13 + bl * (x - .5); let v = textureSampleLevel(strom, klemm, q, 0.); let e = rau(vec3f(q * vec2f(14., 8.) - v.xy * .4, x * 2.2 + u.uhr * .05)).a; let qq = q + vec2f(e, -e) * .006;
    let f = textureSampleLevel(farbe, klemm, qq, 0.); let h = f.a / (.55 + f.a); let dichte = max(h * (1.15 + 1.9 * e) - x * .8, 0.); if (dichte < .001) { continue; }
    var sch = 0.; for (var k = 1; k < 5; k++) { sch += d(qq + li * f32(k) * vec2f(.0065, .0115)); } let hell0 = exp(-max(sch * .25 - h * .55, 0.) * 2.6); let kante = max(h - d(qq + li * vec2f(.004, .007)), 0.);
    let al = 1. - exp(-dichte * 7. / f32(N) * 2.4); let to = f.rgb / max(f.a, .02); c += tr * al * to * (.1 + 1.05 * hell0 + kante * 7.) * (.75 + .6 * u.traege) * mix(1.15, .6, x); tr *= 1. - al * .9;
  }
  let g = farb(q0.x * .35 + u.uhr * .006 + .1) * .014 * (.6 + u.traege) * (1. + 1.2 * fbm(vec3f(q0 * 3., u.uhr * .03))); return vec4f(c * 1.35 + g * tr, 1.);
}`;
export const farbnebel = {
  id: "farbnebel", glaettung: .2, glanz: .13,
  async bauen(k) {
    const sp = GPUTextureUsage.STORAGE_BINDING, v = [0, 1].map(() => k.textur(GB, GH, sp)), d = [0, 1].map(() => k.textur(GB, GH, sp)), f = [0, 1].map(() => k.textur(FB, FH, sp));
    const g = k.gruppe1([{ textur: v[0] }, { textur: f[0] }, { speicher: v[1] }]), m = await k.modul(STROM, "farbnebel-strom"), z = { v, d, f, n: 0 };
    const b = (a1, b1, c1) => g.binden([{ textur: a1 }, { textur: b1 }, { speicher: c1 }]);
    z.treiben = b(v[0], f[0], v[1]); z.teilen = b(v[1], d[0], d[1]); z.druck = [b(d[1], v[0], d[0]), b(d[0], v[0], d[1])]; z.glaetten = b(d[1], v[1], v[0]); z.faerben = [b(f[0], v[0], f[1]), b(f[1], v[0], f[0])];
    for (const s of ["treiben", "teilen", "druck", "glaetten", "faerben"]) z["p_" + s] = await k.rechner(m, s, g.lage);
    const g2 = k.gruppe1([{ textur: f[1] }, { textur: v[0] }]); z.zeig = [g2.gruppe, g2.binden([{ textur: f[0] }, { textur: v[0] }])]; z.p = await k.zeichner(await k.modul(NEBEL, "farbnebel"), { l1: g2.lage }); return z;
  },
  zeichnen(k, z, enc) {
    k.rechnen(enc, (p) => {
      const los = (s, g, w, h) => { p.setPipeline(z["p_" + s]); p.setBindGroup(1, g); p.dispatchWorkgroups(Math.ceil(w / 8), Math.ceil(h / 8)); };
      los("treiben", z.treiben, GB, GH); los("teilen", z.teilen, GB, GH); for (let i = 0; i < 30; i++) los("druck", z.druck[i & 1], GB, GH);
      los("glaetten", z.glaetten, GB, GH); los("faerben", z.faerben[z.n], FB, FH);
    });
    k.malen(enc, k.szene, true, (p) => { p.setPipeline(z.p); p.setBindGroup(1, z.zeig[z.n]); p.draw(3); }); z.n = 1 - z.n;
  },
};
