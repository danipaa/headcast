"""Google's GNM Landmarks Regressor (GLR, Apache-2.0) on this computer: 729 points on a face, with how sure it is of each."""
import os
import numpy as np

S = 448


def box_of(p, grow=1.12):
    a, b = p.min(0), p.max(0)
    size = (b - a).max() * grow
    return *((a + b - size) / 2), size


class Net:
    def __init__(self, model, threads=None):
        import cv2
        import onnxruntime as ort
        self.cv, o = cv2, ort.SessionOptions()
        o.intra_op_num_threads = threads or max(1, min(8, (os.cpu_count() or 4) - 1))
        o.log_severity_level = 3
        have = ort.get_available_providers()
        self.s = ort.InferenceSession(model, o, providers=[p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider") if p in have])
        self.name = self.s.get_inputs()[0].name

    def look(self, rgb, box):
        """One pass on a square region (x, y, size). Returns points, spread per point, and the overall spread in model pixels."""
        x, y, size = box
        k = S / size
        M = np.array([[k, 0, -x * k + (k - 1) / 2], [0, k, -y * k + (k - 1) / 2]])
        if k < .6:  # shrink in one clean step first, then place exactly
            f = max(k * 1.0, .02)
            small = self.cv.resize(rgb, None, fx=f, fy=f, interpolation=self.cv.INTER_AREA)
            fx, fy = small.shape[1] / rgb.shape[1], small.shape[0] / rgb.shape[0]
            M = np.array([[k / fx, 0, -x * k + (k / fx - 1) / 2], [0, k / fy, -y * k + (k / fy - 1) / 2]])
            rgb = small
        im = self.cv.warpAffine(rgb, M, (S, S), flags=self.cv.INTER_LINEAR)
        p = s = None
        for v in self.s.run(None, {self.name: im[None].astype("u1")}):
            if v.shape[-1] == 2:
                p = v.reshape(-1, 2)
            else:
                s = v.reshape(-1)
        s = np.sqrt(np.maximum(0, s))
        return p.astype(float) / k + (x, y), s.astype(float) / k, float(np.sort(s)[364])

    def detect(self, rgb):
        """Find the face from scratch: the whole picture, then overlapping tiles if that is not confident."""
        H, W = rgb.shape[:2]
        z, m = max(W, H), min(W, H)
        tries = [((W - z) / 2, (H - z) / 2, z)] + [((W - m * f) * j / 2, (H - m * f) * i / 2, m * f) for f in (.75, .5) for i in range(3) for j in range(3)]
        best = None
        for i, b in enumerate(tries):
            for _ in range(3):
                o = self.look(rgb, b)
                b = box_of(o[0])
                if b[2] < 24 or o[2] > 40:
                    break
            if b[2] >= 24 and (best is None or o[2] < best[2]):
                best = o
            if best and (best[2] < 5 or (i > 9 and best[2] < 9)):
                break
        return best if best and best[2] < 12 else None


class Follow:
    """Keeps a face in view from frame to frame."""

    def __init__(self, net, careful=False):
        self.net, self.box, self.old, self.careful = net, None, None, careful

    def _pass(self, rgb, b):
        a = self.net.look(rgb, b)
        if not self.careful:
            return a
        j = b[2] * .035  # a second look from slightly further away; the two are averaged by how sure each is
        c = self.net.look(rgb, (b[0] - j * 1.7, b[1] - j * .6, b[2] + j * 2))
        if abs(c[2] - a[2]) > 6:
            return a
        wa, wb = 1 / np.maximum(.3, a[1]) ** 2, 1 / np.maximum(.3, c[1]) ** 2
        return (a[0] * wa[:, None] + c[0] * wb[:, None]) / (wa + wb)[:, None], a[1], a[2]

    def feed(self, rgb):
        if self.box is None:
            o = self.net.detect(rgb)
            if o:
                self.box, self.old = box_of(o[0]), None
            return o
        u = self.box if self.old is None else (self.box[0] * 2 - self.old[0], self.box[1] * 2 - self.old[1], self.box[2])
        o = self._pass(rgb, u)
        b = box_of(o[0])
        off, sc = np.hypot(b[0] + b[2] / 2 - u[0] - u[2] / 2, b[1] + b[2] / 2 - u[1] - u[2] / 2) / u[2], b[2] / u[2]
        if o[2] < 16 and (off > .09 or sc > 1.12 or sc < .82):
            o = self._pass(rgb, b)
            b = box_of(o[0])
        if o[2] > 14 or b[2] < 24:
            self.box = self.old = None
            o = self.net.detect(rgb)
            if not o:
                return None
            b = box_of(o[0])
            self.box = b
            return o
        self.old, self.box = self.box, b
        return o
