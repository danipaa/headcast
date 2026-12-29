import * as THREE from 'three';
const cv = (w, h = w) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
export function canvasTex(c, srgb = true) { const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
/** Eye interior chart is a disc centred on the pupil; radii come from the GNM iris and pupil groups. */
export function eyeCanvas(rgb = [70, 92, 104], ri = .2, rp = .08, S = 1024) {
  const c = cv(S), g = c.getContext('2d'), C = S / 2, R = ri * S, P = rp * S; let s = 11; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647;
  const w = g.createRadialGradient(C, C, R, C, C, S * .5); w.addColorStop(0, '#f4f3ef'); w.addColorStop(.6, '#e6e6e4'); w.addColorStop(1, '#a9b4c4'); g.fillStyle = w; g.fillRect(0, 0, S, S);
  const col = (k, a = 1) => `rgba(${rgb.map(x => Math.min(255, x * k) | 0).join()},${a})`;
  const i = g.createRadialGradient(C, C, P * .8, C, C, R); i.addColorStop(0, col(.4)); i.addColorStop(.35, col(1.15)); i.addColorStop(.78, col(.85)); i.addColorStop(.94, col(.3)); i.addColorStop(1, col(.2, .75)); g.fillStyle = i; g.beginPath(); g.arc(C, C, R * 1.03, 0, 7); g.fill();
  for (let k = 0; k < 420; k++) { const a = rnd() * 6.283, r0 = P * (1 + rnd() * .3), r1 = R * (.55 + rnd() * .38); g.strokeStyle = rnd() > .5 ? col(1.8, .22) : col(.3, .25); g.lineWidth = .8 + rnd() * 1.8; g.beginPath(); g.moveTo(C + Math.cos(a) * r0, C + Math.sin(a) * r0); g.lineTo(C + Math.cos(a + (rnd() - .5) * .06) * r1, C + Math.sin(a) * r1); g.stroke(); }
  g.fillStyle = '#05070a'; g.beginPath(); g.arc(C, C, P, 0, 7); g.fill(); return c;
}
/** The GNM look as a texture for other apps: flat colour, every quad edge, and the region outlines traced in UV space. */
export function wireSheet(m, color, line, field, S = 4096) {
  const c = cv(S), g = c.getContext('2d'); g.fillStyle = color; g.fillRect(0, 0, S, S); const [, s, n] = m.groups.find(x => x[0] === 'skin'), k = S / 4096, U = i => [m.uv[i * 2] * S, (1 - m.uv[i * 2 + 1]) * S]; g.strokeStyle = line; g.lineCap = 'round';
  g.globalAlpha = .5; g.lineWidth = 1.5 * k; g.beginPath(); for (let q = s; q < s + n; q++) for (let e = 0; e < 4; e++) { g.moveTo(...U(m.quads[q * 4 + e])); g.lineTo(...U(m.quads[q * 4 + (e + 1) % 4])); } g.stroke();
  g.globalAlpha = .95; g.lineWidth = 4 * k; g.beginPath(); for (let t = s * 6; t < (s + n) * 6; t += 3) for (let ch = 0; ch < 4; ch++) { const f = [0, 1, 2].map(i => field[m.vtris[t + i] * 4 + ch] - .5), P = []; for (let i = 0; i < 3; i++) { const j = (i + 1) % 3; if (f[i] > 0 !== f[j] > 0) { const x = f[i] / (f[i] - f[j]), A = U(m.tris[t + i]), B = U(m.tris[t + j]); P.push([A[0] + (B[0] - A[0]) * x, A[1] + (B[1] - A[1]) * x]); } } if (P.length === 2) { g.moveTo(...P[0]); g.lineTo(...P[1]); } } g.stroke(); return c;
}
