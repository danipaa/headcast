// The lens over the 3D view, kept cheap on purpose. At rest it does nothing at all.
// Changing surface: the old picture is kept once, then drawn over the new one behind a rising front of liquid glass.
// The round glass shows the other surface through a stencil, so no picture is ever copied or blurred for it.
import * as THREE from 'three';
const NOISE = `float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }`;
const WAVE = `precision highp float; uniform sampler2D tA; uniform vec2 uRes; uniform float uD, uT, uP; uniform vec3 uHot; out vec4 o; ${NOISE}
void main() { vec2 px = gl_FragCoord.xy; float x = px.x / uRes.y, calm = sin(uP * 3.1416), w = (sin(x * 4.6 + uT * 2.1) * .5 + sin(x * 10.7 - uT * 3.1) * .2 + (noise(vec2(x * 3.6, uT * 1.2)) - .5) * 1.2) * .075 * calm, y = mix(-.16, 1.16, uP) + w, sd = px.y / uRes.y - y;
  float W = .06 * calm + .001, k = sd / W, a = smoothstep(-.06, .06, k); vec2 q = px; float e = exp(-max(k, 0.) * 1.6); q.y += e * W * uRes.y * .9; q.x += e * (noise(px / uRes.y * 11. + uT) - .5) * W * uRes.y * .8;
  vec3 c = textureLod(tA, clamp(q / uRes, vec2(.0005), vec2(.9995)), 0.).rgb; float shine = calm * (exp(-pow(k * 5., 2.)) * .34 + exp(-pow((k - .9) * 3., 2.)) * .1); o = vec4(c * a + mix(uHot, vec3(1.), .3) * shine, a); }`;
const RIM = `precision highp float; uniform vec4 uLens; uniform float uD; uniform vec3 uHot; out vec4 o; void main() { vec2 v = gl_FragCoord.xy - uLens.xy; float R = max(uLens.z * uLens.w, 1.), l = length(v), d = l / R; if (d > 1.14) discard; vec2 n = v / max(l, 1.); float rim = smoothstep(.7, 1., d), ins = 1. - smoothstep(R - .8 * uD, R + .8 * uD, l), out1 = (1. - ins) * (1. - smoothstep(1., 1.14, d)) * .5;
  vec3 c = ins * (uHot * pow(rim, 5.) * .2 + vec3(.9, 1., .98) * pow(rim, 9.) * .35 * smoothstep(-.2, .9, n.y - n.x * .4)) + mix(uHot, vec3(1.), .6) * (1. - smoothstep(0., 1.4 * uD, abs(l - R))) * .75; o = vec4(c, ins * .3 * smoothstep(.8, 1., d) + out1); }`;
const MASK = 'precision highp float; uniform vec4 uLens; out vec4 o; void main() { if (length(gl_FragCoord.xy - uLens.xy) > uLens.z * uLens.w) discard; o = vec4(0.); }';
const ADD = 'precision highp float; uniform sampler2D tA; uniform float uP; out vec4 o; void main() { o = vec4(texelFetch(tA, ivec2(gl_FragCoord.xy), 0).rgb, uP); }';
export class Lens {
  constructor(stage) {
    this.s = stage; const v = x => ({ value: x }); this.u = { tA: v(null), uRes: v(new THREE.Vector2(1, 1)), uD: v(1), uT: v(0), uP: v(0), uLens: v(new THREE.Vector4()), uHot: v(new THREE.Vector3(.31, .94, .78)) };
    const mk = (f, x = {}) => new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: this.u, depthTest: false, depthWrite: false, toneMapped: false, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, vertexShader: 'void main() { gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: f, ...x });
    this.mWave = mk(WAVE); this.mRim = mk(RIM); this.mMask = mk(MASK, { colorWrite: false, stencilWrite: true, stencilRef: 1, stencilFunc: THREE.AlwaysStencilFunc, stencilZPass: THREE.ReplaceStencilOp });
    this.q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.mWave); this.q.frustumCulled = false; this.sc = new THREE.Scene(); this.sc.add(this.q); this.cam = new THREE.Camera(); this.mix = null; this.x = { on: false, k: 0, v: 0, r: 0, p: [0, 0], to: [0, 0] };
  }
  /** Change surface behind a front of glass. */
  wave(from, to, ms = 900) { this.mix = { from, to, ms: this.s.reduced ? 1 : ms, t: 0 }; }
  step(dt) {
    if (this.mix && !this.mix.wait && this.mix.shot) { this.mix.t += Math.min(dt, .05) * 1000; if (this.mix.t >= this.mix.ms) this.mix = null; }
    const x = this.x, to = x.on ? 1 : 0; for (let i = 0; i < 2; i++) { const h = Math.min(dt, .04) / 2; x.v += ((to - x.k) * 190 - x.v * 19) * h; x.k += x.v * h; } if (!x.on && x.k < .012) { x.k = 0; x.v = 0; } const e = 1 - Math.exp(-dt * 22); x.p[0] += (x.to[0] - x.p[0]) * e; x.p[1] += (x.to[1] - x.p[1]) * e;
  }
  get busy() { return !!this.mix || this.x.k > 0; }
  /** Keep the picture that is on the canvas now. */
  keep() { const r = this.s.r, d = r.domElement; r.setRenderTarget(null); /* the skin painter may have left its own target bound */ let t = this.A; if (!t || t.image.width !== d.width || t.image.height !== d.height) { t?.dispose(); t = this.A = new THREE.FramebufferTexture(d.width, d.height); t.minFilter = t.magFilter = THREE.LinearFilter; t.generateMipmaps = false; } r.copyFramebufferToTexture(t); this.u.tA.value = t; }
  /** Add the picture on the canvas to the running average and show that average: noise and jagged edges melt away while nothing moves. */
  blend(n) { const r = this.s.r, { width: w, height: h } = r.domElement; let R = this.sum; if (!R || R.width !== w || R.height !== h) { R?.dispose(); R = this.sum = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, depthBuffer: false }); this.mAdd ||= new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: this.u, depthTest: false, depthWrite: false, toneMapped: false, transparent: true, blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor, vertexShader: this.mWave.vertexShader, fragmentShader: ADD }); }
    this.keep(); this.u.uP.value = 1 / n; r.setRenderTarget(R); this.over(this.mAdd); r.setRenderTarget(null); this.show(); }
  show() { this.u.tA.value = this.sum.texture; this.u.uP.value = 1; this.over(this.mAdd); }
  over(m) { const r = this.s.r, ac = r.autoClear, au = r.shadowMap.autoUpdate; this.q.material = m; r.autoClear = false; r.shadowMap.autoUpdate = false; r.render(this.sc, this.cam); r.autoClear = ac; r.shadowMap.autoUpdate = au; }
  uni(t) { const { u, x } = this, r = this.s.r, D = r.getPixelRatio(); r.getDrawingBufferSize(u.uRes.value); u.uD.value = D; u.uT.value = t % 1000; u.uLens.value.set(x.p[0] * D, u.uRes.value.y - x.p[1] * D, x.r * D, Math.max(0, x.k)); }
  front(t) { this.uni(t); const m = this.mix, k = Math.min(1, m.t / m.ms); this.u.uP.value = k * k * (3 - 2 * k); this.over(this.mWave); }
  /** Everything drawn by f lands only inside the round glass. */
  glass(t, box, f) { this.uni(t); const r = this.s.r, S = r.state.buffers.stencil; r.setScissorTest(true); r.setScissor(...box); this.over(this.mMask); r.clearDepth(); const ac = r.autoClear; r.autoClear = false; S.setTest(true); S.setMask(0); S.setFunc(THREE.EqualStencilFunc, 1, 255); S.setOp(THREE.KeepStencilOp, THREE.KeepStencilOp, THREE.KeepStencilOp); S.setLocked(true); f(); S.setLocked(false); S.setMask(255); S.setTest(false); r.autoClear = ac; r.setScissorTest(false); this.over(this.mRim); }
}
