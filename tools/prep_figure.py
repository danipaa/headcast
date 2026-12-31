"""The body for Headcast: one rest mesh, sliders that each change one measurement by 1 cm, bones, weights, poses, clothing distances.
Source: Google GNM Body preview (Apache 2.0). Everything is stored in the head's own space, so head and body share their neck."""
import os, re, json, numpy as np
from scipy.spatial import cKDTree, ConvexHull
src = open(__file__.replace('prep_figure', 'prep_body')).read(); exec(src[:src.index("J=list(B.joint_names)")])   # flood fill: which head vertex is which body vertex
RQ = remap[q]; from gnm.shape import gnm_common, gnm_deformation_rig as dr
J = [str(x) for x in B.joint_names]; IN = [str(x) for x in B.identity_names]; V = T; E = B.vertex_identity_basis; EJ = B.joint_identity_basis; JP = B.template_joint_positions; nB, nR = len(body), len(ring); n = nB + nR
W64 = B.skinning_weights; W64 = W64 if W64.shape[0] == len(J) else W64.T; top = W64.argmax(0); H = np.ptp(V[:, 1]); lo = V[:, 1].min(); ji = J.index
torso = np.isin(top, [ji(x) for x in ('hips', 'spine_1', 'spine_2', 'spine_3', 'right_leg', 'left_leg', 'right_shoulder', 'left_shoulder')])
sel = lambda nm: top == ji(nm)
def girth(v, y, mask, t=.012):
    p = v[mask & (np.abs(v[:, 1] - y) < t)][:, [0, 2]]; return ConvexHull(p).area
def limb(v, jp, a, b, f, mask, t=.014):
    p, q = jp[ji(a)], jp[ji(b)]; d = q - p; L = np.linalg.norm(d); d = d / L; r = v - p; s = r @ d; m = mask & (np.abs(s - f * L) < t); r = r[m]; u = np.cross(d, [0, 0, 1]); u /= np.linalg.norm(u); w = np.cross(d, u); return ConvexHull(np.c_[r @ u, r @ w]).area
NAMES = ['Height', 'Shoulders', 'Chest', 'Bust', 'Waist', 'Belly', 'Hips', 'Thighs', 'Calves', 'Arms', 'Neck', 'Leg length', 'Arm length', 'Forearms', 'Wrists', 'Ankles', 'Seat']
hb = np.zeros(len(V), bool); hb[m] = True
dist = lambda jp, a, b: np.linalg.norm(jp[ji(a)] - jp[ji(b)])
back = lambda v, y: -v[torso & (np.abs(v[:, 1] - y) < .012)][:, 2].min()
def meas(v, jp):
    l = v[:, 1].min(); h = np.ptp(v[:, 1]); y = lambda f: l + f * h; fr = lambda f, x0=.0, x1=.13: v[torso & (np.abs(v[:, 1] - y(f)) < .012) & (np.abs(v[:, 0]) < x1) & (np.abs(v[:, 0]) >= x0)][:, 2].max()
    return np.array([h, abs(jp[ji('left_arm')][0] - jp[ji('right_arm')][0]), girth(v, y(.765), torso), fr(.725, .04) - fr(.655), girth(v, y(.625), torso), fr(.60) - fr(.70), girth(v, y(.525), torso), limb(v, jp, 'left_leg', 'left_knee', .25, sel('left_leg')), limb(v, jp, 'left_knee', 'left_foot', .3, sel('left_knee')), limb(v, jp, 'left_arm', 'left_elbow', .5, sel('left_arm')), girth(v, jp[ji('neck')][1] + .045, np.isin(top, [ji('neck'), ji('spine_3')]) & (np.abs(v[:, 0]) < .09)),
        dist(jp, 'left_leg', 'left_knee') + dist(jp, 'left_knee', 'left_foot'), dist(jp, 'left_arm', 'left_elbow') + dist(jp, 'left_elbow', 'left_hand'), limb(v, jp, 'left_elbow', 'left_hand', .22, sel('left_elbow')), limb(v, jp, 'left_elbow', 'left_hand', .9, sel('left_elbow')), limb(v, jp, 'left_knee', 'left_foot', .88, sel('left_knee')), back(v, y(.525)) - back(v, y(.62))])
comps = []; sig = np.linalg.norm(B.skeletal_pca_mapping, axis=0)
for k in range(40): e = np.zeros(len(IN)); e[IN.index(f'body_{k:03d}')] = 1; comps.append(e)
for pair in (['spine_1', 'spine_2', 'spine_3'], ['shoulder'], ['leg'], ['knee', 'foot'], ['arm'], ['elbow', 'hand']):
    e = np.zeros(len(IN))
    for p in pair:
        for q in ([f'skel_{p}'] if 'spine' in p else [f'skel_left_{p}', f'skel_right_{p}']): e[IN.index(q)] = .05
    comps.append(e)
C = np.array(comps); sym = [k for k in range(len(C))]
shape = lambda x: (V + np.tensordot(x @ C, E, 1), JP + np.tensordot(x @ C, EJ, 1))
base = meas(V, JP); Jc = np.array([(meas(*shape(1.2 * np.eye(len(C))[k])) - meas(*shape(-1.2 * np.eye(len(C))[k]))) / 2.4 for k in range(len(C))]).T
print('average', dict(zip(NAMES, (base * 100).round(1))))
fields = []; jf = []
for i in range(len(NAMES)):
    g = np.zeros(len(NAMES)); g[i] = .01; A = Jc @ Jc.T; x = Jc.T @ np.linalg.solve(A + np.eye(len(A)) * 2e-6, g); x *= .01 / (Jc[i] @ x); d = np.tensordot(x @ C, E, 1); jd = np.tensordot(x @ C, EJ, 1)
    mi = B.mirror_indices; d = (d + d[mi] * [-1, 1, 1]) / 2; jm = np.array([ji(q.replace('left', '#').replace('right', 'left').replace('#', 'right')) for q in J]); jd = (jd + jd[jm] * [-1, 1, 1]) / 2
    r = meas(V + 4 * d, JP + 4 * jd) - meas(V - 4 * d, JP - 4 * jd); print(NAMES[i], 'sd per cm', np.abs(x).max().round(2), 'effect of 1 cm:', (r / 8 * 100).round(2)); fields.append(d); jf.append(jd)
# muscle: swellings and furrows laid on by hand along the normals
nv = np.zeros_like(V); f_ = np.cross(V[B.quads[:, 2]] - V[B.quads[:, 0]], V[B.quads[:, 3]] - V[B.quads[:, 1]])
for k in range(4): np.add.at(nv, B.quads[:, k], f_)
nv /= np.linalg.norm(nv, axis=1, keepdims=True) + 1e-12; mus = np.zeros(len(V)); P = lambda q: JP[ji(q)]
def blob(c, r, a, face=None, axis=None, long=1):
    d = V - c; 
    if axis is not None: ax = axis / np.linalg.norm(axis); s = d @ ax; d = d - np.outer(s, ax) * (1 - 1 / long)
    g = np.exp(-(np.linalg.norm(d, axis=1) / r) ** 2) * a
    if face is not None: g = g * np.clip((nv @ (np.array(face) / np.linalg.norm(face)) + .25) / .8, 0, 1)
    return g
for s, S in ((1, 'left'), (-1, 'right')):
    sh, el, wr, hp, kn, an = P(S + '_arm'), P(S + '_elbow'), P(S + '_hand'), P(S + '_leg'), P(S + '_knee'), P(S + '_foot'); ua, fa, th, cf = el - sh, wr - el, kn - hp, an - kn; yc = lo + .745 * H
    mus += blob(sh + [s * .02, .0, .0], .055, 9) + blob(sh + ua * .48 + [0, 0, .035], .042, 9, [0, .3, 1], ua, 1.7) + blob(sh + ua * .42 + [0, 0, -.04], .05, 8, [0, 0, -1], ua, 1.8) + blob(el + fa * .22, .05, 5, None, fa, 1.6)
    mus += blob(np.array([s * .085, yc + .012, .1]), .062, 10, [0, .1, 1]) - blob(np.array([s * .09, yc - .055, .1]), .028, 5, [0, -.3, 1], np.array([1., 0, 0]), 2.4) + blob(np.array([s * .15, yc - .05, -.05]), .085, 8, [s, 0, -.6]) + blob(P('neck') + [s * .07, .01, -.03], .05, 8, [0, 1, -.4])
    mus += blob(hp + th * .45 + [s * .02, 0, .06], .07, 9, [s * .3, 0, 1], th, 2.2) + blob(hp + th * .78 + [-s * .035, 0, .045], .036, 7, [0, 0, 1], th, 1.5) + blob(hp + th * .5 + [0, 0, -.06], .07, 7, [0, 0, -1], th, 2.) + blob(kn + cf * .27 + [-s * .012, 0, -.05], .048, 10, [0, 0, -1], cf, 1.7) + blob(np.array([s * .08, hp[1] + .01, -.11]), .075, 7, [0, 0, -1])
    for q in range(3): mus += blob(np.array([s * .036, lo + (.60 + .037 * q) * H, .11]), .026, 4.5, [0, 0, 1])
mus -= blob(np.array([0, lo + .66 * H, .12]), .014, 6, [0, 0, 1], np.array([0, 1., 0]), 9) + blob(np.array([0, lo + .67 * H, -.1]), .02, 6, [0, 0, -1], np.array([0, 1., 0]), 9)
keep_h = np.clip((P('neck')[1] + .03 - V[:, 1]) / .05, 0, 1); fields.append(nv * (mus * keep_h / 1000)[:, None]); jf.append(np.zeros_like(JP)); NAMES.append('Muscle')
rest = (V[order] - off).astype('f4'); out = bytearray(); man = {}
def add(nm, a):
    while len(out) % 4: out.append(0)
    man[nm] = dict(o=len(out), n=int(a.size), t={'float32': 'f4', 'int16': 'i2', 'uint16': 'u2', 'uint8': 'u1'}[a.dtype.name]); out.extend(np.ascontiguousarray(a).tobytes())
add('rest', rest)
for nm, d in zip(NAMES, fields): a = d[order]; k = np.abs(a).max() / 32000 or 1; add('d_' + nm, np.round(a / k).astype('i2')); man['d_' + nm]['k'] = float(k)
add('joints', (JP - off).astype('f4')); add('jd', np.array(jf, 'f4')); add('quads', RQ.astype('u2'))
QU = np.load(os.environ['GNM_MODELS'] + '/v4_0/gnm_body.npz')['quad_uvs']; add('uv', np.round(np.asarray(QU)[keep] * 65535).astype('u2'))
rig = B.deformation_rig; W = np.asarray(rig.skinning_weights); W = W if W.shape[0] == 88 else W.T; W = W[:, order]; ix = np.argsort(-W, 0)[:4]; w = np.take_along_axis(W, ix, 0); print('weight lost by keeping 4', 1 - w.sum(0).min()); w /= w.sum(0); add('wi', ix.T.astype('u1')); add('ww', np.round(w.T * 255).astype('u1'))
hr = inv[ring]; add('ring', hr.astype('u2')); dd, near = cKDTree(rest[nB:]).query(rest); add('near', near.astype('u2')); add('fall', np.exp(-(dd / .055) ** 2).astype('f4'))
# clothing distances in metres: along the arm, down the leg, from the neck hole, height; and how far cloth hangs off hollows
arm, leg = np.full(n, -1., 'f4'), np.full(n, -1., 'f4'); R = V[order]
for S in ('left', 'right'):
    a, b, c = P(S + '_arm'), P(S + '_elbow'), P(S + '_hand'); s = 1 if S == 'left' else -1; u1, L1, u2, L2 = (b - a) / np.linalg.norm(b - a), np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b), np.linalg.norm(c - b); isarm = W64[[ji(q) for q in J if q.startswith(S + '_') and any(z in q for z in ('arm', 'elbow', 'hand'))]].sum(0)[order]; t1 = (R - a) @ u1; t2 = (R - b) @ u2; d = np.where(t1 < L1, t1, L1 + np.maximum(0, t2)); k = isarm > .02; arm[k] = np.maximum(arm[k], (d * np.clip(isarm * 1.6, 0, 1) + (np.clip(isarm * 1.6, 0, 1) - 1) * .12)[k])
    a, b, c = P(S + '_leg'), P(S + '_knee'), P(S + '_foot'); isleg = (R[:, 0] * s > 0) & (arm < -.05) & (R[:, 1] < a[1] + .06); leg[isleg] = (a[1] - R[:, 1])[isleg]
nk = P('neck'); col = np.linalg.norm((R - [0, nk[1] + .015, nk[2] + .012]) * [1, .9, 1.05], axis=1); add('fit', np.c_[arm, leg, col, R[:, 1] - off[1]].astype('f4'))
A_ = [[] for _ in range(n)]; 
for f in RQ: 
    for k in range(4): A_[f[k]].append(f[(k + 1) % 4]); A_[f[k]].append(f[(k + 3) % 4])
A2 = np.zeros((n, 8), int)
for i, l in enumerate(A_): l = sorted(set(l)) or [i]; A2[i] = (l * 8)[:8]
sm = R.copy()
for _ in range(220): sm = sm * .4 + sm[A2].mean(1) * .6
hang = np.clip(((sm - R) * nv[order]).sum(1), 0, .042); 
for _ in range(6): hang = hang * .4 + hang[A2].mean(1) * .6
add('hang', hang.astype('f4')); red = np.zeros(n)
for S in ('left', 'right'):
    for j, r, a in ((S + '_elbow', .035, .5), (S + '_knee', .05, .4), (S + '_hand', .07, .25), (S + '_foot', .05, .25)): red += a * np.exp(-(np.linalg.norm(R - P(j), axis=1) / r / 1.5) ** 2)
    for j in J:
        if j.startswith(S + '_hand_') or 'toe' in j and j.startswith(S): red += (.8 if j.endswith('_4') else .55) * np.exp(-(np.linalg.norm(R - P(j), axis=1) / (.012 if 'hand' in j else .04)) ** 2)
add('red', np.clip(red, 0, 1).astype('f4'))
# poses: world rotation of every bone and helper, as quaternions
from scipy.spatial.transform import Rotation as Ro
s2 = .7071
def pose(o):
    r = np.zeros((len(J), 3))
    for k, v in o.items():
        both = not k.startswith(('left', 'right')) and k not in J
        if both: r[ji('right_' + k)] = v; r[ji('left_' + k)] = [v[0], -v[1], -v[2]]
        else: r[ji(k)] = v
    return r
curl = lambda a, b=None: {f'hand_{f}_{k}': [0, 0, (a if f != 'index' else a * .75) * (1 if k < 3 else .8)] for f in ('index', 'middle', 'ring', 'pinky') for k in (1, 2, 3)} | {'hand_thumb_2': [0, .15, .2]}
el = lambda t, x=0: [-s2 * t, s2 * t, x]
POSES = {'Relaxed': {'arm': [.04, 0, .56], 'elbow': el(.22), 'leg': [0, 0, -.02], **curl(.2)}, 'At ease': {'arm': [.1, 0, .58], 'elbow': el(.3), 'hips': [0, .12, .045], 'spine_1': [0, -.06, -.05], 'spine_3': [0, -.05, -.02], 'right_leg': [0, 0, -.05], 'left_leg': [-.2, .1, .1], 'left_knee': [.34, 0, 0], **curl(.24)},
  'Hands on hips': {'arm': [0.441, 0.102, 0.126], 'elbow': [-0.886, 0.198, 1.4], 'hand': [0.2, 0.0, -0.5], 'leg': [0, 0, -.1], **curl(.35)}, 'Walking': {'right_arm': [.42, 0, .6], 'left_arm': [-.42, 0, -.6], 'right_elbow': el(.3), 'left_elbow': [-s2 * .6, -s2 * .6, 0], 'right_leg': [-.42, 0, 0], 'left_leg': [.34, 0, 0], 'right_knee': [.16, 0, 0], 'left_knee': [.2, 0, 0], 'left_foot': [.38, 0, 0], 'left_toe_base': [-.5, 0, 0], 'spine_2': [0, .1, 0], **curl(.28)},
  'Arms open': {'arm': [-.25, 0, -.1], 'elbow': el(.75), 'hand': [0, 0, -.1], 'leg': [0, 0, -.06], **curl(.12)}, 'Waving': {'right_arm': [0, 0, -.95], 'right_elbow': [0, 0, -1.25], 'right_hand': [0, 0, .1], 'left_arm': [.04, 0, -.56], 'left_elbow': [-s2 * .25, -s2 * .25, 0], **curl(.1)}, 'A pose': {}, 'T pose': {'arm': [0, 0, -.76]}}
jt = np.asarray
for nm, o in POSES.items():
    r = pose(o); G = np.asarray(gnm_common.joint_transforms_world(joints=JP.astype('f4'), rotations=r.astype('f4'), translation=np.zeros(3, 'f4'), joint_parent_indices=B.joint_parent_indices)); D = np.asarray(dr.deformation_joint_transforms_world(joint_transforms=G, rotations=r.astype('f4'), bone_aligned_template_joint_orientations=B.bone_aligned_template_joint_orientations, deformation_rig=rig)); qn = Ro.from_matrix(D[:, :3, :3]).as_quat(); qn[qn[:, 3] < 0] *= -1; add('p_' + nm, qn.astype('f4'))
O = '/home/claude/headcast/public/figure/'; open(O + 'figure.bin', 'wb').write(out); ctl = [int(x) for x in rig.control_joint_indices]
json.dump(dict(nBody=nB, nRing=nR, joints=J, parent=[int(x) for x in B.joint_parent_indices], helpers=[str(x) for x in rig.joint_names], ctl=ctl, shapes=NAMES, poses=list(POSES), average={k: round(float(v) * 100, 1) for k, v in zip(NAMES, base)}, arrays=man), open(O + 'figure.json', 'w')); print('bytes', len(out), 'verts', n)
hw = np.load(os.environ['GNM_MODELS'] + '/v4_0/gnm_head.npz')['skinning_weights']; print('head weight at the seam', np.asarray(hw)[..., hr].max(1) if hw.shape[0] < 10 else hw[hr].max(0))
