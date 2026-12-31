"""Named face sliders. Each is the smallest, most natural change of Google's 126 head numbers that moves one measurement and leaves the rest of the face alone.
Natural: judged by how real heads vary (people.bin). Writes public/figure/features.json, used by the website and by the Blender add-on."""
import json, sys, types, numpy as np
sys.path.insert(0, 'addon'); sys.modules.setdefault('bpy', types.ModuleType('bpy'))
import importlib.util as iu
sp = iu.spec_from_file_location('gnm', 'addon/headcast/gnm.py'); g = iu.module_from_spec(sp); sp.loader.exec_module(g); m = g.Head()
B = m.base * 1000; skin = np.zeros(m.nV, bool); skin[np.unique(m.vquads[:m.groups[0][2]])] = True; skin &= m.region('mouth_sock') < 128; mir = m.mirror.astype(int)
def V(x, y, z=None):
    """Front-most skin point at (x, y), or the closest one to (x, y, z)."""
    if z is None: d = np.hypot(B[:, 0] - x, B[:, 1] - y) - B[:, 2] * .02 * (B[:, 2] > 40); d[~skin | (B[:, 2] < 40)] = 1e9
    else: d = np.linalg.norm(B - (x, y, z), axis=1); d[~skin] = 1e9
    return int(d.argmin())
def pair(x, y, z=None): a = V(x, y, z); return a, mir[a]
X, Y, Z = 0, 1, 2
tip = int(np.where(skin & (np.abs(B[:, 0]) < 3) & (B[:, 1] > 240) & (B[:, 1] < 290), B[:, 2], -1e9).argmax()); ear = m.region('ears') > 127; er = np.where(ear & (B[:, 0] > 0))[0]; et, eb, eo = er[B[er, 1].argmax()], er[B[er, 1].argmin()], er[(B[er, 0]).argmax()]
def wide(x, y, z=None): a, b = pair(x, y, z); s = np.sign(B[a, 0]); return [(a, X, s), (b, X, -s)]
def both(p, ax, w=1.): return [(p[0], ax, w / 2), (p[1], ax, w / 2)]
one = lambda v, ax, w=1.: [(v, ax, w)]
F = {
 'Face': {'Face width': (wide(66, 278, 50), 60), 'Face length': (one(V(0, 345), Y) + one(V(0, 203), Y, -1), 120), 'Forehead height': (one(V(0, 372), Y) + one(V(0, 322), Y, -1), 50), 'Cheekbones': (both(pair(50, 283), Z) + [(a, x, w * .5) for a, x, w in wide(58, 281)], 24), 'Cheek fullness': (both(pair(44, 246), Z) + [(a, x, w * .5) for a, x, w in wide(52, 246)], 26)},
 'Jaw': {'Jaw width': (wide(60, 232, 50), 34), 'Chin length': (one(V(0, 219), Y) + one(V(0, 200), Y, -1), 26), 'Chin width': (wide(17, 205), 22), 'Chin forward': (one(V(0, 206), Z) + one(V(0, 236), Z, -1), 24)},
 'Eyes': {'Eye size': (both(pair(31, 309), Y) + both(pair(31, 295), Y, -1), 17), 'Eye spacing': (wide(15.5, 301), 26), 'Eye tilt': (both(pair(47, 303), Y) + both(pair(16, 301), Y, -1), 20), 'Eye depth': (both(pair(31, 309), Z, -1) + both(pair(31, 324), Z), 22)},
 'Brow': {'Brow height': (both(pair(30, 321), Y) + both(pair(31, 303), Y, -1), 22), 'Brow ridge': (both(pair(18, 320), Z) + both(pair(18, 341), Z, -1), 26)},
 'Nose': {'Nose width': (wide(17, 262), 20), 'Nose length': (one(V(0, 303), Y) + one(V(0, 257), Y, -1), 30), 'Nose size': (one(tip, Z) + both(pair(27, 262), Z, -1), 28), 'Nose bridge': (one(V(0, 297), Z) + both(pair(15, 297), Z, -1), 20), 'Bridge width': (wide(8, 292), 18), 'Nose tip up': (one(tip, Y) + one(V(0, 285), Y, -1), 20)},
 'Mouth': {'Mouth width': (wide(25, 231), 20), 'Upper lip': (one(V(0, 240), Y) + one(V(0, 233.5), Y, -1) + one(V(0, 236.5), Z, .5), 15), 'Lower lip': (one(V(0, 229), Y) + one(V(0, 222), Y, -1) + one(V(0, 226), Z, .5), 15), 'Lip gap to nose': (one(V(0, 256), Y) + one(V(0, 241), Y, -1), 20)},
 'Ears and neck': {'Ear size': ([(et, Y, .5), (mir[et], Y, .5), (eb, Y, -.5), (mir[eb], Y, -.5)], 40), 'Ears out': ([(eo, X, 1.), (mir[eo], X, -1.)], 30), 'Neck width': (wide(55, 170, 0), 60)}}
D = (m.iD * 1000).astype(float); P = m.people.P; C = np.linalg.inv(P + 1e-6 * np.eye(len(P))); use = np.where(skin)[0]; sub = use[::3]; J = D[:, sub].transpose(1, 2, 0) # vertex, axis, number
out = {}
for grp, fs in F.items():
    for n, (meas, R) in fs.items():
        q = np.zeros(m.nI)
        for v, ax, w in meas: q += w * D[:, v, ax]
        at = B[[v for v, _, _ in meas]]; d = np.min(np.linalg.norm(B[sub][:, None] - at[None], axis=2), 1); w = np.clip((d - R * .55) / (R * .9), 0, 1) ** 1.5; A = np.einsum('vai,v,vaj->ij', J, w, J) / len(sub)
        M = P / m.nI + A * 6; x = np.linalg.solve(M, q); x /= q @ x; sd = float(np.sqrt(q @ C @ q)); mv = np.linalg.norm(np.tensordot(x, D, 1), axis=1); near = np.min(np.linalg.norm(B[:, None] - at[None], axis=2), 1) < R
        out[n] = dict(group=grp, sd=round(sd, 3), d=[round(float(v), 4) for v in x], q=[round(float(v), 4) for v in q]); print(f'{n:18s} sd {sd:5.2f} mm   largest move {mv[skin].max():.2f}   far away {np.percentile(mv[skin & ~near], 95):.2f} per mm')
json.dump(out, open('public/figure/features.json', 'w'), separators=(',', ':'))
