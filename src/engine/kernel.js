// SIMD normal-equation kernel (source: tools/kernel.ts, built with AssemblyScript).
const B = 'AGFzbQEAAAABFANgAABgCH9/f39/f39/AGABfwF/AwQDAAECBQMBAAAGBgF/AUEACwcbAwdyZXNlcnZlAAIEc3lyawABBm1lbW9yeQIACAEACvkEAwcAQYwIJAAL6gMDCn8CewF9A0AgASALSgRAIAAgAiALbEECdGohDSALQQJ0IgggBGooAgAhCiAFIAhqKAIAIQ79DAAAAAAAAAAAAAAAAAAAAAAhEiAKIQgDQCAIIA5IBEAgEiAIQQJ0IgkgDWr9AAQAIAMgCWr9AAQA/eYB/eQBIRIgCEEEaiEIDAELCyAHIAtBAnRqIBL9HwAgEv0fAZIgEv0fApIgEv0fA5I4AgBBACEMA0AgCyAMTgRAIAAgAiAMbEECdGohDyAMQQJ0IgggBGooAgAhCSAOIAUgCGooAgAiCCAIIA5KGyEQ/QwAAAAAAAAAAAAAAAAAAAAAIRL9DAAAAAAAAAAAAAAAAAAAAAAhEyAKIAkgCSAKSBshCANAIAhBCGoiCSAQTARAIBIgCEECdCIIIA1qIhH9AAQAIAggD2oiCP0ABAD95gH95AEhEiATIBH9AAQQIAj9AAQQ/eYB/eQBIRMgCSEIDAELCyAGIAEgC2wgDGpBAnRqIAggEEgEeyASIAhBAnQiCCANav0ABAAgCCAPav0ABAD95gH95AEFIBILIBP95AEiEv0fACAS/R8BkiAS/R8CkiAS/R8DkiIUOAIAIAYgASAMbCALakECdGogFDgCACAMQQFqIQwMAQsLIAtBAWohCwwBCwsLggEBBH8gAEEQaiIBQfz///8DSwRAAAsjAEEEaiIAIAFBE2pBcHFBBGsiAWoiAj8AIgNBEHRBD2pBcHEiBEsEQCADIAIgBGtB//8DakGAgHxxQRB2IgQgAyAEShtAAEEASARAIARAAEEASARAAAsLCyMAIAIkACABNgIAIABBD2pBcHEL';
let X = null; try { X = new WebAssembly.Instance(new WebAssembly.Module(Uint8Array.from(atob(B), c => c.charCodeAt(0)))).exports; } catch { /* no SIMD: the solver uses its plain loop */ }
const pool = new Map();
const slot = (k, n) => { let s = pool.get(k); if (!s || s.n < n) { s = { p: X.reserve(n * 4), n }; pool.set(k, s); } return s.p; };
/** Reusable float buffer for the jacobian, inside wasm memory when it can be. */
export function jac(n, W) { if (X) { slot('r', W); slot('A', n); slot('B', n); slot('H', n * n); slot('g', n); } const p = X && slot('C', n * W), a = X ? new Float32Array(X.memory.buffer, p, n * W) : new Float32Array(n * W); a.fill(0); return a; }
export function syrk(C, n, W, r) {
  if (!X || C.buffer !== X.memory.buffer) return null;
  const pr = slot('r', W), pA = slot('A', n), pB = slot('B', n), pH = slot('H', n * n), pg = slot('g', n), M = X.memory.buffer; if (C.buffer !== M) return null;
  new Float32Array(M, pr, W).set(r); const A = new Int32Array(M, pA, n), E = new Int32Array(M, pB, n);
  for (let i = 0; i < n; i++) { const p = i * W; let a = 0, b = W; while (a < W && !C[p + a]) a++; while (b > a && !C[p + b - 1]) b--; A[i] = a & ~3; E[i] = Math.min(W, (b + 3) & ~3); }
  X.syrk(C.byteOffset, n, W, pr, pA, pB, pH, pg); return { H: Float64Array.from(new Float32Array(M, pH, n * n)), g: Float64Array.from(new Float32Array(M, pg, n)) };
}
