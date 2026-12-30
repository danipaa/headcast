"""Distance field round neck, shoulders and chest, so long hair rests on the body. Head template millimetres, 10 mm cells, signed, clipped to +-60 mm (half millimetres)."""
import sys, numpy as np
from scipy.spatial import cKDTree
npz, head, out = sys.argv[1:4]
d = np.load(npz, allow_pickle=True); h = np.load(head); T = d['template_vertex_positions']; g = [str(x) for x in d['vertex_group_names']]
H = h['template_vertex_positions']; gi = np.where(np.asarray(d['vertex_groups']).reshape(len(g), -1)[g.index('head')] > .5)[0]
off = T[gi].mean(0) - H.mean(0); V = (T - off) * 1000; Q = d['quads']; fn = np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]]); c = V[Q].mean(1); fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-9
k = (c[:, 1] < 230) & (c[:, 1] > -420) & (np.abs(c[:, 0]) < 330); c, fn = c[k], fn[k]
o, n = np.array([-300, -340, -200]), np.array([61, 56, 41]); G = np.stack(np.meshgrid(*[np.arange(m) * 10 + a for a, m in zip(o, n)], indexing='ij'), -1).reshape(-1, 3)
dist, i = cKDTree(c).query(G, k=4); s = (np.einsum('nkc,nkc->nk', G[:, None] - c[i], fn[i]) / (dist + 1)).mean(1); sd = np.where(s < 0, -1, 1) * dist[:, 0]
a = np.clip(np.round(sd * 2), -120, 120).astype('i1').reshape(*n).transpose(2, 1, 0); a.tofile(out); print('offset', off, a.shape, a.size, 'inside', (a < 0).mean())
for y in (170, 120, 80, 40, 0): j = (y + 340) // 10; print(y, 'half width', [int(x * 10 - 300) for x in np.where((a[20, j] < 0))[0][[0, -1]]] if (a[20, j] < 0).any() else None)
