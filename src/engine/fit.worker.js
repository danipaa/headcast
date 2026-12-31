import { HeadModel, mul3, matToAxis } from './head.js'; import { Solver, camFor } from './solver.js'; import { solveClip } from './clip.js';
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
    const cam0 = camFor(w, h), c = canon(o, cam0); if (!live) { S.o.temporal = S.o.turnT = S.o.fineT = 0; S.setIdentity(new Float64Array(m.nI)); const f = S.newFrame(); S.init(f, c.obs, c.cam); S.step(f, c.obs, c.cam, { iters: 4 }); live = { f, keep: [[S.copy(f), c]], n: 0, cover: [1, 0, 0, 0, 0] }; }
    const L = live; L.n++; S.o.temporal = 9; S.o.turnT = 14; S.o.fineT = 6; const err = S.step(L.f, c.obs, c.cam, { iters: 2, prev: S.copy(L.f) }); if (err > 16) { live = null; return { lost: true }; }
    // The shape learns from views it has not seen yet: straight on, both sides, up and down.
    const hd = matToAxis(mul3(L.f.R, L.f.H)), yaw = hd[1], pit = hd[0], hold = L.keep.reduce((q, k) => Math.min(q, Math.hypot(yaw - k.yaw, pit - k.pit)), 9); L.keep[0].yaw ??= yaw; L.keep[0].pit ??= pit; const b0 = L.keep[0]; if (yaw - b0.yaw > .28) L.cover[1] = 1; if (yaw - b0.yaw < -.28) L.cover[2] = 1; if (pit - b0.pit > .16) L.cover[3] = 1; if (pit - b0.pit < -.16) L.cover[4] = 1; let fresh = L.n < 30;
    if (L.n % 6 === 0 && L.n > 8 && L.n < 1800 && L.keep.length < 12 && err < 7 && (hold > .13 || (L.keep.length < 4 && L.n % 18 === 0))) { fresh = true; L.keep.push(Object.assign([S.copy(L.f), c], { yaw, pit })); S.o.temporal = S.o.turnT = S.o.fineT = 0; S.solveIdentity(L.keep.map(k => k[0]), L.keep.map(k => k[1].obs), L.keep.map(k => k[1].cam), { rounds: 1, focal: false }); }
    return { ...S.rig(L.f), id: fresh ? Float32Array.from(S.id) : null, cover: L.cover, cam: cam0, err: err / c.k };
  },
};
onmessage = async ({ data: { id, op, a } }) => { try { postMessage({ id, r: await ops[op](a) }); } catch (e) { postMessage({ id, err: e.message || String(e) }); } };
