"""Fits the GNM head to 729 image landmarks with a bounded Gauss-Newton solver. The numpy twin of the website's solver.js.

Camera: x right, y up, looking down -z.  u = cx + f x / -z,  v = cy - f y / -z.  Chain: eyes, head joint, neck joint, translation."""
import numpy as np
from .gnm import axis, rodrigues

NP_, REF = 13, 250
_e = np.eye(3)


def cam_for(w, h):
    f = float(max(w, h))
    return dict(f=f, f0=f, cx=w / 2, cy=h / 2, w=w, h=h)


def canon(p, s, cam):
    """Landmarks at a common scale, so the priors mean the same at any resolution."""
    k = REF / (p.max(0) - p.min(0)).max()
    return dict(p=p.astype(float) * k, s=s.astype(float) * k, k=k, cam={**cam, "f": cam["f"] * k, "f0": cam["f0"] * k, "cx": cam["cx"] * k, "cy": cam["cy"] * k})


class Frame:
    __slots__ = ("R", "H", "t", "eyes", "w", "d")

    def __init__(self, nE, nD):
        self.R, self.H, self.t, self.eyes, self.w, self.d = np.eye(3), np.eye(3), np.array([0, 0, -.6]), np.zeros(4), np.zeros(nE), np.zeros(nD)

    def copy(self):
        o = Frame(0, 0)
        for k in self.__slots__:
            setattr(o, k, getattr(self, k).copy())
        return o


def _solve(A, b):
    try:
        return np.linalg.solve(A, b)
    except np.linalg.LinAlgError:
        return np.linalg.lstsq(A, b, rcond=None)[0]


def _bounded(H, g, x, lo, hi):
    n = len(x)
    d, free = np.zeros(n), np.ones(n, bool)
    for _ in range(6):
        i, z = np.where(free)[0], np.where(~free)[0]
        v = _solve(H[np.ix_(i, i)], g[i] - H[np.ix_(i, z)] @ d[z])
        d[i] = v
        a, b = x[i] + v < lo[i] - 1e-6, x[i] + v > hi[i] + 1e-6
        if not (a | b).any():
            break
        d[i[a]], d[i[b]] = lo[i[a]] - x[i[a]], hi[i[b]] - x[i[b]]
        free[i[a | b]] = False
    return d


class Solver:
    def __init__(self, m, **o):
        self.m = m
        self.o = dict(expr=9, sparse=2, ident=3, real=.8, eye=5, turn=14, focal=400, fine=6, fineT=0, gap=4, temporal=0, turnT=0, **o)
        lm = self.lm = m.lm.astype(int)
        self.L = L = len(lm)
        self.B = m.base[lm].astype(float)
        self.E = np.stack([m.expression(k)[lm] for k in range(m.nE)]).astype(float)
        self.I = m.iD[:, lm].astype(float)
        j = m.at[lm]
        self.nD = len(m.fScale)
        self.D = np.where(j[None, :, None] >= 0, m.fDel[:, np.maximum(j, 0)] * m.fScale[:, None, None], 0).astype(float)
        sk = m.skin[lm].astype(float)
        self.wh = 1 - sk[:, 0] / sk.sum(1)
        self.eye = np.where(sk[:, 2] > 127, 1, np.where(sk[:, 3] > 127, 2, 0))
        self.pairs = find_pairs(m)
        self.pa, self.pb, self.pw = (np.array(x) for x in zip(*self.pairs))
        self.pa, self.pb = self.pa.astype(int), self.pb.astype(int)
        n = NP_ + m.nE
        self.lo, self.hi = np.full(n, -np.inf), np.full(n, np.inf)
        self.lo[NP_:], self.hi[NP_:] = 0, 1
        self.lo[6:9], self.hi[6:9], self.lo[9:13], self.hi[9:13] = -1, 1, -.7, .7
        self.set_identity(np.zeros(m.nI))

    def frame(self):
        return Frame(self.m.nE, self.nD)

    def set_identity(self, i):
        self.id = np.array(i, float)
        self.N = self.B + np.tensordot(self.id, self.I, 1)
        self.J = self.m.joints_for(self.id)

    def init(self, fr, ob):
        p, cam, N = ob["p"], ob["cam"], self.N
        a, b, x = N.min(0), N.max(0), p.max(0) - p.min(0)
        z = -cam["f"] * max((b[0] - a[0]) / x[0], (b[1] - a[1]) / x[1])
        mx, c = p.mean(0), N.mean(0)
        fr.R, fr.H = np.eye(3), np.eye(3)
        fr.t = np.array([(mx[0] - cam["cx"]) * -z / cam["f"] - c[0], -(mx[1] - cam["cy"]) * -z / cam["f"] - c[1], z - c[2]])
        fr.eyes[:], fr.w[:], fr.d[:] = 0, 0, 0
        self.step(fr, ob, pose_only=True, iters=12)

    def lin(self, fr, ob):
        L, J, cam = self.L, self.J, ob["cam"]
        X = self.N + np.tensordot(fr.w, self.E, 1) + np.tensordot(fr.d, self.D, 1)
        Q = np.zeros((L, 3))
        for e in (1, 2):
            i = self.eye == e
            q = (X[i] - J[e + 1]) @ rodrigues((-fr.eyes[e * 2 - 1], fr.eyes[e * 2 - 2], 0)).T
            Q[i], X[i] = q, q + J[e + 1]
        w, u, RH = self.wh[:, None], 1 - self.wh[:, None], fr.R @ fr.H
        A = (X - J[1]) @ fr.H.T
        Y = (u * (X - J[0]) + w * (A + J[1] - J[0])) @ fr.R.T
        M = u[..., None] * fr.R + w[..., None] * RH
        P = Y + J[0] + fr.t
        d = np.maximum(-P[:, 2], .05)
        s = np.maximum(ob["s"], .7)
        U = np.stack([ob["p"][:, 0] - (cam["cx"] + cam["f"] * P[:, 0] / d), ob["p"][:, 1] - (cam["cy"] - cam["f"] * P[:, 1] / d)], 1)
        er = np.hypot(U[:, 0], U[:, 1])
        h = 2.5 * s
        k = np.where(er > h, np.sqrt(h / np.maximum(er, 1e-9)), 1) / s
        g = cam["f"] / d * k
        G = np.zeros((L, 2, 3))
        G[:, 0, 0], G[:, 0, 2], G[:, 1, 1], G[:, 1, 2] = g, g * P[:, 0] / d, -g, -g * P[:, 1] / d
        # how far apart two points are says more about a mouth or a lid than where each one is
        x = U[self.pa] - U[self.pb]
        e = np.hypot(x[:, 0], x[:, 1])
        q = self.pw * self.o["gap"] * np.where(e > 4, np.sqrt(4 / np.maximum(e, 1e-9)), 1)
        return dict(Y=Y, Z=w * A, Q=Q, M=M, RH=RH, G=G, K=k, q=q, r=np.concatenate([(U * k[:, None]).ravel(), (x * q[:, None]).ravel()]), err=er.mean())

    def _rows(self, C, l):
        """C: (n, L, 2) to a jacobian with the distance rows added: (rows, n)."""
        d = C[:, self.pa] * (l["q"] / l["K"][self.pa])[None, :, None] - C[:, self.pb] * (l["q"] / l["K"][self.pb])[None, :, None]
        return np.concatenate([C.reshape(len(C), -1), d.reshape(len(C), -1)], 1)

    def cols(self, fr, l, ident=False, focal=False):
        G, nE = l["G"], self.m.nE
        put = lambda V: np.einsum("lij,lj->li", G, V)
        C = np.zeros((NP_ + nE, self.L, 2))
        for k in range(3):
            C[k], C[3 + k], C[6 + k] = put(np.cross(_e[k], l["Y"])), G[:, :, k], put(np.cross(_e[k], l["Z"]) @ fr.R.T)
        for e in (1, 2):
            m, q, z = (self.eye == e)[:, None], l["Q"], np.zeros(self.L)
            C[7 + e * 2] = put(np.stack([q[:, 2], z, -q[:, 0]], 1) @ l["RH"].T) * m
            C[8 + e * 2] = put(np.stack([z, q[:, 2], -q[:, 1]], 1) @ l["RH"].T) * m
        GM = np.einsum("lij,ljk->lik", G, l["M"])
        C[NP_:] = np.einsum("lij,klj->kli", GM, self.E, optimize=True)
        out = [C]
        if ident:
            out.append(np.einsum("lij,klj->kli", GM, self.I, optimize=True))
        if focal:
            P = l["Y"] + self.J[0] + fr.t
            out.append(np.stack([G[:, 0, 0] * P[:, 0], G[:, 1, 1] * P[:, 1]], 1)[None])
        return self._rows(np.concatenate(out), l)

    def fine_step(self, fr, ob, prev):
        o = self.o
        if not o["fine"]:
            return
        l = self.lin(fr, ob)
        C = self._rows(np.einsum("lij,klj->kli", np.einsum("lij,ljk->lik", l["G"], l["M"]), self.D, optimize=True), l)
        H, g = C @ C.T, C @ l["r"]
        i = np.diag_indices(self.nD)
        H[i] += o["fine"] ** 2
        g -= o["fine"] ** 2 * fr.d
        if prev is not None and o["fineT"]:
            H[i] += o["fineT"] ** 2
            g -= o["fineT"] ** 2 * (fr.d - prev.d)
        fr.d = np.clip(fr.d + _solve(H, g), -4, 4)

    def prior(self, fr, H, g, prev):
        o, D = self.o, np.zeros(len(g))
        def add(i, w, d):
            D[i] += w
            g[i] -= w * d
        add(slice(6, 9), o["turn"] ** 2, axis(fr.H))
        if prev is not None and o["turnT"]:
            add(slice(6, 9), o["turnT"] ** 2, axis(fr.H @ prev.H.T))
        add(slice(9, 13), o["eye"] ** 2, fr.eyes)
        for k in (0, 1):
            a, b, d = 9 + k, 11 + k, fr.eyes[k] - fr.eyes[k + 2]
            H[a, a] += 900; H[b, b] += 900; H[a, b] -= 900; H[b, a] -= 900
            g[a] -= 900 * d
            g[b] += 900 * d
        e = slice(NP_, NP_ + self.m.nE)
        add(e, o["expr"] ** 2, fr.w)
        g[e] -= o["sparse"]
        if prev is not None and o["temporal"]:
            add(e, o["temporal"] ** 2, fr.w - prev.w)
        H[np.diag_indices(len(g))] += D
        for i in range(6):
            H[i, i] = H[i, i] * 1.0001 + 1e-3

    def vars(self, fr):
        return np.concatenate([np.zeros(6), axis(fr.H), fr.eyes, fr.w])

    def apply(self, fr, d):
        fr.R = rodrigues(d[:3]) @ fr.R
        fr.t = fr.t + d[3:6]
        if len(d) > 6:
            fr.H = rodrigues(d[6:9]) @ fr.H
            fr.eyes = np.clip(fr.eyes + d[9:13], -.7, .7)
            fr.w = np.clip(fr.w + d[NP_:NP_ + self.m.nE], 0, 1)

    def step(self, fr, ob, pose_only=False, iters=4, prev=None):
        for _ in range(iters):
            l = self.lin(fr, ob)
            C = self.cols(fr, l)
            if pose_only:
                C = C[:6]
                H = C @ C.T
                H[np.diag_indices(6)] += 1e-3 + np.diag(H) * 1e-3
                self.apply(fr, _solve(H, C @ l["r"]))
                continue
            H, g = C @ C.T, C @ l["r"]
            self.prior(fr, H, g, prev)
            self.apply(fr, _bounded(H, g, self.vars(fr), self.lo, self.hi))
            self.fine_step(fr, ob, prev)
        return self.lin(fr, ob)["err"]

    def solve_identity(self, frames, obs, rounds=6, focal=True, say=None):
        """One head shape shared by all frames. Every frame's own pose and expression is eliminated exactly."""
        m, o, nI, nF = self.m, self.o, self.m.nI, NP_ + self.m.nE
        n, cams = nI + 1, list({id(x["cam"]): x["cam"] for x in obs}.values())
        for q in range(rounds):
            H, g, back = np.zeros((n, n)), np.zeros(n), []
            for fr, ob in zip(frames, obs):
                if not q:
                    self.step(fr, ob, iters=2)
                l = self.lin(fr, ob)
                C = self.cols(fr, l, True, True)
                K, k = C @ C.T, C @ l["r"]
                self.prior(fr, K, k, None)
                x = self.vars(fr)
                act = np.where(~(((x <= self.lo + 1e-7) & (k[:nF] < 0)) | ((x >= self.hi - 1e-7) & (k[:nF] > 0))))[0]
                A, B = K[np.ix_(act, act)], K[act, nF:]
                S = _solve(A, np.concatenate([k[act, None], B], 1))
                y, Xs = S[:, 0], S[:, 1:]
                g += k[nF:] - B.T @ y
                H += K[nF:, nF:] - B.T @ Xs
                back.append((act, y, Xs))
            F, lam, P = len(frames), o["ident"] ** 2 * len(frames) ** .5 * o["real"], m.people
            g[:nI] -= lam * (P.P @ (self.id - P.mu))
            H[:nI, :nI] += lam * P.P
            wf = o["focal"] ** 2 * F if focal else 1e12
            H[-1, -1] += wf
            g[-1] -= wf * np.log(obs[0]["cam"]["f"] / obs[0]["cam"]["f0"])
            d = _solve(H, g)
            df = max(-.15, min(.15, d[-1]))
            i = np.clip(self.id + d[:nI], -30, 30)
            for fr, (act, y, Xs) in zip(frames, back):
                s = np.zeros(nF)
                s[act] = y - Xs[:, :nI] @ d[:nI] - Xs[:, nI] * df
                self.apply(fr, s)
            if focal:
                for c in cams:
                    c["f"] *= np.exp(df)
            self.set_identity(i)
            for fr, ob in zip(frames, obs):
                self.step(fr, ob, iters=1)
            if say:
                say((q + 1) / rounds)
        return float(np.mean([self.step(fr, ob, iters=2) for fr, ob in zip(frames, obs)]))

    def rig(self, fr):
        return dict(w=fr.w.astype("f4"), d=fr.d.astype("f4"), trans=fr.t.astype("f4"),
                    rot=np.concatenate([axis(fr.R), axis(fr.H), axis(rodrigues((-fr.eyes[1], fr.eyes[0], 0))), axis(rodrigues((-fr.eyes[3], fr.eyes[2], 0)))]).astype("f4"))


def find_pairs(m):
    """Landmark pairs that open and close: inner lips, mouth corners, eyelids."""
    lm, ul, ll, out = m.lm.astype(int), m.region("upper_lip"), m.region("lower_lip"), []
    P = m.base[lm] * 1000
    f = P[:, 2] >= 90
    up, lo = np.where(f & (ul[lm] > 127))[0], np.where(f & (ul[lm] <= 127) & (ll[lm] > 127))[0]
    def inner(A, x, s):
        d = np.abs(P[A, 0] - x)
        v = np.where(d > 3, 1e9, P[A, 1] * s + d * .5)
        return A[v.argmin()] if v.min() < 1e8 else -1
    seen = set()
    for x in range(-18, 19, 4):
        a, b = inner(up, x, 1), inner(lo, x, -1)
        if a >= 0 and b >= 0 and (a, b) not in seen:
            seen.add((a, b))
            out.append((a, b, 1.))
    al = np.concatenate([up, lo])
    out.append((al[P[al, 0].argmin()], al[P[al, 0].argmax()], .8))
    out.append((up[(P[up, 1] - np.abs(P[up, 0]) * .5).argmax()], lo[(P[lo, 1] + np.abs(P[lo, 0]) * .5).argmin()], .7))
    for s in "lr":
        mv = np.linalg.norm(m.expression(m.ix["eyes_closed_" + s]), axis=1) * 1000
        sd = np.sign(m.base[mv.argmax(), 0])
        x = P[:, 0] * sd
        near = np.where((x > 14) & (x < 50) & (np.abs(P[:, 1] - 302) < 13) & (P[:, 2] > 70) & (m.skin[lm, 2] < 128) & (m.skin[lm, 3] < 128))[0]
        for dx in (-7, -2, 3, 8):
            d = np.abs(x[near] - 31.5 - dx)
            a = np.where((d <= 3.5) & (P[near, 1] > 303.5) & (mv[lm[near]] > 4), P[near, 1] + d * .4, 1e9)
            b = np.where((d <= 3.5) & (P[near, 1] < 301), -P[near, 1] + d * .4, 1e9)
            if a.min() < 1e8 and b.min() < 1e8:
                out.append((near[a.argmin()], near[b.argmin()], .8))
    return out


# ---- finishing passes ----
_SG = {5: np.array([-3, 12, 17, 12, -3]) / 35, 7: np.array([-2, 3, 6, 7, 6, 3, -2]) / 21}


def _conv(R, K):
    r = len(K) // 2
    i = np.clip(np.arange(len(R))[:, None] + np.arange(-r, r + 1), 0, len(R) - 1)
    return np.einsum("k,tkn->tn", K, R[i])


def _gauss(R, sig):
    r = int(np.ceil(sig * 2.5))
    K = np.exp(-((np.arange(-r, r + 1) / sig) ** 2) / 2)
    return _conv(R, K / K.sum())


def _adaptive(R, fps, slow, still, quick):
    if len(R) < 7:
        return R
    s, l, t = _gauss(R, slow * fps / 30), _conv(R, _SG[7 if fps > 24 else 5]), np.arange(len(R))
    v = np.abs(l[np.minimum(t + 2, len(R) - 1)] - l[np.maximum(t - 2, 0)]) * fps / 4
    return s + (l - s) * np.clip((v - still) / (quick - still), 0, 1)


def smooth_take(rows, rot, trans, fine, m, fps, amount=1.):
    import re
    if not amount or len(rows) < 7:
        return rows, rot, trans, fine
    fast = np.array([bool(re.search("lip|jaw|mouth|tongue|chin|eyes_closed", n)) for n in m.expr])
    w = np.clip(np.where(fast, _adaptive(rows, fps, .7 * amount, .08, .5), _adaptive(rows, fps, 1.7 * amount, .25, 1.6)), 0, 1)
    for s in "lr":  # a blink that nearly closes is a blink
        i = m.ix["eyes_closed_" + s]
        w[:, i] = np.where(w[:, i] > .62, np.minimum(1, w[:, i] + (w[:, i] - .62) * .75), w[:, i])
    return w, _adaptive(rot, fps, 2 * amount, .08, .7), _adaptive(trans, fps, 2.4 * amount, .008, .08), _gauss(fine, 1.8 * amount * fps / 30)


class Clip:
    """Landmarks for a whole clip in, one fixed head and its performance out. A generator, so Blender stays awake."""

    def __init__(self, S, obs, w, h, fps, smooth=1., keep=None):
        self.S, self.obs, self.size, self.fps, self.smooth, self.keep = S, obs, (w, h), fps, smooth, keep

    def run(self):
        S, T = self.S, len(self.obs)
        cam = cam_for(*self.size)
        O = [canon(p, s, cam) for p, s, _ in self.obs]
        n = min(16, T)
        span, keys = T / n, []
        for i in range(n):
            r = range(int(i * span), max(int(i * span) + 1, min(T, int((i + 1) * span))))
            keys.append(min(r, key=lambda t: self.obs[t][2]))
        S.o["temporal"] = S.o["turnT"] = S.o["fineT"] = 0
        S.set_identity(np.zeros(S.m.nI))
        kf = []
        for i in keys:
            f = S.frame()
            S.init(f, O[i])
            S.step(f, O[i], iters=4)
            kf.append(f)
        yield "Solving the head shape", .02
        for q in range(8):
            S.solve_identity(kf, [O[i] for i in keys], rounds=1)
            yield "Solving the head shape", .4 * (q + 1) / 8
        fk = O[keys[0]]["cam"]["f"] / O[keys[0]]["cam"]["f0"]
        for x in O:
            x["cam"]["f"] = x["cam"]["f0"] * fk
        tk = max(.4, self.fps / 15) ** .5
        S.o.update(temporal=9 * tk * (T > 1), turnT=14 * tk * (T > 1), fineT=5 * tk * (T > 1))
        fr, R, e = S.frame(), [], 0
        S.init(fr, O[0])
        for t in range(T):
            x = S.step(fr, O[t], iters=2 if t else 10, prev=fr.copy() if t else None)
            if x > 14:
                S.init(fr, O[t])
                x = S.step(fr, O[t], iters=6)
            e += x / O[t]["k"] / T
            R.append(S.rig(fr))
            if t % 6 == 0:
                yield "Solving the performance", .4 + .6 * t / T
        g = lambda k: np.stack([r[k] for r in R]).astype(float)
        self.rows, self.rot, self.trans, self.fine = smooth_take(g("w"), g("rot"), g("trans"), g("d"), S.m, self.fps, self.smooth)
        self.id, self.err, self.cam = S.id.astype("f4"), e, {**cam, "f": cam["f"] * fk}
        yield "Done", 1


class Live:
    """The same head, one camera frame at a time. The shape learns from views it has not seen yet."""

    def __init__(self, S):
        self.S, self.f = S, None

    def feed(self, p, s, w, h):
        S = self.S
        c = canon(p, s, cam_for(w, h))
        if self.f is None:
            S.o["temporal"] = S.o["turnT"] = S.o["fineT"] = 0
            S.set_identity(np.zeros(S.m.nI))
            self.f, self.n = S.frame(), 0
            S.init(self.f, c)
            S.step(self.f, c, iters=4)
            self.keep = [[self.f.copy(), c, *self._look()]]
        self.n += 1
        S.o.update(temporal=9, turnT=14, fineT=6)
        err = S.step(self.f, c, iters=2, prev=self.f.copy())
        if err > 16:
            self.f = None
            return None
        yaw, pit = self._look()
        hold, fresh = min(np.hypot(yaw - k[2], pit - k[3]) for k in self.keep), self.n < 30
        if self.n % 6 == 0 and 8 < self.n < 1800 and len(self.keep) < 12 and err < 7 and (hold > .13 or (len(self.keep) < 4 and self.n % 18 == 0)):
            fresh = True
            self.keep.append([self.f.copy(), c, yaw, pit])
            S.o["temporal"] = S.o["turnT"] = S.o["fineT"] = 0
            S.solve_identity([k[0] for k in self.keep], [k[1] for k in self.keep], rounds=1, focal=False)
        return {**S.rig(self.f), "id": S.id.astype("f4") if fresh else None, "err": err / c["k"]}

    def _look(self):
        a = axis(self.f.R @ self.f.H)
        return a[1], a[0]
