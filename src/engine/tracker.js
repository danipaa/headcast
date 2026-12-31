// Runs the landmark model on whatever this device is best at and keeps every lane busy.
import { S, download, boxOf } from './landmarks.js';
const FILES = { gpu: ['/models/glr_head_small.onnx', 16702383], cpu: ['/models/glr_head_small.tflite', 33359088] };
export class Rpc { constructor(w, onProg) { this.w = w; this.q = new Map(); this.n = 0; w.onmessage = ({ data }) => { if (data.id) { const p = this.q.get(data.id); this.q.delete(data.id); data.err ? p[1](new Error(data.err)) : p[0](data.r); } else onProg?.(data); }; w.onerror = e => { for (const p of this.q.values()) p[1](new Error(e.message || 'The worker stopped.')); this.q.clear(); }; } call(op, a, t = []) { return new Promise((r, j) => { this.q.set(++this.n, [r, j]); this.w.postMessage({ id: this.n, op, a }, t); }); } end() { this.w.terminate(); } }
const lane = () => new Rpc(new Worker(new URL('./lm.worker.js', import.meta.url), { type: 'module' }));
export class Tracker {
  static async create(onProgress, { force } = {}) {
    const t = new Tracker(), base = location.origin; t.lanes = []; t.cut = []; let adapter = null; if (force !== 'cpu') try { adapter = await navigator.gpu?.requestAdapter({ powerPreference: 'high-performance' }); if (force !== 'gpu' && (adapter?.info?.isFallbackAdapter || adapter?.isFallbackAdapter || /swiftshader|llvmpipe/i.test(adapter?.info?.architecture + adapter?.info?.vendor + adapter?.info?.description))) adapter = null; } catch { /* no WebGPU */ }
    if (adapter) { const l = lane(); try { const bytes = await download(base + FILES.gpu[0], FILES.gpu[1], p => onProgress('Downloading the face model (17 MB, once)', p)); onProgress('Warming up the graphics card', 1); const i = await Promise.race([l.call('init', { kind: 'gpu', bytes, base }, [bytes]), new Promise((_, j) => setTimeout(() => j(new Error('GPU start timed out')), force === 'gpu' ? 9e5 : 45000))]); if (i.ms > 180 && force !== 'gpu') throw new Error('GPU slower than CPU'); t.lanes = [l]; t.kind = 'GPU'; t.ms = i.ms; t.depth = 2; return t; } catch (e) { console.warn('Falling back to CPU:', e.message); l.end(); } }
    const cores = navigator.hardwareConcurrency || 4, mob = /Mobi|Android|iPhone|iPad/.test(navigator.userAgent) || innerWidth < 820, n = Math.max(1, Math.min(mob ? 3 : 6, (navigator.deviceMemory || 8) < 4 ? 2 : 9, Math.floor(cores * (mob ? .5 : .75)))), bytes = await download(base + FILES.cpu[0], FILES.cpu[1], p => onProgress('Downloading the face model (33 MB, once)', p)); onProgress(`Starting ${n} processor ${n > 1 ? 'lanes' : 'lane'}`, 1);
    const first = lane(), i = await first.call('init', { kind: 'cpu', bytes, base }); t.lanes = [first]; t.kind = 'CPU'; t.ms = i.ms / n; t.depth = n; const more = Array.from({ length: n - 1 }, lane); t.more = Promise.all(more.map(l => l.call('init', { kind: 'cpu', bytes, base }).then(() => t.lanes.push(l), () => l.end()))); await t.more; t.ms = i.ms / t.lanes.length; t.depth = t.lanes.length; return t;
  }
  constructor() { this.k = 0; this.cv = new OffscreenCanvas(S, S); this.cx = this.cv.getContext('2d'); }
  async detect(src) { const bmp = await createImageBitmap(src); return this.lanes[0].call('detect', { bmp }, [bmp]); }
  /** Crop on this thread, infer on the next free lane. */
  async track(src, box) { const a = await this.pass(src, box); if (!this.careful) return a; const j = box.size * .035, b = await this.pass(src, { x: box.x - j * 1.7, y: box.y - j * .6, size: box.size + j * 2 }); if (Math.abs((b.spread ?? 1) - (a.spread ?? 1)) > 6) return a; const p = a.p.slice(); for (let i = 0; i < p.length; i++) { const wa = 1 / Math.max(.3, a.s ? a.s[i >> 1] : 1) ** 2, wb = 1 / Math.max(.3, b.s ? b.s[i >> 1] : 1) ** 2; p[i] = (a.p[i] * wa + b.p[i] * wb) / (wa + wb); } return { ...a, p }; }
  /** One look at one crop. */
  pass(src, box) { const k = S / box.size, { cx } = this; cx.fillStyle = '#000'; cx.fillRect(0, 0, S, S); cx.imageSmoothingQuality = 'high'; cx.setTransform(k, 0, 0, k, -box.x * k, -box.y * k); cx.drawImage(src, 0, 0); cx.setTransform(1, 0, 0, 1, 0, 0); const bmp = this.cv.transferToImageBitmap(), l = this.lanes.reduce((a, b) => b.q.size < a.q.size ? b : a); return l.call('track', { bmp, box, cut: true }, [bmp]); }
  /**
   * Track a whole clip. `frames` yields drawable canvases in order; results come back in order too.
   * Lanes run ahead using the newest known face box, and a frame whose face drifted out of its box is redone.
   */
  async clip(frames, T, { onFrame, cancelled }) {
    const obs = new Array(T).fill(null); let box = null, prev = null, newest = -1, busy = new Set(), t = 0, miss = 0, found = false;
    for await (const src of frames) {
      if (cancelled()) throw new Error('cancelled'); const i = t++;
      if (!box) { const o = await this.detect(src.c); if (!o) { src.free(); if (!found && i > 60) throw new Error('No face found in the first seconds. Use a clip where one face is large and well lit.'); miss++; continue; } found = true; obs[i] = o; box = boxOf(o); prev = null; newest = i; onFrame(i, o, src.c); src.free(); continue; }
      const ahead = prev ? Math.min(3, i - newest) : 0, use = { x: box.x + (prev ? (box.x - prev.x) * ahead : 0), y: box.y + (prev ? (box.y - prev.y) * ahead : 0), size: box.size };
      const job = (async () => { let o = await this.track(src.c, use), b = boxOf(o); const off = Math.hypot(b.x + b.size / 2 - use.x - use.size / 2, b.y + b.size / 2 - use.y - use.size / 2) / use.size, sc = b.size / use.size; if (o.spread < 16 && (off > .09 || sc > 1.12 || sc < .82)) { o = await this.track(src.c, b); b = boxOf(o); } if (o.spread > 14 || b.size < 24) { o = await this.detect(src.c); if (!o) { miss++; if (i > newest) box = null; src.free(); return; } b = boxOf(o); } obs[i] = o; if (i > newest) { prev = i - newest === 1 ? box : null; box = b; newest = i; } onFrame(i, o, src.c); src.free(); })().finally(() => busy.delete(job)); busy.add(job); if (busy.size >= this.depth + (this.kind === 'GPU' ? 0 : 1)) await Promise.race(busy);
    }
    await Promise.all(busy); if (!found) throw new Error('No face found in this video.'); let last = obs.find(Boolean); for (let i = 0; i < t; i++) { if (obs[i]) last = obs[i]; else obs[i] = last; } return { obs: obs.slice(0, t), miss };
  }
}
