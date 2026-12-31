// Fits the GNM head to 729 image landmarks with a bounded Gauss-Newton solver.
// Camera: x right, y up, looking down -z.  u = cx + f x/-z,  v = cy - f y/-z.
// Chain: eyes -> head joint -> neck joint -> translation, the same rig the viewport and exports use.
import { rodrigues, mul3, matToAxis } from './head.js'; import { jac, syrk } from './kernel.js';

const NP = 13; // 3 neck rotation, 3 translation, 3 head rotation, 4 eye angles
const REF = 250; // observations are rescaled so the face is about this many pixels, which keeps the priors meaningful at any resolution

function cholSolve(A, b, n) {
  for (let j = 0; j < n; j++) {
    const J = j * n; let d = A[J + j]; for (let k = 0; k < j; k++) d -= A[J + k] * A[J + k];
    d = Math.sqrt(Math.max(d, 1e-12)); A[J + j] = d;
    for (let i = j + 1; i < n; i++) { const I = i * n; let s = A[I + j]; for (let k = 0; k < j; k++) s -= A[I + k] * A[J + k]; A[I + j] = s / d; }
  }
  return cholBack(A, b, n);
}
function cholBack(L, b, n) {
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
    this.m = model; this.o = { expr: 9, sparse: 2, ident: 3, real: .8, eye: 5, turn: 14, focal: 400, fine: 6, fineT: 0, gap: 4, temporal: 0, turnT: 0, ...opts };
    const L = this.L = model.lm.length, lm = model.lm, sk = model.skin; this.pairs = findPairs(model); const W = this.W = (L * 2 + this.pairs.length * 2 + 3) & ~3;
    this.B = new Float64Array(L * 3); this.E = new Float64Array(model.nE * L * 3); this.I = new Float64Array(model.nI * L * 3);
    const inv = new Map(); lm.forEach((v, l) => { if (!inv.has(v)) inv.set(v, []); inv.get(v).push(l); });
    for (let l = 0; l < L; l++) for (let c = 0; c < 3; c++) this.B[l * 3 + c] = model.base[lm[l] * 3 + c];
    for (let k = 0; k < model.nE; k++) for (let i = model.eOff[k]; i < model.eOff[k + 1]; i++) for (const l of inv.get(model.eIdx[i]) || [])
      for (let c = 0; c < 3; c++) this.E[(k * L + l) * 3 + c] = model.eDel[i * 3 + c] * model.eScale[k];
    this.eNZ = Array.from({ length: model.nE }, (_, k) => { const a = []; for (let l = 0; l < L; l++) { const o = (k * L + l) * 3; if (this.E[o] || this.E[o + 1] || this.E[o + 2]) a.push(l); } return Uint16Array.from(a); });
    for (let k = 0; k < model.nI; k++) for (let l = 0; l < L; l++) for (let c = 0; c < 3; c++) this.I[(k * L + l) * 3 + c] = model.iDel[(k * model.nV + lm[l]) * 3 + c] * model.iScale[k];
    this.eye = new Int8Array(L); this.wh = new Float64Array(L); // eye: 0 none, 1 left, 2 right.  wh: how much the head joint moves this point
    for (let l = 0; l < L; l++) { const s = lm[l] * 4, t = sk[s] + sk[s + 1] + sk[s + 2] + sk[s + 3]; this.wh[l] = 1 - sk[s] / t; if (sk[s + 2] > 127) this.eye[l] = 1; else if (sk[s + 3] > 127) this.eye[l] = 2; }
    const n = this.nx = NP + model.nE;
    this.lo = new Float64Array(n).fill(-Infinity); this.hi = new Float64Array(n).fill(Infinity);
    for (let k = 0; k < model.nE; k++) { this.lo[NP + k] = 0; this.hi[NP + k] = 1; }
    for (let k = 6; k < 9; k++) { this.lo[k] = -1; this.hi[k] = 1; } for (let k = 9; k < 13; k++) { this.lo[k] = -0.7; this.hi[k] = 0.7; }
    this.X = new Float64Array(L * 3);
    // Fine shapes: what Google's full expression space holds beyond the 68 named shapes, each scaled to one standard deviation.
    this.nD = model.fine ? model.fine.n : 0; this.D = new Float64Array(this.nD * L * 3); this.dL = [];
    for (let k = 0; k < this.nD; k++) { const { basis, scale, n } = model.fine; for (let l = 0; l < L; l++) { const j = model.fine.at[lm[l]]; if (j < 0) continue; for (let c = 0; c < 3; c++) this.D[(k * L + l) * 3 + c] = basis[(k * model.fine.nv + j) * 3 + c] * scale[k]; } }
  }
  newFrame() { return { R: rodrigues(0, 0, 0), H: rodrigues(0, 0, 0), t: [0, 0, -0.6], eyes: new Float64Array(4), w: new Float64Array(this.m.nE), d: new Float64Array(this.nD) }; }
  copy(f) { return { R: f.R.slice(), H: f.H.slice(), t: [...f.t], eyes: f.eyes.slice(), w: f.w.slice(), d: f.d.slice() }; }
  setIdentity(id) {
    this.id = Float64Array.from(id); const P = this.N = Float64Array.from(this.B);
    for (let k = 0; k < this.m.nI; k++) if (id[k]) for (let i = 0; i < P.length; i++) P[i] += id[k] * this.I[k * P.length + i];
    this.J = this.m.jointsFor(id);
  }
  /** Bring landmarks to a common scale. Returns new {p, s} plus the matching camera. */
  static canon(obs, cam) {
    let a = 1e9, b = -1e9, c = 1e9, d = -1e9; for (let i = 0; i < obs.p.length; i += 2) { a = Math.min(a, obs.p[i]); b = Math.max(b, obs.p[i]); c = Math.min(c, obs.p[i + 1]); d = Math.max(d, obs.p[i + 1]); }
    const k = REF / Math.max(b - a, d - c); return { obs: { p: Float64Array.from(obs.p, v => v * k), s: obs.s && Float64Array.from(obs.s, v => v * k) }, k, cam: { ...cam, f: cam.f * k, f0: cam.f0 * k, cx: cam.cx * k, cy: cam.cy * k } };
  }
  /** Rough pose from the landmark box. */
  init(fr, obs, cam) {
    let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, mx = 0, my = 0; const L = this.L;
    for (let l = 0; l < L; l++) { const x = obs.p[l * 2], y = obs.p[l * 2 + 1]; mx += x; my += y; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    let bx0 = 1e9, bx1 = -1e9, by0 = 1e9, by1 = -1e9, c = [0, 0, 0]; const b = this.N;
    for (let l = 0; l < L; l++) { const i = l * 3; bx0 = Math.min(bx0, b[i]); bx1 = Math.max(bx1, b[i]); by0 = Math.min(by0, b[i + 1]); by1 = Math.max(by1, b[i + 1]); c[0] += b[i] / L; c[1] += b[i + 1] / L; c[2] += b[i + 2] / L; }
    const z = -cam.f * Math.max((bx1 - bx0) / (x1 - x0), (by1 - by0) / (y1 - y0)); mx /= L; my /= L;
    fr.R = rodrigues(0, 0, 0); fr.H = rodrigues(0, 0, 0); fr.t = [(mx - cam.cx) * -z / cam.f - c[0], -(my - cam.cy) * -z / cam.f - c[1], z - c[2]];
    fr.eyes.fill(0); fr.w.fill(0); fr.d.fill(0);
    this.step(fr, obs, cam, { poseOnly: true, iters: 12 });
  }
  /** Residuals, projection jacobian and the per-point frames needed for the other derivatives. */
  linearize(fr, obs, cam) {
    const { L, N, E, m, eye, wh, J } = this, X = this.X; X.set(N);
    for (let k = 0; k < m.nE; k++) { const w = fr.w[k]; if (!w) continue; const o = k * L * 3; for (const l of this.eNZ[k]) { const i = l * 3; X[i] += w * E[o + i]; X[i + 1] += w * E[o + i + 1]; X[i + 2] += w * E[o + i + 2]; } }
    for (let k = 0, D = this.D; k < this.nD; k++) { const w = fr.d[k], o = k * L * 3; if (w) for (let i = 0; i < L * 3; i++) X[i] += w * D[o + i]; }
    const eR = [null, rodrigues(-fr.eyes[1], fr.eyes[0], 0), rodrigues(-fr.eyes[3], fr.eyes[2], 0)], H = fr.H, R = fr.R, RH = mul3(R, H);
    const r = new Float64Array(this.W), P = new Float64Array(L * 6), Y = new Float64Array(L * 3), Z = new Float64Array(L * 3), Q = new Float64Array(L * 3), M = new Float64Array(L * 9), K = new Float64Array(L + this.pairs.length), U = new Float64Array(L * 2);
    const dx = J[3] - J[0], dy = J[4] - J[1], dz = J[5] - J[2]; let err = 0;
    for (let l = 0; l < L; l++) {
      const i = l * 3, e = eye[l]; let x = X[i], y = X[i + 1], z = X[i + 2];
      if (e) { const j = (e + 1) * 3, q = eR[e], a = x - J[j], b = y - J[j + 1], c = z - J[j + 2]; x = q[0] * a + q[1] * b + q[2] * c; y = q[3] * a + q[4] * b + q[5] * c; z = q[6] * a + q[7] * b + q[8] * c; Q[i] = x; Q[i + 1] = y; Q[i + 2] = z; x += J[j]; y += J[j + 1]; z += J[j + 2]; }
      const w = wh[l], u = 1 - w, hx = x - J[3], hy = y - J[4], hz = z - J[5], ax = H[0] * hx + H[1] * hy + H[2] * hz, ay = H[3] * hx + H[4] * hy + H[5] * hz, az = H[6] * hx + H[7] * hy + H[8] * hz;
      Z[i] = w * ax; Z[i + 1] = w * ay; Z[i + 2] = w * az;
      const nx = u * (x - J[0]) + w * (ax + dx), ny = u * (y - J[1]) + w * (ay + dy), nz = u * (z - J[2]) + w * (az + dz);
      const rx = R[0] * nx + R[1] * ny + R[2] * nz, ry = R[3] * nx + R[4] * ny + R[5] * nz, rz = R[6] * nx + R[7] * ny + R[8] * nz;
      Y[i] = rx; Y[i + 1] = ry; Y[i + 2] = rz; for (let k = 0; k < 9; k++) M[l * 9 + k] = u * R[k] + w * RH[k];
      const px = rx + J[0] + fr.t[0], py = ry + J[1] + fr.t[1], d = Math.max(-(rz + J[2] + fr.t[2]), 0.05);
      const s = obs.s ? Math.max(obs.s[l], .7) : 1, eu = obs.p[l * 2] - (cam.cx + cam.f * px / d), ev = obs.p[l * 2 + 1] - (cam.cy - cam.f * py / d), er = Math.hypot(eu, ev);
      err += er; const h = 2.5 * s, k = (er > h ? Math.sqrt(h / er) : 1) / s, g = cam.f / d * k; K[l] = k; U[l * 2] = eu; U[l * 2 + 1] = ev;
      r[l * 2] = eu * k; r[l * 2 + 1] = ev * k; P[l * 6] = g; P[l * 6 + 2] = g * px / d; P[l * 6 + 4] = -g; P[l * 6 + 5] = -g * py / d;
    }
    // How far apart two points are says more about a mouth or a lid than where each one is: head pose and shape errors cancel out.
    this.pairs.forEach(([a, b, w], i) => { const o = L * 2 + i * 2, x = U[a * 2] - U[b * 2], y = U[a * 2 + 1] - U[b * 2 + 1], e = Math.hypot(x, y), q = w * this.o.gap * (e > 4 ? Math.sqrt(4 / e) : 1); K[this.L + i] = q; r[o] = x * q; r[o + 1] = y * q; });
    return { Y, Z, Q, M, RH, r, P, K, err: err / L };
  }
  columns(fr, lin, { id = false, focal = false } = {}) {
    const { L, m, E, I } = this, { Y, Z, Q, M, P, RH } = lin, R = fr.R, nI = id ? m.nI : 0, n = NP + m.nE + nI + (focal ? 1 : 0), W = this.W, C = jac(n, W);
    const put = (c, l, x, y, z) => { const q = l * 6, o = c * W + l * 2; C[o] = P[q] * x + P[q + 2] * z; C[o + 1] = P[q + 4] * y + P[q + 5] * z; };
    const rot = (A, c, l, x, y, z) => put(c, l, A[0] * x + A[1] * y + A[2] * z, A[3] * x + A[4] * y + A[5] * z, A[6] * x + A[7] * y + A[8] * z);
    const mv = (c, l, x, y, z) => { const q = l * 9; put(c, l, M[q] * x + M[q + 1] * y + M[q + 2] * z, M[q + 3] * x + M[q + 4] * y + M[q + 5] * z, M[q + 6] * x + M[q + 7] * y + M[q + 8] * z); };
    for (let l = 0; l < L; l++) {
      const x = Y[l * 3], y = Y[l * 3 + 1], z = Y[l * 3 + 2], a = Z[l * 3], b = Z[l * 3 + 1], c = Z[l * 3 + 2];
      put(0, l, 0, -z, y); put(1, l, z, 0, -x); put(2, l, -y, x, 0); put(3, l, 1, 0, 0); put(4, l, 0, 1, 0); put(5, l, 0, 0, 1);
      if (this.wh[l]) { rot(R, 6, l, 0, -c, b); rot(R, 7, l, c, 0, -a); rot(R, 8, l, -b, a, 0); }
      const e = this.eye[l]; if (e) { const p = Q[l * 3], q = Q[l * 3 + 1], s = Q[l * 3 + 2]; rot(RH, 7 + e * 2, l, s, 0, -p); rot(RH, 8 + e * 2, l, 0, s, -q); }
    }
    for (let k = 0; k < m.nE; k++) for (const l of this.eNZ[k]) { const o = (k * L + l) * 3; mv(NP + k, l, E[o], E[o + 1], E[o + 2]); }
    for (let k = 0; k < nI; k++) for (let l = 0; l < L; l++) { const o = (k * L + l) * 3; mv(NP + m.nE + k, l, I[o], I[o + 1], I[o + 2]); }
    if (focal) for (let l = 0, c = n - 1, J = this.J; l < L; l++) { C[c * W + l * 2] = P[l * 6] * (Y[l * 3] + J[0] + fr.t[0]); C[c * W + l * 2 + 1] = P[l * 6 + 4] * (Y[l * 3 + 1] + J[1] + fr.t[1]); }
    this.link(C, n, lin.K); return { C, n };
  }
  /** Rows for the distances between paired points. */
  link(C, n, K) { const { L, W, pairs } = this; pairs.forEach(([a, b], i) => { const o = L * 2 + i * 2, q = K[this.L + i], u = q / K[a], v = q / K[b]; for (let c = 0; c < n; c++) { const p = c * W; C[p + o] = C[p + a * 2] * u - C[p + b * 2] * v; C[p + o + 1] = C[p + a * 2 + 1] * u - C[p + b * 2 + 1] * v; } }); }
  /** Linear pass over the fine shapes with everything else held. */
  fineStep(fr, obs, cam, prev) {
    const { nD, L, D, o } = this; if (!nD || !o.fine) return; const { M, P, r, K } = this.linearize(fr, obs, cam), W = this.W, C = jac(nD, W);
    for (let k = 0; k < nD; k++) for (let l = 0; l < L; l++) { const i = (k * L + l) * 3, x = D[i], y = D[i + 1], z = D[i + 2]; if (!x && !y && !z) continue; const q = l * 9, p = l * 6, a = M[q] * x + M[q + 1] * y + M[q + 2] * z, b = M[q + 3] * x + M[q + 4] * y + M[q + 5] * z, c = M[q + 6] * x + M[q + 7] * y + M[q + 8] * z; C[k * W + l * 2] = P[p] * a + P[p + 2] * c; C[k * W + l * 2 + 1] = P[p + 4] * b + P[p + 5] * c; }
    this.link(C, nD, K); const { H, g } = this.normal(C, nD, r); for (let k = 0; k < nD; k++) { H[k * nD + k] += o.fine ** 2; g[k] -= o.fine ** 2 * fr.d[k]; if (prev?.d && o.fineT) { H[k * nD + k] += o.fineT ** 2; g[k] -= o.fineT ** 2 * (fr.d[k] - prev.d[k]); } }
    const d = cholSolve(H, g, nD); for (let k = 0; k < nD; k++) fr.d[k] = Math.max(-4, Math.min(4, fr.d[k] + d[k]));
  }
  normal(C, n, r) {
    const W = this.W, fast = syrk(C, n, W, r); if (fast) return fast; const H = new Float64Array(n * n), g = new Float64Array(n), A = new Int32Array(n), B = new Int32Array(n);
    for (let i = 0; i < n; i++) { let a = 0, b = W; const p = i * W; while (a < W && !C[p + a]) a++; while (b > a && !C[p + b - 1]) b--; A[i] = a; B[i] = b; }
    for (let i = 0; i < n; i++) {
      const p = i * W; let s = 0; for (let k = A[i]; k < B[i]; k++) s += C[p + k] * r[k]; g[i] = s;
      for (let j = 0; j <= i; j++) { const q = j * W, b = Math.min(B[i], B[j]); let h = 0; for (let k = Math.max(A[i], A[j]); k < b; k++) h += C[p + k] * C[q + k]; H[i * n + j] = H[j * n + i] = h; }
    }
    return { H, g };
  }
  prior(fr, H, g, n, prev) {
    const { o, m } = this, add = (i, w, d) => { H[i * n + i] += w; g[i] -= w * d; }, tw = o.turn ** 2, a = matToAxis(fr.H);
    for (let k = 0; k < 3; k++) add(6 + k, tw, a[k]);
    if (prev?.H && o.turnT) { const q = matToAxis(mul3(fr.H, transpose(prev.H))); for (let k = 0; k < 3; k++) add(6 + k, o.turnT ** 2, q[k]); }
    for (let k = 0; k < 4; k++) add(9 + k, o.eye ** 2, fr.eyes[k]);
    for (let k = 0; k < 2; k++) { const a = 9 + k, b = 11 + k, w = 900, d = fr.eyes[k] - fr.eyes[k + 2]; H[a * n + a] += w; H[b * n + b] += w; H[a * n + b] -= w; H[b * n + a] -= w; g[a] -= w * d; g[b] += w * d; }
    for (let k = 0; k < m.nE; k++) { const i = NP + k; add(i, o.expr ** 2, fr.w[k]); g[i] -= o.sparse; if (prev && o.temporal) add(i, o.temporal ** 2, fr.w[k] - prev.w[k]); }
    for (let i = 0; i < 6; i++) H[i * n + i] = H[i * n + i] * 1.0001 + 1e-3;
  }
  vars(fr, n) { const x = new Float64Array(n), a = matToAxis(fr.H); for (let k = 0; k < 3; k++) x[6 + k] = a[k]; for (let k = 0; k < 4; k++) x[9 + k] = fr.eyes[k]; for (let k = 0; k < this.m.nE; k++) x[NP + k] = fr.w[k]; return x; }
  apply(fr, d) {
    fr.R = mul3(rodrigues(d[0], d[1], d[2]), fr.R); for (let i = 0; i < 3; i++) fr.t[i] += d[3 + i];
    if (d.length > 6) { fr.H = mul3(rodrigues(d[6], d[7], d[8]), fr.H); for (let i = 0; i < 4; i++) fr.eyes[i] = Math.max(-.7, Math.min(.7, fr.eyes[i] + d[9 + i])); for (let k = 0; k < this.m.nE; k++) fr.w[k] = Math.min(1, Math.max(0, fr.w[k] + d[NP + k])); }
  }
  step(fr, obs, cam, { poseOnly = false, iters = 4, prev = null } = {}) {
    for (let it = 0; it < iters; it++) {
      const lin = this.linearize(fr, obs, cam), c = this.columns(fr, lin), n = poseOnly ? 6 : c.n, { H, g } = this.normal(c.C, n, lin.r);
      if (poseOnly) { for (let i = 0; i < 6; i++) H[i * 7] += 1e-3 + H[i * 7] * 1e-3; this.apply(fr, cholSolve(H, g, 6)); continue; }
      this.prior(fr, H, g, n, prev); this.apply(fr, boundedStep(H, g, n, this.vars(fr, n), this.lo, this.hi)); this.fineStep(fr, obs, cam, prev);
    }
    return this.linearize(fr, obs, cam).err;
  }
  /** One head shape shared by several frames or photos. Every frame's pose and expression is eliminated exactly, so shape never has to fight a stale expression. */
  solveIdentity(frames, obs, cams, { rounds = 6, focal = true, onProgress } = {}) {
    const { m } = this, nI = m.nI, nF = NP + m.nE, n = nI + 1, uniq = [...new Set(cams)];
    for (let q = 0; q < rounds; q++) {
      const H = new Float64Array(n * n), g = new Float64Array(n), back = [];
      frames.forEach((fr, f) => {
        if (!q) this.step(fr, obs[f], cams[f], { iters: 2 });
        const lin = this.linearize(fr, obs[f], cams[f]), { C, n: N } = this.columns(fr, lin, { id: true, focal: true }), K = this.normal(C, N, lin.r); this.prior(fr, K.H, K.g, N, null);
        // variables resting on a bound and pushed outward stay put for this round
        const x = this.vars(fr, nF), act = []; for (let i = 0; i < nF; i++) if (!((x[i] <= this.lo[i] + 1e-7 && K.g[i] < 0) || (x[i] >= this.hi[i] - 1e-7 && K.g[i] > 0))) act.push(i);
        const a = act.length, A = new Float64Array(a * a), y = new Float64Array(a); for (let i = 0; i < a; i++) { y[i] = K.g[act[i]]; for (let j = 0; j <= i; j++) A[i * a + j] = K.H[act[i] * N + act[j]]; }
        cholSolve(A, y, a); const Xs = []; for (let c = 0; c < n; c++) { const b = new Float64Array(a); for (let i = 0; i < a; i++) b[i] = K.H[act[i] * N + nF + c]; Xs.push(cholBack(A, b, a)); }
        for (let u = 0; u < n; u++) { const row = (nF + u) * N; let s = K.g[nF + u]; for (let i = 0; i < a; i++) s -= K.H[row + act[i]] * y[i]; g[u] += s; for (let v = 0; v <= u; v++) { let h = K.H[row + nF + v]; const Xv = Xs[v]; for (let i = 0; i < a; i++) h -= K.H[row + act[i]] * Xv[i]; H[u * n + v] += h; } }
        back.push({ act, y, Xs });
      });
      const R_ = this.o.real && m.people ? 30 : 6, F = frames.length, lam = this.o.ident ** 2 * F ** .5, R = this.o.real && m.people; if (R) { const l = lam * this.o.real, d = Float64Array.from(this.id, (x, i) => x - R.mu[i]); for (let k = 0; k < nI; k++) { let s = 0; for (let j = 0; j < nI; j++) s += R.P[k * nI + j] * d[j]; g[k] -= l * s; for (let j = 0; j <= k; j++) H[k * n + j] += l * R.P[k * nI + j]; } } // stay close to how real heads vary
      else for (let k = 0; k < nI; k++) { H[k * n + k] += lam; g[k] -= lam * this.id[k]; }
      const lf = Math.log(cams[0].f / cams[0].f0), wf = focal ? this.o.focal ** 2 * F : 1e12; H[n * n - 1] += wf; g[nI] -= wf * lf;
      const d = cholSolve(H, g, n), id = this.id.slice(), df = Math.max(-.15, Math.min(.15, d[nI])); for (let k = 0; k < nI; k++) id[k] = Math.max(-R_, Math.min(R_, id[k] + d[k]));
      frames.forEach((fr, f) => { const { act, y, Xs } = back[f], s = new Float64Array(nF); act.forEach((i, a) => { let v = y[a]; for (let c = 0; c < nI; c++) v -= Xs[c][a] * d[c]; s[i] = v - Xs[nI][a] * df; }); this.apply(fr, s); });
      if (focal) for (const c of uniq) c.f *= Math.exp(df); this.setIdentity(id); frames.forEach((fr, f) => this.step(fr, obs[f], cams[f], { iters: 1 }));
      onProgress && onProgress((q + 1) / rounds);
    }
    let e = 0; frames.forEach((fr, f) => { e += this.step(fr, obs[f], cams[f], { iters: 2 }) / frames.length; });
    return e;
  }
  /** Frame -> the 4-joint rig rotation vector used by HeadModel.pose and the exporters. */
  rig(fr) {
    const r = new Float32Array(12); r.set(matToAxis(fr.R), 0); r.set(matToAxis(fr.H), 3);
    r.set(matToAxis(rodrigues(-fr.eyes[1], fr.eyes[0], 0)), 6); r.set(matToAxis(rodrigues(-fr.eyes[3], fr.eyes[2], 0)), 9);
    return { rot: r, trans: Float32Array.from(fr.t), w: Float32Array.from(fr.w), d: Float32Array.from(fr.d) };
  }
}
const transpose = a => [a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]];
export const camFor = (w, h) => { const f = Math.max(w, h); return { f, f0: f, cx: w / 2, cy: h / 2, w, h }; };

/** Zero-lag smoothing over a finished clip. */
export function smoothClip(rows, amount = 1) {
  if (!amount || rows.length < 5) return rows;
  const K = [-3, 12, 17, 12, -3].map(x => x / 35), n = rows[0].length, T = rows.length;
  return rows.map((r, t) => { const o = new Float32Array(n); for (let i = 0; i < n; i++) { let s = 0; for (let k = -2; k <= 2; k++) s += K[k + 2] * rows[Math.min(T - 1, Math.max(0, t + k))][i]; o[i] = r[i] + (s - r[i]) * amount; } return o; });
}

/** Landmark pairs that open and close: inner lips, mouth corners, eyelids. [upper, lower, weight] */
export function findPairs(m) {
  const { lm, base: B } = m, P = l => [0, 1, 2].map(c => B[lm[l] * 3 + c] * 1000), ul = m.region('upper_lip'), ll = m.region('lower_lip'), out = [], L = lm.length, pts = Array.from({ length: L }, (_, l) => P(l)), up = [], lo = [];
  for (let l = 0; l < L; l++) { const z = pts[l][2]; if (z < 90) continue; if (ul[lm[l]] > 127) up.push(l); else if (ll[lm[l]] > 127) lo.push(l); }
  const inner = (A, x, s) => { let b = -1, q = 1e9; for (const l of A) { const d = Math.abs(pts[l][0] - x); if (d > 3) continue; const v = pts[l][1] * s + d * .5; if (v < q) { q = v; b = l; } } return b; };
  const seen = new Set(); for (let x = -18; x <= 18; x += 4) { const a = inner(up, x, 1), b = inner(lo, x, -1); if (a >= 0 && b >= 0 && !seen.has(a + '_' + b)) { seen.add(a + '_' + b); out.push([a, b, 1]); } }
  const all = [...up, ...lo]; if (all.length) { const l = all.reduce((p, q) => pts[q][0] < pts[p][0] ? q : p), r = all.reduce((p, q) => pts[q][0] > pts[p][0] ? q : p); out.push([l, r, .8]); const t = up.reduce((p, q) => pts[q][1] - Math.abs(pts[q][0]) * .5 > pts[p][1] - Math.abs(pts[p][0]) * .5 ? q : p), b = lo.reduce((p, q) => pts[q][1] + Math.abs(pts[q][0]) * .5 < pts[p][1] + Math.abs(pts[p][0]) * .5 ? q : p); out.push([t, b, .7]); }
  for (const s of [1, -1]) { const e = m.exprIndex['eyes_closed_' + (s > 0 ? 'l' : 'r')], mv = new Map(); for (let i = m.eOff[e]; i < m.eOff[e + 1]; i++) mv.set(m.eIdx[i], Math.hypot(m.eDel[i * 3], m.eDel[i * 3 + 1], m.eDel[i * 3 + 2]) * m.eScale[e] * 1000); const cx = m.base[0] * 0 + 31.5, near = []; for (let l = 0; l < L; l++) { const p = pts[l], sd = Math.sign([...mv.keys()].length ? B[[...mv.entries()].reduce((a, b) => b[1] > a[1] ? b : a)[0] * 3] : 1); if (p[0] * sd > 14 && p[0] * sd < 50 && Math.abs(p[1] - 302) < 13 && p[2] > 70 && m.skin[lm[l] * 4 + 2] < 128 && m.skin[lm[l] * 4 + 3] < 128) near.push([l, p, sd]); }
    for (const dx of [-7, -2, 3, 8]) { let a = -1, b = -1, qa = 1e9, qb = 1e9; for (const [l, p, sd] of near) { const d = Math.abs(p[0] * sd - cx - dx); if (d > 3.5) continue; const h = mv.get(lm[l]) || 0; if (p[1] > 303.5 && h > 4) { const v = p[1] + d * .4; if (v < qa) { qa = v; a = l; } } if (p[1] < 301) { const v = -p[1] + d * .4; if (v < qb) { qb = v; b = l; } } } if (a >= 0 && b >= 0) out.push([a, b, .8]); } }
  return out;
}
