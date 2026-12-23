// Effekt-Modus, Teil 2: Räume, die aus dem Klang selbst entstehen.
const einfach = (code) => async function (k) { const m = await k.modul(code, this.id); return { p: await k.zeichner(m) }; };

export const spektrum = {
  id: "spektrum", glaettung: .16, glanz: .15,
  bauen: einfach(/* wgsl */`
const B = 26.; const TAKT = .11;                      // halbe Zahl der Säulen, Sekunden je Reihe
fn hoehe(z: vec2f, bruch: f32) -> f32 {
  let b = (abs(z.x + .5) - .5) / B; if (b > 1.) { return 0.; } let alt = (z.y + bruch) * TAKT; if (alt < 0.) { return 0.; }
  let v = bandZeit(.015 + b * .9, alt); return (.06 + 7.6 * pow(v, 2.7)) * smoothstep(1., .75, b) * exp(-alt * .16) * select(1., smoothstep(0., 1., bruch), z.y < .5);
}
struct Treffer { t: f32, n: vec3f, z: vec2f, h: f32 };
fn lauf(ro: vec3f, rd: vec3f, bruch: f32, n: i32) -> Treffer {
  var o: Treffer; o.t = -1.; let H = 7.7; var t0 = 0.; if (ro.y > H) { if (rd.y >= 0.) { return o; } t0 = (H - ro.y) / rd.y; }
  let s = sign(rd.xz); let inv = 1. / max(abs(rd.xz), vec2f(1e-5)); var p = ro.xz + rd.xz * t0; var z = floor(p); var seite = (select(p - z, z + 1. - p, s > vec2f(0.))) * inv; var t = t0;
  for (var i = 0; i < n; i++) {
    let naechst = t0 + min(seite.x, seite.y); let h = hoehe(z, bruch); let y0 = ro.y + rd.y * t; let y1 = ro.y + rd.y * naechst;
    // Turm mit schmaler Gasse: Quader in der Zelle
    if (min(y0, y1) < h && h > 0.) {
      let m = vec3f(z.x + .5, h * .5, z.y + .5); let k = quader(ro - m, rd, vec3f(.4, h * .5, .4));
      if (k.x < k.y && k.x > t0) { let q = (ro + rd * k.x - m) / vec3f(.4, h * .5, .4); let a = abs(q); o.t = k.x; o.z = z; o.h = h; o.n = select(select(vec3f(0., 0., sign(q.z)), vec3f(0., sign(q.y), 0.), a.y > a.z), vec3f(sign(q.x), 0., 0.), a.x > a.y && a.x > a.z); return o; }
    }
    if (y1 < 0. && rd.y < 0.) { break; }
    if (seite.x < seite.y) { z.x += s.x; seite.x += inv.x; } else { z.y += s.y; seite.y += inv.y; } t = naechst; if (t > 90.) { break; }
  }
  return o;
}
fn farbeVon(z: vec2f) -> vec3f { return farb(abs(z.x + .5) / B * .82 + .02); }
fn himmel(rd: vec3f) -> vec3f { return farb(.12 + u.uhr * .01) * .05 * exp(-max(rd.y, 0.) * 5.) * (.4 + u.traege * 1.3) + vec3f(.001, .0015, .004); }
fn schein(p: vec3f, h: f32, z: vec2f, n: vec3f, rd: vec3f, bruch: f32) -> vec3f {
  let f = farbeVon(z); let v = clamp(h / 6., 0., 1.); let y = p.y / max(h, .02);
  let stock = smoothstep(.5, .32, abs(fract(p.y * 9.) - .5)) * .8 + .2;               // Leuchtzeilen im Glas
  let innen = f * stock * (pow(y, 2.2) * 1.7 + .05) * (.12 + v * 2.2); let oben = f * (.12 + 3.6 * v * v) + vec3f(1.) * v * v * v * .5;
  var c = select(innen, oben, n.y > .5); let fr = pow(1. - max(dot(-rd, n), 0.), 4.);
  var nb = vec3f(0.); for (var i = 0; i < 4; i++) { let o = array<vec2f, 4>(vec2f(1., 0.), vec2f(-1., 0.), vec2f(0., 1.), vec2f(0., -1.))[i]; let hh = hoehe(z + o, bruch); nb += farbeVon(z + o) * hh * hh * smoothstep(1.2, 0., abs(hh - p.y)); }
  return c + nb * .035 * select(1., .4, n.y > .5) + fr * himmel(reflect(rd, n)) * 3.;
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let vor = fract(u.zeit / TAKT); let bruch = vor;
  let a = sin(u.uhr * .06) * .38; let ro0 = vec3f(sin(a) * 13., 3.7 + sin(u.uhr * .045) * 1., -7.6); let rd = kamera(uv, ro0, vec3f(0., 2.1, 6.), 1.2);
  let ro = ro0 - vec3f(0., 0., vor);                    // die Stadt gleitet stetig nach hinten
  let tr = lauf(ro, rd, bruch, 110); var c = himmel(rd); let tb = select(1e3, -ro.y / rd.y, rd.y < 0.);
  if (tr.t > 0.) { let p = ro + rd * tr.t; c = mix(himmel(rd), schein(p, tr.h, tr.z, tr.n, rd, bruch), exp(-tr.t * .021)); }
  else if (tb < 80.) {
    let p = ro + rd * tb; let r = reflect(rd, vec3f(0., 1., 0.)); let q = lauf(p + vec3f(0., .001, 0.), r, bruch, 26); var s = himmel(r); if (q.t > 0.) { let pp = p + r * q.t; s = schein(pp, q.h, q.z, q.n, r, bruch) * exp(-q.t * .1); }
    let z = floor(p.xz); var nb = vec3f(0.); for (var y = -1; y <= 1; y++) { for (var x = -1; x <= 1; x++) { let zz = z + vec2f(f32(x), f32(y)); let h = hoehe(zz, bruch); let d = length(p.xz - zz - .5); nb += farbeVon(zz) * h * h * .06 / (.3 + d * d * 2.); } }
    c = mix(himmel(rd), nb * .5 + s * (.08 + .7 * pow(1. - max(-rd.y, 0.), 4.)), exp(-tb * .03));
  }
  return vec4f(c, 1.);
}`),
};

export const rabbithole = {
  id: "kaninchenbau", glaettung: .16, glanz: .13, vignette: .2,
  bauen: einfach(/* wgsl */`
fn mitte(z: f32) -> vec2f { return vec2f(sin(z * .21) * 1.05 + sin(z * .083 + 1.) * 1.5, cos(z * .17) * .8 + sin(z * .071) * 1.2); }
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let z0 = u.uhr * 3.2; let j = streu(pos.xy);
  let m0 = mitte(z0); let ro = vec3f(m0, z0); let zi = vec3f(mitte(z0 + 3.4), z0 + 3.4);
  let f = normalize(zi - ro); let nei = sin(u.uhr * .11) * .7; let up = vec3f(sin(nei), cos(nei), 0.); let r = normalize(cross(up, f)); let o = cross(f, r); let rd = normalize(uv.x * r + uv.y * o + f * .82);
  var c = vec3f(0.); var tr = 1.; var t = .12 + j * .05;
  for (var i = 0; i < 130; i++) {
    let p = ro + rd * t; let q = p.xy - mitte(p.z); let ra = length(q); let tiefe = p.z - z0;
    let wand = 1.28 + .16 * rau(vec3f(q / max(ra, .01) * 1.5, p.z * .35)).a; let ab = wand - ra;
    if (ab < 0.) { break; }
    let H = .98; var ds = max(ab - H, .0) * .75 + .02 + t * .0065;
    if (ab < H) {
      let th = atan2(q.y, q.x) + p.z * .16; let w = abs(fract(th / (2. * PI) * 2.) * 2. - 1.);                    // gespiegelt, damit nichts springt
      let sek = clamp(tiefe * .085, 0., 4.); let s = bandZeit(.02 + w * .86, sek); let wl = welle(fract(th / (2. * PI) + .5), sek * .6);
      let N = 72.; let M = 5.5; let zz = vec2f(th / (2. * PI) * N, p.z * M); let id = floor(zz); let ord = vec2f(mo(id.x, N), id.y); let k = h21(ord + 11.);
      let lang = H * clamp(.1 + .75 * s * (.45 + .75 * k) + wl * .22, .06, 1.); let h = ab / lang;
      if (h < 1.) {
        let bg = (vec2f(h21(ord + 3.), h21(ord + 5.)) - .5) * .5; let lo = fract(zz) - .5 - bg * h - vec2f(0., (h * h) * .28 * (k - .5)); let da = length(lo * vec2f(ra * 2. * PI / N * 11., 2.)); let dick = mix(.42, .1, h);
        let d = smoothstep(dick + .22, dick * .35, da) * 1.;
        if (d > .001) {
          let puls = pow(max(1. - abs(tiefe * .125 - u.phase) * 2.2, 0.), 2.) * u.traege;                      // Lichtwelle auf jeden Schlag
          let fa = mix(farb(w * .5 + p.z * .018), farb(w * .5 + p.z * .018 + .3), h); let le = pow(h, 2.4) * (1.1 + 5.5 * s * s) + .05 + puls * 2.4 * (.3 + h);
          let dd = min(d * 16. * ds, 1.); c += tr * dd * fa * le * exp(-t * .1) * smoothstep(.08, .7, t); tr *= 1. - dd * .85;
          if (tr < .02) { break; }
        }
        ds = min(ds, .018 + t * .0058);
      }
    }
    t += ds; if (t > 26.) { break; }
  }
  let ende = farb(z0 * .018 + .35) * (.05 + .55 * u.traege) + vec3f(.05) * u.schlag; c += tr * ende * smoothstep(8., 24., t);
  return vec4f(c * 1.25, 1.);
}`),
};

export const strudel = {
  id: "strudel", glaettung: .14, glanz: .17, vignette: .2,
  bauen: einfach(/* wgsl */`
fn sterne(d: vec3f) -> vec3f {
  var c = vec3f(0.); for (var k = 0; k < 2; k++) { let s = 60. + f32(k) * 70.; let p = d * s; let i = floor(p); let r = h33(i + f32(k) * 9.); let q = fract(p) - .5 - (r - .5) * .7; let m = pow(h31(i + 4.), 22.); c += glut(3. + 8. * r.x) * m * smoothstep(.12, .0, length(q)) * 9.; }
  let n = fbm(d * 2.2 + 3.) + .35 * fbm(d * 7.); c += mix(u.farbe[3].rgb, u.farbe[1].rgb, .5 + n) * pow(max(n + .22, 0.), 2.) * .085; return c;
}
const INNEN = 2.4; const AUSSEN = 11.5;
fn scheibe(p: vec3f, rd: vec3f) -> vec4f {
  let r = length(p.xz); if (r < INNEN || r > AUSSEN) { return vec4f(0.); } let x = (r - INNEN) / (AUSSEN - INNEN);
  let om = 5.2 / pow(r, 1.5); let ph = atan2(p.z, p.x);
  // Zwei Lagen, die sich ablösen: so wickelt sich das Muster nie endlos auf
  var g = 0.; for (var k = 0; k < 2; k++) { let zy = fract(u.uhr * .07 + f32(k) * .5); let a = ph + om * zy * 14. + 7. * log(r); let ge = 1. - abs(zy * 2. - 1.); let q = vec3f(cos(a) * 1.9, sin(a) * 1.9, r * 1.5 + f32(k) * 7.); g += ge * (.5 + 1.15 * fbm(q) + .6 * rau(q * vec3f(2.2, 2.2, 3.4)).a); }
  let arm = .5 + .5 * cos(ph * 3. + log(r) * 9. + u.uhr * 1.1); let s = band(.04 + (1. - x) * .76);
  let ring = .16 + 2.9 * s * s; let rand = smoothstep(0., .06, x) * smoothstep(1., .55, x);
  let schub = 1. + .75 * dot(normalize(vec3f(-p.z, 0., p.x)), -rd) / sqrt(r * .42);                          // zur Seite, die auf uns zukommt, heller
  let f = mix(farb(x * .85 + u.uhr * .012), vec3f(1., .93, .85), .55 * exp(-x * 9.)); let h = pow(max(g, 0.), 1.7) * mix(.55, 1.35, arm);
  return vec4f(f * h * ring * rand * pow(max(schub, .1), 2.6) * mix(3.8, .8, sqrt(x)), clamp(h * rand * 1.15, 0., .96));
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let w = u.uhr * .035; let e = .3 + .17 * sin(u.uhr * .05); let ab = 13.6 - 1.4 * u.traege;
  let ro = vec3f(sin(w) * cos(e), sin(e), -cos(w) * cos(e)) * ab; var rd = kamera(dreh(.22 * sin(u.uhr * .04)) * uv, ro, vec3f(0.), 1.32);
  var p = ro; var v = rd; let h2 = dot(cross(p, v), cross(p, v)); var c = vec3f(0.); var tr = 1.; var nah = 1e3; let j = streu(pos.xy);
  p += v * j * .1; var gef = false;
  for (var i = 0; i < 190; i++) {
    let r2 = dot(p, p); let r = sqrt(r2); nah = min(nah, r); if (r < 1.) { gef = true; break; } if (r > 26. && dot(p, v) > 0.) { break; }
    let ds = clamp(r * .085, .035, .6) * select(1., .55, abs(p.y) < .35 && r < 12.); let ac = -1.5 * h2 * p / (r2 * r2 * r); v += ac * ds; let q = p + v * ds;
    if (p.y * q.y < 0.) { let k = p.y / (p.y - q.y); let s = scheibe(mix(p, q, k), normalize(v)); c += tr * s.rgb; tr *= 1. - s.a; if (tr < .02) { break; } }
    // feiner leuchtender Dunst über der Scheibe
    let rh = length(p.xz); if (rh > INNEN && rh < AUSSEN) { let x = (rh - INNEN) / (AUSSEN - INNEN); c += tr * farb(x * .85 + u.uhr * .012) * exp(-abs(p.y) * 5.5) * .035 * ds * (1. - x) * (1. + 5. * u.traege); }
    p = q;
  }
  if (!gef) { c += tr * sterne(normalize(v)); }
  c += vec3f(1., .9, .8) * tr * exp(-pow((nah - 1.62) * 5., 2.)) * (.03 + .16 * u.traege) * select(1., 0., gef);   // Lichtring um die Mitte
  return vec4f(c, 1.);
}`),
};

export const lasertunnel = {
  id: "lasertunnel", glaettung: .16, glanz: .15, vignette: .15,
  bauen: einfach(/* wgsl */`
fn rauch(p: vec3f) -> f32 {
  let w = vec3f(0., u.zeit * .05, -u.zeit * .55); let v = vec3f(fbm(p * .4 + w * .4), fbm(p * .4 + 7.), fbm(p * .4 + 17.));
  return smoothstep(-.35, .6, fbm(p * .75 + v * 1.9 + w) + .45 * rau(p * 2.7 + v * 2.6 + w * 1.6).a + .22 * rau(p * 7. + v * 3. + w * 2.4).a);
}
fn radius(a: f32, k: f32) -> f32 {                     // Umriss des Kegels: Kreis, Blüte, Dreieck gehen weich ineinander über
  let g = u.takt * .0625 + k * .3; let e1 = .5 + .5 * sin(g * 2.1); let e2 = .5 + .5 * sin(g * 1.3 + 2.); let dr = u.uhr * .12 * select(-1., 1., k == 1.);
  return 1. + (.05 + .16 * u.bass) * e1 * cos((a + dr) * 6.) + .1 * e2 * cos((a - dr * 1.4) * 3.) + .03 * welle(fract(a / (2. * PI) + .5), 0.);
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let L = 13.; let ro = vec3f(sin(u.uhr * .09) * .45, cos(u.uhr * .07) * .35, 0.); let rd = kamera(uv, ro, vec3f(ro.xy * -.3, L), .95);
  let Q = vec3f(0., 0., L); var c = vec3f(0.); let zu = normalize(Q - ro);
  for (var k = 0; k < 3; k++) {
    let kk = f32(k); let oeffnung = .15 + kk * .125 + .035 * u.traege; let q = ro - Q; let a = atan2(rd.y, rd.x);
    // Schnitt Sehstrahl mit Kegel x²+y² = (oeffnung·R·(L−z))², Umriss R in zwei Schritten nachziehen
    var rr = radius(a, kk); var t = -1.; var p = vec3f(0.);
    for (var i = 0; i < 5; i++) {
      let m = oeffnung * rr; let A = dot(rd.xy, rd.xy) - m * m * rd.z * rd.z; let Bh = dot(q.xy, rd.xy) - m * m * q.z * rd.z; let D = dot(q.xy, q.xy) - m * m * q.z * q.z; let di = Bh * Bh - A * D; if (di < 0.) { break; }
      let s = sqrt(di); let t1 = (-Bh - s) / A; let t2 = (-Bh + s) / A; t = select(min(t1, t2), max(t1, t2), min(t1, t2) < .05); p = ro + rd * t; rr = mix(rr, radius(atan2(p.y, p.x), kk), .8);
    }
    if (t < .05 || p.z > L) { continue; }
    let w = atan2(p.y, p.x); let e = 1e-2; let dRa = (radius(w + e, kk) - radius(w - e, kk)) / (2. * e); let ur = vec2f(cos(w), sin(w)); let ut = vec2f(-ur.y, ur.x);
    let n = normalize(vec3f(ur - ut * dRa / max(rr, .2), oeffnung * rr)); let streif = 1. / max(abs(dot(n, rd)), .035); let ent = L - p.z;
    let teile = 5. + kk * 3.; let lauf = u.takt * .25 * select(-1., 1., k == 1) ; let seg = fract(w / (2. * PI) * teile + lauf); let ga = mix(1., .3 + .7 * smoothstep(0., .1, seg) * smoothstep(.66, .56, seg), smoothstep(.45, .9, .5 + .5 * sin(u.takt * .0982 + kk * 2.)));
    let s = bandZeit(.02 + .75 * abs(fract(w / PI) * 2. - 1.), ent * .025); let r = rauch(p);
    let rl = fract(ent * .22 - u.takt * .5 + kk * .33); let ring = pow(rl, 9.) * (.7 + 1.9 * u.traege) + .3 * smoothstep(.12, .0, abs(fract(ent * 1.32 + kk * .5) - .5));
    let f = mix(farb(kk * .25 + u.takt * .0156), farb(kk * .25 + .2 + u.takt * .0156), .5 + .5 * sin(w * 2. + u.uhr * .3));
    c += f * streif * ga * ((.018 + .34 * r * r) * (.35 + 1.3 * s) + ring * (.1 + .8 * r)) * .62 * (1. + 1.4 * exp(-ent * .35)) * smoothstep(.05, .9, t);
  }
  let d = length(cross(rd, Q - ro)); let r0 = rauch(ro + rd * 4.);
  c += farb(u.takt * .0156) * (.05 / (d * d * 6. + .05)) * (.12 + .5 * u.bass) * (.4 + r0) + vec3f(1.) * smoothstep(.09, .04, d) * 14.;
  return vec4f(c, 1.);
}`),
};
