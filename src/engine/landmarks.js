// Google's GNM Landmarks Regressor (GLR, Apache-2.0) running on this device.
// Fast path: ONNX Runtime on WebGPU. Everywhere else: LiteRT on the CPU, several copies side by side.
export const S = 448;
export async function download(url, total, onProgress) { const res = await fetch(url); if (!res.ok) throw new Error('The face model did not download. Check your connection and try again.'); const rd = res.body.getReader(), buf = new Uint8Array(total); let n = 0; for (;;) { const { done, value } = await rd.read(); if (done) break; buf.set(value, n); n += value.length; onProgress?.(n / total); } return buf.buffer; }
export class LandmarkNet {
  static async gpu(bytes, base) {
    const net = new LandmarkNet('webgpu'), ort = net.ort = await import('onnxruntime-web/webgpu'); ort.env.wasm.numThreads = 1; ort.env.logLevel = 'error';
    net.s = await ort.InferenceSession.create(new Uint8Array(bytes), { executionProviders: ['webgpu'], graphOptimizationLevel: 'all' }); return net.prove(base);
  }
  static async cpu(bytes, base) { const net = new LandmarkNet('cpu'), { loadLiteRt, loadAndCompile, Tensor } = await import('@litertjs/core'); await loadLiteRt(base + '/litert/'); net.T = Tensor; net.model = await loadAndCompile(new Uint8Array(bytes), { accelerator: 'wasm' }); return net.prove(base); }
  constructor(kind) { this.kind = kind; this.cv = new OffscreenCanvas(S, S); this.cx = this.cv.getContext('2d', { willReadFrequently: true }); this.x = new Uint8Array(S * S * 3); }
  /** Check against a known face before trusting a device with the visitor's, and time it. */
  async prove(base) { const r = await fetch(base + '/demos/check.jpg'), b = await createImageBitmap(await r.blob()), t = await this.detect(b); if (!(t && t.spread < 4 && Math.abs(t.p[0] - 186) < 25 && Math.abs(t.p[1] - 303) < 30)) throw new Error('This device failed the accuracy check.'); const t0 = performance.now(); for (let i = 0; i < 3; i++) await this.pass(b, this.boxFrom(t)); this.ms = (performance.now() - t0) / 3; b.close(); return this; }
  async run(x) {
    if (this.s) { const o = await this.s.run({ [this.s.inputNames[0]]: new this.ort.Tensor('uint8', x, [1, S, S, 3]) }), r = {}; for (const v of Object.values(o)) r[v.dims.at(-1) === 2 ? 'p' : 's'] = v.data; return r; }
    const t = new this.T(x, [1, S, S, 3]), out = await this.model.run({ [this.model.getInputDetails()[0].name]: t }), r = {}; for (const c of Object.values(out)) { const a = Float32Array.from(c.toTypedArray()); r[a.length === 1458 ? 'p' : 's'] = a; c.delete(); } t.delete?.(); return r;
  }
  /** One pass on a square region {x,y,size}. If `cut`, src is already that region at 448 px. */
  async pass(src, box, cut) {
    const { cx, x } = this, k = S / box.size; if (cut) cx.drawImage(src, 0, 0); else { cx.fillStyle = '#000'; cx.fillRect(0, 0, S, S); cx.imageSmoothingQuality = 'high'; cx.setTransform(k, 0, 0, k, -box.x * k, -box.y * k); cx.drawImage(src, 0, 0); cx.setTransform(1, 0, 0, 1, 0, 0); }
    const d = cx.getImageData(0, 0, S, S).data; for (let i = 0, j = 0; i < d.length; i += 4) { x[j++] = d[i]; x[j++] = d[i + 1]; x[j++] = d[i + 2]; }
    const r = await this.run(x), p = new Float32Array(1458), s = new Float32Array(729); for (let l = 0; l < 729; l++) { p[l * 2] = r.p[l * 2] / k + box.x; p[l * 2 + 1] = r.p[l * 2 + 1] / k + box.y; s[l] = Math.sqrt(Math.max(0, r.s[l])) / k; }
    return { p, s, spread: Math.sqrt(Math.max(0, Float32Array.from(r.s).sort()[364])) };
  }
  boxFrom(o) { return boxOf(o); }
  /** Find the face from scratch: whole image, then overlapping tiles if that is not confident. */
  async detect(src) {
    const W = src.width, H = src.height, z = Math.max(W, H), m = Math.min(W, H), tries = [{ x: (W - z) / 2, y: (H - z) / 2, size: z }]; for (const f of [.75, .5]) for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) { const s = m * f; tries.push({ x: (W - s) * j / 2, y: (H - s) * i / 2, size: s }); }
    let best = null; for (const [i, t] of tries.entries()) { let b = t, o; for (let k = 0; k < 3; k++) { o = await this.pass(src, b); b = boxOf(o); if (b.size < 24 || o.spread > 40) break; } if (b.size >= 24 && (!best || o.spread < best.spread)) best = o; if (best && best.spread < 5) break; if (i > 9 && best && best.spread < 9) break; }
    return best && best.spread < 12 ? best : null;
  }
}
export function boxOf(o, grow = 1.12) { let a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (let l = 0; l < 729; l++) { const x = o.p[l * 2], y = o.p[l * 2 + 1]; a = Math.min(a, x); b = Math.max(b, x); c = Math.min(c, y); d = Math.max(d, y); } const size = Math.max(b - a, d - c) * grow; return { x: (a + b - size) / 2, y: (c + d - size) / 2, size }; }
