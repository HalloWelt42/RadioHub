// Chill-Modus, Teil 1: Feuer, Himmel und Wasser.
const einfach = (code) => async function (k) { const m = await k.modul(code, this.id); return { p: await k.zeichner(m) }; };

export const lagerfeuer = {
  id: "lagerfeuer", glaettung: .2, glanz: .16,
  bauen: einfach(/* wgsl */`
const HOLZ = 6;
fn scheit(i: i32) -> array<vec3f, 2> {
  let a = f32(i) * 1.0472 + .3 * h11(f32(i)); let d = vec2f(cos(a), sin(a));
  return array<vec3f, 2>(vec3f(d.x * .95, .1, d.y * .95), vec3f(-d.x * .08, .52 + .1 * h11(f32(i) + 4.), -d.y * .08));
}
fn boden(p: vec2f) -> f32 { return .055 * fbm(vec3f(p * 1.1, 2.)) + .018 * rau(vec3f(p * 5., 5.)).a - .05 * exp(-dot(p, p) * 1.6); }
fn karte(p: vec3f) -> vec2f {                          // Abstand, Stoff: 0 Boden, 1 Holz, 2 Stein, 3 Baum
  var o = vec2f((p.y - boden(p.xz)) * .8, 0.); let r = length(p.xz);
  if (r < 2.2) {
    for (var i = 0; i < HOLZ; i++) { let s = scheit(i); let ba = s[1] - s[0]; let h = clamp(dot(p - s[0], ba) / dot(ba, ba), 0., 1.); let q = p - s[0] - ba * h; let rinde = .012 * rau(vec3f(atan2(q.y, q.x + q.z) * 2., h * 2.5, f32(i)) * 3.).a; let d = length(q) - .1 - rinde; if (d < o.x) { o = vec2f(d * .8, 1. + h * .5); } }
    let n = 13.; let a = atan2(p.z, p.x); let k = floor(a / (2. * PI) * n + .5); let w = k / n * 2. * PI; let z = h13(mo(k, n) + 3.); let c = vec3f(cos(w), 0., sin(w)) * (1.42 + .12 * z.x) + vec3f(0., .06, 0.); let e = vec3f(.2 + .07 * z.y, .15 + .06 * z.z, .19); let q = (p - c) / e; let d = (length(q) - 1.) * .14 + .02 * rau(p * 3. + z * 5.).a; if (d < o.x) { o = vec2f(d, 2.); }
  }
  if (r > 5.) { let z = floor((p.xz + 1.1) / 2.2); let j = (vec2f(h21(z), h21(z + 9.)) - .5) * 1.2; let q = p.xz + 1.1 - (z + .5) * 2.2 - j; let d = length(q) - .12 - .1 * h21(z + 3.) - .03 * rau(vec3f(q * 4., p.y * .8)).a; if (d < o.x && length((z + .5) * 2.2 + j) > 6.) { o = vec2f(d * .6, 3.); } }
  return o;
}
fn flackern(p: f32) -> f32 { return .82 + .3 * rau(vec3f(u.zeit * 1.9, p, 0.)).a + .16 * rau(vec3f(u.zeit * 5., p, 3.)).r; }
fn kraft() -> f32 { return .82 + .5 * u.traege + .22 * u.bass; }
fn flamme(p: vec3f) -> vec2f {                         // Dichte, Hitze
  let H = 2.35 * kraft(); let y = p.y - .12; if (y < 0. || y > H * 1.15) { return vec2f(0.); } let x = y / H;
  let auf = u.zeit * 2.5; let w1 = rau(vec3f(p.x * .8, y * .65 - auf * .42, p.z * .8)); let w2 = rau(vec3f(p.x * .8 + 9., y * .65 - auf * .42, p.z * .8 + 4.));
  let q = p.xz + vec2f(w1.r + .5 * w1.g, w2.r + .5 * w2.g) * (.1 + x * .55); let r = length(q);
  let breit = .66 * pow(1. - x * .82, .7) * smoothstep(-.12, .1, x) ; let n = fbm(vec3f(q.x * 2.1, y * 1.05 - auf, q.y * 2.1)) + .55 * rau(vec3f(q.x * 5., y * 2.1 - auf * 1.6, q.y * 5.) + 3.).a;
  let d = (1. - r / max(breit, .02)) + n * (.55 + 1.7 * x) - x * .75; return vec2f(smoothstep(0., .32, d), clamp(d * .8 + .35 - x * .32, 0., 1.4));
}
fn licht(p: vec3f, n: vec3f) -> vec3f {
  var c = vec3f(0.); for (var i = 0; i < 3; i++) { let y = .4 + f32(i) * .55; let o = vec3f(.18 * rau(vec3f(u.zeit * 1.3, f32(i), 1.)).a, y, .18 * rau(vec3f(u.zeit * 1.3, f32(i), 7.)).a); let l = o - p; let d2 = dot(l, l); c += glut(2.15 - f32(i) * .2) * (max(dot(n, l) / sqrt(d2), 0.) * .85 + .1) / (d2 + .22) * flackern(f32(i)) * (1.3 - f32(i) * .3); }
  return c * kraft() * 3.6;
}
fn funke(x: f32, r: vec3f, k: f32) -> vec3f {          // Bahn eines Funkens: aus der Glut hoch, oben weiter ausschwingend
  let hoch = .5 + pow(x, .8) * (2.3 + 2.6 * r.z); let w = r.y * 6.283; let weit = .12 + x * (.35 + .75 * r.x);
  return vec3f(cos(w) * weit + .24 * x * sin(x * 7. + k + u.uhr * .5), hoch, sin(w) * weit + .2 * x * cos(x * 6. + k * 1.7));
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let j = streu(pos.xy); let a = sin(u.uhr * .035) * .5; let ro = vec3f(sin(a) * 4.5, 1.05, -cos(a) * 4.5); let rd = kamera(uv, ro, vec3f(0., 1.12, 0.), 1.72);
  var t = 0.; var st = 0.; var tref = false; for (var i = 0; i < 110; i++) { let k = karte(ro + rd * t); if (k.x < .0012 * t) { tref = true; st = k.y; break; } t += k.x; if (t > 26.) { break; } }
  var c = mix(vec3f(.004, .007, .016), vec3f(.001, .002, .006), smoothstep(0., .5, rd.y)); let sk = rd * 90.; let si = floor(sk); let sr = h33(si); c += vec3f(.8, .9, 1.) * pow(sr.x, 40.) * smoothstep(.22, 0., length(fract(sk) - .5 - (sr - .5) * .5)) * 3. * smoothstep(.05, .4, rd.y);
  if (tref) {
    let p = ro + rd * t; let e = vec2f(.0025 + t * .0006, 0.); let n = normalize(vec3f(karte(p + e.xyy).x - karte(p - e.xyy).x, karte(p + e.yxy).x - karte(p - e.yxy).x, karte(p + e.yyx).x - karte(p - e.yyx).x));
    var al = vec3f(.05, .036, .024) * (1. + .9 * rau(p * 5.).a); var gl = vec3f(0.); let r = length(p.xz);
    if (st >= 1. && st < 2.) {
      let k = rau(p * vec3f(6., 6., 6.)); al = vec3f(.05, .028, .016) * (1. + k.a); let heiss = smoothstep(.9, .15, length(p - vec3f(0., .22, 0.))); let riss = smoothstep(.16, .0, abs(k.g + .3 * k.b));
      gl = glut(1.25 + .75 * heiss) * pow(heiss, 1.6) * (riss * 5.5 + .35) * (.7 + .5 * rau(vec3f(p.xz * 2., u.zeit * .7)).a + .8 * u.traege); al *= 1. - heiss * .8;
    } else if (st == 2.) { al = vec3f(.085, .08, .078) * (1. + .8 * rau(p * 4.).a); } else if (st == 3.) { al = vec3f(.085, .06, .045) * (1. + .8 * rau(vec3f(p.x * 5., p.y * 1.2, p.z * 5.)).a); }
    else { let g = smoothstep(1., .1, r) * smoothstep(-.12, .3, rau(vec3f(p.xz * 5., u.zeit * .12)).a); gl = glut(1.55) * g * 2.6 * (.6 + .8 * u.traege); }
    let oben = normalize(vec3f(-p.x, .9 - p.y, -p.z)); var sch = 1.; var s = .05; if (st < 2.5) { for (var i = 0; i < 14; i++) { let d = karte(p + n * .01 + oben * s).x; sch = min(sch, 7. * d / s); s += clamp(d, .03, .3); if (s > r + .2 || sch < .02) { break; } } }
    let f = al * licht(p, n) * mix(.18, 1., clamp(sch, 0., 1.)) * 3.2 + gl + al * vec3f(.012, .02, .045); c = mix(c, f, exp(-max(t - 6., 0.) * .1));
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
}`),
};

export const polarlicht = {
  id: "polarlicht", glaettung: .1, glanz: .12, belichtung: 1.1,
  bauen: einfach(/* wgsl */`
fn falte(p: vec2f) -> f32 {                            // Grundriss der Vorhänge: schmale, gewundene Bänder
  let t = u.uhr * .05; let w = vec2f(rau(vec3f(p * .55, t)).a, rau(vec3f(p * .55 + 7., t)).a); let q = p + w * 1.5; let n = rau(vec3f(q * vec2f(.42, .9), t * .7)).r + .28 * rau(vec3f(q * vec2f(1.1, 1.9), t * 1.6 + 4.)).r;
  let b = 1. - smoothstep(0., .16, abs(n + .02)); let st = .5 + .85 * rau(vec3f(q.x * 6.5, q.y * 1.4, u.uhr * .32)).g + .45 * rau(vec3f(q.x * 17., q.y * 3., u.uhr * .5)).r;
  return b * b * max(st, .04) * smoothstep(-.42, .3, rau(vec3f(p * .22, t * .5 + 9.)).a + .22 * u.traege);
}
fn aurora(rd: vec3f, j: f32) -> vec3f {
  if (rd.y < .02) { return vec3f(0.); } var c = vec3f(0.); let N = 54;
  for (var i = 0; i < N; i++) {
    let x = (f32(i) + j) / f32(N); let h = 1. + 1.9 * x * x; let t = h / (rd.y + .06); let p = rd.xz * t; if (length(p) > 15.) { continue; } let d = falte(p * .62 + vec2f(u.uhr * .012, 0.));
    // unten Stickstoffsaum in Rosa, darüber Sauerstoff grün, oben rot bis violett
    let gr = vec3f(.05, 1., .32) * exp(-x * 4.2) * smoothstep(.0, .06, x); let ro = vec3f(.55, .06, .42) * exp(-pow((x - .5) * 2.8, 2.)) * .42; let sa = vec3f(.85, .12, .5) * smoothstep(.055, 0., x) * (.25 + 1.8 * u.hoehe);
    c += d * (gr + ro + sa) * x * 2.4 * exp(-length(p) * .11) ;
  }
  return c / f32(N) * 21. * (.6 + .95 * u.traege) * smoothstep(.02, .16, rd.y);
}
fn sterne(rd: vec3f) -> vec3f { var c = vec3f(0.); for (var k = 0; k < 3; k++) { let q = rd * (70. + f32(k) * 55.); let i = floor(q); let r = h33(i + f32(k) * 31.); let m = pow(h31(i + 5.), 30.); let f = .75 + .35 * sin(u.zeit * (2. + 5. * r.y) + r.z * 40.) * smoothstep(.6, .1, rd.y); c += glut(3.5 + 7. * r.x) * m * f * smoothstep(.17, 0., length(fract(q) - .5 - (r - .5) * .6)) * 5.; } return c; }
fn kamm(x: f32, k: f32) -> f32 { var h = 0.; var a = .5; var f = 1.; for (var i = 0; i < 5; i++) { h += a * (1. - abs(rau(vec3f(x * f, k * 7.7, k * 3.1)).r) * 2.1); a *= .47; f *= 2.13; } return h; }
fn himmel(rd: vec3f, j: f32, mitSternen: f32) -> vec3f {
  let az = atan2(rd.x, rd.z); let ho = rd.y; let n = mix(vec3f(.004, .012, .022), vec3f(.0012, .0028, .009), smoothstep(0., .5, ho)) + vec3f(.004, .02, .014) * exp(-abs(ho) * 7.) * (.6 + u.traege); var c = n; var frei = 1.;
  let h1 = .028 + .16 * max(kamm(az * 2.3, 1.) - .32, 0.); let h2 = .002 + .13 * max(kamm(az * 3.4 + 3., 2.) - .42, 0.);
  let w = 1.6 / u.res.y; let b1 = smoothstep(h1 - w, h1 + w, ho); let b2 = smoothstep(h2 - w, h2 + w, ho); frei = b1 * b2;
  if (frei > 0.) { c = n + aurora(rd, j) + sterne(rd) * mitSternen; }
  let s1 = kamm(az * 2.3 + .006, 1.) - kamm(az * 2.3 - .006, 1.); let schnee = smoothstep(-.3, .35, rau(vec3f(az * 14., ho * 40., 3.)).a * .8 + (ho - h1 * .45) * 9.);
  let berg = (vec3f(.004, .0065, .011) + vec3f(.012, .06, .036) * schnee * clamp(.6 + s1 * 5., .25, 1.1) * (.35 + u.traege * .8)); c = mix(mix(berg, c, b1), c, b1); c = mix(berg * .32, c, b2); return c;
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let j = streu(pos.xy); let ro = vec3f(0., 1.5, 0.); let rd = kamera(uv, ro, ro + vec3f(sin(u.uhr * .012) * .5, .33, 1.), 1.05); var c: vec3f;
  if (rd.y > 0.) { c = himmel(rd, j, 1.); } else {
    let t = -ro.y / min(rd.y, -.0008); let p = ro.xz + rd.xz * t; let f = exp(-t * .02); let k = vec3f(p * vec2f(.7, 1.5), u.zeit * .22); let n = normalize(vec3f((rau(k).a + .5 * rau(k * 3.1).a) * .035 * f, 1., (rau(k + 13.).a + .5 * rau(k * 3.1 + 5.).a) * .075 * f)); var r = reflect(rd, n); r.y = abs(r.y);
    let fr = .1 + .85 * pow(1. - max(-dot(rd, n), 0.), 4.); c = himmel(r, j, .5) * fr + vec3f(.0006, .0018, .0032);
    let ufer = smoothstep(2.6, 1.9, t - .8 * rau(vec3f(p * 1.4, 1.)).a - .5 * sin(p.x * .9)); let kies = rau(vec3f(p * 9., 0.)).a; c = mix(c, vec3f(.0025, .0045, .005) * (1. + 1.6 * kies), ufer);
  }
  return vec4f(c, 1.);
}`),
};

export const sternenhimmel = {
  id: "sternenhimmel", glaettung: .12, glanz: .12, belichtung: 1.2, vignette: .3,
  bauen: einfach(/* wgsl */`
const F = vec3f(0., .425, .905); const BD = vec3f(-.52, .772, -.363);        // Blickmitte und Verlauf des Bandes durch das Bild
var<private> fein: f32 = 1.;                                                    // Winkel je Bildpunkt, damit Sterne überall gleich groß und rund sind
fn sterne(d: vec3f, dichte: f32, ho: f32) -> vec3f {
  var c = vec3f(0.); let px = 1.05 / u.res.y * fein;
  for (var k = 0; k < 5; k++) {
    let s = array<f32, 5>(17., 34., 70., 130., 230.)[k]; let i = floor(d * s); let r = h33(i + f32(k) * 17.); if (r.x > mix(.1, .75, dichte * smoothstep(0., 3., f32(k)))) { continue; }
    let l = normalize(i + .5 + (h33(i + f32(k) * 5. + 2.) - .5) * .42); let w = length(cross(d, l)); let g = h31(i + 9.); let m = (.12 + 1.6 * pow(g, 9.)) * array<f32, 5>(1.5, .85, .42, .2, .1)[k];
    let fl = 1. + (.3 + .9 * u.hoehe) * sin(u.zeit * (2.5 + 6. * r.y) + r.z * 60.) * mix(.35, 1., smoothstep(.5, .03, ho)); let f = mix(vec3f(1.), glut(mix(2.6, 11.8, pow(r.z, 1.4))), .95); let br = px * (1. + .55 * m);
    let hof = m * m * .0000085 / (w * w + .000012) * smoothstep(.2 / s, .02 / s, w);
    c += f * max(fl, .15) * (m * exp(-w * w / (br * br)) * 4.5 + hof);
  }
  return c;
}
fn milch(d: vec3f) -> vec4f {                          // Farbe, Dichte: Sternwolken, davor Staub, der Blau stärker schluckt als Rot
  let pol = normalize(cross(F, BD)); let kern = normalize(F - .2 * BD); let w = vec3f(fbm(d * 2.6), fbm(d * 2.6 + 5.), fbm(d * 2.6 + 11.));
  let b = dot(d, pol) + .035 * w.x; let na = length(d - kern * dot(d, kern)); let bauch = exp(-na * na * 5.5); let breit = .12 + .11 * bauch; let ba = exp(-b * b / (breit * breit)); let weit = exp(-b * b / .16);
  let q = d + w * .11; let wo = fbm(q * 6.) * .9 + rau(q * 15.).a * .6 + rau(q * 37.).a * .35; let wolke = exp(wo * 2.3); let korn = 1. + .8 * rau(d * 95.).b + .5 * rau(d * 160.).r;
  let f1 = 1. - abs(rau(q * 5.2 + 3.).r) * 2.6; let f2 = 1. - abs(rau(q * 12. + w * 1.5).r) * 2.6; let f3 = 1. - abs(rau(q * 27.).g) * 2.4;
  let spalt = exp(-pow((b - .022 - .03 * w.y) / .052, 2.)); let staub = (max(f1, 0.) * 1.1 + max(f2, 0.) * .7 + max(f3, 0.) * .35) * (spalt * 1.5 + ba * .42) * smoothstep(-.35, .25, fbm(d * 3.7 + 21.));
  let durch = exp(-staub * vec3f(.95, 1.32, 1.8) * 1.15); let ton = mix(vec3f(.4, .56, 1.), vec3f(1., .77, .5), smoothstep(.05, .85, bauch + .25 * w.z));
  let rot = pow(max(rau(d * 7.3 + 31.).a + .03, 0.), 2.) * 9. * exp(-b * b / .014) + pow(max(rau(d * 16. + 47.).a - .04, 0.), 2.) * 11. * exp(-b * b / .006);
  let blau = pow(max(rau(d * 9. + 77.).a - .06, 0.), 2.) * 6. * ba; let licht = ba * wolke * korn * (.34 + 1.25 * bauch);
  return vec4f((ton * licht + vec3f(1., .13, .3) * rot * .75 + vec3f(.25, .5, 1.) * blau) * durch + vec3f(.1, .14, .3) * weit * .16, clamp(ba * wolke * .7, 0., 1.) * durch.g);
}
fn ufer(x: f32) -> f32 { return .018 + .035 * rau(vec3f(x * 1.1, 0., 4.)).r + .012 * rau(vec3f(x * 5., 0., 8.)).a + .06 * smoothstep(.45, 1.7, abs(x + .05)); }
fn berge(x: f32) -> f32 { return .062 + .075 * (1. - abs(rau(vec3f(x * 1.5, 3., 2.)).r) * 2.2) * .8 + .022 * (1. - abs(rau(vec3f(x * 4.6, 5., 2.)).r) * 2.) + .006 * rau(vec3f(x * 21., 0., 1.)).a; }
fn tannen(x: f32, y: f32) -> f32 {
  var o = 0.; for (var k = 0; k < 3; k++) { let n = 15. + f32(k) * 10.; let i = floor(x * n + f32(k) * .37); for (var e = -2.; e < 2.5; e += 1.) { let z = i + e; let m = (z + .5 + (h11(z + f32(k) * 71.) - .5) * .7 - f32(k) * .37) / n; let rand = smoothstep(.25, 1.6, abs(m + .02)); if (h11(z * 3.1 + f32(k)) > .25 + rand) { continue; } let hh = (.035 + .06 * h11(z * 1.7 + f32(k) * 13.)) * (.75 + 3.1 * rand) * (1. - f32(k) * .16); let g = ufer(m) - .008; let r = (y - g) / hh; if (r > 0. && r < 1.) { let za = fract(r * (8. + 6. * rand) + h11(z)); let br = hh * .19 * (1. - r) * (.58 + .62 * (1. - za)) + .0006; let zi = hh * .03 * rau(vec3f(x * 120., y * 120., 0.)).a; if (abs(x - m) < br + zi) { o = 1.; } } } }
  return o;
}
fn drehen(rd: vec3f) -> vec3f { let a = .3 * sin(u.uhr * .018); let ax = normalize(vec3f(-.35, .72, 1.)); return rd * cos(a) + cross(ax, rd) * sin(a) + ax * dot(ax, rd) * (1. - cos(a)); }
// Die Landschaft liegt auf einer geraden Bildebene (Lote bleiben senkrecht), der Himmel als winkeltreue Kuppel dahinter (Sterne bleiben rund)
fn himmel(q: vec2f, st: f32) -> vec3f {
  let e = (q - vec2f(0., .4)) * .5; let l = 1. + dot(e, e); fein = 1. / l; let k = vec3f(2. * e, 2. - l) / l; let rd = vec3f(k.x, k.y * .9285 + k.z * .3714, k.z * .9285 - k.y * .3714);
  let d = drehen(rd); let ho = max(q.y / sqrt(1. + q.y * q.y), 0.); let m = milch(d); let klar = smoothstep(-.02, .3, ho);
  var c = mix(vec3f(.008, .0135, .031), vec3f(.0015, .0028, .009), smoothstep(0., .65, ho)); let luft = .75 + .6 * rau(vec3f(rd.x * 2.2, ho * 5., u.uhr * .03)).a;
  c += vec3f(.008, .022, .014) * exp(-pow((ho - .13) * 9., 2.)) * luft + vec3f(.04, .019, .009) * exp(-ho * 17.);
  return c + m.rgb * .115 * (.8 + .55 * u.traege) * mix(vec3f(.55, .4, .28), vec3f(1.), klar) * smoothstep(-.03, .16, ho) + sterne(d, m.w, ho) * st * smoothstep(0., .14, ho);
}
fn zelt(x: f32, y: f32) -> vec4f {                     // Farbe, Deckung
  let q = vec2f(x + .3, y - ufer(-.3) + .003) / .036; let k = 1. - q.y - abs(q.x) * .86 - .12 * q.y * (1. - q.y); if (q.y < 0. || q.y > 1. || k < 0.) { return vec4f(0.); }
  let naht = smoothstep(.0, .05, abs(q.x - .06 * (1. - q.y))); let mensch = smoothstep(.02, .06, length((q - vec2f(-.26, .17)) * vec2f(1., .8)) - .13); let l = exp(-length(q - vec2f(.1, .22)) * 1.7) * 1.9 + .12;
  return vec4f(vec3f(1., .47, .13) * l * mix(.55, 1., naht) * mix(.35, 1., mensch) * (.55 + .75 * u.traege + .25 * u.bass), 1.);
}
fn land(x: f32, y: f32, st: f32) -> vec3f {
  let w = 1.2 / u.res.y; var c = himmel(vec2f(x, y), st); let b = berge(x); let bd = smoothstep(b + w, b - w, y);
  if (bd > 0.) { let hang = rau(vec3f(x * 9., y * 26., 1.)).a; let bf = mix(vec3f(.0085, .013, .026), vec3f(.017, .024, .038), smoothstep(.02, .0, y - .02)) * (1. + .55 * hang) + vec3f(.02, .026, .04) * smoothstep(.1, .5, hang + (y - .09) * 6.) * .8; c = mix(c, bf, bd); }
  let nebel = exp(-pow((y - .03 - .008 * rau(vec3f(x * 2.5 - u.uhr * .01, 0., 5.)).a) * 62., 2.)); c += vec3f(.016, .024, .042) * nebel * (.8 + .7 * rau(vec3f(x * 3.4 - u.uhr * .02, y * 14., u.uhr * .02)).a);
  let g = ufer(x); let v = max(smoothstep(g + w, g - w, y), tannen(x, y)); let schein = exp(-length(vec2f(x + .3, (y - .035) * 1.4)) * 24.) * (.5 + .7 * u.traege); c = mix(c, vec3f(.0011, .0016, .0028) + vec3f(.11, .046, .012) * schein, v);
  let z = zelt(x, y); c = mix(c, z.rgb, z.a); return c + vec3f(.05, .021, .006) * schein * .35;
}
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let x = uv.x / .92; let y = uv.y / .92 + .4; let see = -.004; var c: vec3f;
  if (y >= see) { c = land(x, y, 1.); }
  else {
    let t = 1. / max(see - y, .002); let k = vec3f(x * t * .9, t * .5, u.zeit * .16); let well = (rau(k).a + .45 * rau(k * 2.7 + 3.).a); let amp = .011 * smoothstep(0., .1, see - y) + .0015; let ry = 2. * see - y + abs(well) * amp * 2.4; let rx = x + well * amp * .55;
    let fr = .34 + .5 * exp(-(see - y) * 7.); c = land(rx, ry, .55) * fr * vec3f(.86, .95, 1.06) + vec3f(.0012, .002, .0042); c = mix(c, vec3f(.0012, .0017, .003), smoothstep(.006, .001, see - y) * .7);
  }
  { let zz = u.takt / 32.; let r = h13(floor(zz) + 31.); let q0 = fract(zz) * 32. / 1.9;                 // selten: höchstens eine Sternschnuppe je 32 Schläge
    if (q0 < 1. && r.x < .7) {
    let s = vec2f(mix(-1.3, 1.3, r.y), mix(.15, .85, r.z)); let ri = normalize(vec2f(select(-1., 1., s.x < 0.), -.38 - .3 * r.x)); let q = uv - s - ri * q0 * 1.2; let la = dot(q, -ri); let qu = abs(dot(q, vec2f(-ri.y, ri.x))); let hx = sin(PI * q0);
    let sw = smoothstep(0., .008, la) * exp(-la * 5.5); let ton = mix(vec3f(.55, 1., .8), vec3f(1., .75, .5), smoothstep(0., .35, la)); c += (ton * sw * (smoothstep(.0026, .0003, qu) * 3. + .0000035 / (qu * qu + .00002)) + vec3f(1.) * exp(-dot(q, q) * 70000.) * 4.) * hx * step(.06, y); } }
  return vec4f(c, 1.);
}`),
};

/* Wasserlicht: Lichtstrahlen werden an der echten Wellenfläche gebrochen; wo sie sich am Grund bündeln, wird es hell */
const WELLEN = /* wgsl */`
fn wasser(p: vec2f) -> f32 {
  var h = 0.; var a = .052; var f = 1.; var r = vec2f(.8, .6); let t = u.uhr * .62;
  for (var i = 0; i < 7; i++) { let q = dot(p, r) * f * 1.55 + t * (1.1 + f32(i) * .35); h += a * (pow(.5 + .5 * sin(q), 1.6) * 2. - 1.); a *= .62; f *= 1.55; r = vec2f(r.x * -.737 - r.y * .676, r.x * .676 - r.y * .737); }
  h += .03 * rau(vec3f(p * 1.4, t * .55)).a;
  for (var k = 0; k < 3; k++) { let zz = u.takt / 4. + f32(k) / 3.; let r2 = h13(floor(zz) + f32(k) * 17.); let x = fract(zz); let c = (r2.xy - .5) * 7.; let d = length(p - c) - x * 6.5; h += .055 * sin(d * 7.) * exp(-d * d * 2.4) * (1. - x) * smoothstep(0., .08, x) * (.25 + u.traege); }
  return h;
}
fn wnorm(p: vec2f) -> vec3f { let e = .015; return normalize(vec3f(wasser(p - vec2f(e, 0.)) - wasser(p + vec2f(e, 0.)), 2. * e, wasser(p - vec2f(0., e)) - wasser(p + vec2f(0., e)))); }
const SONNE = vec3f(.33, -.9, .28); const KACHEL = 8.; const TIEFE = 3.4;`;
const BUENDELN = WELLEN + /* wgsl */`
struct Aus { @builtin(position) pos: vec4f, @location(0) alt: vec2f, @location(1) neu: vec2f, @location(2) f: vec3f };
const G = 300u;
@vertex fn vs(@builtin(vertex_index) n: u32, @builtin(instance_index) k: u32) -> Aus {
  let zelle = vec2f(f32((n / 6u) % G), f32((n / 6u) / G)); let e = array<vec2f, 6>(vec2f(0., 0.), vec2f(1., 0.), vec2f(0., 1.), vec2f(0., 1.), vec2f(1., 0.), vec2f(1., 1.))[n % 6u];
  let p = ((zelle + e) / f32(G) - .5) * KACHEL * 1.12; let ior = array<f32, 3>(.757, .7485, .74)[k]; let d = refract(normalize(SONNE), wnorm(p), ior); let g = refract(normalize(SONNE), vec3f(0., 1., 0.), .7485);
  let z = p + d.xz / -d.y * TIEFE - g.xz / -g.y * TIEFE; var o: Aus; o.alt = p; o.neu = z; o.pos = vec4f(z / KACHEL * 2., 0., 1.); o.f = array<vec3f, 3>(vec3f(1., 0., 0.), vec3f(0., 1., 0.), vec3f(0., 0., 1.))[k]; return o;
}
@fragment fn fs(a: Aus) -> @location(0) vec4f { let x = abs(determinant(mat2x2f(dpdx(a.alt), dpdy(a.alt)))); let y = abs(determinant(mat2x2f(dpdx(a.neu), dpdy(a.neu)))); return vec4f(a.f * min(x / max(y, 1e-9), 14.), 1.); }`;
const BECKEN = WELLEN + /* wgsl */`
@group(1) @binding(0) var netz: texture_2d<f32>;
fn buendel(p: vec3f) -> vec3f {                        // gebündeltes Licht an jedem Punkt im Wasser, entlang der gebrochenen Sonnenrichtung
  let g = refract(normalize(SONNE), vec3f(0., 1., 0.), .7485); let q = p.xz - g.xz / -g.y * -p.y * 1.; let v = q / KACHEL + .5; let m = abs(fract(v * .5) * 2. - 1.); let uv = 1. - m;
  let scharf = clamp(-p.y / TIEFE, 0., 1.); return mix(vec3f(1.), textureSampleLevel(netz, klemm, vec2f(uv.x, 1. - uv.y), 0.).rgb, .25 + .75 * scharf);
}
fn grund(p: vec2f) -> f32 { return -TIEFE + .32 * fbm(vec3f(p * .35, 1.)) + .035 * sin((p.x * .7 + p.y * 2.4 + 2.4 * rau(vec3f(p * .5, 3.)).a) * 5.) * smoothstep(.3, -.1, rau(vec3f(p * .3, 6.)).a); }
fn felsen(p: vec3f) -> f32 { let z = floor(p.xz / 3.2); let r = h13(z.x * 7.3 + z.y * 31.7); if (r.x > .42 || length((z + .5) * 3.2 - vec2f(0., -1.)) < 2.4) { return 9.; } let c = vec3f((z.x + .5 + (r.y - .5) * .4) * 3.2, -TIEFE + .1, (z.y + .5 + (r.z - .5) * .4) * 3.2); let e = vec3f(.75 + .3 * r.y, .5 + .5 * r.z, .65); return (length((p - c) / e) - 1.) * .42 + .3 * fbm(p * 1.1 + r * 9.) + .05 * rau(p * 4.).a; }
fn karte(p: vec3f) -> f32 { return min((p.y - grund(p.xz)) * .8, felsen(p) * .75); }
@fragment fn fs(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let j = streu(pos.xy); let w = u.uhr * .06; let ro = vec3f(sin(w) * .8, -1.75 + .12 * sin(u.uhr * .21), -3.6 + .5 * cos(w * .7)); let rd = kamera(uv, ro, vec3f(sin(w * .6) * .8, -1.85, 2.), .95);
  let tief = mix(u.farbe[1].rgb, vec3f(.02, .42, .62), .55); let abs3 = vec3f(.34, .085, .06); let sonne = refract(normalize(SONNE), vec3f(0., 1., 0.), .7485);
  let wasserf = tief * (.035 + .16 * smoothstep(-.5, .8, rd.y)) * (.75 + .6 * u.traege);
  var t = .05; var tref = false; for (var i = 0; i < 90; i++) { let p = ro + rd * t; let d = karte(p); if (d < .002 * t) { tref = true; break; } t += d; if (p.y > 0. || t > 30.) { break; } }
  let to = select(1e3, -ro.y / rd.y, rd.y > 0.); var c = wasserf; if (to < t) { tref = false; t = to; }
  if (tref) {
    let p = ro + rd * t; let e = vec2f(.006, 0.); let n = normalize(vec3f(karte(p + e.xyy) - karte(p - e.xyy), karte(p + e.yxy) - karte(p - e.yxy), karte(p + e.yyx) - karte(p - e.yyx))); let fels = felsen(p) * .75 < (p.y - grund(p.xz)) * .8;
    var al = vec3f(.62, .53, .38) * (.85 + .25 * rau(p * 7.).a + .12 * rau(p * 31.).r); if (fels) { al = mix(vec3f(.13, .14, .13), vec3f(.1, .2, .12), smoothstep(-.1, .3, n.y * .4 + rau(p * 2.).a)) * (1. + .7 * rau(p * 5.).a); }
    let li = buendel(p) * max(dot(n, -sonne), 0.) * vec3f(1., .97, .86) * 1.05 * exp(-abs3 * -p.y * .7); c = al * (li + tief * (.16 + .2 * max(n.y, 0.))) * (.8 + .5 * u.traege);
  } else if (to < 60.) {
    let p = ro + rd * to; let n = -wnorm(p.xz); let r = refract(rd, n, 1.333); let glanz = select(0., 1., length(r) > .5); let so = pow(max(dot(normalize(r + vec3f(0., 1e-4, 0.)), -normalize(SONNE)), 0.), 90.) * 26.; let him = mix(vec3f(.35, .6, .75), vec3f(.75, .9, 1.), max(r.y, 0.)) * mix(.28, .8, pow(max(r.y, 0.), 1.5)) + vec3f(1., .95, .8) * so; let tot = tief * .13 * (1. + 2. * fbm(vec3f(p.xz * .8, u.zeit * .2))); c = mix(max(tot, vec3f(0.)), him, glanz);
  }
  c = mix(wasserf, c, exp(-abs3 * t * .85));
  // Lichtbahnen: gebündeltes Licht im Wasser selbst
  var v = vec3f(0.); let N = 34; let bis = min(t, 11.); let ds = bis / f32(N); let ph = .35 + .65 * pow(max(dot(rd, -normalize(SONNE)), 0.), 3.);
  for (var i = 0; i < N; i++) { let s = (f32(i) + j) * ds; let p = ro + rd * s; let b = buendel(p); v += b * b * exp(-abs3 * (s + -p.y * .8)) * ds; }
  c += v * tief * ph * .055 * (.7 + .8 * u.traege);
  for (var i = 0; i < 40; i++) { let r = h13(f32(i)); let l = 1. + r.x * 5.; let o = (fract(r + vec3f(u.zeit * .006, u.zeit * .004 * (r.y - .3), 0.)) - .5) * 2. * l; let q = dreh(.0) * o.xy; let d = length(uv - q / l * 1.5); c += tief * smoothstep(.006 / l * 2., 0., d) * .22 / l; }
  return vec4f(c, 1.);
}`;
export const wasserlicht = {
  id: "wasserlicht", glaettung: .14, glanz: .13, vignette: .4,
  async bauen(k) {
    const netz = k.textur(1024, 1024), g1 = k.gruppe1([{ textur: netz }]), a = await k.modul(BUENDELN, "wasserlicht-netz"), b = await k.modul(BECKEN, "wasserlicht");
    return { netz, g1, n: await k.zeichner(a, { vs: "vs", plus: true }), p: await k.zeichner(b, { l1: g1.lage }) };
  },
  zeichnen(k, z, enc) {
    k.malen(enc, z.netz, true, (p) => { p.setPipeline(z.n); p.draw(300 * 300 * 6, 3); });
    k.malen(enc, k.szene, true, (p) => { p.setPipeline(z.p); p.setBindGroup(1, z.g1.gruppe); p.draw(3); });
  },
};
