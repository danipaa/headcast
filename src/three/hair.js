import * as THREE from 'three';
export const HAIR = { // lay: how hair combs over the crown and down the sides; side: length on the sides
  None: null,
  Buzz: { n: 34000, len: .0045, jit: .3, curl: 0, grav: 0, lift: 1, w: .0006, seg: 1, side: 1, lay: [0, 0, 0], clump: 0 },
  Short: { n: 24000, len: .03, jit: .3, curl: .15, grav: .3, lift: .5, w: .0013, seg: 5, side: .4, lay: [.25, 0, .8], clump: .35 },
  Afro: { n: 26000, len: .024, jit: .25, curl: 1.5, grav: 0, lift: 1, w: .0013, seg: 7, side: .55, lay: [0, 0, 0], clump: .5 },
  Swept: { n: 24000, len: .062, jit: .2, curl: .05, grav: .1, lift: .62, w: .0014, seg: 7, side: .22, lay: [-.5, 0, -.8], clump: .45 },
  Long: { n: 20000, len: .24, jit: .1, curl: .08, grav: 3, lift: .1, w: .0019, seg: 14, side: 1, part: 1, clump: .5 },
  Wavy: { n: 19000, len: .23, jit: .13, curl: .9, grav: 2.8, lift: .14, w: .0019, seg: 18, side: 1, part: 1, clump: .55 },
};
const lerp = (a, b, t) => a + (b - a) * t, st = (a, b, x) => { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
/** Lowest height at which hair grows, front to back, on the GNM template. */
export const hairline = (x, z) => { const f = st(.03, .105, z), side = st(.045, .07, Math.abs(x)); return lerp(lerp(.225, .305, st(-.045, .035, z)), .372 - side * .012, f); };
export function buildHair(model, neutral, normals, P, { length = 1, volume = 1, density = 1, wide = 1, mobile = false } = {}) {
  let s = 3; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647, base = model.base, ears = model.region('ears'), ext = model.region('skin_exterior'), T = model.vtris.subarray(0, model.groups[0][2] * 6), tri = [], area = []; let tot = 0;
  const grow = i => ext[i] > 200 && ears[i] < 30 && base[i * 3 + 1] > hairline(base[i * 3], base[i * 3 + 2]);
  for (let t = 0; t < T.length; t += 3) { if (!(grow(T[t]) && grow(T[t + 1]) && grow(T[t + 2]))) continue; const [a, b, c] = [T[t] * 3, T[t + 1] * 3, T[t + 2] * 3], u = [0, 1, 2].map(k => neutral[b + k] - neutral[a + k]), v = [0, 1, 2].map(k => neutral[c + k] - neutral[a + k]); tot += Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]); tri.push(t); area.push(tot); }
  // average head centre and radii, used to keep long strands outside the skull
  const C = [0, 0, 0]; let cn = 0; for (let i = 0; i < model.nV; i++) if (grow(i)) { for (let k = 0; k < 3; k++) C[k] += neutral[i * 3 + k]; cn++; } C[0] /= cn; C[1] = C[1] / cn - .03; C[2] /= cn; const R = [0, 0, 0]; for (let i = 0; i < model.nV; i++) if (grow(i)) for (let k = 0; k < 3; k++) R[k] = Math.max(R[k], Math.abs(neutral[i * 3 + k] - C[k]));
  const N = Math.floor(P.n * density * (mobile ? .5 : 1)), G = P.seg, nv = (G + 1) * 2, pos = new Float32Array(N * nv * 3), nor = new Float32Array(N * nv * 3), col = new Float32Array(N * nv * 3), idx = new Uint32Array(N * G * 6); let ii = 0;
  for (let h = 0; h < N; h++) {
    const r = rnd() * tot; let lo = 0, hi = area.length - 1; while (lo < hi) { const m = (lo + hi) >> 1; area[m] < r ? lo = m + 1 : hi = m; } const t = tri[lo]; let u = rnd(), v = rnd(); if (u + v > 1) { u = 1 - u; v = 1 - v; } const w = 1 - u - v, p = [0, 0, 0], n = [0, 0, 0], tp = [0, 0, 0];
    for (let k = 0; k < 3; k++) { p[k] = w * neutral[T[t] * 3 + k] + u * neutral[T[t + 1] * 3 + k] + v * neutral[T[t + 2] * 3 + k]; n[k] = w * normals[T[t] * 3 + k] + u * normals[T[t + 1] * 3 + k] + v * normals[T[t + 2] * 3 + k]; tp[k] = w * base[T[t] * 3 + k] + u * base[T[t + 1] * 3 + k] + v * base[T[t + 2] * 3 + k]; }
    const edge = st(0, .02, tp[1] - hairline(tp[0], tp[2])), up = st(.325, .375, tp[1]), L = P.len * length * (1 + (rnd() - .5) * 2 * P.jit) * lerp(.45, 1, edge) * lerp(P.side, 1, up);
    // comb direction, flattened onto the scalp so strands lie down instead of standing up
    const sgn = Math.sign(p[0] + .014 + (rnd() - .5) * .004) || 1, top = P.part ? [sgn * 1, -.1, -.35] : P.lay, dn = [n[0] * .1, -1, -.25], c = [0, 1, 2].map(k => lerp(dn[k], top[k], up)), dot = c[0] * n[0] + c[1] * n[1] + c[2] * n[2], cl = [Math.sin(p[0] * 340 + p[2] * 210), Math.sin(p[1] * 300 + p[0] * 170), Math.sin(p[2] * 320 + p[1] * 230)];
    const flat = P.lay && !P.lay[2] ? 0 : 1; let d = n.map((x, k) => (c[k] - dot * x) * flat + x * P.lift * volume * lerp(.55, 1, up) + cl[k] * P.clump * .4 + (rnd() - .5) * .22); let l = Math.hypot(...d); d = d.map(x => x / l);
    const ph = P.clump ? cl[0] * 2 + cl[1] * 1.4 + rnd() * .9 : rnd() * 6.28, cr = P.curl * .004, sh = .72 + rnd() * .5, q = p.slice(), step = L / G; const sx = [d[1] * n[2] - d[2] * n[1], d[2] * n[0] - d[0] * n[2], d[0] * n[1] - d[1] * n[0]]; l = Math.hypot(...sx) || 1; let side = sx.map(x => x / l); if (l < .05) side = [n[2] || .1, 0, -n[0]];
    for (let g = 0; g <= G; g++) {
      const f = g / G, wd = P.w * wide * (1 - f * .75), a = ph + f * L * 170, cx = Math.cos(a) * cr * st(0, .3, f), cy = Math.sin(a) * cr * st(0, .3, f), o = (h * nv + g * 2) * 3;
      for (let e = 0; e < 2; e++) for (let k = 0; k < 3; k++) { pos[o + e * 3 + k] = q[k] + side[k] * (cx + (e ? wd : -wd)) + n[k] * cy; nor[o + e * 3 + k] = n[k] * .8 + (e ? 1 : -1) * side[k] * .55 + cl[k] * .15; col[o + e * 3 + k] = sh * lerp(.45, 1.1, f); }
      if (g < G) {
        d[1] -= P.grav * step * 9; if (P.part) { d[0] -= (q[0] - C[0]) / R[0] * .2; d[2] -= (q[2] - C[2]) / R[2] * .12 + .03; } if (P.lay?.[2]) { const e = [q[0] - C[0], q[1] - C[1], q[2] - C[2]], el = Math.hypot(...e); for (let k = 0; k < 3; k++) d[k] -= e[k] / el * .16; } l = Math.hypot(...d); d = d.map(x => x / l); for (let k = 0; k < 3; k++) q[k] += d[k] * step;
        const e = [(q[0] - C[0]) / R[0], (q[1] - C[1]) / R[1], (q[2] - C[2]) / R[2]], y = Math.max(e[1], -.4), m = Math.hypot(e[0], y > e[1] ? 0 : e[1], e[2]), mn = (q[1] > C[1] ? 1.0 : lerp(1, .84, st(0, .16, C[1] - q[1]))) + .012 + .03 * volume * rnd(); if (m < mn && q[1] > C[1] - .2) { const c = mn / Math.max(m, .3); q[0] = C[0] + (q[0] - C[0]) * c; q[2] = C[2] + (q[2] - C[2]) * c; if (q[1] > C[1]) q[1] = C[1] + (q[1] - C[1]) * c; }
        if (P.part && q[2] > C[2] + R[2] * .55 && q[1] < C[1] + .03) { q[0] += Math.sign(q[0] || 1) * .006; q[2] -= .006; }
        const b = h * nv + g * 2; idx[ii++] = b; idx[ii++] = b + 1; idx[ii++] = b + 2; idx[ii++] = b + 1; idx[ii++] = b + 3; idx[ii++] = b + 2; }
    }
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3)); geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); geo.normalizeNormals(); geo.setIndex(new THREE.BufferAttribute(idx, 1)); return geo;
}
