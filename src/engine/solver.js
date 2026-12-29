// Fits the GNM head to 729 image landmarks with a bounded Gauss-Newton solver.
// Camera: x right, y up, looking down -z.  u = cx + f x/-z,  v = cy - f y/-z.
import { rodrigues, mul3, matToAxis } from './head.js';

const NP = 10; // 3 rotation, 3 translation, 4 eye angles

function cholSolve(A, b, n) {
  const L = A;
  for (let j = 0; j < n; j++) {
    let d = L[j * n + j]; for (let k = 0; k < j; k++) d -= L[j * n + k] ** 2;
    d = Math.sqrt(Math.max(d, 1e-12)); L[j * n + j] = d;
    for (let i = j + 1; i < n; i++) { let s = L[i * n + j]; for (let k = 0; k < j; k++) s -= L[i * n + k] * L[j * n + k]; L[i * n + j] = s / d; }
  }
  for (let i = 0; i < n; i++) { let s = b[i]; for (let k = 0; k < i; k++) s -= L[i * n + k] * b[k]; b[i] = s / L[i * n + i]; }
  for (let i = n - 1; i >= 0; i--) { let s = b[i]; for (let k = i + 1; k < n; k++) s -= L[k * n + i] * b[k]; b[i] = s / L[i * n + i]; }
  return b;
}
/** Solve H d = g with lo <= x+d <= hi by freezing variables that hit a bound. */
function boundedStep(H, g, n, x, lo, hi) {
  const frozen = new Uint8Array(n), d = new Float64Array(n);
  for (let round = 0; round < 6; round++) {
    const idx = []; for (let i = 0; i < n; i++) if (!frozen[i]) idx.push(i);
    const m = idx.length, A = new Float64Array(m * m), b = new Float64Array(m);
    for (let a = 0; a < m; a++) {
      const i = idx[a]; let s = g[i];
      for (let j = 0; j < n; j++) if (frozen[j] && d[j]) s -= H[i * n + j] * d[j];
      b[a] = s; for (let c = 0; c <= a; c++) A[a * m + c] = H[i * n + idx[c]];
    }
    cholSolve(A, b, m); let hit = false;
    for (let a = 0; a < m; a++) {
      const i = idx[a]; d[i] = b[a];
      if (x[i] + d[i] < lo[i] - 1e-6) { d[i] = lo[i] - x[i]; frozen[i] = 1; hit = true; }
      else if (x[i] + d[i] > hi[i] + 1e-6) { d[i] = hi[i] - x[i]; frozen[i] = 1; hit = true; }
    }
    if (!hit) break;
  }
  return d;
}

export class Solver {
  constructor(model, opts = {}) {
    this.m = model; this.o = { expr: 6, sparse: 2, ident: 6, eye: 5, temporal: 0, ...opts };
    const L = this.L = model.lm.length, lm = model.lm;
    this.B = new Float64Array(L * 3); this.E = new Float64Array(model.nE * L * 3); this.I = new Float64Array(model.nI * L * 3);
    const inv = new Map(); lm.forEach((v, l) => { if (!inv.has(v)) inv.set(v, []); inv.get(v).push(l); });
    for (let l = 0; l < L; l++) for (let c = 0; c < 3; c++) this.B[l * 3 + c] = model.base[lm[l] * 3 + c];
    for (let k = 0; k < model.nE; k++) for (let i = model.eOff[k]; i < model.eOff[k + 1]; i++) for (const l of inv.get(model.eIdx[i]) || [])
      for (let c = 0; c < 3; c++) this.E[(k * L + l) * 3 + c] = model.eDel[i * 3 + c] * model.eScale[k];
    for (let k = 0; k < model.nI; k++) for (let l = 0; l < L; l++) for (let c = 0; c < 3; c++) this.I[(k * L + l) * 3 + c] = model.iDel[(k * model.nV + lm[l]) * 3 + c] * model.iScale[k];
    this.eye = new Int8Array(L); // 0 none, 1 left, 2 right
    for (let l = 0; l < L; l++) { if (model.skin[lm[l] * 4 + 2] > 127) this.eye[l] = 1; else if (model.skin[lm[l] * 4 + 3] > 127) this.eye[l] = 2; }
    const n = this.nx = NP + model.nE;
    this.lo = new Float64Array(n).fill(-Infinity); this.hi = new Float64Array(n).fill(Infinity);
    for (let k = 0; k < model.nE; k++) { this.lo[NP + k] = 0; this.hi[NP + k] = 1; }
    for (let k = 6; k < 10; k++) { this.lo[k] = -0.7; this.hi[k] = 0.7; }
    // rows of E that actually move landmarks -> sparse accumulation
  }
  newFrame() { return { R: rodrigues(0, 0, 0), t: [0, 0, -0.6], eyes: new Float64Array(4), w: new Float64Array(this.m.nE) }; }
  setIdentity(id) {
    this.id = Float64Array.from(id); const P = this.N = Float64Array.from(this.B);
    for (let k = 0; k < this.m.nI; k++) if (id[k]) for (let i = 0; i < P.length; i++) P[i] += id[k] * this.I[k * P.length + i];
    this.J = this.m.jointsFor(id);
  }
  /** Rough pose from the landmark box and in-plane tilt. */
  init(fr, obs, cam) {
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, mx = 0, my = 0; const L = this.L;
    for (let l = 0; l < L; l++) { const x = obs.p[l * 2], y = obs.p[l * 2 + 1]; mx += x; my += y; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    let bx0 = 1e9, bx1 = -1e9, by0 = 1e9, by1 = -1e9, c = [0, 0, 0];
    for (let l = 0; l < L; l++) { const b = this.N, i = l * 3; bx0 = Math.min(bx0, b[i]); bx1 = Math.max(bx1, b[i]); by0 = Math.min(by0, b[i + 1]); by1 = Math.max(by1, b[i + 1]); c[0] += b[i] / L; c[1] += b[i + 1] / L; c[2] += b[i + 2] / L; }
    const z = -cam.f * Math.max((bx1 - bx0) / (x1 - x0), (by1 - by0) / (y1 - y0)); mx /= L; my /= L;
    fr.R = rodrigues(0, 0, 0); fr.t = [(mx - cam.cx) * -z / cam.f - c[0], -(my - cam.cy) * -z / cam.f - c[1], z - c[2]];
    fr.eyes.fill(0); fr.w.fill(0);
    this.step(fr, obs, cam, { poseOnly: true, iters: 12 });
  }
  eyeR(fr) { return [null, rodrigues(-fr.eyes[1], fr.eyes[0], 0), rodrigues(-fr.eyes[3], fr.eyes[2], 0)]; }
  /** Point in bind pose, after expression and eye rotation. */
  local(fr, out) {
    const { L, N, E, m } = this; out.set(N);
    for (let k = 0; k < m.nE; k++) { const w = fr.w[k]; if (w) for (let i = 0, o = k * L * 3; i < L * 3; i++) out[i] += w * E[o + i]; }
    const R = this.eyeR(fr);
    for (let l = 0; l < L; l++) if (this.eye[l]) {
      const r = R[this.eye[l]], j = (this.eye[l] + 1) * 3, J = this.J, x = out[l * 3] - J[j], y = out[l * 3 + 1] - J[j + 1], z = out[l * 3 + 2] - J[j + 2];
      out[l * 3] = J[j] + r[0] * x + r[1] * y + r[2] * z; out[l * 3 + 1] = J[j + 1] + r[3] * x + r[4] * y + r[5] * z; out[l * 3 + 2] = J[j + 2] + r[6] * x + r[7] * y + r[8] * z;
    }
    return out;
  }
  /** Per-landmark residual and the 2x3 projection jacobian in camera space. */
  linearize(fr, obs, cam) {
    const L = this.L, X = this.local(fr, new Float64Array(L * 3)), r = new Float64Array(L * 2), P = new Float64Array(L * 6), Y = new Float64Array(L * 3), R = fr.R, J0 = this.J;
    let err = 0;
    for (let l = 0; l < L; l++) {
      const a = X[l * 3] - J0[0], b = X[l * 3 + 1] - J0[1], c = X[l * 3 + 2] - J0[2];
      const rx = R[0] * a + R[1] * b + R[2] * c, ry = R[3] * a + R[4] * b + R[5] * c, rz = R[6] * a + R[7] * b + R[8] * c;
      Y[l * 3] = rx; Y[l * 3 + 1] = ry; Y[l * 3 + 2] = rz;
      const x = rx + J0[0] + fr.t[0], y = ry + J0[1] + fr.t[1], d = Math.max(-(rz + J0[2] + fr.t[2]), 0.05);
      const s = Math.max(obs.s ? obs.s[l] : 1, obs.min || 0.6);
      const eu = obs.p[l * 2] - (cam.cx + cam.f * x / d), ev = obs.p[l * 2 + 1] - (cam.cy - cam.f * y / d), e = Math.hypot(eu, ev);
      err += e; const h = 3 * s, w = (e > h ? Math.sqrt(h / e) : 1) / s;
      r[l * 2] = eu * w; r[l * 2 + 1] = ev * w; const g = cam.f / d * w;
      P[l * 6] = g; P[l * 6 + 2] = g * x / d; P[l * 6 + 4] = -g; P[l * 6 + 5] = -g * y / d;
    }
    return { X, Y, r, P, err: err / L };
  }
  columns(fr, lin, wantId) {
    const { L, m, E } = this, { X, Y, P } = lin, R = fr.R, nI = wantId ? m.nI : 0, n = NP + m.nE + nI, C = new Float64Array(n * L * 2);
    const put = (c, l, x, y, z) => { const q = l * 6; C[(c * L + l) * 2] = P[q] * x + P[q + 2] * z; C[(c * L + l) * 2 + 1] = P[q + 4] * y + P[q + 5] * z; };
    const rot = (c, l, x, y, z) => put(c, l, R[0] * x + R[1] * y + R[2] * z, R[3] * x + R[4] * y + R[5] * z, R[6] * x + R[7] * y + R[8] * z);
    for (let l = 0; l < L; l++) {
      const x = Y[l * 3], y = Y[l * 3 + 1], z = Y[l * 3 + 2];
      put(0, l, 0, -z, y); put(1, l, z, 0, -x); put(2, l, -y, x, 0); put(3, l, 1, 0, 0); put(4, l, 0, 1, 0); put(5, l, 0, 0, 1);
      const e = this.eye[l]; if (e) { const j = (e + 1) * 3, a = X[l * 3] - this.J[j], b = X[l * 3 + 1] - this.J[j + 1], c = X[l * 3 + 2] - this.J[j + 2]; rot(4 + e * 2, l, c, 0, -a); rot(5 + e * 2, l, 0, c, -b); }
      for (let k = 0; k < m.nE; k++) { const o = (k * L + l) * 3; if (E[o] || E[o + 1] || E[o + 2]) rot(NP + k, l, E[o], E[o + 1], E[o + 2]); }
      for (let k = 0; k < nI; k++) { const o = (k * L + l) * 3; rot(NP + m.nE + k, l, this.I[o], this.I[o + 1], this.I[o + 2]); }
    }
    return { C, n };
  }
  normal(C, n, r) {
    const M = this.L * 2, H = new Float64Array(n * n), g = new Float64Array(n);
    const nz = []; for (let i = 0; i < n; i++) { let a = M, b = 0; for (let k = 0; k < M; k++) if (C[i * M + k]) { if (k < a) a = k; b = k + 1; } nz.push([a, b]); }
    for (let i = 0; i < n; i++) {
      let s = 0; for (let k = nz[i][0]; k < nz[i][1]; k++) s += C[i * M + k] * r[k]; g[i] = s;
      for (let j = 0; j <= i; j++) { let h = 0; const a = Math.max(nz[i][0], nz[j][0]), b = Math.min(nz[i][1], nz[j][1]); for (let k = a, p = i * M, q = j * M; k < b; k++) h += C[p + k] * C[q + k]; H[i * n + j] = H[j * n + i] = h; }
    }
    return { H, g };
  }
  prior(fr, H, g, n, prev) {
    const { o, m } = this;
    for (let k = 0; k < 4; k++) { const i = 6 + k; H[i * n + i] += o.eye ** 2; g[i] -= o.eye ** 2 * fr.eyes[k]; }
    for (let k = 0; k < 2; k++) { const a = 6 + k, b = 8 + k, w = 900, d = fr.eyes[k] - fr.eyes[k + 2]; H[a * n + a] += w; H[b * n + b] += w; H[a * n + b] -= w; H[b * n + a] -= w; g[a] -= w * d; g[b] += w * d; }
    for (let k = 0; k < m.nE; k++) {
      const i = NP + k; H[i * n + i] += o.expr ** 2; g[i] -= o.expr ** 2 * fr.w[k] + o.sparse;
      if (prev && o.temporal) { H[i * n + i] += o.temporal ** 2; g[i] -= o.temporal ** 2 * (fr.w[k] - prev.w[k]); }
    }
    for (let i = 0; i < 6; i++) H[i * n + i] *= 1.0001, H[i * n + i] += 1e-3;
  }
  apply(fr, d) {
    fr.R = mul3(rodrigues(d[0], d[1], d[2]), fr.R); for (let i = 0; i < 3; i++) fr.t[i] += d[3 + i];
    if (d.length > 6) { for (let i = 0; i < 4; i++) fr.eyes[i] += d[6 + i]; for (let k = 0; k < this.m.nE; k++) fr.w[k] = Math.min(1, Math.max(0, fr.w[k] + d[NP + k])); }
  }
  step(fr, obs, cam, { poseOnly = false, iters = 4, prev = null } = {}) {
    let err = 0;
    for (let it = 0; it < iters; it++) {
      const lin = this.linearize(fr, obs, cam); err = lin.err;
      const { C, n } = poseOnly ? { C: this.columns(fr, lin).C.subarray(0, 6 * this.L * 2), n: 6 } : this.columns(fr, lin), { H, g } = this.normal(C, n, lin.r);
      if (poseOnly) { for (let i = 0; i < 6; i++) H[i * 7] += 1e-3 + H[i * 7] * 1e-3; const d = cholSolve(H, g, 6); this.apply(fr, d); continue; }
      this.prior(fr, H, g, n, prev);
      const x = new Float64Array(n); for (let k = 0; k < 4; k++) x[6 + k] = fr.eyes[k]; for (let k = 0; k < this.m.nE; k++) x[NP + k] = fr.w[k];
      this.apply(fr, boundedStep(H, g, n, x, this.lo, this.hi));
    }
    return this.linearize(fr, obs, cam).err;
  }
  /** Shared identity across several frames/photos, each with its own camera. */
  solveIdentity(frames, obs, cams, { rounds = 6, focal = true, onProgress } = {}) {
    const { m, L } = this, nI = m.nI; let err = 0;
    for (let q = 0; q < rounds; q++) {
      const H = new Float64Array((nI + 1) ** 2), g = new Float64Array(nI + 1), n = nI + 1;
      frames.forEach((fr, f) => {
        if (q) this.step(fr, obs[f], cams[f], { iters: 2 });
        const lin = this.linearize(fr, obs[f], cams[f]), A = this.columns(fr, lin, true), M = L * 2, k0 = NP + m.nE, nP = 6 + 1; err += lin.err / frames.length / rounds;
        // eliminate pose (Schur complement) so shape is not fighting a frozen pose
        const S = new Float64Array((6 + n) * M); S.set(A.C.subarray(0, 6 * M)); S.set(A.C.subarray(k0 * M, (k0 + nI) * M), 6 * M);
        for (let l = 0; l < L; l++) { const P = lin.P, J = this.J; const x = lin.Y[l * 3] + J[0] + fr.t[0], y = lin.Y[l * 3 + 1] + J[1] + fr.t[1]; S[((6 + nI) * L + l) * 2] = P[l * 6] * x; S[((6 + nI) * L + l) * 2 + 1] = P[l * 6 + 4] * y; }
        const N = 6 + n, K = this.normal(S, N, lin.r), App = new Float64Array(36), X = []; 
        for (let i = 0; i < 6; i++) for (let j = 0; j < 6; j++) App[i * 6 + j] = K.H[i * N + j] + (i === j ? 1e-2 : 0);
        const solve = (b) => cholSolve(Float64Array.from(App), b, 6);
        for (let c = 0; c < n; c++) { const b = new Float64Array(6); for (let i = 0; i < 6; i++) b[i] = K.H[i * N + 6 + c]; X.push(solve(b)); }
        const y0 = solve(Float64Array.from(K.g.subarray(0, 6)));
        for (let a = 0; a < n; a++) { let s = K.g[6 + a]; for (let i = 0; i < 6; i++) s -= K.H[(6 + a) * N + i] * y0[i]; g[a] += s; for (let b = 0; b < n; b++) { let h = K.H[(6 + a) * N + 6 + b]; for (let i = 0; i < 6; i++) h -= K.H[(6 + a) * N + i] * X[b][i]; H[a * n + b] += h; } }
      });
      const F = frames.length, lam = this.o.ident ** 2 * F ** 0.5;
      for (let k = 0; k < nI; k++) { H[k * n + k] += lam; g[k] -= lam * this.id[k]; }
      const lf = Math.log(cams[0].f / cams[0].f0), wf = focal ? 60 * F : 1e12; H[n * n - 1] += wf; g[nI] -= wf * lf;
      const d = cholSolve(H, g, n), id = this.id.slice(); for (let k = 0; k < nI; k++) id[k] = Math.max(-3.5, Math.min(3.5, id[k] + d[k]));
      if (focal) for (const c of new Set(cams)) { const k = Math.exp(Math.max(-0.2, Math.min(0.2, d[nI]))); c.f *= k; }
      this.setIdentity(id);
      if (focal) frames.forEach((fr, f) => this.step(fr, obs[f], cams[f], { poseOnly: true, iters: 3 }));
      onProgress && onProgress((q + 1) / rounds);
    }
    let e = 0; frames.forEach((fr, f) => { e += this.step(fr, obs[f], cams[f], { iters: 3 }) / frames.length; });
    return e;
  }
  /** Frame -> the 4-joint rig rotation vector used by HeadModel.pose and the exporters. */
  rig(fr) {
    const r = new Float32Array(12); r.set(matToAxis(fr.R), 0);
    r.set(matToAxis(rodrigues(-fr.eyes[1], fr.eyes[0], 0)), 6); r.set(matToAxis(rodrigues(-fr.eyes[3], fr.eyes[2], 0)), 9);
    return { rot: r, trans: Float32Array.from(fr.t), w: Float32Array.from(fr.w) };
  }
}
export const camFor = (w, h) => { const f = Math.max(w, h) * 1.25; return { f, f0: f, cx: w / 2, cy: h / 2, w, h }; };

/** Zero-lag smoothing over a finished clip. */
export function smoothClip(rows, amount = 1) {
  if (!amount || rows.length < 5) return rows;
  const K = [-3, 12, 17, 12, -3].map(x => x / 35), n = rows[0].length, T = rows.length;
  return rows.map((r, t) => { const o = new Float32Array(n); for (let i = 0; i < n; i++) { let s = 0; for (let k = -2; k <= 2; k++) s += K[k + 2] * rows[Math.min(T - 1, Math.max(0, t + k))][i]; o[i] = r[i] + (s - r[i]) * amount; } return o; });
}
