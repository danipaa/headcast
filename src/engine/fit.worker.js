import { HeadModel } from './head.js'; import { Solver, camFor } from './solver.js'; import { solveClip } from './clip.js';
let m, S, live; const say = (stage, progress) => postMessage({ progress, stage });
const canon = (o, cam) => Solver.canon(o, cam);
const ops = {
  async init({ base }) { m = await HeadModel.load(base); S = new Solver(m); return true; },
  clip(a) { return solveClip(m, S, a, say); },
  photos({ obs, sizes }) {
    S.o.temporal = S.o.turnT = S.o.fineT = 0; S.setIdentity(new Float64Array(m.nI)); const cams = sizes.map(([w, h]) => camFor(w, h)), O = obs.map((o, i) => canon(o, cams[i])); if (O.length > 1) O.forEach(o => (o.cam.free = 1));
    const kf = O.map(o => { const f = S.newFrame(); S.init(f, o.obs, o.cam); S.step(f, o.obs, o.cam, { iters: 4 }); return f; }), err = S.solveIdentity(kf, O.map(o => o.obs), O.map(o => o.cam), { rounds: 12, onProgress: p => say('Matching your head across ' + obs.length + (obs.length > 1 ? ' photos' : ' photo'), p) }) / O[0].k; const fk = O[0].cam.f / O[0].cam.f0; cams.forEach(c => (c.f *= fk));
    const r = kf.map(f => S.rig(f)); return { id: Float32Array.from(S.id), rows: r.map(x => x.w), fine: r.map(x => x.d), rot: r.map(x => x.rot), trans: r.map(x => x.trans), cams, cam: cams[0], err };
  },
  liveStart() { live = null; return true; },
  live({ o, w, h }) {
    const cam0 = camFor(w, h), c = canon(o, cam0); if (!live) { S.o.temporal = S.o.turnT = S.o.fineT = 0; S.setIdentity(new Float64Array(m.nI)); const f = S.newFrame(); S.init(f, c.obs, c.cam); S.step(f, c.obs, c.cam, { iters: 4 }); live = { f, keep: [[S.copy(f), c]], n: 0 }; }
    const L = live; L.n++; S.o.temporal = 9; S.o.turnT = 14; S.o.fineT = 6; const err = S.step(L.f, c.obs, c.cam, { iters: 2, prev: S.copy(L.f) }); if (err > 16) { live = null; return { lost: true }; }
    if (L.n < 90 && L.n % 15 === 0) { L.keep.push([S.copy(L.f), c]); S.o.temporal = S.o.turnT = S.o.fineT = 0; S.solveIdentity(L.keep.map(k => k[0]), L.keep.map(k => k[1].obs), L.keep.map(k => k[1].cam), { rounds: 1, focal: false }); }
    return { ...S.rig(L.f), id: L.n < 92 ? Float32Array.from(S.id) : null, cam: cam0, err: err / c.k };
  },
};
onmessage = async ({ data: { id, op, a } }) => { try { postMessage({ id, r: await ops[op](a) }); } catch (e) { postMessage({ id, err: e.message || String(e) }); } };
