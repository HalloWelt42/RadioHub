// Lichtkern des Partymodus (RAD-182): WebGPU, alles rechnet in linearem Licht mit offenem Helligkeitsumfang (rgba16float).
// Ablauf je Bild: Effekt -> zeitliche Glättung -> Überstrahlung -> Filmkurve -> Bildschirm (SDR oder echtes HDR).
import { VORSPANN } from "./bibliothek.wgsl.js";
import { BAENDER, VERLAUF, WELLE } from "./klangbild.js";

export const LICHT = "rgba16float";
const COVER = 1024;
const S = 6;                                               // Stufen der Überstrahlung
const RAUSCHEN = /* wgsl */`
@group(0) @binding(0) var ziel: texture_storage_3d<rgba16float, write>;
fn h(p: vec3i, n: i32) -> vec3f {
  let q = vec3u(((p % n) + n) % n); var v = q * 1664525u + vec3u(1013904223u + u32(n));
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> vec3u(16u); v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  return vec3f(v & vec3u(65535u)) / 32767.5 - 1.;
}
fn perlin(p: vec3f, n: i32) -> f32 {
  let i = vec3i(floor(p)); let f = fract(p); let w = f * f * f * (f * (f * 6. - 15.) + 10.); var s = 0.;
  for (var k = 0; k < 8; k++) {
    let o = vec3i(k & 1, (k >> 1) & 1, k >> 2); let ov = vec3f(o); let g = normalize(h(i + o, n) + 1e-4);
    let a = mix(1. - w, w, ov); s += dot(g, f - ov) * a.x * a.y * a.z;
  }
  return s * 1.5;
}
@compute @workgroup_size(4, 4, 4) fn los(@builtin(global_invocation_id) g: vec3u) {
  let p = (vec3f(g) + .5) / 128.;
  let a = perlin(p * 8., 8); let b = perlin(p * 16., 16); let c = perlin(p * 32., 32);
  textureStore(ziel, g, vec4f(a, b, c, a * .55 + b * .29 + c * .16));
}`;
const NACH = /* wgsl */`
struct Nach { misch: f32, glanz: f32, belichtung: f32, gipfel: f32, korn: f32, bild: f32, vignette: f32, schwelle: f32, blitz: vec4f };
@group(0) @binding(0) var<uniform> n: Nach;
@group(0) @binding(1) var s: sampler;
@group(0) @binding(2) var a: texture_2d<f32>;
@group(0) @binding(3) var b: texture_2d<f32>;
@vertex fn dreieck(@builtin(vertex_index) i: u32) -> @builtin(position) vec4f { return vec4f(f32(i32(i & 1u) * 4 - 1), f32(i32(i >> 1u) * 4 - 1), 0., 1.); }
fn yc(c: vec3f) -> vec3f { return vec3f(c.r * .25 + c.g * .5 + c.b * .25, (c.r - c.b) * .5, -c.r * .25 + c.g * .5 - c.b * .25); }
fn rg(c: vec3f) -> vec3f { return vec3f(c.x + c.y - c.z, c.x + c.z, c.x - c.y - c.z); }
fn stau(c: vec3f) -> vec3f { return c / (1. + max(c.r, max(c.g, c.b))); }
fn loes(c: vec3f) -> vec3f { return c / max(1. - max(c.r, max(c.g, c.b)), 1e-3); }
// Zeitliche Glättung: Vorbild nur soweit übernehmen, wie es zur Umgebung des neuen Bildes passt
@fragment fn zeitlich(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let i = vec2i(pos.xy); let g = vec2i(textureDimensions(a)) - 1; var m1 = vec3f(0.); var m2 = vec3f(0.); var c0 = vec3f(0.);
  for (var y = -1; y <= 1; y++) { for (var x = -1; x <= 1; x++) {
    let c = yc(stau(max(textureLoad(a, clamp(i + vec2i(x, y), vec2i(0), g), 0).rgb, vec3f(0.)))); m1 += c; m2 += c * c; if (x == 0 && y == 0) { c0 = c; } } }
  m1 /= 9.; let w = sqrt(max(m2 / 9. - m1 * m1, vec3f(0.))) * 1.6 + .002;
  let alt = clamp(yc(stau(textureLoad(b, i, 0).rgb)), m1 - w, m1 + w);
  return vec4f(max(loes(rg(mix(alt, c0, n.misch))), vec3f(0.)), 1.);
}
@fragment fn runter(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let t = 1. / vec2f(textureDimensions(a)); let q = pos.xy * 2. * t; var c = vec3f(0.); var g = 0.;
  for (var y = -1; y <= 1; y++) { for (var x = -1; x <= 1; x++) {
    let k = textureSampleLevel(a, s, q + vec2f(f32(x), f32(y)) * t * 1.5, 0.).rgb; var w = (2. - abs(f32(x))) * (2. - abs(f32(y)));
    if (n.schwelle > 0.) { w /= 1. + max(k.r, max(k.g, k.b)) * .25; } c += k * w; g += w; } }
  return vec4f(c / g, 1.);
}
@fragment fn hoch(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let z = vec2f(textureDimensions(b)); let t = 1. / vec2f(textureDimensions(a)); let q = pos.xy / z; var c = vec3f(0.);
  for (var y = -1; y <= 1; y++) { for (var x = -1; x <= 1; x++) { c += textureSampleLevel(a, s, q + vec2f(f32(x), f32(y)) * t, 0.).rgb * (2. - abs(f32(x))) * (2. - abs(f32(y))); } }
  return vec4f(c / 16. * .85 + textureLoad(b, vec2i(pos.xy), 0).rgb, 1.);
}
fn film(x: vec3f) -> vec3f {
  let m = mat3x3f(.59719, .076, .0284, .35458, .90834, .13383, .04823, .01566, .83777); let o = mat3x3f(1.60475, -.10208, -.00327, -.53108, 1.10813, -.07276, -.07367, -.00605, 1.07602);
  let v = m * x; return clamp(o * ((v * (v + .0245786) - .000090537) / (v * (.983729 * v + .432951) + .238081)), vec3f(0.), vec3f(1.));
}
fn zf(p: vec2f) -> f32 { return fract(52.9829189 * fract(dot(p + 5.588238 * (n.bild % 64.), vec2f(.06711056, .00583715)))); }
@fragment fn schluss(@builtin(position) pos: vec4f) -> @location(0) vec4f {
  let g = NENNER; let q = pos.xy / g; var c = textureSampleLevel(a, s, q, 0.).rgb;
  c = mix(c, textureSampleLevel(b, s, q, 0.).rgb / 3.2, n.glanz) + textureSampleLevel(b, s, q, 0.).rgb * n.glanz * .35;
  let r = (q - .5) * vec2f(g.x / g.y, 1.) / (g.x / g.y); c *= 1. - n.vignette * smoothstep(.15, .62, length(r)); c *= n.belichtung;
  var f = film(c * 1.05); let spitz = max(c.r, max(c.g, c.b));
  f *= 1. + (n.gipfel - 1.) * smoothstep(1., 14., spitz);           // nur auf HDR-Schirmen: Lichtspitzen über Weiß hinaus
  var e = select(1.055 * pow(max(f, vec3f(1e-6)), vec3f(1. / 2.4)) - .055, f * 12.92, f <= vec3f(.0031308));
  e = mix(e, n.blitz.rgb, n.blitz.a);
  let z = zf(pos.xy) + zf(pos.yx + 17.) - 1.; e += z * (1. / 255. + n.korn * (1. - e) * .5);
  return vec4f(e, 1.);
}`;

export class Kern {
  /** null, wenn der Browser keine passende Grafikkarte bietet; die Leinwand bleibt dann unberührt */
  static async neu(leinwand) {
    const k = new Kern(); k.leinwand = leinwand;
    const ad = await navigator.gpu?.requestAdapter({ powerPreference: "high-performance" }).catch(() => null);
    if (!ad) return null;
    const messen = ad.features.has("timestamp-query");
    const g = k.g = await ad.requestDevice({ requiredFeatures: messen ? ["timestamp-query"] : [] }).catch(() => null);
    if (!g) return null;
    g.addEventListener("uncapturederror", (e) => console.error("GPU:", e.error.message));
    k.schirm = matchMedia("(dynamic-range: high)"); k.hdr = k.schirm.matches; k.ctx = leinwand.getContext("webgpu"); k.anschliessen();
    k.schirmwechsel = () => { k.hdr = k.schirm.matches; k.anschliessen(); k.W = 0; }; k.schirm.addEventListener("change", k.schirmwechsel);
    k.wdh = g.createSampler({ magFilter: "linear", minFilter: "linear", addressModeU: "repeat", addressModeV: "repeat", addressModeW: "repeat" });
    k.klemm = g.createSampler({ magFilter: "linear", minFilter: "linear" });
    k.werte = new Float32Array(64); k.ub = g.createBuffer({ size: 256, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
    const flach = (w, h) => g.createTexture({ size: [w, h], format: "r8unorm", usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST });
    k.spek = flach(BAENDER, VERLAUF); k.well = flach(WELLE, VERLAUF);
    k.rausch = g.createTexture({ size: [128, 128, 128], dimension: "3d", format: LICHT, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.STORAGE_BINDING });
    const alle = GPUShaderStage.VERTEX | GPUShaderStage.FRAGMENT | GPUShaderStage.COMPUTE;
    k.alle = alle;
    k.lage0 = g.createBindGroupLayout({ entries: [
      { binding: 0, visibility: alle, buffer: {} }, { binding: 1, visibility: alle, sampler: {} }, { binding: 2, visibility: alle, sampler: {} },
      { binding: 3, visibility: alle, texture: {} }, { binding: 4, visibility: alle, texture: {} }, { binding: 5, visibility: alle, texture: { viewDimension: "3d" } }] });
    k.gruppe0 = g.createBindGroup({ layout: k.lage0, entries: [
      { binding: 0, resource: { buffer: k.ub } }, { binding: 1, resource: k.wdh }, { binding: 2, resource: k.klemm },
      { binding: 3, resource: k.spek.createView() }, { binding: 4, resource: k.well.createView() }, { binding: 5, resource: k.rausch.createView() }] });
    // Rauschen einmal erzeugen
    const rp = g.createComputePipeline({ layout: "auto", compute: { module: g.createShaderModule({ code: RAUSCHEN }) } });
    const e = g.createCommandEncoder(), r = e.beginComputePass(); r.setPipeline(rp);
    r.setBindGroup(0, g.createBindGroup({ layout: rp.getBindGroupLayout(0), entries: [{ binding: 0, resource: k.rausch.createView() }] }));
    r.dispatchWorkgroups(32, 32, 32); r.end(); g.queue.submit([e.finish()]);
    // Nachbearbeitung
    k.lageN = g.createBindGroupLayout({ entries: [{ binding: 0, visibility: 2, buffer: {} }, { binding: 1, visibility: 2, sampler: {} }, { binding: 2, visibility: 2, texture: {} }, { binding: 3, visibility: 2, texture: {} }] });
    k.nb = g.createBuffer({ size: 48, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST });
    k.nb1 = g.createBuffer({ size: 48, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST }); g.queue.writeBuffer(k.nb1, 0, new Float32Array([0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0, 0]));
    const nm = g.createShaderModule({ code: NACH.replace("NENNER", "vec2f(GB, GH)") + "\noverride GB: f32 = 1.;\noverride GH: f32 = 1.;" });
    k.nm = nm; k.np = {};
    for (const s of ["zeitlich", "runter", "hoch"]) k.np[s] = g.createRenderPipeline({ layout: g.createPipelineLayout({ bindGroupLayouts: [k.lageN] }), vertex: { module: nm, entryPoint: "dreieck" }, fragment: { module: nm, entryPoint: s, targets: [{ format: LICHT }] } });
    if (messen) { k.zq = g.createQuerySet({ type: "timestamp", count: 2 }); k.zb = g.createBuffer({ size: 16, usage: GPUBufferUsage.QUERY_RESOLVE | GPUBufferUsage.COPY_SRC }); k.zl = g.createBuffer({ size: 16, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ }); }
    k.gpuMs = 0; k.bildNr = 0; k.massstab = 1; k.blitz = [0, 0, 0, 0]; k.titelStand = 0;
    k.cover = k.textur(COVER, COVER, GPUTextureUsage.COPY_DST, "rgba8unorm-srgb");
    return k;
  }
  /** Cover des laufenden Titels, aus einer Leinwand der Kante COVER */
  coverLaden(leinwand) { this.g.queue.copyExternalImageToTexture({ source: leinwand }, { texture: this.cover }, [COVER, COVER]); }
  /** gibt die Grafikkarte samt allem, was darauf liegt, wieder frei */
  frei() { this.schirm.removeEventListener("change", this.schirmwechsel); this.ctx.unconfigure(); this.g.destroy(); }
  anschliessen() {
    this.format = this.hdr ? LICHT : navigator.gpu.getPreferredCanvasFormat();
    this.ctx.configure({ device: this.g, format: this.format, alphaMode: "opaque", usage: GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC, toneMapping: { mode: this.hdr ? "extended" : "standard" } });
  }
  textur(w, h, weitere = 0, format = LICHT) {
    return this.g.createTexture({ size: [Math.max(1, Math.round(w)), Math.max(1, Math.round(h))], format, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.RENDER_ATTACHMENT | weitere });
  }
  groesse(w, h) {
    const lw = Math.round(w), lh = Math.round(h), iw = Math.round(w * this.massstab), ih = Math.round(h * this.massstab);
    if (this.W === iw && this.H === ih && this.leinwand.width === lw && this.leinwand.height === lh) return false;
    this.leinwand.width = lw; this.leinwand.height = lh; this.W = iw; this.H = ih;
    for (const t of this.flaechen || []) t.destroy();
    this.szene = this.textur(iw, ih); this.alt = [this.textur(iw, ih), this.textur(iw, ih)]; this.ab = []; this.auf = [];
    for (let i = 1; i <= S; i++) { this.ab.push(this.textur(iw >> i, ih >> i)); if (i < S) this.auf.push(this.textur(iw >> i, ih >> i)); }
    this.flaechen = [this.szene, ...this.alt, ...this.ab, ...this.auf];
    this.ng = {}; this.np.schluss = this.g.createRenderPipeline({ layout: this.g.createPipelineLayout({ bindGroupLayouts: [this.lageN] }), vertex: { module: this.nm, entryPoint: "dreieck" }, fragment: { module: this.nm, entryPoint: "schluss", targets: [{ format: this.format }], constants: { GB: lw, GH: lh } } });
    this.frisch = true; return true;
  }
  /** Gruppe 1 eines Effekts: Liste aus {puffer, art} oder {textur} oder {speicher: Textur} */
  gruppe1(teile) {
    const g = this.g;
    const lage = g.createBindGroupLayout({ entries: teile.map((t, binding) => t.puffer
      ? { binding, visibility: t.art === "storage" ? GPUShaderStage.COMPUTE : this.alle, buffer: { type: t.art || "read-only-storage" } }
      : t.speicher ? { binding, visibility: GPUShaderStage.COMPUTE, storageTexture: { access: "write-only", format: t.speicher.format } } : { binding, visibility: this.alle, texture: {} }) });
    const binden = (l) => g.createBindGroup({ layout: lage, entries: l.map((t, binding) => ({ binding, resource: t.puffer ? { buffer: t.puffer } : (t.speicher || t.textur).createView() })) });
    return { lage, gruppe: binden(teile), binden };
  }
  async modul(code, name) {
    const m = this.g.createShaderModule({ code: VORSPANN + code, label: name }), i = await m.getCompilationInfo(), vor = VORSPANN.split("\n").length - 1;
    const f = i.messages.filter((x) => x.type === "error"); if (f.length) throw new Error(f.map((x) => `${name} Zeile ${x.lineNum - vor}: ${x.message}`).join("\n"));
    return m;
  }
  layout(l1) { return this.g.createPipelineLayout({ bindGroupLayouts: l1 ? [this.lage0, l1] : [this.lage0] }); }
  zeichner(m, { vs = "dreieck", fs = "fs", l1, plus = false, format = LICHT, art = "triangle-list" } = {}) {
    const eins = { srcFactor: "one", dstFactor: "one", operation: "add" };
    return this.g.createRenderPipelineAsync({ layout: this.layout(l1), vertex: { module: m, entryPoint: vs }, primitive: { topology: art }, fragment: { module: m, entryPoint: fs, targets: [{ format, ...(plus ? { blend: { color: eins, alpha: eins } } : {}) }] } });
  }
  rechner(m, einstieg, l1) { return this.g.createComputePipelineAsync({ layout: this.layout(l1), compute: { module: m, entryPoint: einstieg } }); }
  puffer(daten, usage = GPUBufferUsage.STORAGE) {
    const b = this.g.createBuffer({ size: typeof daten === "number" ? daten : daten.byteLength, usage: usage | GPUBufferUsage.COPY_DST }); if (typeof daten !== "number") this.g.queue.writeBuffer(b, 0, daten); return b;
  }
  /** ein Zeichendurchgang in eine Lichtfläche */
  anfang() { const z = this.zeitAnfang; this.zeitAnfang = null; return z || {}; }
  malen(enc, ziel, leeren, tun) {
    const p = enc.beginRenderPass({ ...this.anfang(), colorAttachments: [{ view: ziel.createView(), loadOp: leeren ? "clear" : "load", storeOp: "store", clearValue: [0, 0, 0, 1] }] });
    p.setBindGroup(0, this.gruppe0); tun(p); p.end();
  }
  rechnen(enc, tun) { const p = enc.beginComputePass(this.anfang()); p.setBindGroup(0, this.gruppe0); tun(p); p.end(); }
  nach(enc, art, ziel, a, b, opt = {}) {
    const s = opt.schluessel; this.ng[s] ||= this.g.createBindGroup({ layout: this.lageN, entries: [{ binding: 0, resource: { buffer: opt.eins ? this.nb1 : this.nb } }, { binding: 1, resource: this.klemm }, { binding: 2, resource: a.createView() }, { binding: 3, resource: b.createView() }] });
    const p = enc.beginRenderPass({ colorAttachments: [{ view: ziel, loadOp: "clear", storeOp: "store", clearValue: [0, 0, 0, 1] }], ...(opt.zeit ? { timestampWrites: opt.zeit } : {}) });
    p.setPipeline(this.np[art]); p.setBindGroup(0, this.ng[s]); p.draw(3); p.end();
  }
  bild(effekt, z, klang, farben, zeit, dt) {
    const g = this.g, w = this.werte, n = this.bildNr++;
    const hal = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b); } return r; };
    const zitter = effekt.glaettung === 1 ? [0, 0] : [hal(n % 16 + 1, 2) - .5, hal(n % 16 + 1, 3) - .5];
    w.set([this.W, this.H, zeit, dt, klang.bass, klang.mitte, klang.hoehe, klang.energie, klang.schlag, klang.phase, klang.takt, klang.uhr, n, ...zitter, klang.traege], 0);
    farben.forEach((f, i) => w.set([...f, 1], 16 + i * 4));
    effekt.werte?.(this, z, w.subarray(32), klang, zeit, dt);
    g.queue.writeBuffer(this.ub, 0, w);
    g.queue.writeTexture({ texture: this.spek }, klang.verlauf, { bytesPerRow: BAENDER }, [BAENDER, VERLAUF]);
    g.queue.writeTexture({ texture: this.well }, klang.wellen, { bytesPerRow: WELLE }, [WELLE, VERLAUF]);
    const nd = [this.frisch ? 1 : effekt.glaettung ?? .12, effekt.glanz ?? .12, (effekt.belichtung ?? 1) * (this.blende ?? 1), this.hdr ? 3.5 : 1, effekt.korn ?? .012, n, effekt.vignette ?? .35, 0, ...this.blitz];
    g.queue.writeBuffer(this.nb, 0, new Float32Array(nd)); this.frisch = false;
    const enc = g.createCommandEncoder(), messen = this.zq && !this.liest;
    this.zeitAnfang = messen ? { timestampWrites: { querySet: this.zq, beginningOfPassWriteIndex: 0 } } : null;   // misst ab dem ersten Durchgang des Effekts
    if (effekt.zeichnen) effekt.zeichnen(this, z, enc, dt); else this.malen(enc, this.szene, true, (p) => { p.setPipeline(z.p); if (z.g1) p.setBindGroup(1, z.g1.gruppe); p.draw(3); });
    const neu = this.alt[n & 1], alt = this.alt[1 - (n & 1)];
    this.nach(enc, "zeitlich", neu.createView(), this.szene, alt, { schluessel: "z" + (n & 1) });
    for (let i = 0; i < S; i++) this.nach(enc, "runter", this.ab[i].createView(), i ? this.ab[i - 1] : neu, neu === this.alt[0] ? this.alt[1] : this.alt[0], { schluessel: "r" + i + (i ? "" : n & 1), eins: i === 0 });
    for (let i = S - 2; i >= 0; i--) this.nach(enc, "hoch", this.auf[i].createView(), i === S - 2 ? this.ab[S - 1] : this.auf[i + 1], this.ab[i], { schluessel: "h" + i });
    this.nach(enc, "schluss", this.ctx.getCurrentTexture().createView(), neu, this.auf[0], { schluessel: "s" + (n & 1), zeit: messen ? { querySet: this.zq, endOfPassWriteIndex: 1 } : null });
    if (messen) { enc.resolveQuerySet(this.zq, 0, 2, this.zb, 0); enc.copyBufferToBuffer(this.zb, 0, this.zl, 0, 16); }
    g.queue.submit([enc.finish()]);
    if (messen) { this.liest = true; this.zl.mapAsync(GPUMapMode.READ).then(() => { const t = new BigInt64Array(this.zl.getMappedRange()); const ms = Number(t[1] - t[0]) / 1e6; this.zl.unmap(); if (ms > 0 && ms < 500) this.gpuMs = this.gpuMs ? this.gpuMs + (ms - this.gpuMs) * .1 : ms; this.liest = false; }).catch(() => { this.liest = false; }); }
  }
}
