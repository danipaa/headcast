// Speech audio -> mouth shapes. Band energies stand in for formants, so it reads as speech in any language but is not phoneme-exact.
export async function lipsync(file, exprIndex, fps = 30) {
  const ac = new (window.AudioContext || window.webkitAudioContext)(), au = await ac.decodeAudioData(await file.arrayBuffer()); ac.close();
  const sr = au.sampleRate, x = au.getChannelData(0), T = Math.max(2, Math.floor(au.duration * fps)), N = 1024, re = new Float32Array(N), im = new Float32Array(N), feats = [];
  for (let t = 0; t < T; t++) {
    const c = Math.floor((t / fps) * sr); let e = 0; for (let i = 0; i < N; i++) { const v = x[c + i - N / 2] || 0; e += v * v; re[i] = v * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / N)); im[i] = 0; } fft(re, im);
    const band = (a, b) => { let s = 0; for (let k = Math.floor(a / sr * N); k < Math.min(N / 2, b / sr * N); k++) s += re[k] ** 2 + im[k] ** 2; return s; };
    const tot = band(80, 8000) + 1e-9; feats.push({ e: Math.sqrt(e / N), f1: band(500, 1100) / tot, lo: band(150, 450) / tot, hi: band(1800, 3200) / tot, s: band(4500, 8000) / tot });
  }
  const peak = feats.map(f => f.e).sort((a, b) => a - b)[Math.floor(T * .95)] || 1, rows = [], rot = [], sm = { o: 0, w: 0, r: 0, s: 0 }; let blink = 1.5 * fps, seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let t = 0; t < T; t++) {
    const f = feats[t], l = Math.min(1, f.e / peak), on = l < .06 ? 0 : Math.pow(l, .6), g = { o: on * Math.min(1, .25 + f.f1 * 1.6), w: on * Math.min(1, f.hi * 5), r: on * Math.max(0, f.lo - .35) * 1.4, s: on * Math.min(1, f.s * 2.5) };
    for (const k in sm) sm[k] += (g[k] - sm[k]) * (g[k] > sm[k] ? .65 : .45);
    const w = new Float32Array(Object.keys(exprIndex).length), set = (n, v) => { w[exprIndex[n]] = Math.min(1, Math.max(0, v)); }, both = (n, v) => { set(n + '_l', v); set(n + '_r', v); };
    set('jaw_drop', sm.o * .62 * (1 - sm.s * .7)); both('lip_stretcher', sm.w * .45); both('lip_corner_puller', sm.w * .22); both('lip_pucker', sm.r * .8); for (const q of ['lb', 'lt', 'rb', 'rt']) set('lip_funneler_' + q, sm.r * .4 + sm.s * .15); both('upper_lip_raiser', sm.s * .25 + sm.o * .12); both('lower_lip_depressor', sm.o * .35 + sm.s * .3); both('inner_brow_raiser', l > .85 ? .25 : .05);
    if (t >= blink) { const b = t - blink; both('eyes_closed', [.5, 1, .8, .35][b] || 0); if (b > 3) blink = t + fps * (1.6 + rnd() * 3); }
    rows.push(w); const s = t / fps; rot.push([Math.sin(s * 1.1) * .03 + sm.o * .035, Math.sin(s * .7) * .06, Math.sin(s * .53) * .025]);
  }
  return { fps, T, rows, rot, url: URL.createObjectURL(file) };
}
function fft(re, im) { const n = re.length; for (let i = 1, j = 0; i < n; i++) { let b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
  for (let l = 2; l <= n; l <<= 1) { const a = -2 * Math.PI / l; for (let i = 0; i < n; i += l) for (let k = 0; k < l / 2; k++) { const c = Math.cos(a * k), s = Math.sin(a * k), p = i + k, q = p + l / 2, x = re[q] * c - im[q] * s, y = re[q] * s + im[q] * c; re[q] = re[p] - x; im[q] = im[p] - y; re[p] += x; im[p] += y; } } }
