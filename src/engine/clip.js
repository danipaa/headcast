import { Solver, camFor } from './solver.js'; import { smoothTake } from './motion.js';
/** Landmarks for a whole clip in, one fixed head and its performance out. */
export function solveClip(m, S, { obs, w, h, fps, smooth = 1 }, say = () => {}) {
  const T = obs.length, cam = camFor(w, h), O = obs.map(o => Solver.canon(o, cam)), n = Math.min(16, T);
  // Shape frames: sharp ones, spread over the clip and over head angles, so profile information gets used.
  const span = T / n, keys = Array.from({ length: n }, (_, i) => { let b = Math.floor(i * span), q = 1e9; for (let t = Math.floor(i * span); t < Math.min(T, Math.floor((i + 1) * span) || 1); t++) if ((obs[t].spread ?? 1) < q) { q = obs[t].spread ?? 1; b = t; } return b; });
  S.o.temporal = S.o.turnT = S.o.fineT = 0; S.setIdentity(new Float64Array(m.nI)); const kf = keys.map(i => { const f = S.newFrame(); S.init(f, O[i].obs, O[i].cam); S.step(f, O[i].obs, O[i].cam, { iters: 4 }); return f; });
  S.solveIdentity(kf, keys.map(i => O[i].obs), keys.map(i => O[i].cam), { rounds: 8, onProgress: p => say('Solving your head shape', p * .4) }); const f = O[keys[0]].cam, fk = f.f / f.f0; O.forEach(o => (o.cam.f = o.cam.f0 * fk)); cam.f *= fk;
  // Time links scale with frame rate: neighbours that are closer in time are held closer together.
  const tk = Math.sqrt(Math.max(.4, (fps || 30) / 15)); S.o.temporal = T > 1 ? 9 * tk : 0; S.o.turnT = T > 1 ? 14 * tk : 0; S.o.fineT = T > 1 ? 5 * tk : 0; const fr = S.newFrame(), rows = [], rot = [], trans = [], fine = []; S.init(fr, O[0].obs, O[0].cam); let e = 0;
  for (let t = 0; t < T; t++) { const { obs: o, cam: c, k } = O[t], prev = S.copy(fr); let x = S.step(fr, o, c, { iters: t ? 2 : 10, prev: t ? prev : null }); if (x > 14) { S.init(fr, o, c); x = S.step(fr, o, c, { iters: 6 }); } e += x / k / T; const r = S.rig(fr); rows.push(r.w); rot.push(r.rot); trans.push(r.trans); fine.push(r.d); if (t % 12 === 0) say('Solving the performance', .4 + .6 * t / T); }
  return { id: Float32Array.from(S.id), ...smoothTake({ rows, rot, trans, fine }, m, fps || 30, smooth), cam, err: e };
}
