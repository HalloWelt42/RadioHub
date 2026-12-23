// Chill-Modus: Lagerfeuer. Scheite mit Rinde, Spaltflächen und Jahresringen, zur Mitte hin verkohlt, dazu Findlinge aus
// Granit, Sandstein und Basalt. Das Feuer ist die Lichtquelle, Mondlicht und Widerschein zeigen die abgewandten Seiten.
export const lagerfeuer = {
  id: "lagerfeuer", glaettung: .2, glanz: .16,
  bauen: async function (k) { const m = await k.modul(CODE, this.id); return { p: await k.zeichner(m) }; },
};

const CODE = /* wgsl */`
const HOLZ = 7; const STEINE = 13.;
var<private> nr: f32 = 0.;                              // welches Scheit, welcher Stein zuletzt am nächsten war

fn smax(a: f32, b: f32, k: f32) -> f32 { return -smin(-a, -b, k); }
fn zellen(p: vec2f) -> vec3f {                          // Schollen: Abstand zur Fuge, Zufall der Scholle, Abstand zur Mitte
  let i = floor(p); var a = 9.; var b = 9.; var w = 0.;
  for (var y = -1; y < 2; y++) { for (var x = -1; x < 2; x++) { let z = i + vec2f(f32(x), f32(y)); let h = vec2f(h21(z), h21(z + 41.)); let d = length(z + .15 + .7 * h - p); if (d < a) { b = a; a = d; w = h.x; } else if (d < b) { b = d; } } }
  return vec3f(b - a, w, a);
}

// ---- Holz ----
struct Scheit { a: vec3f, n: vec3f, l: f32, r: f32 };
fn scheit(i: f32) -> Scheit {
  let z = h13(i * 3. + 1.); let w = i * .8976 + .35 * z.x; let d = vec2f(cos(w), sin(w)); let r = .088 + .034 * z.y;
  let a = vec3f(d.x * (1.02 + .1 * z.z), r + .015, d.y * (1.02 + .1 * z.z)); let b = vec3f(-d.x * .12, .5 + .16 * z.x, -d.y * .12); let v = b - a; let l = length(v); return Scheit(a, v / l, l, r);
}
fn imHolz(p: vec3f, s: Scheit) -> vec3f { let q = p - s.a; let u1 = normalize(cross(s.n, vec3f(0., 1., 0.))); return vec3f(dot(q, u1), dot(q, cross(u1, s.n)), dot(q, s.n)); }   // quer, hoch, längs
fn birke(i: f32) -> bool { return i == 1. || i == 4.; }
fn gespalten(i: f32) -> bool { return i == 0. || i == 3. || i == 5.; }
fn spaltrichtung(i: f32) -> vec2f { let w = .5 + .7 * (h11(i + 6.) - .5); return vec2f(sin(w) * select(-1., 1., i == 3.), cos(w)); }
fn furchen(l: vec3f, i: f32) -> f32 {                   // Rinde: 0 in der Furche, 1 auf der Platte
  let w = l.xy * (1. + .35 * rau(vec3f(l.xy * 6., l.z * 5. + i)).a); let grob = abs(rau(vec3f(w * 24., l.z * 2.6 + i * 9.)).r + .3 * rau(vec3f(w * 55., l.z * 9. + i)).r); let zart = abs(rau(vec3f(w * 62., l.z * 6. + i * 5.)).r);
  return smoothstep(.0, .24, grob) * (.7 + .3 * smoothstep(.0, .16, zart));
}
fn holz(p: vec3f, i: f32) -> f32 {
  let s = scheit(i); let l = imHolz(p, s); let innen = l.z / s.l; let r = s.r * (1. - .24 * smoothstep(.5, 1., innen)) * (1. + .13 * rau(vec3f(l.z * 1.8, i * 3., 1.)).r);
  let ende = abs(l.z - s.l * .5) - s.l * .5; let q = length(l.xy) - r; let grob = max(q, ende); if (grob > .05) { return grob; }
  var d = q - .016 * furchen(l, i) * select(1., .18, birke(i));
  if (gespalten(i)) { let w = spaltrichtung(i); let f = .004 * rau(vec3f(l.xy * 30., l.z * 2.5)).a + .012 * rau(vec3f(l.xy * 5., l.z * 1.2 + i)).r; d = max(d, dot(l.xy, w) - r * .18 - f); }
  return smax(d, ende - .008 * rau(p * 20.).a, .012);
}

// ---- Stein ----
fn riss(q: vec3f) -> f32 {                               // 1 in der Kerbe; gezackt, läuft an beiden Enden aus
  let w = q + .05 * vec3f(rau(q * 7.).a, rau(q * 7. + 3.).a, rau(q * 7. + 6.).a) + .012 * rau(q * 31.).a; return smoothstep(.011, .001, abs(rau(w * 2.3 + 17.).r)) * smoothstep(.02, .16, rau(q * 2.9 + 40.).a);
}
fn stein(p: vec3f, k: f32) -> f32 {
  let w = k / STEINE * 2. * PI; let z = h13(k + 3.); let e = vec3f(.21 + .07 * z.y, .16 + .07 * z.z, .18 + .05 * z.x);
  var q = p - vec3f(cos(w), 0., sin(w)) * (1.46 + .13 * z.x) - vec3f(0., e.y * .42, 0.); let xz = dreh(w + z.z * 6.) * q.xz; q = vec3f(xz.x, q.y, xz.y);
  let k0 = length(q / e); let k1 = length(q / (e * e)); var d = k0 * (k0 - 1.) / max(k1, 1e-3); if (d > .12) { return d - .03; }
  for (var j = 0.; j < 6.; j += 1.) { let h = h33(vec3f(k * 3. + 1., j * 7. + 2., 5.)); let n = normalize(h - .5 + vec3f(0., .12, 0.)); d = smax(d, dot(q, n) - length(e * n) * (.66 + .2 * h.y), .022); }   // Bruchflächen
  return d - .02 * rau(q * 5. + z * 7.).a - .009 * rau(q * 17. + z * 3.).a - .006 * abs(rau(q * 11. + z * 5.).r);
}

fn kohlen(p: vec2f) -> f32 { let r = length(p); if (r > 1.3) { return 0.; } return smoothstep(1.3, .7, r) * (.07 * max(rau(vec3f(p * 7., 2.)).a + .08, 0.) + .035 * abs(rau(vec3f(p * 15., 6.)).r)); }
fn boden(p: vec2f) -> f32 { return .055 * fbm(vec3f(p * 1.1, 2.)) + .022 * rau(vec3f(p * 5., 5.)).a - .06 * exp(-dot(p, p) * 1.4) + kohlen(p); }
fn karte(p: vec3f) -> vec2f {                          // Abstand, Stoff: 0 Boden, 1 Holz, 2 Stein, 3 Baum
  var o = vec2f((p.y - boden(p.xz)) * .8, 0.); let r = length(p.xz);
  let bh = max(r - 1.25, p.y - .9); if (bh > .25) { o.x = min(o.x, bh); } else { for (var i = 0; i < HOLZ; i++) { let d = holz(p, f32(i)) * .75; if (d < o.x) { o = vec2f(d, 1.); nr = f32(i); } } }
  let bs = max(abs(r - 1.5) - .42, p.y - .5); if (bs > .2) { o.x = min(o.x, bs); } else {
    let x = atan2(p.z, p.x) / (2. * PI) * STEINE; let k = floor(x + .5); let n = k + select(-1., 1., x > k);
    let d1 = stein(p, mo(k, STEINE)) * .8; let d2 = stein(p, mo(n, STEINE)) * .8; if (min(d1, d2) < o.x) { o = vec2f(min(d1, d2), 2.); nr = mo(select(n, k, d1 < d2), STEINE); }
  }
  if (r <= 5.) { o.x = min(o.x, 5.4 - r); } else {
    let g = (p.xz + 1.1) / 2.2; let z = floor(g); let m = (z + .5) * 2.2 - 1.1 + (vec2f(h21(z), h21(z + 9.)) - .5) * 1.1; let q = p.xz - m; let rand = (.5 - max(abs(g.x - z.x - .5), abs(g.y - z.y - .5))) * 2.2 + .12;
    if (length(m) > 6.) { let br = length(q) - .13 - .12 * h21(z + 3.) - .1 * exp(-p.y * 3.) * .8; let d = br - .035 * abs(rau(vec3f(q * 9., p.y * 1.1 + z.x)).r); if (d < o.x) { o = vec2f(d * .8, 3.); nr = z.x + z.y * 7.; } }
    o.x = min(o.x, rand);                              // nie über die Zelle des nächsten Baums hinweg
  }
  return o;
}

// ---- Feuer ----
fn flackern(p: f32) -> f32 { return .82 + .3 * rau(vec3f(u.zeit * 1.9, p, 0.)).a + .16 * rau(vec3f(u.zeit * 5., p, 3.)).r; }
fn kraft() -> f32 { return .82 + .5 * u.traege + .22 * u.bass; }
fn flamme(p: vec3f) -> vec2f {                         // Dichte, Hitze
  let H = 2.35 * kraft(); let y = p.y - .16; if (y < 0. || y > H * 1.15) { return vec2f(0.); } let x = y / H;
  let auf = u.zeit * 2.5; let w1 = rau(vec3f(p.x * .8, y * .65 - auf * .42, p.z * .8)); let w2 = rau(vec3f(p.x * .8 + 9., y * .65 - auf * .42, p.z * .8 + 4.));
  let q = p.xz + vec2f(w1.r + .5 * w1.g, w2.r + .5 * w2.g) * (.1 + x * .55); let r = length(q);
  let breit = .62 * pow(1. - x * .82, .7) * smoothstep(-.14, .12, x); let n = fbm(vec3f(q.x * 2.1, y * 1.05 - auf, q.y * 2.1)) + .55 * rau(vec3f(q.x * 5., y * 2.1 - auf * 1.6, q.y * 5.) + 3.).a;
  let d = (1. - r / max(breit, .02)) + n * (.6 + 1.7 * x) - x * .75; return vec2f(smoothstep(0., .32, d) * smoothstep(-.04, .42, y), clamp(d * .8 + .35 - x * .32, 0., 1.4));
}
// Licht des Feuers aus drei Höhen: matt und als Glanz (Rauheit ra), dazu Widerschein von Rauch und Wald und Mondlicht im Rücken der Kamera
fn beleuchten(p: vec3f, n: vec3f, v: vec3f, al: vec3f, ra: f32, sch: f32, ao: f32) -> vec3f {
  var c = vec3f(0.); let a2 = ra * ra * ra * ra;
  for (var i = 0; i < 3; i++) {
    let fi = f32(i); let o = vec3f(.2 * rau(vec3f(u.zeit * 1.3, fi, 1.)).a, .45 + fi * .55, .2 * rau(vec3f(u.zeit * 1.3, fi, 7.)).a); let l0 = o - p; let d2 = dot(l0, l0); let l = l0 / sqrt(d2);
    let nl = max((dot(n, l) + .16) / 1.16, 0.); let h = normalize(l + v); let nh = max(dot(n, h), 0.); let m = nh * nh * (a2 - 1.) + 1.; let gl = a2 / (PI * m * m) * (.04 + .96 * pow(1. - max(dot(v, h), 0.), 5.)) * .3;
    c += glut(2.2 - fi * .18) * (al + gl) * nl / (d2 + .22) * flackern(fi) * (1.3 - fi * .3);
  }
  c *= kraft() * 11.5 * mix(.12, 1., sch); let r = length(p.xz);
  c += al * vec3f(1.05, .4, .12) * kraft() * exp(-r * .28) * (.62 + .38 * n.y) * ao * .62;
  c += al * vec3f(.2, .32, .62) * max(dot(n, normalize(vec3f(-.55, .75, -.8))), 0.) * ao * .42; return c;
}

// ---- Oberflächen ----
struct Stoff { al: vec3f, gl: vec3f, ra: f32 };
fn feinHolz(l: vec3f) -> f32 { return rau(vec3f(l.xy * 62., l.z * 5.)).a + .35 * rau(l * 45.).a; }
fn feinStein(p: vec3f) -> f32 { let q = p + h13(nr + 21.) * 5.; let narbe = min(rau(q * 26.).g + .06, 0.) + .7 * min(rau(q * 57.).r + .08, 0.); return .9 * rau(p * 15.).a + .75 * rau(p * 41.).a + 1.3 * narbe - 1.6 * riss(q); }
fn feinBoden(p: vec3f) -> f32 { return 1.1 * rau(p * 17.).a + .5 * rau(p * 43.).a; }
fn fein(p: vec3f, st: f32) -> f32 { if (st == 1.) { return feinHolz(imHolz(p, scheit(nr))); } if (st == 2.) { return feinStein(p); } if (st == 0.) { return feinBoden(p); } return rau(vec3f(p.x * 16., p.y * 3., p.z * 16.)).a; }

fn stoffHolz(p: vec3f, n: vec3f, i: f32) -> Stoff {
  let s = scheit(i); let l = imHolz(p, s); let innen = l.z / s.l; let r = length(l.xy); let stirn = smoothstep(.75, .95, abs(dot(n, s.n))); let fa = rau(vec3f(l.xy * 62., l.z * 5.)).a; let f = furchen(l, i);
  var al = mix(vec3f(.028, .018, .012), mix(vec3f(.15, .1, .066), vec3f(.24, .19, .145), smoothstep(-.2, .35, rau(l * 7. + i).a)), f) * (1. + .7 * fa); var ra = .85;
  if (birke(i)) { let strich = smoothstep(.12, .24, rau(vec3f(l.xy * 5., l.z * 34. + i * 5.)).r) * smoothstep(-.05, .2, rau(vec3f(l.xy * 8., l.z * 7.)).g + .08); al = mix(vec3f(.58, .53, .46) * (1. + .3 * rau(l * 9.).a), vec3f(.045, .035, .03), max(strich, .8 * smoothstep(.5, .12, f) * step(.1, rau(l * 3.3).r))); ra = .55; }
  var kern = stirn;                                     // freiliegendes Holz: Stirn und Spaltfläche
  if (gespalten(i)) { kern = max(kern, smoothstep(.7, .9, dot(n, normalize(cross(s.n, vec3f(0., 1., 0.))) * spaltrichtung(i).x + cross(normalize(cross(s.n, vec3f(0., 1., 0.))), s.n) * spaltrichtung(i).y))); }
  if (kern > 0.) {
    let e = r + .012 * rau(vec3f(l.xy * 11., i)).a; let ring = .5 + .5 * sin(e * 520. + 2. * rau(vec3f(l.xy * 6., i)).r); let strahl = smoothstep(.05, .0, abs(rau(vec3f(normalize(l.xy + 1e-4) * 6., i * 3.)).r)) * smoothstep(.02, .06, r);
    let faser = .5 + 1.3 * rau(vec3f(l.xy * 38., l.z * 1.6 + i)).a; let hell = mix(vec3f(.26, .145, .068), vec3f(.46, .3, .165), clamp(select(faser, ring, stirn > .5), 0., 1.)); let ast = length((vec2f(l.x, l.z - s.l * .34)) * vec2f(1.5, 1.));
    var kh = hell * (1. + .5 * fa) * (1. - .75 * strahl * stirn); kh *= mix(1., .4 + .3 * sin(ast * 420.), smoothstep(.034, .02, ast) * (1. - stirn)); kh = mix(kh, vec3f(.04, .026, .018), stirn * smoothstep(s.r * .9, s.r * .98, r)); al = mix(al, kh, kern); ra = mix(ra, .7, kern);
  }
  // verkohlt zur Mitte hin: Schollen mit Fugen, aus denen es glüht, obenauf Asche
  let brand = smoothstep(.34, .62, innen + .22 * rau(l * 5. + i).a); let saum = smoothstep(.16, .5, innen + .2 * rau(l * 5. + i).a); al = mix(al, al * vec3f(.3, .2, .15), saum);
  let z = zellen(vec2f(atan2(l.x, l.y) * s.r / .034, l.z / .06 + i * 7.) + .9 * vec2f(rau(l * 11. + i).a, rau(l * 11. + i + 5.).a)); let fuge = smoothstep(.2, .03, z.x);
  al = mix(al, vec3f(.017, .015, .015) * (1. + 1.6 * z.y) * (1. - .7 * fuge), brand); ra = mix(ra, .42, brand * (1. - fuge));
  let asche = brand * smoothstep(.1, .8, n.y) * smoothstep(.02, .3, rau(l * 13. + 4.).a + .1 * z.y) * (1. - fuge); al = mix(al, vec3f(.3, .285, .27) * (1. + .5 * fa), asche * .85); ra = mix(ra, .95, asche);
  let heiss = smoothstep(.42, .95, innen + .12 * rau(l * 4. + i * 3.).a); let atem = .55 + .75 * rau(vec3f(p.xz * 2.2, u.zeit * .55)).a + .7 * u.traege + .25 * u.bass;
  let gl = glut(1.15 + .75 * heiss) * brand * heiss * max(atem, .1) * (fuge * 6.5 + .5 * smoothstep(.55, 1., heiss) * (1. - asche)); return Stoff(al, gl, ra);
}
fn stoffStein(p: vec3f, n: vec3f, k: f32) -> Stoff {
  let z = h13(k + 21.); let q = p + z * 5.; let korn = rau(q * 46.); let fl = rau(q * 2.7).a; var al: vec3f; var ra = .78;
  if (z.x < .5) {                                       // Granit: Feldspat, Quarz, Glimmer
    al = mix(vec3f(.27, .25, .235), vec3f(.34, .27, .235), z.y) * (1. + .5 * fl); al = mix(al, vec3f(.46, .44, .41), .8 * smoothstep(.06, .26, korn.g)); al = mix(al, vec3f(.05, .048, .05), .85 * smoothstep(.1, .24, korn.b)); ra = mix(.7, .4, smoothstep(.1, .24, korn.b));
  } else if (z.x < .78) {                               // Sandstein, geschichtet
    let s = rau(vec3f(q.x * .8, q.y * 9. + 1.2 * rau(q * 2.).a, q.z * .8)); al = mix(vec3f(.19, .115, .07), vec3f(.4, .3, .2), smoothstep(-.16, .16, s.a)) * (1. + .7 * korn.b + .4 * korn.g); ra = .92;
  } else { al = vec3f(.085, .087, .094) * (1. + .9 * fl + .5 * korn.b); ra = .5; }                       // Basalt
  let ader = smoothstep(.022, .004, abs(rau(q * 1.9 + 7.).r + .12 * rau(q * 7.).a)) * step(z.x, .5); al = mix(al, vec3f(.6, .57, .52), ader * .8);
  al *= (1. - .85 * riss(q)) * (.72 + .28 * smoothstep(-.22, .02, rau(q * 26.).g)) * (.8 + .5 * smoothstep(-.3, .35, rau(q * 6.).a));
  let innen = dot(n, normalize(vec3f(-p.x, .25, -p.z))); let russ = smoothstep(.0, .85, innen + .5 * rau(q * 4.).a) * .72; al = mix(al, vec3f(.018, .016, .015), russ);
  let moos = smoothstep(.12, .42, rau(q * 3.1 + 3.).a + .3 * n.y - .55 * innen - .12) * smoothstep(.42, .7, z.z); al = mix(al, vec3f(.052, .078, .02) * (1. + 1.4 * rau(q * 30.).a), moos); ra = mix(ra, 1., max(moos, russ * .6));
  al = mix(al, vec3f(.05, .035, .024), smoothstep(.07, -.01, p.y - boden(p.xz) - .03 * korn.a)); return Stoff(al, vec3f(0.), ra);      // Erde am Fuß
}
fn nadeln(p: vec2f) -> f32 {                             // einzelne Kiefernnadeln, jede mit eigener Richtung
  var o = 0.; for (var k = 0; k < 4; k++) { let f = f32(k); let q = dreh(f * 1.3) * p * (9. + 2.3 * f) + f * 5.3; let i = floor(q); let h = h21(i + f * 17.); let w = h * 6.283; let d = vec2f(cos(w), sin(w)); let m = fract(q) - .5; let s = m - d * clamp(dot(m, d), -.4, .4); o = max(o, smoothstep(.045, .012, length(s)) * step(.3, h21(i + 7.)) * (.45 + .55 * h21(i + 29.))); } return o;
}
fn kiesel(p: vec2f) -> vec2f { let q = p + .05 * rau(vec3f(p * 7., 1.)).a; let z = zellen(q * 7.); return vec2f(smoothstep(0., .07, .1 + .28 * fract(z.y * 13.) - z.z) * step(.84, z.y), fract(z.y * 37.)); }
fn stoffBoden(p: vec3f, r: f32) -> Stoff {
  let k = rau(p * 17.); var al = mix(vec3f(.05, .034, .022), vec3f(.105, .075, .05), smoothstep(-.3, .35, rau(p * 3.).a)) * (1. + .8 * k.a); al = mix(al, vec3f(.17, .105, .055), .75 * nadeln(p.xz) * smoothstep(1.1, 1.9, r));
  let z = kiesel(p.xz); al = mix(al, mix(vec3f(.075, .068, .062), vec3f(.15, .135, .12), z.y) * (1. + .7 * k.a), z.x);
  let ae = smoothstep(1.25, .55, r + .35 * rau(p * 4.).a); al = mix(al, vec3f(.23, .22, .21) * (1. + .6 * k.a), ae); let g = zellen(p.xz * 15. + 1.6 * rau(p * 5.).a); let ko = ae * smoothstep(.0, .1, rau(p * 8. + 2.).a + .5 * (g.y - .5)) * smoothstep(.0, .12, g.x); al = mix(al, vec3f(.014, .013, .013), ko);
  let heiss = smoothstep(.85, .12, r); let gl = glut(1.2 + .65 * heiss) * heiss * (smoothstep(.16, .02, g.x) * 3.4 + .5 * smoothstep(-.1, .3, rau(p * 9.).a)) * (.45 + .9 * rau(vec3f(p.xz * 2.5, u.zeit * .4)).a + .7 * u.traege); return Stoff(al, max(gl, vec3f(0.)), .95);
}

fn funke(x: f32, r: vec3f, k: f32) -> vec3f {          // Bahn eines Funkens: aus der Glut hoch, oben weiter ausschwingend
  let hoch = .5 + pow(x, .8) * (2.3 + 2.6 * r.z); let w = r.y * 6.283; let weit = .12 + x * (.35 + .75 * r.x);
  return vec3f(cos(w) * weit + .24 * x * sin(x * 7. + k + u.uhr * .5), hoch, sin(w) * weit + .2 * x * cos(x * 6. + k * 1.7));
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let j = streu(pos.xy); let a = sin(u.uhr * .035) * .5; let ro = vec3f(sin(a) * 4.1, 1.2, -cos(a) * 4.1); let rd = kamera(uv, ro, vec3f(0., .93, 0.), 1.78);
  var t = 0.; var st = 0.; var tref = false; for (var i = 0; i < 130; i++) { let k = karte(ro + rd * t); if (k.x < .0009 * t) { tref = true; st = k.y; break; } t += k.x; if (t > 26.) { break; } }
  var c = mix(vec3f(.004, .007, .016), vec3f(.001, .002, .006), smoothstep(0., .5, rd.y)); let sk = rd * 90.; let si = floor(sk); let sr = h33(si); c += vec3f(.8, .9, 1.) * pow(sr.x, 40.) * smoothstep(.22, 0., length(fract(sk) - .5 - (sr - .5) * .5)) * 3. * smoothstep(.05, .4, rd.y);
  if (tref) {
    let p = ro + rd * t; let i = nr; let r = length(p.xz); let e = vec2f(.0014 + t * .0005, 0.);
    var n = normalize(vec3f(karte(p + e.xyy).x - karte(p - e.xyy).x, karte(p + e.yxy).x - karte(p - e.yxy).x, karte(p + e.yyx).x - karte(p - e.yyx).x)); let grob = n;
    if (t < 9.) { nr = i; let f = vec2f(.0035, 0.); let f0 = fein(p, st); let g = vec3f(fein(p + f.xyy, st), fein(p + f.yxy, st), fein(p + f.yyx, st)) - f0; n = normalize(n - (g - n * dot(g, n)) * select(.75, .55, st == 1.)); }
    var s = Stoff(vec3f(.05), vec3f(0.), .9); if (st == 1.) { s = stoffHolz(p, grob, i); } else if (st == 2.) { s = stoffStein(p, grob, i); } else if (st == 0.) { s = stoffBoden(p, r); } else { let k = abs(rau(vec3f(p.x * 9., p.y * 1.1 + floor((p.x + 1.1) / 2.2), p.z * 9.)).r); s.al = mix(vec3f(.03, .02, .014), vec3f(.13, .092, .068), smoothstep(0., .2, k)); }
    var sch = 1.; var ao = 1.;
    if (st < 2.5) {
      let oben = normalize(vec3f(-p.x, 1. - p.y, -p.z)); var x = .03; for (var q = 0; q < 14; q++) { let d = karte(p + grob * .012 + oben * x).x; sch = min(sch, 7. * d / x); x += clamp(d, .025, .3); if (x > r + .2 || sch < .02) { break; } } sch = clamp(sch, 0., 1.);
      ao = 0.; for (var q = 1; q < 5; q++) { let h = .035 * f32(q); ao += max(h - karte(p + grob * h).x, 0.) / h; } ao = clamp(1. - ao * .3, .08, 1.);
    }
    let f = beleuchten(p, n, -rd, max(s.al, vec3f(.003)), s.ra, sch, ao) + s.gl; c = mix(c, f, exp(-max(t - 6., 0.) * .1));
  } else { t = 26.; }
  // Flammen und Rauch entlang des Sehstrahls
  let ab = max(-dot(ro, rd) - 1.5, 0.); let bis = min(t, ab + 3.); if (bis > ab) {
    let N = 52; let ds = (bis - ab) / f32(N); var tr = 1.; var fl = vec3f(0.);
    for (var i = 0; i < N; i++) { let p = ro + rd * (ab + (f32(i) + j) * ds); if (length(p.xz) > 1.25) { continue; } let f = flamme(p); if (f.x > 0.) { let em = glut(1.15 + 1.25 * f.y) * pow(f.y + .12, 2.3) * 12.; fl += tr * em * f.x * ds; tr *= exp(-f.x * ds * 1.1); } }
    c = c * tr + fl;
  }
  // Funkenflug: wenige glühende Teilchen lösen sich aus den Flammen, steigen, treiben im Aufwind und verglühen
  for (var i = 0; i < 44; i++) {
    let k = f32(i); let r = h13(k + 5.); let l = 2.6 + 3.2 * r.x; let zz = u.zeit / l + r.y; let x = fract(zz); let r2 = h13(k + floor(zz) * 57.);
    if (r2.x > .72) { continue; }
    let o = funke(x, r2, k); let v = funke(x + .018, r2, k) - o; let q = o - ro; let tt = dot(q, rd); if (tt > t || tt < .5) { continue; }
    let w = q - rd * tt; let zug = v - rd * dot(v, rd); let h = clamp(-dot(w, zug) / max(dot(zug, zug), 1e-6), -1., 0.); let d = length(w + zug * h) / tt;     // kurze Leuchtspur gegen die Flugrichtung
    let hell = (.6 + .7 * u.traege) * smoothstep(0., .06, x) * pow(1. - x, 1.3) * (.65 + .35 * sin(u.zeit * (9. + 7. * r.z) + k * 3.));
    c += glut(2.25 - .85 * x) * hell * (smoothstep(.0021, .0005, d) * 11. + 1.6e-6 / (d * d + 7e-6));
  }
  return vec4f(c, 1.);
}`;
