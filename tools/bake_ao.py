"""Bake per-vertex ambient occlusion of the GNM template (cosine weighted, short range) into public/head_ao.bin."""
import json, os, bpy, numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector
R = os.path.join(os.path.dirname(__file__), '..', 'public', 'data'); j = json.load(open(f'{R}/head.json')); b = open(f'{R}/head.bin', 'rb').read(); T = {'f4': '<f4', 'u2': '<u2', 'u1': 'u1'}
A = lambda k: np.frombuffer(b, T[j['arrays'][k]['t']], j['arrays'][k]['n'], j['arrays'][k]['o']).reshape(j['arrays'][k]['s'])
P = A('base') * 1000.; Q = A('vquads').astype(int); g = {n: (s, c) for n, s, c in j['groups']}; keep = np.concatenate([np.arange(g[n][0], g[n][0] + g[n][1]) for n in ('skin', 'eye')]); q = Q[keep]
t = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]); n = np.zeros_like(P); f = np.cross(P[t[:, 1]] - P[t[:, 0]], P[t[:, 2]] - P[t[:, 0]]); [np.add.at(n, t[:, k], f) for k in range(3)]; n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
bvh = BVHTree.FromPolygons([tuple(x) for x in P], [tuple(x) for x in q], all_triangles=False); K = 144; i = np.arange(K) + .5; r = np.sqrt(i / K); th = np.pi * (1 + 5 ** .5) * i; d = np.stack([r * np.cos(th), r * np.sin(th), np.sqrt(1 - i / K)], 1); D = 70.
ao = np.ones(len(P)); used = np.unique(q)
for v in used:
    N = n[v]; a = np.array([0, 1, 0]) if abs(N[1]) < .9 else np.array([1, 0, 0]); X = np.cross(a, N); X /= np.linalg.norm(X); Y = np.cross(N, X); o = Vector(P[v] + N * .25); s = 0.
    for w in d @ np.stack([X, Y, N]):
        h = bvh.ray_cast(o, Vector(w), D)[3]; s += 1. if h is None else (h / D) ** .7 * .85
    ao[v] = s / K
adj = [[] for _ in P]
for x in q:
    for k in range(4): adj[x[k]].append(x[(k + 1) % 4]); adj[x[(k + 1) % 4]].append(x[k])
ao = np.array([ao[v] * .5 + .5 * np.mean([ao[u] for u in adj[v]]) if adj[v] else 1. for v in range(len(P))]); np.uint8(np.clip(ao, 0, 1) * 255).tofile(f'{R}/../head_ao.bin'); print(ao[used].min(), ao[used].mean())
