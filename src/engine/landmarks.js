// Google's GNM Landmarks Regressor (GLR, Apache-2.0) running on-device through LiteRT.js.
import { loadLiteRt, loadAndCompile, Tensor } from '@litertjs/core';
const S = 448;
export class LandmarkNet {
  static async create(onProgress, base = location.origin) {
    const net = new LandmarkNet();
    await loadLiteRt(base + '/litert/');
    const res = await fetch(base + '/models/glr_head_small.tflite'); if (!res.ok) throw new Error('The face model did not download. Check your connection and try again.');
    const total = 33359088, rd = res.body.getReader(), buf = new Uint8Array(total); let n = 0;
    for (;;) { const { done, value } = await rd.read(); if (done) break; buf.set(value, n); n += value.length; onProgress?.(n / total); }
    let err; for (const accelerator of ('gpu' in navigator ? ['webgpu', 'wasm'] : ['wasm'])) {
      try { net.model = await loadAndCompile(buf, { accelerator }); net.backend = accelerator; 
        // Prove the accelerator on a known face before trusting it with the visitor's.
        const r = await fetch(base + '/demos/hero.jpg'), b = r.ok && await createImageBitmap(await r.blob()), t = b && await net.detect(b, b.width, b.height);
        if (b && !(t && t.spread < 4 && Math.abs(t.p[0] - 186) < 25 && Math.abs(t.p[1] - 303) < 30) && accelerator !== 'wasm') throw new Error('accelerator check failed'); net.check = t && [t.spread, t.p[0], t.p[1]]; return net; }
      catch (e) { err = e; console.warn(accelerator, e); }
    }
    throw err;
  }
  constructor() { this.cv = typeof OffscreenCanvas !== 'undefined' ? new OffscreenCanvas(S, S) : Object.assign(document.createElement('canvas'), { width: S, height: S }); this.cx = this.cv.getContext('2d', { willReadFrequently: true }); this.x = new Uint8Array(S * S * 3); }
  async run(x) {
    const t = new Tensor(x, [1, S, S, 3]), out = await this.model.run({ [this.model.getInputDetails()[0].name]: t }), r = {};
    for (const [k, v] of Object.entries(out)) { const c = this.backend === 'webgpu' ? await v.moveTo('wasm') : v; const a = Float32Array.from(c.toTypedArray()); r[a.length === 1458 ? 'p' : a.length === 729 ? 's' : k] = a; c.delete(); }
    t.delete?.(); return r;
  }
  /** One pass on a square region {x,y,size} of any drawable source. */
  async pass(src, box) {
    const { cx, x } = this; cx.fillStyle = '#000'; cx.fillRect(0, 0, S, S); const k = S / box.size; cx.imageSmoothingQuality = 'high';
    cx.setTransform(k, 0, 0, k, -box.x * k, -box.y * k); cx.drawImage(src, 0, 0); cx.setTransform(1, 0, 0, 1, 0, 0);
    const d = cx.getImageData(0, 0, S, S).data; for (let i = 0, j = 0; i < d.length; i += 4) { x[j++] = d[i]; x[j++] = d[i + 1]; x[j++] = d[i + 2]; }
    const r = await this.run(x), p = new Float32Array(1458), s = new Float32Array(729); let c = 0;
    for (let l = 0; l < 729; l++) { p[l * 2] = r.p[l * 2] / k + box.x; p[l * 2 + 1] = r.p[l * 2 + 1] / k + box.y; s[l] = Math.sqrt(Math.max(0, r.s[l])) / k; }
    const q = Float32Array.from(r.s).sort(); const spread = Math.sqrt(Math.max(q[364], 0)); return { p, s, spread };
  }
  boxFrom(o) { let a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (let l = 0; l < 729; l++) { const x = o.p[l * 2], y = o.p[l * 2 + 1]; a = Math.min(a, x); b = Math.max(b, x); c = Math.min(c, y); d = Math.max(d, y); } const size = Math.max(b - a, d - c) * 1.2; return { x: (a + b - size) / 2, y: (c + d - size) / 2, size }; }
  /** Find the face from scratch: whole image, then overlapping tiles if that is not confident. */
  async detect(src, W, H) {
    const z = Math.max(W, H), full = { x: (W - z) / 2, y: (H - z) / 2, size: z }, m = Math.min(W, H), tries = [full];
    for (const f of [0.75, 0.5]) for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) { const s = m * f; tries.push({ x: (W - s) * j / 2, y: (H - s) * i / 2, size: s }); }
    let best = null;
    for (const [i, t] of tries.entries()) { let b = t, o; for (let k = 0; k < 3; k++) { o = await this.pass(src, b); b = this.boxFrom(o); if (b.size < 24 || o.spread > 40) break; } if (b.size >= 24 && (!best || o.spread < best.spread)) best = o; if (best && best.spread < 5) break; if (i > 9 && best && best.spread < 9) break; }
    return best && best.spread < 12 ? best : null;
  }
}
