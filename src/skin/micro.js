// Pore-level relief as one small repeating tile, laid over the head in its own millimetres. It gives every device the broken-up sheen of real skin,
// whatever size the painted maps are. R, G: slope of the skin cells and fine lines. B, A: slope of the pores. Second picture: R cell pits, G pore pits, B oil, A tint.
import * as THREE from 'three';
export const TILE = 18; // mm
const SRC = `precision highp float; precision highp int; in vec2 vT; uniform int uMode; uniform sampler2D tH; layout(location = 0) out vec4 oA; layout(location = 1) out vec4 oB;
uvec3 pcg(uvec3 v) { v = v * 1664525u + 1013904223u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; v ^= v >> 16u; v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y; return v; }
vec3 h(ivec2 p, int n, int s) { p = ((p % n) + n) % n; return vec3(pcg(uvec3(p, s))) * (1. / 4294967295.); }
float vn(vec2 u, int n, int s) { vec2 p = u * float(n), i = floor(p), f = p - i; f = f * f * f * (f * (f * 6. - 15.) + 10.); ivec2 q = ivec2(i); return mix(mix(h(q, n, s).x, h(q + ivec2(1, 0), n, s).x, f.x), mix(h(q + ivec2(0, 1), n, s).x, h(q + ivec2(1, 1), n, s).x, f.x), f.y) * 2. - 1.; }
vec3 cell(vec2 u, int n, int s, out vec3 id, out vec2 dv) { vec2 p = u * float(n), i = floor(p), f = p - i; float a = 9., b = 9.; for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) { ivec2 o = ivec2(x, y); vec3 r = h(ivec2(i) + o, n, s); vec2 d = vec2(o) + .1 + .8 * r.xy - f; float l = dot(d, d); if (l < a) { b = a; a = l; id = r; dv = d; } else b = min(b, l); } return vec3(sqrt(a), sqrt(b), 0.); }
void main() { vec2 u = vT;
  if (uMode == 0) { vec2 w = vec2(vn(u, 9, 1), vn(u, 9, 2)) * .016 + vec2(vn(u, 26, 3), vn(u, 26, 4)) * .005; vec3 id; vec2 dv;
    vec3 c = cell(u + w, 34, 11, id, dv); float g = c.y - c.x, big = 1. - exp(-g * 5.5); float lift = .75 + .5 * id.z; // polygon islands with V grooves
    vec3 c2 = cell(u + w * 1.4, 78, 12, id, dv); float g2 = c2.y - c2.x, small = 1. - exp(-g2 * 5.);
    float line = 1. - abs(vn(u + w * 2. + vec2(u.y, 0.), 21, 7)); line = pow(line, 9.) * smoothstep(-.3, .6, vn(u, 5, 8)); // longer fine lines run across the islands
    float H = big * .034 * lift + small * .013 - line * .02 + vn(u, 60, 9) * .006 + vn(u, 140, 10) * .003;
    vec3 pi; vec2 pd; cell(u + w * .8, 15, 21, pi, pd); float r = mix(.12, .27, pi.x * pi.x) , q = length(pd * mat2(cos(pi.y * 6.), sin(pi.y * 6.), -sin(pi.y * 6.), cos(pi.y * 6.)) * vec2(1., 1.45)) / r; float pit = exp(-q * q * 1.5) - .16 * exp(-pow(q - 1.55, 2.) * 5.); pit *= step(.12, pi.z);
    vec3 p2; vec2 d2; cell(u + w, 27, 22, p2, d2); float q2 = length(d2) / mix(.1, .2, p2.x); pit += .45 * exp(-q2 * q2 * 1.6) * step(.45, p2.z);
    oA = vec4(H, pit, big * .7 + small * .3, vn(u, 11, 31) * .5 + vn(u, 40, 32) * .3 + vn(u, 90, 33) * .2); oB = vec4(0.); return; }
  vec2 e = 1. / vec2(textureSize(tH, 0)); float mm = ${TILE}. * e.x * 2.; vec4 l = texture(tH, u - vec2(e.x, 0.)), r = texture(tH, u + vec2(e.x, 0.)), d = texture(tH, u - vec2(0., e.y)), t = texture(tH, u + vec2(0., e.y)), c = texture(tH, u);
  vec2 a = vec2(r.x - l.x, t.x - d.x) / mm, b = vec2(r.y - l.y, t.y - d.y) * .1 / mm; oA = vec4(clamp(vec4(a, b) * .5, -.5, .5) + .5); oB = vec4(1. - c.z, clamp(c.y, 0., 1.), .5 + .5 * c.w, clamp(.5 + c.w * .5 + (c.z - .6) * .3, 0., 1.)); }`;
let made;
export function micro(r, S = 1024) {
  if (made) return made; const rt = (type, mip) => new THREE.WebGLRenderTarget(S, S, { count: 2, type, format: THREE.RGBAFormat, depthBuffer: false, wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: mip ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: mip, anisotropy: mip ? 4 : 1 }), a = rt(THREE.HalfFloatType, false), b = rt(THREE.UnsignedByteType, true);
  const u = { uMode: { value: 0 }, tH: { value: null } }, m = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: u, depthTest: false, depthWrite: false, vertexShader: 'out vec2 vT; void main() { vT = uv; gl_Position = vec4(position.xy, 0., 1.); }', fragmentShader: SRC })), s = new THREE.Scene(), c = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1); m.frustumCulled = false; s.add(m);
  const o = r.getRenderTarget(), tm = r.toneMapping, sm = r.shadowMap.autoUpdate; r.toneMapping = THREE.NoToneMapping; r.shadowMap.autoUpdate = false; r.setRenderTarget(a); r.render(s, c); u.uMode.value = 1; u.tH.value = a.textures[0]; r.setRenderTarget(b); r.render(s, c); r.setRenderTarget(o); r.toneMapping = tm; r.shadowMap.autoUpdate = sm; a.dispose(); return (made = b);
}
/** p: rest position in mm, n: rest normal. Fills slope (in head space) and pits for the cells and pores. */
export const MICRO = `uniform sampler2D uM1, uM2; void microSkin(vec3 p, vec3 n, float cells, float pores, out vec3 g, out vec3 pit) { vec3 w = abs(n); w = pow(w, vec3(5.)); w /= w.x + w.y + w.z; p /= ${TILE}.; vec4 a = texture2D(uM1, p.zy), b = texture2D(uM1, p.xz + .37), c = texture2D(uM1, p.xy + .71); a = (a - .50196) * 2.; b = (b - .50196) * 2.; c = (c - .50196) * 2.; vec2 sa = a.xy * cells + a.zw * pores, sb = b.xy * cells + b.zw * pores, sc = c.xy * cells + c.zw * pores; g = w.x * vec3(0., sa.y, sa.x) + w.y * vec3(sb.x, 0., sb.y) + w.z * vec3(sc.x, sc.y, 0.); vec4 t = texture2D(uM2, p.zy) * w.x + texture2D(uM2, p.xz + .37) * w.y + texture2D(uM2, p.xy + .71) * w.z; pit = t.rgb; }`;
