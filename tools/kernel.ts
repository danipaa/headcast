// Packed normal-equation kernel. C: n rows of W floats, r: W floats, A/B: first and last+1 nonzero (multiples of 4).
export function reserve(bytes: i32): i32 { const p: i32 = <i32>heap.alloc(<usize>bytes + 16); return (p + 15) & ~15; }
@inline function hsum(v: v128): f32 { return f32x4.extract_lane(v, 0) + f32x4.extract_lane(v, 1) + f32x4.extract_lane(v, 2) + f32x4.extract_lane(v, 3); }
export function syrk(C: usize, n: i32, W: i32, r: usize, A: usize, B: usize, H: usize, g: usize): void {
  for (let i = 0; i < n; i++) {
    const p = C + <usize>(i * W) * 4, a = load<i32>(A + <usize>i * 4), b = load<i32>(B + <usize>i * 4);
    let s = f32x4.splat(0); for (let k = a; k < b; k += 4) s = f32x4.add(s, f32x4.mul(v128.load(p + <usize>k * 4), v128.load(r + <usize>k * 4))); store<f32>(g + <usize>i * 4, hsum(s));
    for (let j = 0; j <= i; j++) {
      const q = C + <usize>(j * W) * 4, a2 = max(a, load<i32>(A + <usize>j * 4)), b2 = min(b, load<i32>(B + <usize>j * 4));
      let h0 = f32x4.splat(0), h1 = f32x4.splat(0), k = a2;
      for (; k + 8 <= b2; k += 8) { const o = <usize>k * 4; h0 = f32x4.add(h0, f32x4.mul(v128.load(p + o), v128.load(q + o))); h1 = f32x4.add(h1, f32x4.mul(v128.load(p + o, 16), v128.load(q + o, 16))); }
      if (k < b2) h0 = f32x4.add(h0, f32x4.mul(v128.load(p + <usize>k * 4), v128.load(q + <usize>k * 4)));
      const h = hsum(f32x4.add(h0, h1)); store<f32>(H + <usize>(i * n + j) * 4, h); store<f32>(H + <usize>(j * n + i) * 4, h);
    }
  }
}
