// Effekt-Modus, Teil 1: Scheinwerfer, Röhren, Laser und Spiegelkugel als Licht im Raum mit Dunst.
const einfach = (code) => async function (k) { const m = await k.modul(code, this.id); return { p: await k.zeichner(m) }; };

export const kreuzlicht = {
  id: "kreuzlicht", glaettung: .1, glanz: .16,
  bauen: einfach(/* wgsl */`
const ZAHL = 16;
struct Lampe { o: vec3f, d: vec3f, f: vec3f, s: vec3f };
fn lampe(i: i32) -> Lampe {
  var l: Lampe; let oben = i < 8; let k = f32(select(i - 8, i, oben));
  let t = u.takt * .125 * 6.2832;                        // eine Schwenkung in acht Schlägen
  if (oben) {
    let s = select(-1., 1., i >= 4); let j = f32(i % 4);
    l.o = vec3f(s * (1.7 + j * 2.25), 6.55 - j * .12, 2.6 - j * .55);
    let a = sin(t + j * .55) * .42; let b = sin(t * .5 + j * .8) * .28;
    l.d = normalize(vec3f(-s * (.78 + a), -1., -.32 + b));
    l.f = u.farbe[(i / 4 + i32(floor(u.takt * .125)) * 1) % 4].rgb;
  } else {
    l.o = vec3f((k - 3.5) * 2.35, .15, 6.4 - abs(k - 3.5) * .7);
    l.d = normalize(vec3f(-(k - 3.5) * .07 + sin(t * .5 + k * .8) * .55, 1., -.42 + .22 * cos(t * .5 + k)));
    l.f = u.farbe[(i + 2) % 4].rgb;
  }
  let an = .35 + .65 * smoothstep(-.2, .5, sin(t * 2. + f32(i) * 2.399)) ;
  l.f *= an * (.55 + 1.1 * band(.04 + f32(i % 6) * .13)) * select(1.15, 1., oben);
  l.s = normalize(cross(l.d, vec3f(.3, .1, 1.)));
  return l;
}
var<private> L: array<Lampe, ZAHL>;
fn kegel(p: vec3f, i: i32) -> f32 {
  let l = L[i]; let q = p - l.o; let h = dot(q, l.d); if (h < 0.) { return 0.; }
  let r = q - h * l.d; let w = .05 + h * .135; let x = length(r) / w; if (x > 1.15) { return 0.; }
  // Lochscheibe: Speichen, die langsam drehen, geben dem Kegel seine Strahlen
  let a = atan2(dot(r, cross(l.d, l.s)), dot(r, l.s)) + u.uhr * .35 * select(-1., 1., i % 2 == 0);
  let loch = mix(1., smoothstep(-.35, .5, cos(a * 7.)) * smoothstep(.12, .3, x) * 1.7 + smoothstep(.22, .1, x), smoothstep(.4, 2.5, h));
  return smoothstep(1.1, .82, x) * loch * .06 / (w * w * 3. + .02) * exp(-h * .025);
}
fn dunst(p: vec3f) -> f32 { return max(.35 + 1.5 * fbm(p * vec3f(.5, .8, .5) + vec3f(u.zeit * .12, -u.zeit * .03, u.zeit * .07)), .05); }
// Je Lampe nur dort abtasten, wo der Sehstrahl wirklich durch ihren Kegel geht
fn weg(ro: vec3f, rd: vec3f, bis: f32, n: i32, j: f32) -> vec3f {
  var c = vec3f(0.); let k2 = 1. + .1553 * .1553;
  for (var i = 0; i < ZAHL; i++) {
    let l = L[i]; let q = ro - l.o + l.d * .371; let a = dot(rd, l.d); let b = dot(q, l.d);      // Spitze des Kegels liegt etwas hinter der Linse
    let A = 1. - a * a * k2; let B = dot(rd, q) - a * b * k2; let C = dot(q, q) - b * b * k2; let D = B * B - A * C; var t0 = 0.; var t1 = bis;
    if (A > 0.) { if (D < 0.) { continue; } let w = sqrt(D); t0 = max((-B - w) / A, 0.); t1 = min((-B + w) / A, bis); }
    else { let w = sqrt(max(D, 0.)); let x0 = (-B - w) / A; let x1 = (-B + w) / A; if (C < 0. && b > 0.) { t1 = min(bis, select(bis, min(x0, x1), min(x0, x1) > 0.)); } else { t0 = max(max(x0, x1), 0.); } }
    if (t1 <= t0) { continue; } let ds = (t1 - t0) / f32(n); var e = 0.; let zu = .55 + .9 * pow(max(-a, 0.), 3.);
    for (var s = 0; s < n; s++) { let p = ro + rd * (t0 + (f32(s) + j) * ds); let g = kegel(p, i); if (g > 0.) { e += g * dunst(p) * ds; } }
    c += l.f * e * zu;
  }
  return c * 36.;
}
fn linsen(ro: vec3f, rd: vec3f) -> vec3f {
  var c = vec3f(0.);
  for (var i = 0; i < ZAHL; i++) {
    let q = L[i].o - ro; let t = dot(q, rd); if (t < 0.) { continue; }
    let d = length(q - rd * t); let zu = max(dot(-rd, L[i].d), 0.);
    c += L[i].f * (smoothstep(.13, .1, d) * (2. + 26. * zu) + .0022 / (d * d + .006) * (.15 + 5. * pow(zu, 6.)));
  }
  return c;
}
fn traverse(ro: vec3f, rd: vec3f) -> f32 {              // Gitterträger unter der Decke als Umriss
  let t = (2.9 - ro.z) / rd.z; let p = ro + rd * t; let y = p.y - 6.95; if (abs(y) > .3 || t < 0.) { return 0.; }
  let z = abs(fract(p.x * 1.4) - .5) * 2.; return max(smoothstep(.2, .24, abs(y)), smoothstep(.09, .05, abs(y - (z - .5) * .5)));
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  for (var i = 0; i < ZAHL; i++) { L[i] = lampe(i); }
  let uv = sehfeld(pos.xy); let j = streu(pos.xy);
  let ro = vec3f(sin(u.uhr * .06) * .9, 1.3, -6.6); let rd = kamera(uv, ro, vec3f(0., 3.2, 2.), 1.5);
  let tb = select(1e9, -ro.y / rd.y, rd.y < 0.); let bis = min(tb, 21.);
  var c = weg(ro, rd, bis, 14, j) + linsen(ro, rd) * step(1., select(1., 0., tb < 11.));
  c = mix(c, c * .25, traverse(ro, rd) * step(rd.y, 1.));
  if (tb < 40.) {                                       // nasser Hallenboden: Flecken der Kegel und Spiegelbild
    let p = ro + rd * tb; let n = normalize(vec3f(rau(vec3f(p.xz * 1.6, 3.)).a * .05, 1., rau(vec3f(p.xz * 1.6, 9.)).a * .05));
    var fleck = vec3f(0.); for (var i = 0; i < 8; i++) { fleck += L[i].f * kegel(p, i) * max(-L[i].d.y, 0.); }
    let pl = .5 + .5 * smoothstep(-.2, .35, fbm(vec3f(p.xz * .7, 1.)));
    let r2 = reflect(rd, n); let fr = .06 + .8 * pow(1. - max(dot(-rd, n), 0.), 4.);
    c += (fleck * 9. * (.6 + .4 * rau(vec3f(p.xz * 6., 2.)).r) + (weg(p, r2, 14., 6, j) + linsen(p, r2)) * fr * pl * 1.6) * exp(-tb * .04);
  }
  return vec4f(c + vec3f(.0015, .002, .004), 1.);
}`),
};

export const lauflicht = {
  id: "lauflicht", glaettung: .14, glanz: .2,
  bauen: einfach(/* wgsl */`
fn staerke(i: vec2f, h: f32) -> vec4f {                 // Licht einer Röhre in der Höhe h (0 unten, 1 oben)
  let b = u.takt; let muster = i32(floor(b / 16.)) % 4; var w = 0.; let m = length(i); let z = i.x * .5 + i.y;
  if (muster == 0) { w = fract(z * .125 - b * .5); w = pow(w, 5.); }
  else if (muster == 1) { w = pow(.5 + .5 * cos(m * 1.1 - b * 3.1416), 6.); }
  else if (muster == 2) { w = pow(fract(h * .55 - b * .5 + h21(i + 7.) * .35), 7.) * 1.3; }
  else { w = pow(.5 + .5 * cos((atan2(i.y + .01, i.x) * 2. - b * 1.5708)), 7.); }
  let k = h21(i + 3.); let s = band(.03 + .8 * k);
  let saeule = smoothstep(s + .04, s - .04, h) * .55;   // jede Röhre zeigt zugleich ein eigenes Frequenzband
  let punkt = .35 + .65 * smoothstep(.5, .3, abs(fract(h * 26.) - .5));
  return vec4f(farb(z * .035 + b * .0156 + h * .12) * (w * 3.4 + saeule + .02), punkt);
}
fn roehren(ro: vec3f, rd: vec3f, bis: f32) -> vec3f {
  var c = vec3f(0.);
  for (var y = -4; y <= 4; y++) { for (var x = -5; x <= 5; x++) {
    let i = vec2f(f32(x), f32(y)); let hub = .55 * sin(u.uhr * .5 + i.x * .55 + i.y * .8);
    let a = vec3f(i.x * 1.5 + (h21(i) - .5) * .5, 1.05 + hub, i.y * 1.7 + (h21(i + 5.) - .5) * .5); let len = 2.7;
    let w = a - ro; let q = dot(w, rd); let k = rd.y; let n = 1. - k * k;       // engste Stelle zwischen Sehstrahl und Röhre
    let s = clamp((k * q - w.y) / max(n, 1e-4), 0., len); let t = q + k * s; if (t < .3 || t > bis) { continue; }
    let d = length(w + vec3f(0., s, 0.) - rd * t); let e = staerke(i, s / len);
    let nah = smoothstep(.3, 1.6, t);
    c += e.rgb * (smoothstep(.034, .02, d) * 5. * e.w + .0035 / (d * d + .004) * .7 + .009 / (d + .12)) * exp(-t * .07) * nah;
  } }
  return c;
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let a = u.uhr * .045;
  let ro = vec3f(sin(a) * 9.2, 1.45 + .35 * sin(u.uhr * .1), -cos(a) * 9.2); let rd = kamera(uv, ro, vec3f(0., 1.95, 0.), 1.25);
  let tb = select(1e3, -ro.y / rd.y, rd.y < 0.); var c = roehren(ro, rd, tb);
  if (rd.y < 0.) {
    let p = ro + rd * tb; let g = fbm(vec3f(p.xz * .55, 4.)); let nass = smoothstep(-.25, .2, g);
    let n = normalize(vec3f(rau(vec3f(p.xz * 2.2, u.zeit * .15)).a, 0., rau(vec3f(p.zx * 2.2, u.zeit * .15 + 5.)).a) * mix(.16, .035, nass) + vec3f(0., 1., 0.));
    c += roehren(p, reflect(rd, n), 1e3) * (.07 + .75 * pow(1. - max(-rd.y, 0.), 4.)) * mix(.45, 1., nass) * exp(-tb * .035);
  }
  let nebel = .5 + .9 * fbm(rd * 3. + vec3f(0., u.zeit * .04, 0.));
  c += farb(u.takt * .0156) * .012 * (.4 + u.traege) * max(nebel, 0.) * exp(-abs(rd.y) * 4.);
  return vec4f(c, 1.);
}`),
};

export const laserfaecher = {
  id: "laserfaecher", glaettung: .16, glanz: .14,
  bauen: einfach(/* wgsl */`
fn rauch(p: vec3f, fein: f32) -> f32 {
  let w = vec3f(u.zeit * .22, u.zeit * .03, -u.zeit * .12); let v = vec3f(fbm(p * .35 + w * .3), fbm(p * .35 + 9.), fbm(p * .35 + 21.));
  let g = fbm(p * .55 + v * 1.7 + w * .55) + .42 * rau(p * 2.1 + v * 2.6 + w).a + .2 * rau(p * 6.5 + v * 3. + w * 2.).a * fein;
  return smoothstep(-.28, .62, g);
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let ro = vec3f(sin(u.uhr * .07) * .7, 1.5, -7.); let rd = kamera(uv, ro, vec3f(0., 2.35, 3.), 1.2);
  var c = vec3f(0.); let t0 = u.takt * .0625 * 6.2832;
  // drei Geräte: links, Mitte, rechts; je zwei Lichtflächen, die sich langsam neigen
  for (var g = 0; g < 3; g++) {
    let s = f32(g) - 1.; let o = vec3f(s * 5.6, 3.1 - abs(s) * .9, 7.5); let zu = o - ro; let nahe = pow(max(dot(rd, normalize(zu)), 0.), 24.);
    for (var e = 0; e < 2; e++) {
      let k = f32(g * 2 + e); let nei = sin(t0 + k * 1.9) * .42 + (f32(e) - .5) * .5; let rol = sin(t0 * .5 + k * 2.3) * .6 + s * .35;
      let mitte = normalize(vec3f(-s * .55, -.12 + nei * .75, -1.)); let quer = normalize(vec3f(cos(rol), sin(rol), 0.) - mitte * dot(vec3f(cos(rol), sin(rol), 0.), mitte));
      let n = cross(mitte, quer); let nen = dot(rd, n); let t = dot(zu, n) / nen; if (t < .15) { continue; }
      let p = ro + rd * t; let q = p - o; let x = dot(q, mitte); let y = dot(q, quer); if (x < 0.) { continue; }
      let a = atan2(y, x); let weit = .28 + .5 * u.traege + .12 * sin(t0 * 2. + k); let len = length(q); if (abs(a) > weit) { continue; }
      let flaechig = smoothstep(.35, .75, sin(t0 * .5 + k * 1.1) * .5 + .5);             // wechselt weich zwischen Fläche und Einzelstrahlen
      let ns = 9.; let ab = abs(fract((a / weit * .5 + .5) * ns) - .5) / ns * weit * 2. * len; let br = .012 + .0009 * len + .5 * length(fwidthErsatz(t));
      let strahl = smoothstep(br * 1.8, br * .4, abs(ab - 0.) ) * 7.;
      let rand = smoothstep(weit, weit - .012, abs(a)); let kante = smoothstep(.02, 0., abs(abs(a) - weit + .012)) * 2.5;
      let r = rauch(p, 1.); let dichte = min(1. / max(abs(nen), .05), 9.);
      let puls = .5 + .9 * bandZeit(.02 + abs(a) / weit * .7, len * .02);               // Klang läuft vom Gerät nach außen
      let f = mix(u.farbe[(g + e) % 4].rgb, u.farbe[(g + e + 1) % 4].rgb, .5 + .5 * a / weit);
      c += f * (mix(strahl * (.25 + r), (.16 + 1.9 * r * r), flaechig) + kante * (.4 + r)) * rand * dichte * puls * (.32 + 2.2 * nahe) / (1. + len * .13) * .3 * smoothstep(.15, 2.2, t);
    }
    let d = length(zu - rd * dot(zu, rd)); c += u.farbe[g].rgb * (.004 / (d * d + .0025)) * (.5 + u.bass) + vec3f(1.) * smoothstep(.055, .03, d) * 8.;
  }
  let grund = rauch(ro + rd * 6., 0.); c += (u.farbe[0].rgb + u.farbe[1].rgb) * .006 * grund * (.4 + u.traege);
  if (rd.y < 0.) { let p = ro + rd * (-ro.y / rd.y); c += farb(p.x * .05 + .2) * .014 * exp(-length(p - vec3f(0., 0., 5.)) * .2) * (.5 + rau(vec3f(p.xz * 3., 0.)).a) * u.traege * 6.; }
  return vec4f(c, 1.);
}
fn fwidthErsatz(t: f32) -> vec2f { return vec2f(t / u.res.y * 1.4, 0.); }`),
};

export const spiegelkugel = {
  id: "spiegelkugel", glaettung: .07, glanz: .16,
  bauen: einfach(/* wgsl */`
const REIHEN = 26.; const C = vec3f(0., 3.55, -.9); const R = .84; const RAUM = vec3f(7.5, 3., 7.5);
fn strahler(i: i32) -> vec3f { return array<vec3f, 4>(vec3f(-6.6, 5.2, -5.5), vec3f(6.6, 5.4, -5.), vec3f(-6.2, 1.2, 6.), vec3f(6.4, 4.8, 6.4))[i]; }
fn lf(i: i32) -> vec3f { return mix(vec3f(1.), u.farbe[i].rgb, .82) * (.7 + .9 * band(.05 + f32(i) * .2)); }
struct Platte { n: vec3f, k: vec2f, rand: f32 };
fn platte(nW: vec3f) -> Platte {                       // welches Plättchen sitzt an dieser Stelle der gedrehten Kugel
  let dr = u.uhr * .16; let xz = dreh(dr) * nW.xz; let n = vec3f(xz.x, nW.y, xz.y);
  let th = acos(clamp(n.y, -1., 1.)); let re = clamp(floor(th / PI * REIHEN), 0., REIHEN - 1.); let tc = (re + .5) / REIHEN * PI;
  let sp = max(floor(2. * REIHEN * sin(tc)), 3.); let ph = atan2(n.z, n.x) / (2. * PI) + .5; let co = floor(ph * sp); let pc = ((co + .5) / sp - .5) * 2. * PI;
  var o: Platte; o.k = vec2f(re, co); let w = (h33(vec3f(re, co, 1.)) - .5) * .022;                    // kein Plättchen sitzt ganz gerade
  let m = normalize(vec3f(sin(tc) * cos(pc), cos(tc), sin(tc) * sin(pc)) + w); let zz = m.xz * dreh(dr); o.n = vec3f(zz.x, m.y, zz.y);
  let fu = abs(vec2f(fract(th / PI * REIHEN), fract(ph * sp)) - .5); o.rand = smoothstep(.5, .43, max(fu.x, fu.y)); return o;
}
fn kugellicht(p: vec3f) -> vec3f {                     // Licht der Kugel an einem Punkt im Raum
  let q = p - C; let D = length(q); let d = q / D; if (D < R) { return vec3f(0.); } var c = vec3f(0.);
  for (var i = 0; i < 4; i++) {
    let l = normalize(strahler(i) - C); let n = normalize(d + l); if (dot(n, l) < .06) { continue; }
    let pl = platte(n); let r = reflect(-l, pl.n); let o = p - (C + pl.n * R); let ax = dot(o, r); if (ax < 0.) { continue; }
    let s = o - ax * r; let g = R * PI / REIHEN * .46 + ax * .0085;                                    // Größe des Plättchens plus leichte Streuung
    let a = normalize(cross(r, vec3f(0., 1., .01))); let b = cross(r, a); let e = max(abs(dot(s, a)), abs(dot(s, b)));
    c += lf(i) * smoothstep(g * 1.12, g * .72, e) * dot(n, l) * (.0125 / (g * g));
  }
  return c;
}
fn dunst(p: vec3f) -> f32 { return max(.45 + 1.3 * fbm(p * .6 + vec3f(u.zeit * .06, 0., u.zeit * .04)), .1); }
fn wand(p: vec3f, n: vec3f) -> vec3f {
  let e = fract(p * vec3f(.4, .3333, .4) + .5); var fuge = 1.;
  if (abs(n.y) < .5) { let h = select(e.x, e.z, abs(n.x) > .5); fuge = smoothstep(0., .012, abs(h - .5)) * smoothstep(0., .012, abs(e.y - .5)); }
  let al = (.55 + .25 * rau(p * 1.7).a) * mix(.35, 1., fuge); let zu = C - p; let l2 = dot(zu, zu);
  let streuung = .5 * max(dot(n, zu), 0.) / (l2 * sqrt(l2)) * (lf(0) + lf(1) + lf(2) + lf(3)) * .1;
  return al * (kugellicht(p) * 1.15 * max(dot(n, normalize(zu)), .15) + streuung + vec3f(.004, .005, .009));
}
fn raum(ro: vec3f, rd: vec3f) -> vec4f { let m = vec3f(0., 3., 0.); let h = quader(ro - m, rd, RAUM); return vec4f(ro + rd * h.y, h.y); }
fn wandn(p: vec3f) -> vec3f { let q = (p - vec3f(0., 3., 0.)) / RAUM; let a = abs(q); if (a.x > a.y && a.x > a.z) { return vec3f(-sign(q.x), 0., 0.); } if (a.y > a.z) { return vec3f(0., -sign(q.y), 0.); } return vec3f(0., 0., -sign(q.z)); }
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let j = streu(pos.xy); let ro = vec3f(sin(u.uhr * .05) * 1.6, 1.7, -6.6); let rd = kamera(uv, ro, vec3f(0., 2.95, .6), 1.2);
  let w = raum(ro, rd); let hk = kugel(ro, rd, C, R); var bis = w.w; var c: vec3f;
  if (hk.x < 1e8 && hk.x > 0.) {
    bis = hk.x; let p = ro + rd * hk.x; let pl = platte((p - C) / R); let r = reflect(rd, pl.n); let z = raum(p, r); c = wand(z.xyz, wandn(z.xyz)) * 2.6 + (lf(0) + lf(1) + lf(2) + lf(3)) * .018 * (1. + r.y);
    for (var i = 0; i < 4; i++) { let l = normalize(strahler(i) - C); let tr = dot(r, l); c += lf(i) * (pow(max(tr, 0.), 900.) * 60. + pow(max(tr, 0.), 24.) * 1.1); }
    c = c * mix(.05, 1., pl.rand);
  } else {
    let n = wandn(w.xyz); c = wand(w.xyz, n);
    if (n.y > .5) { let r = reflect(rd, normalize(n + vec3f(rau(w.xyz * 4.).r, 0., rau(w.zyx * 4.).r) * .012)); let z = raum(w.xyz + r * .01, r); let f = .05 + .75 * pow(1. - max(-rd.y, 0.), 5.); let hk2 = kugel(w.xyz, r, C, R);
      c += select(wand(z.xyz, wandn(z.xyz)), vec3f(.5), hk2.x < 1e8) * f; }
    let st = length((ro - C).xz + rd.xz * dot((C - ro).xz, rd.xz) / dot(rd.xz, rd.xz)); let hy = ro.y + rd.y * dot((C - ro).xz, rd.xz) / dot(rd.xz, rd.xz); if (st < .012 && hy > C.y) { c = vec3f(.02); }
  }
  // Dunst: Stützstellen dichter an der Kugel, dort liegen die Strahlen eng
  let tm = dot(C - ro, rd); let ab = max(length(C - ro - rd * tm), .05); let a0 = atan2(-tm, ab); let a1 = atan2(bis - tm, ab); var v = vec3f(0.); let N = 36;
  for (var i = 0; i < N; i++) { let a = mix(a0, a1, (f32(i) + j) / f32(N)); let t = tm + ab * tan(a); let ge = (a1 - a0) / f32(N) * ab / (cos(a) * cos(a)); let p = ro + rd * t; v += kugellicht(p) * dunst(p) * ge; }
  c += v * .085;
  for (var i = 0; i < 4; i++) {                        // die Strahler selbst und ihre Kegel zur Kugel
    let o = strahler(i); let zu = C - o; let len = length(zu); let ax = zu / len; let q = o - ro; let k = dot(rd, ax); let s = clamp((dot(q, rd) * k - dot(q, ax)) / max(1. - k * k, 1e-3), 0., len);
    let t = dot(q + ax * s, rd); if (t < 0. || t > bis) { continue; } let d = length(q + ax * s - rd * t); let br = .06 + s / len * R * .95; c += lf(i) * exp(-d * d / (br * br) * 1.6) * .02 / br * dunst(ro + rd * t);
    let dl = length(q - rd * dot(q, rd)); if (dot(q, rd) > 0. && dot(q, rd) < bis) { c += lf(i) * (smoothstep(.12, .09, dl) * 6. + .003 / (dl * dl + .004)); }
  }
  return vec4f(c, 1.);
}`),
};
