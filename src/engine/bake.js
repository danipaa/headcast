// CPU rasteriser + UV texture projection. Runs in a worker; no GPU needed.
export function raster(tris, xy, z, W, H, depth, onPixel) {
  for (let t = 0; t < tris.length; t += 3) {
    const a = tris[t], b = tris[t + 1], c = tris[t + 2];
    const ax = xy[a * 2], ay = xy[a * 2 + 1], bx = xy[b * 2], by = xy[b * 2 + 1], cx = xy[c * 2], cy = xy[c * 2 + 1];
    const A = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax); if (!A) continue;
    const x0 = Math.max(0, Math.ceil(Math.min(ax, bx, cx) - 0.5)), x1 = Math.min(W - 1, Math.floor(Math.max(ax, bx, cx) - 0.5));
    const y0 = Math.max(0, Math.ceil(Math.min(ay, by, cy) - 0.5)), y1 = Math.min(H - 1, Math.floor(Math.max(ay, by, cy) - 0.5));
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const px = x + 0.5, py = y + 0.5;
      const w0 = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / A, w1 = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / A, w2 = 1 - w0 - w1;
      if (w0 < -1e-6 || w1 < -1e-6 || w2 < -1e-6) continue; const i = y * W + x;
      if (z) { const d = w0 * z[a] + w1 * z[b] + w2 * z[c]; if (d >= depth[i]) continue; depth[i] = d; }
      onPixel && onPixel(i, a, b, c, w0, w1, w2);
    }
  }
}
export function project(v, cam) {
  const n = v.length / 3, xy = new Float32Array(n * 2), d = new Float32Array(n);
  for (let i = 0; i < n; i++) { const z = Math.max(-v[i * 3 + 2], 0.02); d[i] = z; xy[i * 2] = cam.cx + cam.f * v[i * 3] / z; xy[i * 2 + 1] = cam.cy - cam.f * v[i * 3 + 1] / z; }
  return { xy, d };
}

const smooth = (a, b, x) => { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); };

/** Per-texel lookup for the skin atlas: which triangle and barycentrics. Built once. */
export function skinAtlas(model, size) {
  const N = size * size, tri = new Int32Array(N).fill(-1), bary = new Float32Array(N * 2), end = model.groups[0][2] * 6, tr = model.tris.subarray(0, end);
  const xy = new Float32Array(model.nR * 2); for (let i = 0; i < model.nR; i++) { xy[i * 2] = model.uv[i * 2] * size; xy[i * 2 + 1] = (1 - model.uv[i * 2 + 1]) * size; }
  const id = new Int32Array(model.nR);
  for (let t = 0; t < tr.length; t += 3) raster(tr.subarray(t, t + 3), xy, null, size, size, null, (i, a, b, c, w0, w1) => { tri[i] = t; bary[i * 2] = w0; bary[i * 2 + 1] = w1; });
  return { size, tri, bary };
}
export class SkinBaker {
  constructor(model, size = 1024) {
    this.m = model; this.a = skinAtlas(model, size); const N = size * size; this.size = size;
    this.sum = new Float32Array(N * 3); this.wt = new Float32Array(N); this.frames = 0;
    const s = model.region('mouth_sock'), k = model.region('eye_sockets'), e = model.region('skin_exterior');
    this.ok = new Float32Array(model.nV); for (let i = 0; i < model.nV; i++) { const y = model.base[i * 3 + 1], x = Math.abs(model.base[i * 3]); this.ok[i] = (e[i] / 255) * (1 - Math.max(s[i], k[i]) / 255) * smooth(0.135, 0.175, y - x * 0.2); }
  }
  /** img: {data(RGBA),width,height}; v: posed vertices in camera space; n: normals */
  add(img, v, n, cam, gain = 1) {
    const { m, a, sum, wt, ok } = this, W = img.width, H = img.height, sx = W / cam.w, sy = H / cam.h, D = img.data;
    const { xy, d } = project(v, cam), S = 512 / Math.max(cam.w, cam.h), zw = Math.ceil(cam.w * S), zh = Math.ceil(cam.h * S);
    const zxy = xy.map(x => x * S), depth = new Float32Array(zw * zh).fill(1e9); raster(m.vtris, zxy, d, zw, zh, depth);
    const face = new Float32Array(m.nV), ear = m.region('ears');
    // stay a few pixels inside the silhouette so background never bleeds in
    const R = 5, safe = new Uint8Array(zw * zh); for (let y = R; y < zh - R; y++) for (let x = R; x < zw - R; x++) { const i = y * zw + x; if (depth[i] < 1e8 && depth[i - R] < 1e8 && depth[i + R] < 1e8 && depth[i - R * zw] < 1e8 && depth[i + R * zw] < 1e8) safe[i] = 1; }
    for (let i = 0; i < m.nV; i++) { const x = -v[i * 3], y = -v[i * 3 + 1], z = -v[i * 3 + 2], l = Math.hypot(x, y, z); face[i] = (n[i * 3] * x + n[i * 3 + 1] * y + n[i * 3 + 2] * z) / l - ear[i] / 255 * 0.3; }
    const N = this.size ** 2, vt = m.vtris;
    for (let i = 0; i < N; i++) {
      const t = a.tri[i]; if (t < 0) continue;
      const A = vt[t], B = vt[t + 1], C = vt[t + 2], w0 = a.bary[i * 2], w1 = a.bary[i * 2 + 1], w2 = 1 - w0 - w1;
      const f = w0 * face[A] + w1 * face[B] + w2 * face[C]; if (f < 0.12) continue;
      const q = w0 * ok[A] + w1 * ok[B] + w2 * ok[C]; if (q < 0.3) continue;
      const iz = w0 / d[A] + w1 / d[B] + w2 / d[C], z = 1 / iz;
      const x = (w0 * xy[A * 2] / d[A] + w1 * xy[B * 2] / d[B] + w2 * xy[C * 2] / d[C]) * z, y = (w0 * xy[A * 2 + 1] / d[A] + w1 * xy[B * 2 + 1] / d[B] + w2 * xy[C * 2 + 1] / d[C]) * z;
      if (x < 2 || y < 2 || x > cam.w - 3 || y > cam.h - 3) continue;
      const zi = Math.min(zh - 1, (y * S) | 0) * zw + Math.min(zw - 1, (x * S) | 0); if (!safe[zi] || z > depth[zi] + 0.006) continue;
      const u = x * sx - 0.5, r = y * sy - 0.5, xi = Math.max(0, Math.min(W - 2, u | 0)), yi = Math.max(0, Math.min(H - 2, r | 0)), fx = u - xi, fy = r - yi, o = (yi * W + xi) * 4;
      const e = smooth(0.12, 0.75, f) ** 2 * smooth(0.3, 0.8, q) * gain + 1e-6, k00 = (1 - fx) * (1 - fy), k10 = fx * (1 - fy), k01 = (1 - fx) * fy, k11 = fx * fy;
      for (let c = 0; c < 3; c++) sum[i * 3 + c] += e * (k00 * D[o + c] + k10 * D[o + 4 + c] + k01 * D[o + W * 4 + c] + k11 * D[o + W * 4 + 4 + c]);
      wt[i] += e;
    }
    this.frames++;
  }
  /** Fill unseen skin: mirror from the other side, then pull-push, then settle to the average tone. */
  finish({ delight = 0.65 } = {}) {
    const { size: S, sum, wt, a, m } = this, N = S * S, col = new Float32Array(N * 3), w = new Float32Array(N); let peak = 0;
    for (let i = 0; i < N; i++) peak = Math.max(peak, wt[i]); const sat = peak * 0.16 || 1;
    const lum = [], nose = m.region('hockey_mask'), tone = [0, 0, 0]; let tn = 0; const samples = [];
    for (let i = 0; i < N; i++) if (wt[i] > 0) {
      w[i] = Math.min(1, wt[i] / sat); for (let c = 0; c < 3; c++) col[i * 3 + c] = sum[i * 3 + c] / wt[i];
      if (w[i] > 0.6 && nose[m.vtris[a.tri[i]]] > 128 && (i % 7) === 0) samples.push([col[i * 3] * .3 + col[i * 3 + 1] * .59 + col[i * 3 + 2] * .11, i]);
    }
    samples.sort((x, y) => x[0] - y[0]); for (const [, i] of samples.slice(samples.length * .35 | 0, samples.length * .75 | 0)) { for (let c = 0; c < 3; c++) tone[c] += col[i * 3 + c]; tn++; }
    for (let c = 0; c < 3; c++) tone[c] = tn ? tone[c] / tn : [190, 150, 128][c]; this.tone = tone;
    const C2 = col.slice(), W2 = w.slice(); // mirrored u -> 1-u, the skin chart is symmetric
    for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const i = y * S + x, j = y * S + S - 1 - x, k = w[j] * (1 - w[i]) * 0.9 * smooth(0.09, 0.15, Math.abs(x / S - 0.5)); if (k > 0) { const t = w[i] + k; for (let c = 0; c < 3; c++) C2[i * 3 + c] = (col[i * 3 + c] * w[i] + col[j * 3 + c] * k) / t; W2[i] = t; } }
    // weak constant observation of skin tone everywhere so the fill settles
    const lv = [{ S, c: C2, w: W2 }]; for (let i = 0; i < N; i++) for (let c = 0; c < 3; c++) C2[i * 3 + c] *= W2[i];
    while (lv.at(-1).S > 4) { const p = lv.at(-1), s = p.S / 2, c = new Float32Array(s * s * 3), q = new Float32Array(s * s);
      for (let y = 0; y < s; y++) for (let x = 0; x < s; x++) { const o = y * s + x; let sw = 0; for (const [dx, dy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { const i = (y * 2 + dy) * p.S + x * 2 + dx; sw += p.w[i]; for (let k = 0; k < 3; k++) c[o * 3 + k] += p.c[i * 3 + k]; } const k = sw > 1 ? 1 / sw : 1; q[o] = sw * k; for (let e = 0; e < 3; e++) c[o * 3 + e] *= k; } lv.push({ S: s, c, w: q }); }
    let up = null; for (let l = lv.length - 1; l >= 0; l--) { const p = lv[l], s = p.S, o = new Float32Array(s * s * 3);
      for (let y = 0; y < s; y++) for (let x = 0; x < s; x++) { const i = y * s + x, k = 1 - Math.min(1, p.w[i]);
        for (let c = 0; c < 3; c++) { let b = tone[c]; if (up) { const h = s / 2, fx = Math.max(0, Math.min(h - 1.001, x / 2 - .25)), fy = Math.max(0, Math.min(h - 1.001, y / 2 - .25)), xi = fx | 0, yi = fy | 0, u = fx - xi, r = fy - yi, g = (a, b) => up[(b * h + a) * 3 + c]; b = (g(xi, yi) * (1 - u) + g(xi + 1, yi) * u) * (1 - r) + (g(xi, yi + 1) * (1 - u) + g(xi + 1, yi + 1) * u) * r; b += (tone[c] - b) * 0.18; } o[i * 3 + c] = p.c[i * 3 + c] + k * b; } } up = o; }
    if (delight) { // even out baked-in lighting: pull blurred brightness toward the average skin tone, on skin only
      const h = 64, r = S / h, L = new Float32Array(h * h), Lt = tone[0] * .3 + tone[1] * .59 + tone[2] * .11;
      for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const i = (y * S + x) * 3; L[(y / r | 0) * h + (x / r | 0)] += (up[i] * .3 + up[i + 1] * .59 + up[i + 2] * .11) / (r * r); }
      let B = L; for (let q = 0; q < 3; q++) { const o = new Float32Array(h * h); for (let y = 0; y < h; y++) for (let x = 0; x < h; x++) { let s = 0, n = 0; for (let j = -2; j <= 2; j++) for (let k = -2; k <= 2; k++) { const a = x + k, b = y + j; if (a >= 0 && b >= 0 && a < h && b < h) { s += B[b * h + a]; n++; } } o[y * h + x] = s / n; } B = o; }
      const hm = m.region('hockey_mask');
      for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const i = y * S + x, t = a.tri[i]; if (t < 0) continue; const k = hm[m.vtris[t]] / 255 * a.bary[i * 2] + hm[m.vtris[t + 1]] / 255 * a.bary[i * 2 + 1] + hm[m.vtris[t + 2]] / 255 * (1 - a.bary[i * 2] - a.bary[i * 2 + 1]);
        const fx = Math.min(h - 1.001, Math.max(0, x / r - .5)), fy = Math.min(h - 1.001, Math.max(0, y / r - .5)), X = fx | 0, Y = fy | 0, u = fx - X, w2 = fy - Y, b = (B[Y * h + X] * (1 - u) + B[Y * h + X + 1] * u) * (1 - w2) + (B[Y * h + h + X] * (1 - u) + B[Y * h + h + X + 1] * u) * w2;
        const g = Math.min(1.9, Math.max(0.55, (Lt / Math.max(b, 8)) ** (delight * k))); for (let c = 0; c < 3; c++) up[i * 3 + c] *= g; }
    }
    const out = new Uint8ClampedArray(N * 4); for (let i = 0; i < N; i++) { out[i * 4] = up[i * 3]; out[i * 4 + 1] = up[i * 3 + 1]; out[i * 4 + 2] = up[i * 3 + 2]; out[i * 4 + 3] = 255; }
    return { size: S, data: out, tone };
  }
}
