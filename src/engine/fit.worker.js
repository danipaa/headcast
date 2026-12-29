import { HeadModel } from './head.js'; import { Solver, camFor, smoothClip } from './solver.js'; import { SkinBaker } from './bake.js';
let m, S, live, atlas = {};
const ops = {
  async init({ base }) { m = await HeadModel.load(base); S = new Solver(m); return true; },
  clip({ obs, w, h, smooth }) {
    const T = obs.length, cam = camFor(w, h), n = Math.min(10, T), keys = [...new Set(Array.from({ length: n }, (_, i) => Math.round(i * (T - 1) / Math.max(1, n - 1))))];
    S.o.temporal = 0; S.setIdentity(new Float64Array(m.nI));
    const kf = keys.map(i => { const f = S.newFrame(); S.init(f, obs[i], cam); S.step(f, obs[i], cam, { iters: 4 }); return f; });
    S.solveIdentity(kf, keys.map(i => obs[i]), keys.map(() => cam), { onProgress: p => postMessage({ progress: p * .5, stage: 'Solving your head shape' }) });
    const fr = S.newFrame(); S.init(fr, obs[0], cam); S.o.temporal = T > 1 ? 9 : 0; let e = 0, rows = [], rot = [], trans = [];
    for (let t = 0; t < T; t++) { const prev = { w: fr.w.slice() }; const x = S.step(fr, obs[t], cam, { iters: t ? 2 : 8, prev: t ? prev : null }); if (x > w * .06) { S.init(fr, obs[t], cam); S.step(fr, obs[t], cam, { iters: 4 }); } e += x / T; const r = S.rig(fr); rows.push(r.w); rot.push(r.rot); trans.push(r.trans); if (t % 10 === 0) postMessage({ progress: .5 + .5 * t / T, stage: 'Solving motion, frame ' + (t + 1) + ' of ' + T }); }
    const cl = r => { for (let i = 0; i < r.length; i++) r[i] = Math.min(1, Math.max(0, r[i])); return r; };
    return { id: Float32Array.from(S.id), rows: smoothClip(rows, smooth).map(cl), rot: smoothClip(rot, smooth), trans: smoothClip(trans, smooth), cam, err: e };
  },
  photos({ obs, sizes }) {
    S.o.temporal = 0; S.setIdentity(new Float64Array(m.nI)); const cams = sizes.map(([w, h]) => camFor(w, h));
    const kf = obs.map((o, i) => { const f = S.newFrame(); S.init(f, o, cams[i]); S.step(f, o, cams[i], { iters: 4 }); return f; });
    const err = S.solveIdentity(kf, obs, cams, { rounds: 8, onProgress: p => postMessage({ progress: p, stage: 'Matching your head across ' + obs.length + (obs.length > 1 ? ' photos' : ' photo') }) });
    const r = kf.map(f => S.rig(f)); return { id: Float32Array.from(S.id), rows: r.map(x => x.w), rot: r.map(x => x.rot), trans: r.map(x => x.trans), cams, cam: cams[0], err };
  },
  bake({ imgs, id, rows, rot, trans, cams, size, delight, verts }) {
    const B = new SkinBaker(m, size), N = m.neutral(id), J = m.jointsFor(id), iris = [];
    imgs.forEach((img, i) => { const v = verts ? verts[i] : m.skinTo(m.addExpr(N.slice(), rows[i]), m.pose(J, rot[i], trans[i]), new Float32Array(m.nV * 3)); B.add(img, v, m.normals(v), cams[i], 1 / (.3 + rows[i].reduce((a, b) => a + b, 0)) ** 2); postMessage({ progress: (i + 1) / (imgs.length + 1), stage: 'Projecting skin' });
      // iris colour: sample the iris ring where it lands in the picture
      const ir = m.region('irises'), c = cams[i], sx = img.width / c.w, sy = img.height / c.h; if (rows[i][m.exprIndex.eyes_closed_l] < .3) for (let q = 0; q < m.nV; q += 3) if (ir[q] > 128) { const z = -v[q * 3 + 2], x = (c.cx + c.f * v[q * 3] / z) * sx | 0, y = (c.cy - c.f * v[q * 3 + 1] / z) * sy | 0; if (x > 0 && y > 0 && x < img.width && y < img.height) { const o = (y * img.width + x) * 4; iris.push([img.data[o], img.data[o + 1], img.data[o + 2]]); } } });
    const t = B.finish({ delight }); iris.sort((a, b) => a[0] + a[1] + a[2] - b[0] - b[1] - b[2]); const mid = iris.slice(iris.length * .3 | 0, iris.length * .6 | 0), eye = mid.length ? [0, 1, 2].map(k => mid.reduce((s, c) => s + c[k], 0) / mid.length) : null;
    return { size: t.size, data: t.data, tone: t.tone, eye };
  },
  liveStart() { live = null; return true; },
  live({ o, w, h }) {
    if (!live) { const cam = camFor(w, h); S.o.temporal = 0; S.setIdentity(new Float64Array(m.nI)); const f = S.newFrame(); S.init(f, o, cam); S.step(f, o, cam, { iters: 4 }); live = { cam, f, keep: [[f, o]], n: 0 }; }
    const L = live; L.n++; S.o.temporal = 7; const prev = { w: L.f.w.slice() }, err = S.step(L.f, o, L.cam, { iters: 2, prev });
    if (err > w * .06) { live = null; return { lost: true }; }
    if (L.n < 90 && L.n % 15 === 0) { L.keep.push([{ R: L.f.R.slice(), t: [...L.f.t], eyes: L.f.eyes.slice(), w: L.f.w.slice() }, o]); S.o.temporal = 0; S.solveIdentity(L.keep.map(k => k[0]), L.keep.map(k => k[1]), L.keep.map(() => L.cam), { rounds: 2 }); }
    return { ...S.rig(L.f), id: L.n < 92 ? Float32Array.from(S.id) : null, cam: L.cam, err };
  },
};
onmessage = async ({ data: { id, op, a } }) => { try { postMessage({ id, r: await ops[op](a) }); } catch (e) { postMessage({ id, err: e.message || String(e) }); } };
