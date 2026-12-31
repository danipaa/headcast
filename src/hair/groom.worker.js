import { Groomer } from './groom.js';
// Finished hair is kept in the browser, packed to about a third of its size, so a style you have used before opens at once.
const VER = 'h8', KEEP = 8; let g, dbp;
const db = () => dbp ||= new Promise((r, j) => { const q = indexedDB.open('headcast-hair', 1); q.onupgradeneeded = () => q.result.createObjectStore('g'); q.onsuccess = () => r(q.result); q.onerror = () => j(q.error); });
const ask = async (mode, f) => { const s = (await db()).transaction('g', mode).objectStore('g'); return new Promise((r, j) => { const q = f(s); q.onsuccess = () => r(q.result); q.onerror = () => j(q.error); }); };
const pack = r => { const c = r.curve, m = c.length / 4, p = new Int16Array(m * 3), w = new Uint8Array(m); for (let i = 0; i < m; i++) { for (let k = 0; k < 3; k++) p[i * 3 + k] = Math.max(-32767, Math.min(32767, Math.round(c[i * 4 + k] * 40000))); w[i] = Math.round(Math.min(1, Math.max(0, c[i * 4 + 3])) * 255); } return { ...r, curve: null, p, w, at: Date.now() }; };
const unpack = r => { const m = r.w.length, c = new Float32Array(m * 4); for (let i = 0; i < m; i++) { c[i * 4] = r.p[i * 3] / 40000; c[i * 4 + 1] = r.p[i * 3 + 1] / 40000; c[i * 4 + 2] = r.p[i * 3 + 2] / 40000; c[i * 4 + 3] = r.w[i] / 255; } const { p, w, at, ...o } = r; return { ...o, curve: c }; };
async function put(key, r) { try { await ask('readwrite', s => s.put(r, key)); const keys = await ask('readonly', s => s.getAllKeys()); if (keys.length > KEEP) { const all = []; for (const k of keys) all.push([k, (await ask('readonly', s => s.get(k)))?.at || 0]); all.sort((a, b) => a[1] - b[1]); for (const [k] of all.slice(0, keys.length - KEEP)) await ask('readwrite', s => s.delete(k)); } } catch { /* no room or private window: it just grows again */ } }
onmessage = async ({ data: { id, k, a, key } }) => {
  try {
    let r = null; const store = key && VER + key;
    if (k === 'init') { g = new Groomer(a); g.lipv = a.lip; }
    else if (k === 'recall') { const v = await ask('readonly', s => s.get(store)).catch(() => null); r = v ? unpack(v) : null; }
    else { if (a.map) { const { d, S, x0, y0, w, h } = a.map; a.field = (x, y, v) => { const i = Math.floor((x - x0) / w * S), j = Math.floor((y - y0) / h * S); return i < 0 || j < 0 || i >= S || j >= S ? v : v * d[j * S + i]; }; } r = g[k](a); }
    const save = store && r && k !== 'recall' ? pack(r) : null, t = r ? Object.values(r).filter(x => x?.buffer).map(x => x.buffer) : []; if (save) for (const [n, v] of Object.entries(save)) if (v?.buffer && t.includes(v.buffer)) save[n] = v.slice();
    postMessage({ id, r }, [...new Set(t)]); if (save) put(store, save);
  } catch (e) { postMessage({ id, e: String(e.stack) }); }
};
