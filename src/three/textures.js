import * as THREE from 'three';
const cv = (w, h = w) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
export function canvasTex(c, srgb = true) { const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
export function dataToCanvas(d, size) { const c = cv(size); c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(d.buffer, d.byteOffset, d.length), size, size), 0, 0); return c; }
/** Eye interior chart is a disc centred on the pupil; radii come from the GNM iris and pupil groups. */
export function eyeCanvas(rgb = [96, 64, 40], ri = .2, rp = .08, S = 1024) {
  const c = cv(S), g = c.getContext('2d'), C = S / 2, R = ri * S, P = rp * S; let s = 11; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647;
  const w = g.createRadialGradient(C, C, R, C, C, S * .5); w.addColorStop(0, '#f1ece6'); w.addColorStop(.5, '#ecdfd6'); w.addColorStop(1, '#c98a7c'); g.fillStyle = w; g.fillRect(0, 0, S, S);
  g.strokeStyle = 'rgba(176,52,44,.16)'; for (let i = 0; i < 70; i++) { let a = rnd() * 6.28, r = S * .5; g.lineWidth = .6 + rnd() * 1.6; g.beginPath(); g.moveTo(C + Math.cos(a) * r, C + Math.sin(a) * r); for (let k = 0; k < 9; k++) { r -= S * .024 * rnd(); a += (rnd() - .5) * .09; g.lineTo(C + Math.cos(a) * r, C + Math.sin(a) * r); } g.stroke(); }
  const lift = Math.max(1, 90 / Math.max(...rgb)), b = rgb.map(x => Math.min(255, x * lift)), col = (k, a = 1) => `rgba(${b.map(x => Math.min(255, x * k) | 0).join()},${a})`;
  const i = g.createRadialGradient(C, C, P * .8, C, C, R); i.addColorStop(0, col(.55)); i.addColorStop(.3, col(1.25)); i.addColorStop(.75, col(.95)); i.addColorStop(.93, col(.4)); i.addColorStop(1, col(.3, .75)); g.fillStyle = i; g.beginPath(); g.arc(C, C, R * 1.03, 0, 7); g.fill();
  for (let k = 0; k < 420; k++) { const a = rnd() * 6.283, r0 = P * (1 + rnd() * .3), r1 = R * (.55 + rnd() * .38); g.strokeStyle = rnd() > .5 ? col(1.7, .22) : col(.35, .25); g.lineWidth = .8 + rnd() * 1.8; g.beginPath(); g.moveTo(C + Math.cos(a) * r0, C + Math.sin(a) * r0); g.lineTo(C + Math.cos(a + (rnd() - .5) * .06) * r1, C + Math.sin(a) * r1); g.stroke(); }
  g.fillStyle = '#060404'; g.beginPath(); g.arc(C, C, P, 0, 7); g.fill(); return c;
}
/** Tileable pore pattern as a tangent-space normal map. */
export function poreCanvas(S = 512, strength = 2.2) {
  const H = new Float32Array(S * S); let s = 5; const rnd = () => (s = s * 16807 % 2147483647) / 2147483647, W = v => (v + S) % S;
  for (let k = 0; k < S * S / 60; k++) { const x = rnd() * S | 0, y = rnd() * S | 0, r = 1.2 + rnd() * 2.4, d = .35 + rnd() * .65, n = Math.ceil(r * 2); for (let j = -n; j <= n; j++) for (let i = -n; i <= n; i++) H[W(y + j) * S + W(x + i)] -= d * Math.exp(-(i * i + j * j) / (r * r)); }
  for (let k = 0; k < 900; k++) { let x = rnd() * S, y = rnd() * S; const a = (rnd() > .5 ? .7 : -.7) + (rnd() - .5) * .5, l = 10 + rnd() * 26; for (let i = 0; i < l; i++) { H[W(y | 0) * S + W(x | 0)] -= .28; x += Math.cos(a); y += Math.sin(a); } }
  const c = cv(S), g = c.getContext('2d'), im = g.createImageData(S, S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) { const dx = (H[y * S + W(x + 1)] - H[y * S + W(x - 1)]) * strength / 2, dy = (H[W(y + 1) * S + x] - H[W(y - 1) * S + x]) * strength / 2, l = Math.hypot(dx, dy, 1), o = (y * S + x) * 4; im.data[o] = (-dx / l * .5 + .5) * 255; im.data[o + 1] = (dy / l * .5 + .5) * 255; im.data[o + 2] = (1 / l * .5 + .5) * 255; im.data[o + 3] = 255; }
  g.putImageData(im, 0, 0); return c;
}
export function matcapCanvas(kind = 'clay') {
  const S = 256, c = cv(S), g = c.getContext('2d'), P = { clay: ['#e9ddd0', '#a58a78', '#2b1d17'], porcelain: ['#ffffff', '#b9b7b6', '#33302f'], bronze: ['#ffdca8', '#a4622e', '#1d0d06'], jade: ['#e2fff0', '#4c9c7f', '#0a221c'] }[kind];
  g.fillStyle = P[2]; g.fillRect(0, 0, S, S); const r = g.createRadialGradient(S * .38, S * .3, 4, S * .5, S * .5, S * .52); r.addColorStop(0, P[0]); r.addColorStop(.55, P[1]); r.addColorStop(1, P[2]); g.fillStyle = r; g.beginPath(); g.arc(S / 2, S / 2, S / 2, 0, 7); g.fill();
  const q = g.createRadialGradient(S * .82, S * .72, 2, S * .82, S * .72, S * .28); q.addColorStop(0, 'rgba(255,190,130,.35)'); q.addColorStop(1, 'rgba(255,190,130,0)'); g.fillStyle = q; g.fillRect(0, 0, S, S); return c;
}
