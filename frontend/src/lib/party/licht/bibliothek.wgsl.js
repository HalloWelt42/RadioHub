// Gemeinsamer WGSL-Vorspann aller Effekte: Gleichwerte, Klangtexturen, Zufall, Rauschen, Kamera, Farben.
export const VORSPANN = /* wgsl */`
struct Werte {
  res: vec2f, zeit: f32, dt: f32,
  bass: f32, mitte: f32, hoehe: f32, energie: f32,
  schlag: f32, phase: f32, takt: f32, uhr: f32,
  bild: f32, zx: f32, zy: f32, traege: f32,
  farbe: array<vec4f, 4>,
  p: array<vec4f, 8>,
};
@group(0) @binding(0) var<uniform> u: Werte;
@group(0) @binding(1) var wdh: sampler;
@group(0) @binding(2) var klemm: sampler;
@group(0) @binding(3) var spek: texture_2d<f32>;
@group(0) @binding(4) var well: texture_2d<f32>;
@group(0) @binding(5) var rausch: texture_3d<f32>;

const PI = 3.14159265;
fn h11(x: f32) -> f32 { return fract(sin(x * 127.1 + 3.7) * 43758.5453); }
fn h21(p: vec2f) -> f32 { var q = fract(vec3f(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
fn h31(p: vec3f) -> f32 { var q = fract(p * .1031); q += dot(q, q.zyx + 31.32); return fract((q.x + q.y) * q.z); }
fn h33(p: vec3f) -> vec3f { var q = fract(p * vec3f(.1031, .1030, .0973)); q += dot(q, q.yxz + 33.33); return fract((q.xxy + q.yxx) * q.zyx); }
fn h13(x: f32) -> vec3f { return h33(vec3f(x, x * 1.7 + 3., x * .31 + 9.)); }
// Rauschtextur: r, g, b = Rauschen mit 1, 2, 4 Zellen je Einheit (um 0), a = Summe daraus (Fraktal)
fn rau(p: vec3f) -> vec4f { return textureSampleLevel(rausch, wdh, p * .125, 0.); }
fn fbm(p: vec3f) -> f32 { return rau(p).a; }
fn fbm2(p: vec3f) -> f32 { return rau(p).a + .3 * rau(p * 5.3 + 1.7).a; }
fn dreh(a: f32) -> mat2x2f { let c = cos(a); let s = sin(a); return mat2x2f(c, s, -s, c); }
fn mo(x: f32, y: f32) -> f32 { return x - y * floor(x / y); }
fn glatt(a: f32, b: f32, x: f32) -> f32 { return smoothstep(a, b, x); }
fn hell(c: vec3f) -> f32 { return dot(c, vec3f(.2126, .7152, .0722)); }
fn band(x: f32) -> f32 { return textureSampleLevel(spek, klemm, vec2f(x, .5 / 256.), 0.).r; }
fn bandZeit(x: f32, sek: f32) -> f32 { return textureSampleLevel(spek, klemm, vec2f(x, (sek * 60. + .5) / 256.), 0.).r; }
fn welle(x: f32, sek: f32) -> f32 { return textureSampleLevel(well, klemm, vec2f(x, (sek * 60. + .5) / 256.), 0.).r * 2. - 1.; }
fn farb(x: f32) -> vec3f {           // stufenlos durch die vier Farben, im Kreis
  let q = fract(x) * 4.; let i = u32(q); let t = smoothstep(0., 1., fract(q));
  let m = mix(u.farbe[i % 4u].rgb, u.farbe[(i + 1u) % 4u].rgb, t); let g = min(m.r, min(m.g, m.b));
  return (m - g * .8) * (1. + g * 1.2);               // Grauanteil herausnehmen, sonst werden Übergänge weißlich
}
fn sehfeld(pos: vec2f) -> vec2f { let q = pos + vec2f(u.zx, u.zy); return (q * 2. - u.res) / u.res.y * vec2f(1., -1.); }
fn kamera(uv: vec2f, ro: vec3f, zu: vec3f, brenn: f32) -> vec3f {
  let f = normalize(zu - ro); let r = normalize(cross(vec3f(0., 1., 0.), f)); let o = cross(f, r);
  return normalize(uv.x * r + uv.y * o + brenn * f);
}
fn streu(pos: vec2f) -> f32 {        // gleichmäßig verteilter Versatz je Bildpunkt, wandert von Bild zu Bild
  let q = pos + 5.588238 * mo(u.bild, 64.);
  return fract(52.9829189 * fract(dot(q, vec2f(.06711056, .00583715))));
}
fn kugel(ro: vec3f, rd: vec3f, c: vec3f, r: f32) -> vec2f {
  let o = ro - c; let b = dot(o, rd); let h = b * b - dot(o, o) + r * r;
  if (h < 0.) { return vec2f(1e9, -1e9); } let s = sqrt(h); return vec2f(-b - s, -b + s);
}
fn quader(ro: vec3f, rd: vec3f, b: vec3f) -> vec2f {
  let m = 1. / rd; let n = m * ro; let k = abs(m) * b; let t1 = -n - k; let t2 = -n + k;
  return vec2f(max(max(t1.x, t1.y), t1.z), min(min(t2.x, t2.y), t2.z));
}
fn glut(t: f32) -> vec3f {           // Farbe glühender Körper, t in tausend Kelvin
  let x = clamp(t, .8, 12.);
  let r = select(1., 1.29 * pow(max(x * 10. - 60., 1.), -.1332), x > 6.6);
  let g = select(.39 * log(x * 10.) - .632, 1.13 * pow(max(x * 10. - 60., 1.), -.0755), x > 6.6);
  let b = select(select(.543 * log(max(x * 10. - 10., 1.)) - 1.196, 0., x < 1.9), 1., x > 6.6);
  return pow(clamp(vec3f(r, g, b), vec3f(0.), vec3f(1.)), vec3f(2.2));
}
fn smin(a: f32, b: f32, k: f32) -> f32 { let h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
fn sdQuader(p: vec3f, b: vec3f) -> f32 { let q = abs(p) - b; return length(max(q, vec3f(0.))) + min(max(q.x, max(q.y, q.z)), 0.); }
fn sdStab(p: vec3f, a: vec3f, b: vec3f, r: f32) -> f32 { let pa = p - a; let ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0., 1.)) - r; }
@vertex fn dreieck(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f {
  return vec4f(f32(i32(i & 1u) * 4 - 1), f32(i32(i >> 1u) * 4 - 1), 0., 1.);
}
`;
