// Funken: 260 000 Teilchen mit Schwerkraft, Luftwiderstand und Aufprall, gerechnet auf der Grafikkarte.
const ANZAHL = 260000;
const CODE = /* wgsl */`
struct Teil { o: vec3f, leben: f32, v: vec3f, alter: f32 };
const QUELLEN = 7;
fn quelle(i: i32) -> vec3f { let x = f32(i) - 3.; return vec3f(x * 2.55, .05, .9 - .16 * x * x); }`;
const RECHNEN = CODE + /* wgsl */`
@group(1) @binding(0) var<storage, read_write> t: array<Teil>;
@compute @workgroup_size(128) fn los(@builtin(global_invocation_id) g: vec3u) {
  let i = g.x; if (i >= arrayLength(&t)) { return; } var a = t[i]; let dt = min(u.dt, .033); a.alter += dt;
  if (a.alter > a.leben) {
    let r = h33(vec3f(f32(i % 4096u), f32(i / 4096u), mo(u.bild, 4093.))); let r2 = h33(r * 917. + 1.); let q = i32(i) % QUELLEN;
    // jede Fontäne hört auf ihr eigenes Band, der Schlag hebt alle
    let s = band(.03 + f32(abs(q - 3)) * .17); let druck = .1 + .75 * s * s + .55 * u.schlag;
    if (r.x > druck * 3.2 * dt * 5.) { a.leben = .0; a.alter = 0.; a.o = vec3f(0., -50., 0.); t[i] = a; return; }
    let w = r.y * 6.2832; let k = pow(r.z, 1.6) * (.15 + .1 * u.bass); let neig = sin(u.uhr * .45 + f32(q) * .7) * .16;
    let kraft = (7.2 + 9.4 * clamp(druck, 0., 1.)) * (.6 + .4 * sqrt(r2.x));
    a.o = quelle(q) + vec3f(cos(w), 0., sin(w)) * .04 * r2.y; a.v = normalize(vec3f(cos(w) * k + neig, 1., sin(w) * k)) * kraft; a.o += a.v * dt * r2.z; a.leben = .9 + 2.5 * r2.y; a.alter = 0.;
  }
  let wind = vec3f(rau(a.o * .8 + vec3f(0., -u.zeit * .5, 0.)).r, rau(a.o * .8 + 13.).r * .4, rau(a.o * .8 + 29.).r) * 3.2;
  a.v += (vec3f(0., -6.6, 0.) + wind - a.v * .55) * dt; a.o += a.v * dt;
  if (a.o.y < .015 && a.v.y < 0.) { let r = h33(vec3f(f32(i), a.alter * 91., 3.)) - .5; a.o.y = .015; a.v = vec3f(a.v.x * .6, -a.v.y * .34, a.v.z * .6) + vec3f(r.x, abs(r.y) * .4, r.z) * 1.3; a.alter += .12; }
  t[i] = a;
}`;
const ZEICHNEN = CODE + /* wgsl */`
@group(1) @binding(0) var<storage, read> t: array<Teil>;
fn blick() -> array<vec3f, 5> { let ro = vec3f(sin(u.uhr * .05) * 2.4, 1.35, -7.); let f = normalize(vec3f(0., 2.95, 1.5) - ro); let r = normalize(cross(vec3f(0., 1., 0.), f)); return array<vec3f, 5>(ro, r, cross(f, r), f, vec3f(1.22)); }
fn bildpunkt(p: vec3f) -> vec3f { let b = blick(); let q = p - b[0]; let z = dot(q, b[3]); return vec3f(vec2f(dot(q, b[1]), dot(q, b[2])) * b[4].x, z); }
struct Aus { @builtin(position) pos: vec4f, @location(0) uv: vec2f, @location(1) f: vec3f };
@vertex fn vs(@builtin(vertex_index) n: u32, @builtin(instance_index) k: u32) -> Aus {
  let zahl = arrayLength(&t); let spiegel = k >= zahl; let a = t[k % zahl]; var o: Aus; o.pos = vec4f(0., 0., -5., 1.); if (a.leben <= 0. || a.alter > a.leben) { return o; }
  var p = a.o; var v = a.v; if (spiegel) { p.y = -p.y; v.y = -v.y; }
  let A = bildpunkt(p); let E = bildpunkt(p - v * .021); if (A.z < .3 || E.z < .3) { return o; }
  let sa = A.xy / A.z; let se = E.xy / E.z; let d = sa - se; let len = length(d); let r = select(vec2f(0., 1.), d / max(len, 1e-6), len > 1e-5); let q = vec2f(-r.y, r.x);
  let br = max(.0085 / A.z * 1.3, 1.1 / u.res.y); let e = vec2f(f32(n & 1u), f32((n >> 1u) & 1u) * 2. - 1.);
  let s = mix(se - r * br, sa + r * br, e.x) + q * br * e.y; o.pos = vec4f((s + vec2f(u.zx, -u.zy) * 2. / u.res.y) * vec2f(u.res.y / u.res.x, 1.), .5, 1.); o.uv = e;
  let x = a.alter / a.leben; let warm = glut(mix(3.2, 1.4, x)); let i = f32(i32(k % zahl) % QUELLEN); let bunt = mix(warm, u.farbe[i32(i) % 4].rgb * 1.5 + warm * .06, .66);
  o.f = bunt * pow(1. - x, 1.3) * (1. + 1.3 * step(.93, h11(f32(k % 977u) + floor(u.zeit * 24.)))) * .62 * (.0085 * 1.3 / A.z / br) * select(1., .2 * exp(-a.o.y * .35), spiegel); return o;
}
@fragment fn fs(a: Aus) -> @location(0) vec4f { let q = 1. - a.uv.y * a.uv.y; return vec4f(a.f * q * smoothstep(0., .75, a.uv.x), 0.); }
@fragment fn grund(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let uv = sehfeld(pos.xy); let b = blick(); let rd = normalize(uv.x * b[1] + uv.y * b[2] + b[3] * b[4].x); let ro = b[0]; var c = vec3f(.0012, .0016, .003);
  for (var i = 0; i < QUELLEN; i++) {                  // Rauch, den jede Fontäne von innen beleuchtet
    let o = quelle(i); let s = band(.03 + f32(abs(i - 3)) * .17); let h = 1.6 + 5. * s; let f = mix(glut(3.1), u.farbe[i % 4].rgb, .55);
    let t = max((o.z - ro.z) / rd.z, 0.); let p = ro + rd * t; let q = p - o; let y = clamp(q.y / h, 0., 1.3); let d = length(vec2f(q.x, max(q.y - h * .8, 0.)));
    let r = .55 + 1.1 * fbm(p * vec3f(.9, .7, .9) + vec3f(0., -u.zeit * .35, f32(i))) + .4 * rau(p * 2.6 + vec3f(0., -u.zeit * .6, 0.)).a;
    if (rd.y * 1. + ro.y > -9.) { c += f * max(r, 0.) * .16 * s * exp(-d * d * .3) * smoothstep(-.15, .25, q.y) * (1.2 - y * .7); }
    if (rd.y < 0.) { let g = ro + rd * (-ro.y / rd.y); let l = length(g - o); let n = rau(vec3f(g.xz * 5., 1.)).r; c += f * s * (.075 / (.12 + l * l)) * (.65 + .6 * n) * exp(-length(g - ro) * .02); }
  }
  return vec4f(c, 1.);
}`;
export const funken = {
  id: "funken", glaettung: .45, glanz: .17,
  async bauen(k) {
    const teile = k.puffer(ANZAHL * 32), a = k.gruppe1([{ puffer: teile, art: "storage" }]), b = k.gruppe1([{ puffer: teile }]);
    const mr = await k.modul(RECHNEN, "funken-rechnen"), mz = await k.modul(ZEICHNEN, "funken");
    return { a, b, teile, r: await k.rechner(mr, "los", a.lage), z: await k.zeichner(mz, { vs: "vs", l1: b.lage, plus: true, art: "triangle-strip" }), g: await k.zeichner(mz, { fs: "grund", l1: b.lage }) };
  },
  zeichnen(k, z, enc) {
    k.rechnen(enc, (p) => { p.setPipeline(z.r); p.setBindGroup(1, z.a.gruppe); p.dispatchWorkgroups(Math.ceil(ANZAHL / 128)); });
    k.malen(enc, k.szene, true, (p) => { p.setBindGroup(1, z.b.gruppe); p.setPipeline(z.g); p.draw(3); p.setPipeline(z.z); p.draw(4, ANZAHL * 2); });
  },
};
