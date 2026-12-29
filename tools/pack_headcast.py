"""Turns a capture.py result into a .headcast project for the Headcast site.

Exact GNM output is kept: Google's 68-shape mapper supplies the editable sliders and
a few extra 'capture detail' shapes carry whatever those sliders cannot express.
Usage: python pack_headcast.py CAPTURE.npz OUT.headcast --name NAME --fps FPS
"""
import argparse, base64, io, json, zipfile
import numpy as np
from PIL import Image
from gnm.shape import gnm_numpy
from gnm.shape.conversion.openxr import openxr_conversion
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--name', default='Capture'); ap.add_argument('--fps', type=float, default=25.0)
ap.add_argument('--mapper'); ap.add_argument('--detail', type=int, default=16); ap.add_argument('--look', default='{}'); a = ap.parse_args()
V = gnm_numpy.GNMMajorVersion.V4; d = np.load(a.src)
head = gnm_numpy.GNM.from_remote(version=V, variant=gnm_numpy.GNMVariant.HEAD); xr = gnm_numpy.GNM.from_remote(version=V, variant=gnm_numpy.GNMVariant.OPENXR_HEAD)
idn, ex, rot, tr = d['identity'][0], d['expression'], d['rotations'], d['translation']; T = len(ex)
conv = openxr_conversion.OpenXRConversion.from_remote(V, **({'model_path': a.mapper} if a.mapper else {}))
w = np.clip(np.asarray(conv.pca_to_openxr(ex), 'f4'), 0, 1)
B = lambda x: np.tensordot(x, head.expression_basis, 1).reshape(len(x), -1)
delta = B(ex); base = np.tensordot(w, xr.expression_basis, 1).reshape(T, -1); res = delta - base
U, S, Vt = np.linalg.svd(res, full_matrices=False); n = min(a.detail, T); coef = U[:, :n] * S[:n]; basis = Vt[:n]
left = res - coef @ basis; mm = lambda r: float(np.sqrt((r.reshape(T, -1, 3) ** 2).sum(-1)).mean() * 1000)
scale = np.abs(basis).max(1) / 32767; q = np.round(basis / scale[:, None]).astype('<i2')
neutral = head.vertex_positions_bind_pose(idn[None], np.zeros((1, head.expression_dim), 'f4'))[0].astype('f4')
X = xr.vertex_identity_basis.reshape(len(xr.vertex_identity_basis), -1); y = (neutral - xr.template_vertex_positions).reshape(-1)
id126 = np.linalg.solve(X @ X.T + 1e-7 * np.eye(len(X)), X @ y).astype('f4')
jerr = np.linalg.norm(xr.joint_positions_bind_pose(id126[None])[0] - head.joint_positions_bind_pose(idn[None])[0], axis=1) * 1000
# fold the camera into the pose: site convention is x right, y up, looking down -z
from scipy.spatial.transform import Rotation as Ro
W = d['W2C'].astype('f8'); K = d['K'].astype('f8'); F = np.diag([1., -1., -1.]); j0 = np.asarray(head.joint_positions_bind_pose(idn[None])[0][0], 'f8')
R = Ro.from_rotvec(rot[:, 0].astype('f8')).as_matrix(); A = F @ W[:, :3, :3]
root = Ro.from_matrix(A @ R).as_rotvec(); trans = (np.einsum('tij,tj->ti', A, j0 + tr) + np.einsum('ij,tj->ti', F, W[:, :3, 3]) - j0).astype('f4')
rot = np.concatenate([root[:, None], rot[:, 1:]], 1).astype('f4'); fpx = float(K[0, 0, 0] + K[0, 1, 1]) / 2; im = d['images']; H, Wd = im.shape[1:3]
b64 = lambda x: base64.b64encode(np.ascontiguousarray(x).tobytes()).decode()
keys = sorted({round(i * (T - 1) / max(1, min(12, T) - 1)) for i in range(min(12, T))})
p = dict(format='headcast-1', name=a.name, id=b64(id126), override=b64(neutral), needsSkin=keys, **json.loads(a.look), take=dict(name=a.name + ' performance', fps=a.fps, rows=b64(w), rot=b64(rot.reshape(T, 12)), trans=b64(trans), cam=dict(f=fpx, f0=fpx, cx=float(K[0, 0, 2]), cy=float(K[0, 1, 2]), w=Wd, h=H), detail=dict(n=n, scale=b64(scale.astype('f4')), basis=b64(q), coef=b64(coef.astype('f4')))))
with zipfile.ZipFile(a.out, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('project.json', json.dumps(p))
    for k in keys:
        f = io.BytesIO(); Image.fromarray(im[k]).save(f, 'JPEG', quality=95); z.writestr(f'frames/{k}.jpg', f.getvalue())
print(f'{T} frames. Sliders alone are {mm(res):.2f} mm from the Google fit, with detail shapes {mm(left):.3f} mm. Joint error {jerr.max():.2f} mm.')
