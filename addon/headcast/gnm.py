"""Google's GNM head and body in numpy: shape from numbers, expressions, joints, and the group of plausible people.

Mesh data (c) Google LLC, Apache-2.0. Everything here is in metres with Y up; blender_() turns it to Blender's Z up."""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
_T = {"f4": "<f4", "u2": "<u2", "i2": "<i2", "u1": "u1", "i1": "i1", "u4": "<u4"}
JOINTS = ("neck", "head", "left_eye", "right_eye")


def path(*p):
    return os.path.join(HERE, "data", *p)


def blender_(a):
    a = np.asarray(a)
    return np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1)


def yup_(a):
    a = np.asarray(a)
    return np.stack([a[..., 0], a[..., 2], -a[..., 1]], -1)


def rodrigues(v):
    x, y, z = v
    a = (x * x + y * y + z * z) ** .5
    if a < 1e-9:
        return np.array([[1, -z, y], [z, 1, -x], [-y, x, 1]], float)
    c, s = np.cos(a), np.sin(a)
    k, x, y, z = 1 - c, x / a, y / a, z / a
    return np.array([[c + x * x * k, x * y * k - z * s, x * z * k + y * s], [y * x * k + z * s, c + y * y * k, y * z * k - x * s], [z * x * k - y * s, z * y * k + x * s, c + z * z * k]])


def axis(m):
    c = max(-1, min(1, (m[0, 0] + m[1, 1] + m[2, 2] - 1) / 2))
    a = np.arccos(c)
    if a < 1e-6:
        return np.zeros(3)
    return np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) * a / (2 * np.sin(a))


class _Pack:
    def __init__(self, name):
        with open(path(name + ".json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        self.raw = np.fromfile(path(name + ".bin"), "u1")


class Head(_Pack):
    def __init__(self):
        super().__init__("head")
        m = self.meta
        self.nV, self.expr, self.ident, self.groups = m["nV"], m["expr"], m["ident"], m["groups"]
        for k, a in m["arrays"].items():
            t = np.dtype(_T[a["t"]])
            setattr(self, k, self.raw[a["o"]:a["o"] + a["n"] * t.itemsize].view(t).reshape(a["s"]))
        self.nE, self.nI = len(self.expr), len(self.ident)
        self.ix = {n: i for i, n in enumerate(self.expr)}
        self.iD = self.iDel.astype("f4") * self.iScale[:, None, None]
        self.at = np.full(self.nV, -1)
        self.at[self.fIdx] = np.arange(len(self.fIdx))
        self.people = _people()
        q = self.vquads[:self.groups[0][2]].astype(int)
        self.tri = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])

    def region(self, n):
        return self.regions[self.meta["regions"].index(n)]

    def neutral(self, i):
        return self.base + np.tensordot(np.asarray(i, "f4"), self.iD, 1)

    def joints_for(self, i):
        return self.joints + np.tensordot(np.asarray(i, float), self.iJoint, 1)

    def expression(self, k):
        d = np.zeros((self.nV, 3), "f4")
        a, b = self.eOff[k], self.eOff[k + 1]
        np.add.at(d, self.eIdx[a:b], self.eDel[a:b] * self.eScale[k])
        return d

    def fine_shape(self, k):
        d = np.zeros((self.nV, 3), "f4")
        d[self.fIdx] = self.fDel[k] * self.fScale[k]
        return d

    def solve_id(self, V):
        """The 126 numbers that come closest to a given neutral head. Used on heads made on the website."""
        if not hasattr(self, "_gram"):
            A = self.iD.reshape(self.nI, -1).astype(float)
            self._A, self._gram = A, A @ A.T
            self._gram[np.diag_indices(self.nI)] += 1e-9 * np.trace(self._gram) / self.nI
        d = (np.asarray(V, float) - self.base).ravel()
        x = np.linalg.solve(self._gram, self._A @ d)
        return x.astype("f4"), (d - x @ self._A).reshape(-1, 3).astype("f4")

    def normals(self, V, tri=None):
        t = self.tri if tri is None else tri
        n = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]])
        o = np.zeros_like(V, dtype="f4")
        for c in range(3):
            np.add.at(o, t[:, c], n)
        return o / np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-12)


class _people:
    """How real heads vary: their average, how the numbers move together, and a pool to blend new people from."""

    def __init__(self):
        with open(path("people.json"), encoding="utf-8") as f:
            j = json.load(f)
        n, b = j["n"], np.fromfile(path("people.bin"), "u1")
        T = n * (n + 1) // 2
        self.n, self.groups, self.per = n, j["groups"], j["per"]
        self.mu, sc = b[:n * 4].view("<f4").copy(), b[n * 4:n * 8].view("<f4")
        tri = b[n * 8:n * 8 + T * 2].view("<i2")
        self.pool = b[n * 8 + T * 2:n * 8 + T * 2 + j["pool"] * n * 2].view("<i2").reshape(-1, n) * sc
        P = np.zeros((n, n))
        P[np.tril_indices(n)] = tri * j["ps"]
        self.P = P + np.tril(P, -1).T

    def fresh(self, g, rng):
        o = g * self.per
        a, c, t = self.pool[o + rng.integers(self.per)], self.pool[o + rng.integers(self.per)], .2 + rng.random() * .3
        k = 1.12 / np.hypot(1 - t, t)
        return (self.mu + ((a - self.mu) * (1 - t) + (c - self.mu) * t) * (.55 + .45 * k)).astype("f4")


class Body(_Pack):
    def __init__(self):
        super().__init__("figure")
        m = self.meta
        for k, a in m["arrays"].items():
            t = np.dtype(_T[a["t"]])
            n = int(np.prod(a["s"])) if "s" in a else a["n"]
            v = self.raw[a["o"]:a["o"] + n * t.itemsize].view(t)
            setattr(self, k, v.reshape(a["s"]) if "s" in a else v)
        self.shapes = m["shapes"]


_head = None


def head():
    global _head
    if _head is None:
        _head = Head()
    return _head
