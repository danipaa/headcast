// Strand hair: every hair is a real curve, drawn as a camera-facing ribbon with the reflect, transmit and inner-bounce lobes of a hair fibre.
import * as THREE from 'three';
import { HAIR } from './styles.js';
const TW = 256, DW = 2048;
const VERT = `precision highp float; precision highp int; precision highp sampler2D;
in vec3 iId; in vec2 iUv; in vec3 iMeta; in vec3 iLink; uniform sampler2D uPos, uNrm, uCurve, uGuide; uniform mat4 uHead; uniform float uPx, uWidth, uTip, uKG, uLift, uTime, uWind; uniform int uK; out vec3 vP, vT; out vec4 vX; out float vCov; out float vLen;
vec4 tx(sampler2D s, int i, int w) { return texelFetch(s, ivec2(i % w, i / w), 0); }
vec3 vert3(sampler2D s) { return tx(s, int(iId.x + .5), ${TW}).xyz * (1. - iUv.x - iUv.y) + tx(s, int(iId.y + .5), ${TW}).xyz * iUv.x + tx(s, int(iId.z + .5), ${TW}).xyz * iUv.y; }
#ifdef HEAD
vec3 off(int g, float t) { float f = t * (uKG - 1.), i = min(floor(f), uKG - 2.); int b = g * int(uKG) + int(i); return mix(tx(uGuide, b, 512).xyz, tx(uGuide, b + 1, 512).xyz, f - i); }
vec4 pt(int k, vec3 corr) { vec4 c = tx(uCurve, gl_InstanceID * uK + k, ${DW}); float t = float(k) / float(uK - 1); vec3 d = mix(off(int(iLink.x + .5), t), off(int(iLink.y + .5), t), iLink.z); vec3 p = (uHead * vec4(c.xyz, 1.)).xyz + d + corr * exp(-t * iMeta.z / 30.); return vec4(p, c.w); }
#endif
void main() { int k = int(position.x + .5); float t = position.x / float(uK - 1);
#ifdef HEAD
  vec3 corr = vert3(uPos) - (uHead * vec4(tx(uCurve, gl_InstanceID * uK, ${DW}).xyz, 1.)).xyz - mix(off(int(iLink.x + .5), 0.), off(int(iLink.y + .5), 0.), iLink.z); vec4 c = pt(k, corr), a = pt(max(k - 1, 0), corr), b = pt(min(k + 1, uK - 1), corr);
#else
  vec3 R = vert3(uPos), N = normalize(vert3(uNrm)), X = tx(uPos, int(iId.y + .5), ${TW}).xyz - tx(uPos, int(iId.x + .5), ${TW}).xyz; X = normalize(X - N * dot(X, N)); mat3 F = mat3(X, cross(N, X), N);
  #define PT(i) tx(uCurve, gl_InstanceID * uK + (i), ${DW})
  vec4 c = PT(k), a = PT(max(k - 1, 0)), b = PT(min(k + 1, uK - 1)); c.xyz = R + F * (c.xyz * uLift); a.xyz = R + F * (a.xyz * uLift); b.xyz = R + F * (b.xyz * uLift);
#endif
  vec3 T = b.xyz - a.xyz; T = dot(T, T) < 1e-14 ? vec3(0., 1., 0.) : normalize(T); vec4 mv = modelViewMatrix * vec4(c.xyz, 1.); vec3 tv = normalize((modelViewMatrix * vec4(T, 0.)).xyz);
  float w = uWidth * (.8 + .4 * iMeta.y) * mix(1., uTip, smoothstep(.45, 1., t));
#ifdef DEPTHONLY
  vec3 s = normalize(cross(tv, vec3(0., 0., 1.)) + 1e-6); w = max(w, .00038); vCov = 1.;
#else
  vec3 V = normalize(-mv.xyz), s = normalize(cross(tv, V) + 1e-6); float px = uPx * -mv.z, W = max(w, px * 1.05); vCov = w / W; w = W;
#ifdef SOFT
  float gz = 1. - abs(dot(normalize((modelViewMatrix * vec4(N, 0.)).xyz), V)); vCov *= gz * gz * 1.3;
#endif
#endif
  mv.xyz += s * w * .5 * position.y; vP = (modelMatrix * vec4(c.xyz, 1.)).xyz; vT = normalize((modelMatrix * vec4(T, 0.)).xyz); vX = vec4(t, c.w, iMeta.xy); vLen = iMeta.z; gl_Position = projectionMatrix * mv; }`;
const FRAG = `precision highp float; in vec3 vP, vT; in vec4 vX; in float vCov, vLen; uniform vec3 uL[4], uC[4], uCol, uSky, uGround, uCam; uniform float uNoise, uGrey, uShine, uRough, uDens, uOp, uRootDark; uniform sampler2D uDeep; uniform mat4 uDeepM; out vec4 o;
#define PI 3.14159265
#define gl_FragColor o
float h2(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float G(float b, float x) { return exp(-.5 * x * x / (b * b)) / (2.5066 * b); }
float deep(vec3 p) { vec4 q = uDeepM * vec4(p, 1.); vec2 uv = q.xy * .5 + .5; if (uv.x < 0. || uv.y < 0. || uv.x > 1. || uv.y > 1.) return 1.; float s = 0., a = h2(gl_FragCoord.xy) * 6.28; mat2 r = mat2(cos(a), -sin(a), sin(a), cos(a)); for (int i = 0; i < 6; i++) { float k = float(i) + .5; vec2 d = r * vec2(cos(k * 2.4), sin(k * 2.4)) * sqrt(k / 6.) * .0062; float z = textureLod(uDeep, uv + d, 0.).r; s += exp(-max(0., (q.z - z) * .64 - .0012) * uDens); } return s / 6.; }
vec3 fibre(vec3 L, vec3 V, vec3 T, vec3 c, float rough, float back) { float sl = clamp(dot(T, L), -1., 1.), sv = clamp(dot(T, V), -1., 1.), vl = dot(V, L); float cd = max(.05, sqrt(max(0., (1. + sqrt(max(0., 1. - sl * sl)) * sqrt(max(0., 1. - sv * sv)) + sl * sv) * .5))); vec3 Lp = L - sl * T, Vp = V - sv * T; float cp = dot(Lp, Vp) * inversesqrt(dot(Lp, Lp) * dot(Vp, Vp) + 1e-4), ch = sqrt(clamp(.5 + .5 * cp, 0., 1.)); float b = max(.12, rough * rough), al = .035; vec3 S = vec3(0.);
  float f = .0465 + .9535 * pow(1. - sqrt(clamp(.5 + .5 * vl, 0., 1.)), 5.); S += G(b * 1.41 * ch + .02, sl + sv + al * 4. * ch) * .25 * ch * f * uShine * 2.3; // surface shine
  float a = 1. / (1.19 / cd + .36 * cd), h = (1. + a * (.6 - .8 * cp)) * ch; float ft = 1. - (.0465 + .9535 * pow(1. - cd * sqrt(clamp(1. - h * h, 0., 1.)), 5.)); S += G(b * .5 + .04, sl + sv - al) * exp(-3.65 * cp - 3.98) * ft * ft * pow(c, vec3(.5 * sqrt(max(0., 1. - h * h * a * a)) / cd)) * back; // light through the hair
  float f3 = .0465 + .9535 * pow(1. - cd * .5, 5.); S += G(b * 2., sl + sv - al * 4.) * exp(17. * cp - 16.78) * (1. - f3) * (1. - f3) * f3 * pow(c, vec3(.8 / cd)) * 3.4; // inner bounce: the coloured glint
  return S; }
void main() { float t = vX.x, occ = vX.y; vec3 T = normalize(vT), V = normalize(uCam - vP); vec3 c = uCol; float r = vX.z, r2 = vX.w; c *= exp((r - .5) * .75); c = mix(c, c.grb * .9 + c * .1, (r2 - .5) * .12); c = mix(c * uRootDark, c, smoothstep(0., .22, t)); c *= 1. + .25 * smoothstep(.5, 1., t); if (fract(r * 7.31 + r2) < uGrey) c = mix(vec3(.42, .41, .39), vec3(.62, .61, .6), r); c = clamp(c, .002, .95);
  vec3 N = normalize(V - T * dot(V, T)); vec3 sum = vec3(0.); float ro = uRough * (.9 + .25 * r2), dp = deep(vP); float lum = dot(c, vec3(.3, .59, .11)); for (int i = 0; i < 4; i++) { vec3 L = uL[i]; float sh = i == 0 ? dp : mix(.12, 1., occ * occ); float wrap = clamp((dot(N, L) + .55) / 1.55, 0., 1.); vec3 tint = pow(c / max(lum, .01), vec3((1. - sh) * .45)); vec3 ms = pow(c, vec3(.78)) * .62 * wrap * tint * (.25 + .75 * sqrt(max(0., 1. - dot(T, L) * dot(T, L)))) / PI * 1.35; sum += uC[i] * (fibre(L, V, T, c, ro, sh) * sh * mix(.3, 1., smoothstep(0., .3, t)) * mix(.45, 1., occ) + ms * sh); }
  float up = N.y * .5 + .5; vec3 amb = mix(uGround, uSky, up); sum += amb * (pow(c, vec3(.8)) * .62 + .03 * uShine * pow(1. - abs(dot(T, V)), 1.) ) * occ * occ; o = vec4(sum, vCov * uOp * (1. - .0 * t));
  #ifdef SOFT
  o.a *= 1. - t * .6;
  #else
  o.a = clamp(o.a + (h2(gl_FragCoord.xy * .713 + r * 91.7) - .5) * min(1., 2.4 * (1. - o.a) + .1) * uNoise, 0., 1.); if (o.a < .12) discard; // stacked hairs must not all pick the same sub-pixels
  #endif
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;
const DVERT = `precision highp float; uniform sampler2D uPos; in float aV; out float vZ; uniform mat4 uDeepM; void main() { int i = int(aV + .5); vec4 p = modelMatrix * vec4(texelFetch(uPos, ivec2(i % ${TW}, i / ${TW}), 0).xyz, 1.); gl_Position = projectionMatrix * viewMatrix * p; }`;
const lin = h => { const c = new THREE.Color(h); return new THREE.Vector3(c.r, c.g, c.b); };

export class Hair {
  constructor(stage) {
    this.s = stage; const m = stage.m, sf = stage.sf; this.p = { ...HAIR }; this.parts = {}; this.wanted = {}; this.group = new THREE.Group(); stage.head.add(this.group); this.w = new Worker(new URL('./groom.worker.js', import.meta.url), { type: 'module' }); this.calls = new Map(); this.n = 0; this.w.onmessage = ({ data }) => { const f = this.calls.get(data.id); this.calls.delete(data.id); if (data.e) { console.error(data.e); f?.[1](new Error('The hair could not be grown.')); } else f?.[0](data.r); };
    const sk = m.groups[0], ey = m.groups[1], eye = new Uint16Array(ey[2] * 6); for (let i = 0; i < ey[2]; i++) { const [a, b, c, d] = m.vquads.subarray((ey[1] + i) * 4, (ey[1] + i) * 4 + 4); eye.set([a, b, c, a, c, d], i * 6); } const ul = m.region('upper_lip'), ll = m.region('lower_lip'), so = m.region('mouth_sock'), lip = Uint8Array.from(ul, (x, i) => x > 127 || ll[i] > 127 || so[i] > 127 ? 1 : 0);
    this.ready = this.call('init', { base: m.base.slice(), quads: m.vquads.slice(sk[1] * 4, (sk[1] + sk[2]) * 4), eye, ears: m.region('ears').slice(), sock: so.slice(), lip });
    const v = x => ({ value: x }), V = () => new THREE.Vector3(); this.u = { uPos: sf.u.uPos, uNrm: sf.u.uNrm, uHead: v(new THREE.Matrix4()), uPx: v(.001), uL: v([V(), V(), V(), V()]), uC: v([V(), V(), V(), V()]), uSky: v(V()), uGround: v(V()), uCam: v(V()), uDeep: v(null), uDeepM: v(new THREE.Matrix4()), uTime: v(0), uWind: v(0) };
    const Q = stage.mobile ? 512 : 1024; this.deep = new THREE.WebGLRenderTarget(Q, Q, { type: THREE.HalfFloatType, format: THREE.RGBAFormat, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter }); this.u.uDeep.value = this.deep.texture; this.dc = new THREE.OrthographicCamera(-.24, .24, .27, -.27, .5, 4); this.dc.layers.set(2); this.off = new THREE.Matrix4();
    this.zf = 'precision highp float; out vec4 o; uniform float uNear, uFar; void main() { o = vec4(gl_FragCoord.z, 0., 0., 1.); }'; this.dm = new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: { uPos: sf.u.uPos, uDeepM: this.u.uDeepM }, vertexShader: DVERT, fragmentShader: this.zf }); const h = new THREE.Mesh(sf.geo, this.dm); h.layers.set(2); h.frustumCulled = false; stage.head.add(h); this.hd = h;
  }
  call(k, a) { const id = ++this.n; return new Promise((r, j) => { this.calls.set(id, [r, j]); this.w.postMessage({ id, k, a }); }); }
  get busy() { return this.calls.size > 0; }
  /** Change settings; only what depends on them grows again. */
  set(p, map) {
    const old = this.p, q = this.p = { ...old, ...p }; if (map !== undefined) this.map = map; const ch = (...k) => k.some(x => q[x] !== old[x]) || map !== undefined, cap = this.s.mobile ? .45 : 1, first = !this.once; this.once = true; const jobs = [];
    if (first || ch('style', 'length', 'volume', 'curl', 'mess', 'seed')) jobs.push(this.grow('head', { ...q, cap })); if (first || ch('brows', 'browThick', 'browLen')) jobs.push(this.grow('brows', { ...q, map: this.map?.brow })); if (first || ch('lashes', 'lashLen')) jobs.push(this.grow('lashes', q)); if (first || ch('stache', 'beard', 'stacheLen', 'beardLen', 'beardStyle')) jobs.push(this.grow('beard', { ...q, cap, map: this.map?.beard })); if (first) jobs.push(this.grow('fuzz', { cap })); this.paint(); return Promise.all(jobs);
  }
  async grow(k, a) { const t = this.wanted[k] = (this.wanted[k] || 0) + 1; await this.ready; if (this.wanted[k] !== t) return; const d = await this.call(k, a); if (this.wanted[k] !== t) return; this.drop(k); if (d) this.build(k, d); if (k === 'head' || k === 'beard') this.cover(); this.s.dirty = true; this.onGrown?.(k); }
  drop(k) { const p = this.parts[k]; if (!p) return; for (const m of [p.mesh, p.dmesh]) { m?.removeFromParent(); m?.material.dispose(); } p.mesh.geometry.dispose(); p.curve.dispose(); p.gt?.dispose(); delete this.parts[k]; }
  build(k, d) {
    const K = d.K, n = d.n, g = new THREE.InstancedBufferGeometry(), v = new Float32Array(K * 6), ix = []; for (let i = 0; i < K; i++) { v.set([i, -1, 0, i, 1, 0], i * 6); if (i) { const a = i * 2; ix.push(a - 2, a - 1, a, a, a - 1, a + 1); } } g.setAttribute('position', new THREE.BufferAttribute(v, 3)); g.setIndex(ix); const id = new Float32Array(n * 3), uv = new Float32Array(n * 2), me = new Float32Array(n * 3); for (let i = 0; i < n; i++) { id.set(d.roots.subarray(i * 6, i * 6 + 3), i * 3); uv.set(d.roots.subarray(i * 6 + 3, i * 6 + 5), i * 2); me[i * 3] = d.meta[i * 2]; me[i * 3 + 1] = d.meta[i * 2 + 1]; me[i * 3 + 2] = d.len[i]; } const at = (nm, a, s) => g.setAttribute(nm, new THREE.InstancedBufferAttribute(a, s)); at('iId', id, 3); at('iUv', uv, 2); at('iMeta', me, 3); at('iLink', d.link || new Float32Array(n * 3), 3); g.instanceCount = n;
    const ft = (a, w) => { const h = Math.ceil(a.length / 4 / w), o = new Float32Array(w * h * 4); o.set(a); const t = new THREE.DataTexture(o, w, h, THREE.RGBAFormat, THREE.FloatType); t.needsUpdate = true; return t; }, curve = ft(d.curve, DW), P = { k, d, curve, n }; if (d.link) { P.gt = ft(new Float32Array(d.GN * d.KG * 4), 512); this.sim = null; }
    const val = x => ({ value: x }), W = { head: .000132, brows: .000108, lashes: .000074, beard: d.long > 4 ? .000135 : .00012, fuzz: .00004 }[k], u = P.u = { ...this.u, uCurve: val(curve), uGuide: val(P.gt || null), uK: val(K), uKG: val(d.KG || 1), uWidth: val(W), uTip: val({ head: .45, brows: .3, lashes: .16, beard: d.long > 4 ? .5 : .8, fuzz: .5 }[k]), uLift: val(1), uCol: val(new THREE.Vector3()), uGrey: val(0), uShine: val(1), uRough: val({ head: d.kind === 'curls' ? .42 : .34, brows: .5, lashes: .4, beard: .46, fuzz: .5 }[k]), uDens: val(k === 'head' ? (d.kind === 'buzz' ? 260 : 105) : 170), uNoise: val(1), uOp: val(k === 'fuzz' ? .55 : 1), uRootDark: val(k === 'head' ? .72 : .85) }; P.W = W;
    const def = k === 'head' ? { HEAD: 1 } : k === 'fuzz' ? { SOFT: 1 } : {}, mk = (o, fs) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: u, vertexShader: VERT, fragmentShader: fs, side: THREE.DoubleSide, ...o }); const mat = mk({ defines: def, alphaToCoverage: k !== 'fuzz', ...(k !== 'fuzz' && { blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor }), transparent: k === 'fuzz', depthWrite: k !== 'fuzz' }, FRAG); const M = P.mesh = new THREE.Mesh(g, mat); M.frustumCulled = false; M.renderOrder = k === 'fuzz' ? 3 : 1; const shadow = k !== 'fuzz'; if (shadow) { const dm = mk({ defines: { ...def, DEPTHONLY: 1 } }, 'precision highp float; out vec4 o; void main() { o = vec4(1.); }'); M.castShadow = true; M.customDepthMaterial = dm; const q = P.dmesh = new THREE.Mesh(g, mk({ defines: { ...def, DEPTHONLY: 1 } }, this.zf)); q.layers.set(2); q.frustumCulled = false; this.group.add(q); }
    this.parts[k] = P; this.group.add(M); this.paint();
  }
  /** Colour, shine and thickness: no regrowing. */
  paint() { const p = this.p; for (const [k, P] of Object.entries(this.parts)) { const u = P.u; u.uCol.value.copy(lin(k === 'head' ? p.color : k === 'beard' ? p.beardColor : k === 'fuzz' ? '#b79a78' : p.browColor)); if (k === 'lashes') u.uCol.value.multiplyScalar(.35); u.uGrey.value = k === 'head' || k === 'beard' ? p.grey : k === 'brows' ? p.grey * .6 : 0; if (k === 'head' && this.s.skin) this.s.skin.u.uScalp.value.copy(u.uCol.value).multiplyScalar(1.3).addScalar(.012); u.uShine.value = p.shine * (k === 'brows' ? .35 : k === 'lashes' ? .22 : 1); u.uWidth.value = P.W * (k === 'fuzz' ? 1 : p.thick); P.frac = k === 'head' ? Math.min(1, p.density) : 1; } this.s.dirty = true; if (this.s.skin) this.s.skin.lit = true; }
  cover() { const s = this.s, m = s.m, o = new Float32Array(m.nV).fill(1), hd = this.parts.head?.d, h = hd?.occ, sc = hd ? hd.scalp.slice() : new Float32Array(m.nV), b = this.parts.beard?.d.cover; for (let i = 0; i < o.length; i++) o[i] = (h ? h[i] : 1) * (b ? 1 - b[i] * .45 : 1); if (b) for (let i = 0; i < o.length; i++) sc[i] = Math.max(sc[i], b[i] * .8); s.skin?.setOcc(o, sc); }
  /** Guides follow the head's shape, then swing on springs. */
  pose(dt) {
    const s = this.s, P = this.parts.head, G = s.G[1], M = this.u.uHead.value, R = G.R, ly = s.camView ? 0 : -.0645; M.set(R[0], R[1], R[2], G.t[0], R[3], R[4], R[5], G.t[1] + ly, R[6], R[7], R[8], G.t[2], 0, 0, 0, 1); if (!P) return false; const d = P.d, n = d.GN, K = d.KG, T = P.gt.image.data;
    if (this.idN !== s.N || !this.sim || this.sim.d !== d) { this.idN = s.N; const o = new Float32Array(n * K * 3), B = s.m.base, N = s.N; for (let g = 0; g < n; g++) { for (let k = 0; k < K; k++) for (let c = 0; c < 3; c++) { let a = 0, w = 0; for (let j = Math.max(0, k - 1); j <= Math.min(K - 1, k + 1); j++) { const v = d.gv[g * K + j] * 3; a += N[v + c] - B[v + c]; w++; } o[(g * K + k) * 3 + c] = a / w; } } const was = this.sim; this.sim = { d, o, x: was?.d === d ? was.x : new Float32Array(n * K * 3), v: was?.d === d ? was.v : new Float32Array(n * K * 3), fresh: was?.d !== d }; }
    const S = this.sim, { o, x, v } = S, Gd = d.guide, move = this.p.move * (s.camView ? 0 : 1), pos = s.pos, nr = s.nrm, wind = this.p.wind; let live = 0; const E = M.elements, h = Math.min(dt, .033) / 2, tm = this.u.uTime.value += dt;
    for (let g = 0; g < n; g++) { const L = d.gl[g] / 1000; for (let k = 0; k < K; k++) { const i = (g * K + k) * 3, px = Gd[i] / 1000 + o[i], py = Gd[i + 1] / 1000 + o[i + 1], pz = Gd[i + 2] / 1000 + o[i + 2], tx = E[0] * px + E[4] * py + E[8] * pz + E[12], ty = E[1] * px + E[5] * py + E[9] * pz + E[13], tz = E[2] * px + E[6] * py + E[10] * pz + E[14], j = (g * K + k) * 4; let X = tx, Y = ty, Z = tz;
      if (move > 0 && !S.fresh && k > 0) { const l = k / (K - 1) * L, f = (1.5 + .85 / Math.sqrt(Math.max(.004, l))) / (.35 + .65 * move), w2 = (f * 6.283) ** 2, c = 2 * .32 * f * 6.283, wx = wind * l * w2 * .05 * (Math.sin(tm * 1.7 + g * .13 + l * 9) + .6 * Math.sin(tm * 3.1 + g * .31)); X = x[i]; Y = x[i + 1]; Z = x[i + 2]; let a = v[i], b = v[i + 1], e = v[i + 2]; for (let q = 0; q < 2; q++) { a += (w2 * (tx - X) - c * a + wx) * h; b += (w2 * (ty - Y) - c * b) * h; e += (w2 * (tz - Z) - c * e + wx * .5) * h; X += a * h; Y += b * h; Z += e * h; }
        const vv = d.gv[g * K + k] * 3, sx = pos[vv], sy = pos[vv + 1], sz = pos[vv + 2], nx = nr[vv], ny = nr[vv + 1], nz = nr[vv + 2], hh = (X - sx) * nx + (Y - sy) * ny + (Z - sz) * nz, rest = (tx - sx) * nx + (ty - sy) * ny + (tz - sz) * nz, lo = Math.min(rest, .0015 + rest * .45); if (hh < lo) { const q = lo - hh; X += nx * q; Y += ny * q; Z += nz * q; } const D = Math.hypot(X - tx, Y - ty, Z - tz), mx = l * .75; if (D > mx) { const q = mx / D; X = tx + (X - tx) * q; Y = ty + (Y - ty) * q; Z = tz + (Z - tz) * q; } v[i] = a; v[i + 1] = b; v[i + 2] = e; live = Math.max(live, D); }
      x[i] = X; x[i + 1] = Y; x[i + 2] = Z; if (S.fresh || move <= 0) v[i] = v[i + 1] = v[i + 2] = 0; const mx = E[0] * Gd[i] + E[4] * Gd[i + 1] + E[8] * Gd[i + 2], my = E[1] * Gd[i] + E[5] * Gd[i + 1] + E[9] * Gd[i + 2], mz = E[2] * Gd[i] + E[6] * Gd[i + 1] + E[10] * Gd[i + 2]; T[j] = X - (mx / 1000 + E[12]); T[j + 1] = Y - (my / 1000 + E[13]); T[j + 2] = Z - (mz / 1000 + E[14]); } }
    S.fresh = false; P.gt.needsUpdate = true; return live > .0002 || wind > 0;
  }
  /** Lamps, camera and the light-depth picture used for soft self-shadowing. */
  light(changed) {
    const s = this.s, u = this.u, L = [s.key, s.fill, s.rim, s.rim2], P = new THREE.Vector3(); L.forEach((l, i) => { u.uL.value[i].copy(l.getWorldPosition(P)).normalize(); u.uC.value[i].set(l.color.r, l.color.g, l.color.b).multiplyScalar(l.intensity); }); const e = s.scene.environmentIntensity; u.uSky.value.set(1, .97, .93).multiplyScalar(e * 1.15); u.uGround.value.set(.62, .56, .5).multiplyScalar(e * .75); s.cam.getWorldPosition(u.uCam.value);
    const H = s.r.domElement.height, f = 2 * Math.tan(s.cam.fov * Math.PI / 360) / H; u.uPx.value = f; const dist = s.cam.position.distanceTo(s.ctl.target), w0 = .000105 / (f * Math.max(.1, dist)); for (const [k, p] of Object.entries(this.parts)) { if (k === 'fuzz') { p.mesh.visible = s.skin?.p.fuzz > .02 && w0 > .2; continue; } const q = Math.min(1, Math.max(this.s.mobile ? .4 : .8, w0 / .42)) * (p.frac ?? 1); p.mesh.geometry.instanceCount = Math.floor(p.n * q); p.u.uWidth.value = p.W * this.p.thick * Math.min(1.8, 1 / Math.sqrt(q / (p.frac ?? 1))); }
    if (!changed) return; const c = this.dc, r = s.r, au = r.shadowMap.autoUpdate, cc = r.getClearColor(new THREE.Color()), ca = r.getClearAlpha(), t = new THREE.Vector3(0, .19, 0).applyMatrix4(s.head.matrixWorld), sc = s.obj.scale.x; s.key.getWorldPosition(c.position).normalize().multiplyScalar(2).add(t); c.up.set(0, 1, 0); c.lookAt(t); c.near = 2 - .32 * sc; c.far = 2 + .32 * sc; c.left = -.25 * sc; c.right = .25 * sc; c.top = .28 * sc; c.bottom = -.28 * sc; c.updateProjectionMatrix(); c.updateMatrixWorld(); // depth 0..1 over 64 cm; stored and compared in metres
    r.shadowMap.autoUpdate = false; r.setClearColor(0xffffff, 1); r.setRenderTarget(this.deep); r.clear(); r.render(s.scene, c); r.setRenderTarget(null); r.setClearColor(cc, ca); r.shadowMap.autoUpdate = au; u.uDeepM.value.set(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, .5, .5, 0, 0, 0, 1).multiply(c.projectionMatrix).multiply(c.matrixWorldInverse);
  }
  show(on) { this.group.visible = on; this.hd.visible = on; }
}
