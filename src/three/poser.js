// Direct posing: every handle is a soft patch of the face plus the expressions that move it.
// Dragging solves for the mix of expressions whose on-screen motion best follows the pointer.
const LR = s => [s, s === 'l' ? 'left' : 'right', s === 'l' ? 'L' : 'R'];
const DEF = [];
for (const s of ['l', 'r']) { const [, w] = LR(s), n = s === 'l' ? 'Left' : 'Right';
  DEF.push([`${n} inner brow`, s, [`inner_brow_raiser_${s}`, `brow_lowerer_${s}`], `inner_brow_raiser_${s}`, .019], [`${n} outer brow`, s, [`outer_brow_raiser_${s}`, `brow_lowerer_${s}`], `outer_brow_raiser_${s}`, .02],
    [`${n} upper lid`, s, [`eyes_closed_${s}`, `upper_lid_raiser_${s}`], `eyes_closed_${s}`, .013], [`${n} lower lid`, s, [`lid_tightener_${s}`, `cheek_raiser_${s}`], `lid_tightener_${s}`, .012],
    [`${n} nose`, s, [`nose_wrinkler_${s}`, `upper_lip_raiser_${s}`], `nose_wrinkler_${s}`, .015], [`${n} cheek`, s, [`cheek_raiser_${s}`, `cheek_puff_${s}`, `cheek_suck_${s}`], `cheek_puff_${s}`, .026],
    [`${n} upper lip`, s, [`upper_lip_raiser_${s}`, `lip_suck_${s}t`, `lip_funneler_${s}t`, `lip_pucker_${s}`], `upper_lip_raiser_${s}`, .012], [`${n} lip corner`, s, [`lip_corner_puller_${s}`, `lip_corner_depressor_${s}`, `lip_stretcher_${s}`, `lip_pucker_${s}`, `dimpler_${s}`], `lip_corner_puller_${s}`, .015],
    [`${n} lower lip`, s, [`lower_lip_depressor_${s}`, `lip_suck_${s}b`, `lip_funneler_${s}b`, 'chin_raiser_t'], `lower_lip_depressor_${s}`, .013], [`${n} jaw`, s, ['jaw_drop', 'jaw_sideways_left', 'jaw_sideways_right'], null, .028],
    [`${n} eye`, s, 'gaze', null, .013]); }
DEF.push(['Chin', 'c', ['jaw_drop', 'jaw_sideways_left', 'jaw_sideways_right', 'jaw_thrust', 'chin_raiser_b'], null, .02]);
export class Poser {
  constructor(m) {
    this.m = m; const nV = m.nV, B = m.base, skin = m.region('skin_exterior'), face = m.region('hockey_mask'), L = m.region('left'), R = m.region('right'), dense = n => { const k = m.exprIndex[n], o = new Float32Array(nV * 3); for (let i = m.eOff[k]; i < m.eOff[k + 1]; i++) for (let c = 0; c < 3; c++) o[m.eIdx[i] * 3 + c] = m.eDel[i * 3 + c] * m.eScale[k]; return o; };
    this.delta = {}; this.h = DEF.map(([name, side, shapes, key, r]) => { const h = { name, side, shapes, r, gaze: shapes === 'gaze' }; if (!h.gaze) for (const n of shapes) this.delta[n] ||= dense(n);
      if (h.gaze) { const J = m.joints, j = side === 'l' ? 2 : 3; h.c = [J[j * 3], J[j * 3 + 1], J[j * 3 + 2] + .012]; }
      else if (key) { const d = this.delta[key]; let s = 0, c = [0, 0, 0], mx = 0; for (let v = 0; v < nV; v++) mx = Math.max(mx, Math.hypot(d[v * 3], d[v * 3 + 1], d[v * 3 + 2])); for (let v = 0; v < nV; v++) if (skin[v] > 127) { const w = Math.hypot(d[v * 3], d[v * 3 + 1], d[v * 3 + 2]) / mx; if (w > .6) { const q = w ** 4; s += q; for (let k = 0; k < 3; k++) c[k] += q * B[v * 3 + k]; } } h.c = c.map(x => x / s); }
      else { const t = side === 'c' ? [0, .176, .1] : [side === 'l' ? .045 : -.045, .192, .068]; let b = 1e9; for (let v = 0; v < nV; v++) if (skin[v] > 127) { const q = Math.hypot(B[v * 3] - t[0], B[v * 3 + 1] - t[1], B[v * 3 + 2] - t[2]); if (q < b) { b = q; h.c = [B[v * 3], B[v * 3 + 1], B[v * 3 + 2]]; } } }
      return h; });
    // Ownership: gaussian falloff around each centre, softly normalised so neighbours meet along a blend instead of overlapping.
    const n = this.h.length, W = this.W = this.h.map(() => new Float32Array(nV)), eyes = ['irises', 'pupils', 'scleras'].map(x => m.region(x)), socket = m.region('eye_sockets');
    for (let v = 0; v < nV; v++) { const eye = eyes.some(r => r[v] > 127) ? (B[v * 3] > 0 ? 'l' : 'r') : null; if (!eye && !(skin[v] > 127) || (!eye && socket[v] > 127)) continue; let s = 0; const g = this.h.map((h, i) => { if (h.gaze) return eye === h.side ? 9 : 0; if (eye) return 0; if (h.side === 'l' && B[v * 3] < -.004 || h.side === 'r' && B[v * 3] > .004) return 0; const d = Math.hypot(B[v * 3] - h.c[0], B[v * 3 + 1] - h.c[1], (B[v * 3 + 2] - h.c[2]) * .8) / h.r; return Math.exp(-d * d * .9); }); for (const x of g) s += x ** 3; for (let i = 0; i < n; i++) { const q = g[i] ** 3 / (s + 1e-9) * Math.min(1, Math.max(0, (g[i] - .12) / .3)); W[i][v] = q > .02 ? q * q * (3 - 2 * q) : 0; } }
    this.twin = this.h.map(h => h.side === 'c' ? -1 : this.h.findIndex(x => x.side === (h.side === 'l' ? 'r' : 'l') && x.name.split(' ').slice(1).join() === h.name.split(' ').slice(1).join()));
  }
  at(v) { let b = -1, x = .12; for (let i = 0; i < this.h.length; i++) if (this.W[i][v] > x) { x = this.W[i][v]; b = i; } return b; }
  /** Screen-space jacobian: how far the patch moves in pixels per unit of each expression. toPx maps a local direction to pixels. */
  begin(i, pos, G, toPx) {
    const h = this.h[i], { m } = this, W = this.W[i]; if (h.gaze) return { i, gaze: true, k: 1 / Math.max(20, Math.hypot(...toPx([.0125, 0, 0]))) }; const R = G[1].R;
    const J = h.shapes.map(n => { const d = this.delta[n]; let s = 0, x = 0, y = 0, z = 0; for (let v = 0; v < m.nV; v++) { const w = W[v] ** 2; if (w < .1) continue; s += w; x += w * d[v * 3]; y += w * d[v * 3 + 1]; z += w * d[v * 3 + 2]; } x /= s; y /= s; z /= s; return toPx([R[0] * x + R[1] * y + R[2] * z, R[3] * x + R[4] * y + R[5] * z, R[6] * x + R[7] * y + R[8] * z]); });
    return { i, J, shapes: h.shapes, idx: h.shapes.map(n => m.exprIndex[n]) };
  }
  /** Bounded least squares by projected coordinate descent. w0: expression values when the drag began. */
  solve(s, dx, dy, w0) {
    const { J, idx } = s, n = J.length, x = new Float32Array(n), big = Math.max(...J.map(j => Math.hypot(...j))), soft = this.h[s.i].shapes.map((q, k) => (big * (/sideways|thrust|dimpler/.test(q) ? .5 : k ? .22 : .13)) ** 2);
    for (let it = 0; it < 60; it++) for (let k = 0; k < n; k++) { let ex = dx, ey = dy; for (let q = 0; q < n; q++) if (q !== k) { ex -= x[q] * J[q][0]; ey -= x[q] * J[q][1]; } const v = (J[k][0] * ex + J[k][1] * ey) / (J[k][0] ** 2 + J[k][1] ** 2 + soft[k]); x[k] = Math.min(1 - w0[idx[k]], Math.max(-w0[idx[k]], v)); }
    return x;
  }
}
/** Same expression on the other side of the face. */
export const mirrorName = n => n.replace(/_(l|r)$/, (_, s) => '_' + (s === 'l' ? 'r' : 'l')).replace(/_(l|r)(b|t)$/, (_, s, q) => '_' + (s === 'l' ? 'r' : 'l') + q).replace(/_(left|right)$/, (_, s) => '_' + (s === 'left' ? 'right' : 'left'));
