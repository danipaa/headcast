// The GNM surface: quad mesh drawn with crisp anti-aliased lines, region outlines, a selectable glow and a neck that dissolves.
// Vertex data lives in two float textures, so posing 17,821 points costs one small upload per frame.
import * as THREE from 'three';
import { canvasTex, eyeCanvas } from './textures.js';
const TW = 256;
const LABELS = ['forehead_region', 'left_brow_region', 'right_brow_region', 'middle_brow_region', 'left_orbital_region', 'right_orbital_region', 'nose_region', 'left_cheek_region', 'right_cheek_region', 'upper_lip_region', 'lower_lip_region', 'chin_region', 'left_zygomatic_region', 'right_zygomatic_region', 'left_infraorbital_region', 'right_infraorbital_region', 'left_parotid_region', 'right_parotid_region', 'left_temple_region', 'right_temple_region'];

/**
 * Region outlines as smooth curves. Each facial region becomes a soft mask on the mesh; regions are four-coloured so
 * neighbours never share a channel, and the shader draws a line wherever a channel crosses one half.
 */
export function regionField(m) {
  const nV = m.nV, n = LABELS.length + 2, lab = new Int16Array(nV).fill(n - 1), skin = m.groups.find(g => g[0] === 'skin'), mask = m.region('hockey_mask'); for (let v = 0; v < nV; v++) if (mask[v] > 127) lab[v] = n - 2;
  LABELS.forEach((x, i) => { const r = m.region(x); for (let v = 0; v < nV; v++) if (r[v] > 127) lab[v] = i; });
  const nb = Array.from({ length: nV }, () => []), seen = new Set(); for (let q = skin[1]; q < skin[1] + skin[2]; q++) for (let k = 0; k < 4; k++) { const a = m.vquads[q * 4 + k], b = m.vquads[q * 4 + (k + 1) % 4], h = a < b ? a * 65536 + b : b * 65536 + a; if (!seen.has(h)) { seen.add(h); nb[a].push(b); nb[b].push(a); } }
  let W = Array.from({ length: n }, (_, i) => Float32Array.from(lab, l => l === i ? 1 : 0)); for (let it = 0; it < 14; it++) W = W.map(w => { const o = new Float32Array(nV); for (let v = 0; v < nV; v++) { const l = nb[v]; if (!l.length) { o[v] = w[v]; continue; } let s = 0; for (const u of l) s += w[u]; o[v] = w[v] * .4 + s / l.length * .6; } return o; });
  for (let v = 0; v < nV; v++) { let b = 0; for (let i = 1; i < n; i++) if (W[i][v] > W[b][v]) b = i; lab[v] = b; }
  const adj = Array.from({ length: n }, () => new Set()); for (let v = 0; v < nV; v++) for (const u of nb[v]) if (lab[u] !== lab[v]) { adj[lab[v]].add(lab[u]); adj[lab[u]].add(lab[v]); }
  const order = [...Array(n).keys()].sort((a, b) => adj[b].size - adj[a].size), col = new Int8Array(n).fill(-1), go = k => { if (k === n) return true; const i = order[k]; for (let c = 0; c < 4; c++) { if ([...adj[i]].some(j => col[j] === c)) continue; col[i] = c; if (go(k + 1)) return true; col[i] = -1; } return false; }; if (!go(0)) order.forEach(i => { if (col[i] < 0) col[i] = 0; });
  for (let v = 0; v < nV; v++) { let t = 0; for (let i = 0; i < n; i++) t += W[i][v] ** 4; for (let i = 0; i < n; i++) W[i][v] = t ? W[i][v] ** 4 / t : 0; } const field = new Float32Array(nV * 4); for (let i = 0; i < n; i++) for (let v = 0; v < nV; v++) field[v * 4 + col[i]] += W[i][v];
  return field;
}
export class Surface {
  constructor(m, { dpr = 1 } = {}) {
    this.m = m; const field = this.field = regionField(m); const nQ = m.vquads.length / 4, N = nQ * 6, H = Math.ceil(m.nV / TW);
    const mk = () => { const t = new THREE.DataTexture(new Float32Array(TW * H * 4), TW, H, THREE.RGBAFormat, THREE.FloatType); t.needsUpdate = true; return t; }; this.pos = mk(); this.nrm = mk();
    const id = new Float32Array(N), cr = new Float32Array(N * 2), uv = new Float32Array(N * 2), ed = new Float32Array(N * 4), rest = new Float32Array(N * 3), C = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (let q = 0, i = 0; q < nQ; q++) for (const k of [0, 1, 2, 0, 2, 3]) { const v = m.vquads[q * 4 + k], r = m.quads[q * 4 + k]; id[i] = v; cr.set(C[k], i * 2); uv[i * 2] = m.uv[r * 2]; uv[i * 2 + 1] = m.uv[r * 2 + 1]; for (let e = 0; e < 4; e++) ed[i * 4 + e] = field[v * 4 + e]; for (let c = 0; c < 3; c++) rest[i * 3 + c] = m.base[v * 3 + c]; i++; }
    const g = this.geo = new THREE.BufferGeometry(), at = (n, a, s, z) => g.setAttribute(n, new THREE.BufferAttribute(a, s, z)); at('position', rest, 3); at('normal', rest, 3); at('aV', id, 1); at('aC', cr, 2); at('uv', uv, 2); at('aB', ed, 4); m.groups.forEach(([, s, c], i) => g.addGroup(s * 6, c * 6, i)); g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, .25, 0), .6);
    const col = (c) => ({ value: new THREE.Color(c) }), val = v => ({ value: v });
    this.u = { uPos: val(this.pos), uNrm: val(this.nrm), uLine: col('#ffffff'), uGlowC: col('#d9ff3c'), uThin: val(.42), uBold: val(.8), uW: val(.5 * dpr), uFade: val(1), uSeed: val(0), uTurn: val(0), uZone: val(0), uWire: val(0), uCav: val(1), uRimC: col('#c9fff0'), uRim: val(.55), uScan: val(-1), uScanC: col('#4ff0c8') };
    this.patch = (mat, { lines = false, skin = false } = {}) => { mat.onBeforeCompile = s => {
      Object.assign(s.uniforms, this.u);
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>
attribute float aV; attribute vec2 aC; attribute vec4 aB; uniform highp sampler2D uPos, uNrm; varying vec2 vC; varying vec4 vB; varying vec3 vR; varying float vGlow, vCav;
ivec2 cellOf(float v) { int i = int(v + .5); return ivec2(i % ${TW}, i / ${TW}); }`)
        .replace('#include <beginnormal_vertex>', 'vec3 objectNormal = texelFetch(uNrm, cellOf(aV), 0).xyz;')
        .replace('#include <begin_vertex>', 'vec4 gp = texelFetch(uPos, cellOf(aV), 0); vec3 transformed = gp.xyz; vGlow = gp.w; vCav = texelFetch(uNrm, cellOf(aV), 0).w; vC = aC; vB = aB; vR = position;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>
varying vec2 vC; varying vec4 vB; varying vec3 vR; varying float vGlow, vCav; uniform vec3 uLine, uGlowC, uRimC, uScanC; uniform float uThin, uBold, uW, uFade, uWire, uCav, uRim, uScan, uSeed, uTurn, uZone;
vec3 zone(vec3 p) { float X = abs(p.x); vec3 c = vec3(.6, .72, .64); if (p.y > 200.) c = vec3(.63, .7, .74); if (p.z > 8. && p.y > 186. && p.y < 262. && X < 74.) c = vec3(.66, .74, .62); if (p.z > 40. && p.y > 238. && p.y < 292. && X > 22. && X < 72.) c = vec3(.74, .62, .8); if (p.z > 60. && p.y > 204. && p.y < 252. && X < 36.) c = vec3(.86, .76, .56); if (p.z > 70. && length(vec2(X - 31., (p.y - 304.) * 1.25)) < 24.) c = vec3(.66, .82, .62); if (p.z > 100. && p.y > 246. && p.y < 312. && X < 7. + (312. - p.y) * .2) c = vec3(.9, .9, .84); if (p.z > 20. && p.y > 326. && p.y < 366. && X < 74.) c = vec3(.48, .62, .8); if (X > 73. && p.z < 40. && p.y > 240. && p.y < 322.) c = vec3(.5, .74, .76); return c; }
float grain(vec3 p) { p = fract(p * vec3(443.897, 441.423, 437.195)); p += dot(p, p.yzx + 19.19); return fract((p.x + p.y) * p.z); }`)
        .replace('#include <map_fragment>', `#include <map_fragment>
${skin ? 'float nk = vR.y - .112 - .16 * max(0., -vR.z - .02) + .1 * max(0., abs(vR.x) - .06); if (uFade > .5 && nk < .052) { float g = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715))) + uTurn); if (g > smoothstep(-.012, .052, nk)) discard; }' : ''}
${skin ? 'if (uZone > .5) diffuseColor.rgb = zone(vR * 1000.) * .72;' : ''}
float line = 0.; ${lines ? `{ vec2 gx = vec2(length(vec2(dFdx(vC.x), dFdy(vC.x))), length(vec2(dFdx(vC.y), dFdy(vC.y)))) + 1e-6;
vec4 d = vec4(vC.y / gx.y, (1. - vC.x) / gx.x, (1. - vC.y) / gx.y, vC.x / gx.x); float px = 1. / max(gx.x, gx.y);
float thin = 1. - smoothstep(uW - .5, uW + .5, min(min(d.x, d.y), min(d.z, d.w))); vec4 g4 = sqrt(dFdx(vB) * dFdx(vB) + dFdy(vB) * dFdy(vB)) + 1e-5, b = 1. - smoothstep(vec4(uW * 1.2 - .45), vec4(uW * 1.2 + .6), abs(vB - .5) / g4); b *= smoothstep(vec4(.0004), vec4(.0016), g4 * px);
line = max(thin * uThin * smoothstep(1.5, 9., px), max(max(b.x, b.y), max(b.z, b.w)) * uBold); }` : ''}
diffuseColor.rgb *= mix(1., clamp(1. - vCav * 2.6, .28, 1.18), uCav);
diffuseColor.rgb = mix(diffuseColor.rgb, uLine, line * (1. - uWire * .0));
float glow = clamp(vGlow, 0., 1.); diffuseColor.rgb = mix(diffuseColor.rgb, uGlowC, glow * .72);
if (uWire > .5) { diffuseColor.a = max(line, .035 + glow * .5); }`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
float fr = pow(1. - saturate(dot(normal, normalize(vViewPosition))), 3.2); totalEmissiveRadiance += uRimC * fr * uRim * ${skin ? '1.' : '.2'} * smoothstep(-.2, .9, normal.y * .4 + abs(normal.x));
totalEmissiveRadiance += uLine * line * (.12 + uWire * .9) + uGlowC * glow * .34;
float sb = uScan < 0. ? 0. : exp(-pow((vR.y - uScan) / .005, 2.)) + .35 * exp(-max(0., vR.y - uScan) / .02) * step(uScan, vR.y); totalEmissiveRadiance += uScanC * sb * 1.6;`); };
      mat.customProgramCacheKey = () => 'gnm' + lines + skin; return mat; };
    this.eyeR = this.radii(); const std = (c, r, x = {}) => new THREE.MeshPhysicalMaterial({ color: c, roughness: r, flatShading: true, ...x });
    this.eyeMap = canvasTex(eyeCanvas(undefined, ...this.eyeR));
    const M = this.mats = { skin: this.patch(std('#2f7fc4', .6, { sheen: .5, sheenRoughness: .55, sheenColor: new THREE.Color('#8cc4ff'), specularIntensity: .5 }), { lines: true, skin: true }), eye: this.patch(std('#fff', .3, { map: this.eyeMap })), cornea: this.patch(std('#fff', .03, { transparent: true, opacity: .14, clearcoat: 1, clearcoatRoughness: .03, depthWrite: false })), teeth: this.patch(std('#ece7da', .28, { clearcoat: .6, clearcoatRoughness: .2 })), gums: this.patch(std('#234f8c', .45)), tongue: this.patch(std('#2b5fa6', .45, { clearcoat: .3 })) };
    const wire = (skin) => this.patch(new THREE.MeshPhysicalMaterial({ color: '#7fd8ff', transparent: true, depthWrite: false, side: THREE.DoubleSide, roughness: 1, flatShading: true }), { lines: true, skin }); this.wires = Object.fromEntries(Object.keys(M).map(k => [k, k === 'cornea' ? M.cornea : wire(k === 'skin')]));
    this.order = m.groups.map(x => x[0]); this.mesh = new THREE.Mesh(g, this.list(M)); this.mesh.frustumCulled = false; this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.customDepthMaterial = this.patch(new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking })); const od = this.mesh.customDepthMaterial.onBeforeCompile; this.mesh.customDepthMaterial.onBeforeCompile = s => { od(s); s.fragmentShader = s.fragmentShader.replace('#include <map_fragment>', 'if (uFade > .5 && vR.y < .125) discard;'); };
    this.mesh.customDepthMaterial.customProgramCacheKey = () => 'gnmdepth'; this.mesh.raycast = () => {};
    this.glow = new Float32Array(m.nV); this.goal = new Float32Array(m.nV); this.cav = new Float32Array(m.nV); this.deg = new Float32Array(m.nV); for (const v of m.edges) this.deg[v]++;
  }
  list(M) { return this.order.map(n => M[n]); }
  radii() { const { m } = this, ir = m.region('irises'), pu = m.region('pupils'); let ri = 0, rp = 0; for (let i = 0; i < m.nR; i++) { const d = Math.hypot(m.uv[i * 2] - .5, m.uv[i * 2 + 1] - .5); if (ir[m.rv[i]] > 128) ri = Math.max(ri, d); if (pu[m.rv[i]] > 128) rp = Math.max(rp, d); } return [ri || .2, Math.min(rp || .08, .1)]; }
  setEye(rgb) { const o = this.eyeMap; this.eyeMap = this.mats.eye.map = canvasTex(eyeCanvas(rgb, ...this.eyeR)); o.dispose(); }
  setColor(hex) { const c = new THREE.Color(hex), k = (l, s = 1) => { const h = {}; c.getHSL(h); return new THREE.Color().setHSL(h.h, Math.min(1, h.s * s), Math.max(0, Math.min(1, h.l * l))); }; this.mats.skin.color.copy(c); this.mats.skin.sheenColor.copy(k(1.7)); this.mats.gums.color.copy(k(.55)); this.mats.tongue.color.copy(k(.72)); for (const [n, w] of Object.entries(this.wires)) if (n !== 'cornea') w.color.copy(k(1.4)); }
  /** Push posed vertices to the GPU, with a cheap crease term so lids, lips and nose read clearly. */
  update(pos, nrm) {
    const { m, cav, deg, glow } = this, P = this.pos.image.data, N = this.nrm.image.data, e = m.edges; cav.fill(0);
    for (let i = 0; i < e.length; i += 2) { const a = e[i] * 3, b = e[i + 1] * 3, x = pos[b] - pos[a], y = pos[b + 1] - pos[a + 1], z = pos[b + 2] - pos[a + 2], l = 1 / (Math.hypot(x, y, z) || 1); cav[e[i]] += (x * nrm[a] + y * nrm[a + 1] + z * nrm[a + 2]) * l; cav[e[i + 1]] -= (x * nrm[b] + y * nrm[b + 1] + z * nrm[b + 2]) * l; }
    for (let i = 0; i < m.nV; i++) { const a = i * 3, b = i * 4; P[b] = pos[a]; P[b + 1] = pos[a + 1]; P[b + 2] = pos[a + 2]; P[b + 3] = glow[i]; N[b] = nrm[a]; N[b + 1] = nrm[a + 1]; N[b + 2] = nrm[a + 2]; N[b + 3] = cav[i] / (deg[i] || 1); }
    this.pos.needsUpdate = this.nrm.needsUpdate = true;
  }
  /** Ease the highlight toward its goal. Returns true while it is still moving. */
  ease(dt) { const { glow, goal } = this, P = this.pos.image.data, k = 1 - Math.exp(-dt * 13); let mv = 0; for (let i = 0; i < glow.length; i++) { const d = goal[i] - glow[i]; if (d > .003 || d < -.003) { glow[i] += d * k; mv = 1; } else glow[i] = goal[i]; P[i * 4 + 3] = glow[i]; } if (mv || this.wasMv) this.pos.needsUpdate = true; this.wasMv = mv; return !!mv; }
  /** Nearest front-facing hit of a local-space ray. */
  hit(o, d, pos, fade) {
    const { m } = this, t = m.vtris, B = m.base; let best = Infinity, tri = -1, bu = 0, bv = 0; const cor = m.groups.find(x => x[0] === 'cornea'), c0 = cor[1] * 6, c1 = c0 + cor[2] * 6;
    for (let i = 0; i < t.length; i += 3) {
      if (i >= c0 && i < c1) continue; const a = t[i] * 3, b = t[i + 1] * 3, c = t[i + 2] * 3; if (fade && B[a + 1] < .125) continue;
      const e1x = pos[b] - pos[a], e1y = pos[b + 1] - pos[a + 1], e1z = pos[b + 2] - pos[a + 2], e2x = pos[c] - pos[a], e2y = pos[c + 1] - pos[a + 1], e2z = pos[c + 2] - pos[a + 2], px = d[1] * e2z - d[2] * e2y, py = d[2] * e2x - d[0] * e2z, pz = d[0] * e2y - d[1] * e2x, det = e1x * px + e1y * py + e1z * pz; if (det < 1e-14) continue;
      const sx = o[0] - pos[a], sy = o[1] - pos[a + 1], sz = o[2] - pos[a + 2], u = sx * px + sy * py + sz * pz; if (u < 0 || u > det) continue; const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x, v = d[0] * qx + d[1] * qy + d[2] * qz; if (v < 0 || u + v > det) continue;
      const w = (e2x * qx + e2y * qy + e2z * qz) / det; if (w > 0 && w < best) { best = w; tri = i; bu = u / det; bv = v / det; }
    }
    if (tri < 0) return null; const w = [1 - bu - bv, bu, bv], k = w.indexOf(Math.max(...w)); return { t: best, tri, v: t[tri + k], p: [o[0] + d[0] * best, o[1] + d[1] * best, o[2] + d[2] * best] };
  }
}
