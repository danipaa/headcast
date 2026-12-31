"""Real head statistics and a pool of plausible people, drawn from GNM's own identity sampler (Apache-2.0, Google; learned from scans).
Writes public/figure/people.bin: mean (126), precision (126x126), then the pool, with people.json describing it."""
import numpy as np, sys, os, json
sys.path.insert(0, os.environ.get('GNM_SRC', '/home/claude/gnm_src')); from gnm.shape import semantic_sampler as ss
M = os.environ.get('GNM_MODELS', '/home/claude/work/models') + '/v4_0/'; H = np.load(M + 'gnm_head.npz', allow_pickle=True); X = np.load(M + 'gnm_openxr_head.npz', allow_pickle=True)
B = H['vertex_identity_basis'].reshape(253, -1); A = X['vertex_identity_basis'].reshape(126, -1); G = X['vertex_groups']; gn = list(map(str, X['vertex_group_names'])); g = lambda n: G[gn.index(n)]
w = np.repeat(.25 + g('hockey_mask') + g('skin_exterior') * .3, 3); Aw = A * w; S1 = np.linalg.solve(Aw @ Aw.T + 1e-6 * np.eye(126) * np.trace(Aw @ Aw.T) / 126, Aw); S = ss.IdentitySampler(); rng = np.random.default_rng(2027)
def draw(g, e, n, k=.95):
    z = rng.normal(size=(n, 64)).astype('f4') * k; lab = np.zeros((n, 6), 'f4'); lab[:, g] = 1; lab[:, 2 + e] = 1; return ((S._decoder.predict([z, lab]) @ B) * w) @ S1.T
old = np.load('/tmp/lab/pool.npz') if os.path.exists('/tmp/lab/pool.npz') else None
al = np.concatenate([draw(g, e, 700, 1.) for g in range(2) for e in range(4)]); mu = al.mean(0); C = np.cov(al.T); d = np.sqrt(np.diag(C)); print('mean', np.abs(mu).max().round(2), 'sd', d.min().round(2), np.median(d).round(2), d.max().round(2))
C = C + np.diag(.12 * d**2 + .02); P = np.linalg.inv(C); print('precision', np.abs(P).max().round(2), 'cond', np.linalg.cond(C).round(0))
mm = lambda x: np.sqrt((((x - mu) @ P) * (x - mu)).sum(-1) / 126); print('distance of real people', np.percentile(mm(al), [5, 50, 95]).round(2))
t = open('/home/claude/headcast/src/faces-ids.js').read(); D = json.loads(t[t.index('{'):t.rindex('}') + 1]); print({k: mm(np.array(v)).round(2) for k, v in D.items()})
pool = np.concatenate([draw(g, e, 26, 1.) for g in range(2) for e in range(4)]); sc = np.maximum(np.abs(pool).max(0), 1e-3) / 32000; tri = P[np.tril_indices(126)]; ps = np.abs(tri).max() / 32000
buf = mu.astype('f4').tobytes() + sc.astype('f4').tobytes() + np.round(tri / ps).astype('i2').tobytes() + np.round(pool / sc).astype('i2').tobytes(); o = '/home/claude/headcast/public/figure/'; open(o + 'people.bin', 'wb').write(buf); json.dump(dict(n=126, pool=len(pool), per=26, ps=float(ps), groups=['f-me', 'f-as', 'f-wh', 'f-bl', 'm-me', 'm-as', 'm-wh', 'm-bl']), open(o + 'people.json', 'w')); print(len(buf))
if old is not None: # the cast
    K = dict(FW='FEMALE_WHITE', FA='', FM='', FB='', MW='', MA='', MM='', MB=''); m = {k: old[k].mean(0) for k in K}
    cast = dict(Noor=('FM', 16, 1.25), Mateo=('MM', 14, 1.15), Ingrid=('FW', 8, 1.2), Kofi=('MB', 14, 1.2), Yuki=('FA', 18, 1.2), Arjun=('MM', 18, 1.2), Astrid=('FW', 2, 1.15), Malik=('MB', 10, 1.2), Rosa=('FM', 7, 1.2), Viktor=('MW', 10, 1.2), Zola=('FB', 10, 1.25), Eleanor=('FW', 9, 1.2))
    out = {n: [round(float(v), 2) for v in m[k] + (old[k][i] - m[k]) * e] for n, (k, i, e) in cast.items()}; print({n: mm(np.array(v)).round(2) for n, v in out.items()}); t = [l for l in t.split('\n') if not l.startswith('export const CAST') and not l.startswith('// The cast')]
    open('/home/claude/headcast/src/faces-ids.js', 'w').write('\n'.join(t).rstrip() + '\n// The cast: people from the GNM identity sampler, in the same numbers. Made by tools/prep_people.py.\nexport const CAST = ' + json.dumps(out, separators=(',', ':')) + ';\n')
