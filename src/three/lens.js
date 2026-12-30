// The lens over the 3D view. At rest it does nothing at all: the view is drawn straight to the page, perfectly sharp.
// While something changes it copies the finished picture and adds what a real lens does: focus lost and found, a front of
// liquid glass between two surfaces, and a round glass that shows the other surface underneath.
import * as THREE from 'three';
const FS = `precision highp float; uniform sampler2D tA, tB; uniform vec2 uRes; uniform float uD, uT, uP, uMix, uFocus, uSide; uniform vec4 uLens; uniform vec3 uHot; out vec4 o;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
vec3 one(float s, vec2 q, float l) { vec2 u = clamp(q / uRes, vec2(.0005), vec2(.9995)); return s < .5 ? textureLod(tA, u, l).rgb : textureLod(tB, u, l).rgb; }
// colour fringing: red bends least, blue most
vec3 glass(float s, vec2 q, vec2 d, float l) { return vec3(one(s, q - d, l).r, one(s, q, l).g, one(s, q + d, l).b); }
void main() { vec2 px = gl_FragCoord.xy, q = px; float side = uMix > .5 ? 0. : uSide, edge = 0., shine = 0., rnd = hash(px + uT); vec2 fr = vec2(0.);
  if (uMix > .5) { // the front rises like water: what is under it is already the new surface
    float x = px.x / uRes.y, calm = sin(uP * 3.1416), w = (sin(x * 4.6 + uT * 2.1) * .5 + sin(x * 10.7 - uT * 3.1) * .2 + (noise(vec2(x * 3.6, uT * 1.2)) - .5) * 1.2) * .075 * calm, y = mix(-.16, 1.16, uP) + w, sd = y - px.y / uRes.y; side = step(0., sd + (rnd - .5) * .012 * calm);
    float W = .046 * calm + .001, k = sd / W; edge = step(abs(k), 1.); shine = calm * (exp(-pow((k - .62) * 5., 2.)) * .30 + exp(-pow((k + .8) * 9., 2.)) * .16 + exp(-pow((abs(k) - 1.) * W * uRes.y / (1.1 * uD), 2.)) * .5 + exp(-max(0., abs(k) - 1.) * 2.2) * .05); q.y += edge * k * k * k * W * uRes.y * .62; q.x += edge * (1. - k * k) * (noise(px / uRes.y * 11. + uT) - .5) * W * uRes.y * .7; fr = vec2(0., edge * k * k * 2.6 * uD); }
  vec3 c; float foc = uFocus * uFocus;
  if (foc > .0004) { float R = foc * uRes.y * .042, l = log2(max(1., R / 3.2)); vec3 s = vec3(0.), n = vec3(0.); float a0 = rnd * 6.283; for (int i = 0; i < 16; i++) { float k = (float(i) + .5) / 16., a = float(i) * 2.39996 + a0; vec3 w = vec3(1. - k * .55, 1., .45 + k * .55); s += one(side, q + vec2(cos(a), sin(a)) * sqrt(k) * R, l) * w; n += w; } c = s / n; }
  else c = edge > .004 ? glass(side, q, fr, 0.) : textureLod(tA, px / uRes, 0.).rgb;
  if (foc <= .0004 && edge <= .004 && side > .5) c = textureLod(tB, px / uRes, 0.).rgb;
  c += mix(uHot, vec3(1.), .25) * shine;
  if (uLens.w > .002) { vec2 v = px - uLens.xy; float R = uLens.z * uLens.w, d = length(v) / max(R, 1.); if (d < 1.12) { vec2 n = v / max(length(v), 1.); float rim = smoothstep(.72, 1., d), inn = smoothstep(1., 1. - 1.6 * uD / R * 1.5, d);
      vec2 g = uLens.xy + v * mix(.88, 1., d * d) - n * pow(rim, 4.) * R * .1; vec3 b = glass(1. - uSide, g, n * rim * rim * 1.8 * uD, 0.); b *= 1. - .28 * smoothstep(.8, 1., d); b += uHot * pow(rim, 5.) * .16 + vec3(.9, 1., .98) * pow(rim, 9.) * .3 * smoothstep(-.2, .9, n.y - n.x * .4);
      c = mix(c * (1. - .5 * (1. - smoothstep(1., 1.12, d)) * uLens.w), b, inn); c += mix(uHot, vec3(1.), .6) * (1. - smoothstep(0., 1.4 * uD, abs(length(v) - R))) * .75; } }
  o = vec4(c, 1.); }`;
export class Lens {
  constructor(stage) {
    this.s = stage; const v = x => ({ value: x }); this.u = { tA: v(null), tB: v(null), uRes: v(new THREE.Vector2(1, 1)), uD: v(1), uT: v(0), uP: v(0), uMix: v(0), uFocus: v(0), uSide: v(0), uLens: v(new THREE.Vector4()), uHot: v(new THREE.Vector3(.31, .94, .78)) };
    this.q = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: this.u, depthTest: false, depthWrite: false, toneMapped: false, vertexShader: 'void main() { gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: FS })); this.q.frustumCulled = false; this.sc = new THREE.Scene(); this.sc.add(this.q); this.cam = new THREE.Camera();
    this.f = 0; this.fTo = 0; this.kick = 0; this.mix = null; this.x = { on: false, k: 0, v: 0, r: 0, p: [0, 0], to: [0, 0] };
  }
  tex(k) { const d = this.s.r.domElement, t = this[k]; if (t && t.image.width === d.width && t.image.height === d.height) return t; t?.dispose(); const n = new THREE.FramebufferTexture(d.width, d.height); n.minFilter = THREE.LinearMipmapLinearFilter; n.magFilter = THREE.LinearFilter; n.generateMipmaps = true; return (this[k] = n); }
  /** Lose focus for a moment and find it again. */
  pull(a = 1) { if (!this.s.reduced) this.kick = Math.max(this.kick, a); }
  /** Change surface behind a front of glass. */
  wave(from, to, ms = 1250) { this.mix = { from, to, ms: this.s.reduced ? 1 : ms, t: 0 }; }
  step(dt) {
    this.kick = Math.max(0, this.kick - dt * 1.7); const a = this.kick, goal = Math.max(this.fTo, a > 0 ? Math.sin(Math.min(1, a) * 3.1416) * .8 + .12 * Math.max(0, Math.sin(a * 9.4)) : 0); this.f += (goal - this.f) * (1 - Math.exp(-dt * 14)); if (this.f < .02 && !goal) this.f = 0;
    if (this.mix && !this.mix.wait) { this.mix.t += dt * 1000; if (this.mix.t >= this.mix.ms) { this.mix = null; } }
    const x = this.x, to = x.on ? 1 : 0; x.v += ((to - x.k) * 170 - x.v * 17) * Math.min(dt, .033); x.k += x.v * Math.min(dt, .033); if (!x.on && x.k < .012) { x.k = 0; x.v = 0; } const e = 1 - Math.exp(-dt * (x.free ? 5 : 16)); x.p[0] += (x.to[0] - x.p[0]) * e; x.p[1] += (x.to[1] - x.p[1]) * e;
  }
  get busy() { return this.f > 0 || this.mix || this.x.k > 0; }
  copy(k) { const t = this.tex(k), r = this.s.r; r.copyFramebufferToTexture(t); if (this.f > 0) { const g = r.getContext(); r.state.bindTexture(g.TEXTURE_2D, r.properties.get(t).__webglTexture); g.generateMipmap(g.TEXTURE_2D); r.state.unbindTexture(); } return t; }
  /** Compose the copies back onto the page. */
  draw(t) { const { u } = this, r = this.s.r, D = r.getPixelRatio(), x = this.x; r.getDrawingBufferSize(u.uRes.value); u.uD.value = D; u.uT.value = t % 1000; const m = this.mix, k = m ? Math.min(1, m.t / m.ms) : 0; u.uMix.value = m ? 1 : 0; u.uP.value = k * k * (3 - 2 * k); u.uFocus.value = this.f; u.tA.value = this.A; u.tB.value = this.B || this.A; u.uLens.value.set(x.p[0] * D, u.uRes.value.y - x.p[1] * D, x.r * D, x.k); const ac = r.autoClear, au = r.shadowMap.autoUpdate; r.autoClear = false; r.shadowMap.autoUpdate = false; r.render(this.sc, this.cam); r.autoClear = ac; r.shadowMap.autoUpdate = au; }
}
