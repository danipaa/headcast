"""Face tracking inside Blender: webcam, video and photo. Nothing leaves this computer."""
import importlib, os, subprocess, sys, threading, time, traceback, urllib.request
import bpy
import numpy as np
from . import gnm, person

SITE = "https://headcast.vercel.app"
MODEL, SIZE = "glr_head_small.onnx", 16702383
NEEDS = ("onnxruntime", "opencv-python-headless")
state = {"busy": None, "p": 0., "note": "", "error": None, "live": None, "fps": 0., "stop": False}


def home():
    try:
        d = bpy.utils.extension_path_user(__package__, path="tracking", create=True)
    except (ValueError, AttributeError):
        d = bpy.utils.user_resource("DATAFILES", path="headcast", create=True)
    return d


def ready():
    p = os.path.join(home(), "lib")
    return os.path.exists(os.path.join(home(), MODEL)) and os.path.isdir(os.path.join(p, "onnxruntime")) and os.path.isdir(os.path.join(p, "cv2"))


def libs():
    p = os.path.join(home(), "lib")
    if p not in sys.path:
        sys.path.append(p)
    importlib.invalidate_caches()


def python():
    """The Python inside Blender. sys.executable is Blender itself on some systems."""
    e = sys.executable
    if "python" in os.path.basename(e).lower():
        return e
    for p in (os.path.join(sys.prefix, "bin", "python.exe"), os.path.join(sys.prefix, "bin", f"python{sys.version_info[0]}.{sys.version_info[1]}"), os.path.join(sys.prefix, "bin", "python3")):
        if os.path.exists(p):
            return p
    raise RuntimeError("Blender's own Python was not found, so the tracking parts cannot be installed.")


def job(note, fn):
    """Run fn on another thread. Blender stays usable; the panel shows how far it is."""
    if state["busy"]:
        return False
    state.update(busy=note, p=0., note=note, error=None, stop=False)

    def go():
        try:
            fn()
        except Stop:
            state["note"] = "Stopped"
        except Exception as e:  # shown to the person in the panel
            traceback.print_exc()
            state["error"] = str(e) or type(e).__name__
        state["busy"] = None
    threading.Thread(target=go, daemon=True).start()
    wake()
    return True


class Stop(Exception):
    pass


def say(note, p=None):
    if state["stop"]:
        raise Stop
    state["note"] = note
    if p is not None:
        state["p"] = float(p)


_after = []


def on_main(fn):
    """Blender data may only be touched from its main thread."""
    _after.append(fn)


def wake():
    if not bpy.app.timers.is_registered(_pump):
        bpy.app.timers.register(_pump, first_interval=.05)


def _pump():
    while _after:
        try:
            _after.pop(0)()
        except Exception as e:
            traceback.print_exc()
            state["error"] = str(e)
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()
    return .1 if state["busy"] or _after else None


def install():
    d = home()
    say("Downloading the tracking parts (about 60 MB)", .05)
    lib = os.path.join(d, "lib")
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = subprocess.run([python(), "-m", "pip", "install", "--upgrade", "--no-deps", "--only-binary=:all:", "--disable-pip-version-check", "--target", lib, *NEEDS], capture_output=True, text=True, **flags)
    if r.returncode:
        if "No module named pip" in r.stderr:
            subprocess.run([python(), "-m", "ensurepip"], capture_output=True, **flags)
            r = subprocess.run([python(), "-m", "pip", "install", "--no-deps", "--only-binary=:all:", "--target", lib, *NEEDS], capture_output=True, text=True, **flags)
        if r.returncode:
            raise RuntimeError("The tracking parts did not install. Check the internet connection. " + (r.stderr.strip().splitlines() or [""])[-1][:200])
    p = os.path.join(d, MODEL)
    if not os.path.exists(p) or os.path.getsize(p) != SIZE:
        q = urllib.request.Request(f"{SITE}/models/{MODEL}", headers={"User-Agent": "Headcast for Blender"})
        with urllib.request.urlopen(q, timeout=60) as src, open(p + ".part", "wb") as out:
            n = 0
            while True:
                b = src.read(1 << 18)
                if not b:
                    break
                out.write(b)
                n += len(b)
                say("Downloading the face model (17 MB)", .5 + .5 * n / SIZE)
        if os.path.getsize(p + ".part") != SIZE:
            raise RuntimeError("The face model did not download completely. Try again.")
        os.replace(p + ".part", p)
    libs()
    say("Ready", 1)


_net = _solver = None


def net():
    global _net
    if _net is None:
        libs()
        from .landmarks import Net
        _net = Net(os.path.join(home(), MODEL))
    return _net


def solver():
    from .solver import Solver
    return Solver(gnm.head())


# ---------------------------------------------------------------- video and photo
def read_video(path, careful=True, limit=0):
    """Landmarks for every frame. Returns observations, size and frame rate."""
    libs()
    import cv2
    from .landmarks import Follow
    v = cv2.VideoCapture(path)
    if not v.isOpened():
        raise RuntimeError("That video could not be opened. MP4 and MOV work best.")
    fps, T = v.get(cv2.CAP_PROP_FPS) or 30, int(v.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    F, obs, step, i, t0, size, first = Follow(net(), careful), [], max(1, round(fps / 30)), 0, time.time(), None, 0
    while True:
        ok = v.grab()
        if not ok or (limit and len(obs) >= limit):
            break
        i += 1
        if (i - 1) % step:
            continue
        ok, im = v.retrieve()
        if not ok:
            break
        size = im.shape[1], im.shape[0]
        o = F.feed(im[..., ::-1])
        if o is None and not obs:
            first += 1
            if first > 90:
                raise RuntimeError("No face was found in the first seconds. Use a clip where one face is large and well lit.")
            continue
        obs.append(o or obs[-1])
        left = (time.time() - t0) / i * (T - i)
        say(f"Tracking frame {i} of {T}" + (f", about {int(left)} s left" if i > 12 and left > 2 else ""), .7 * i / T)
    v.release()
    if not obs:
        raise RuntimeError("No face was found in this video.")
    return obs, size, fps / step


def solve(obs, size, fps, smooth):
    from .solver import Clip
    c = Clip(solver(), obs, *size, fps, smooth)
    for note, p in c.run():
        say(note, .7 + .3 * p)
    return c


def video_job(rig, path, start, fit, smooth, scene_fps, careful=True):
    name = rig.name

    def go():
        say("Starting the tracker")
        c = solve(*read_video(path, careful), smooth)

        def done():
            r = bpy.data.objects.get(name)
            if not r:
                raise RuntimeError("The person was deleted while tracking ran.")
            if fit:
                person.apply_shape(r, c.id)
                person.sync(r)
            end = person.bake(r, gnm.head().expr, c.rows, still(c.rot), start, scene_fps / c.fps)
            s = bpy.context.scene
            s.frame_start, s.frame_end = min(s.frame_start, start), max(int(end) + 1, start + 1)
            s.frame_set(start)
            state["note"] = f"Done: {len(c.rows)} frames, {c.err:.1f} px average error"
        on_main(done)
    return job("Tracking the video", go)


def still(rot):
    """Take the camera's angle out: the head turns around where it usually looks."""
    from .gnm import axis, rodrigues
    rot = np.asarray(rot, float).copy()
    W = [rodrigues(r[:3]) @ rodrigues(r[3:6]) for r in rot]
    m = np.median([axis(w) for w in W], 0)
    U = rodrigues(m).T
    for r, w in zip(rot, W):
        r[:3], r[3:6] = 0, axis(U @ w)
    return rot


def photo_job(rig, path):
    name = rig.name

    def go():
        libs()
        import cv2
        from .solver import cam_for, canon
        im = cv2.imdecode(np.fromfile(path, "u1"), cv2.IMREAD_COLOR)
        if im is None:
            raise RuntimeError("That picture could not be opened. Use a JPG or PNG.")
        say("Looking for the face", .1)
        o = net().detect(im[..., ::-1])
        if not o:
            raise RuntimeError("No face was found. Use a photo where the face is large, sharp and evenly lit.")
        S = solver()
        c = canon(o[0], o[1], cam_for(im.shape[1], im.shape[0]))
        f = S.frame()
        S.init(f, c)
        S.step(f, c, iters=4)
        for q in range(12):
            S.solve_identity([f], [c], rounds=1)
            say("Shaping the head", .2 + .8 * (q + 1) / 12)
        i = S.id.astype("f4")

        def done():
            r = bpy.data.objects.get(name)
            if r:
                person.apply_shape(r, i)
                person.sync(r)
                state["note"] = "The face now has this shape"
        on_main(done)
    return job("Reading the photo", go)


# ---------------------------------------------------------------- webcam
class Camera:
    def __init__(self, index, rig, fit):
        libs()
        import cv2
        self.v = cv2.VideoCapture(index, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(index)
        if not self.v.isOpened():
            self.v.release()
            self.v = cv2.VideoCapture(index)
        if not self.v.isOpened():
            raise RuntimeError("The camera did not start. Close other programs that use it, and check that Windows lets desktop apps use the camera.")
        for k, x in ((cv2.CAP_PROP_FRAME_WIDTH, 1280), (cv2.CAP_PROP_FRAME_HEIGHT, 720), (cv2.CAP_PROP_FPS, 30), (cv2.CAP_PROP_BUFFERSIZE, 1)):
            self.v.set(k, x)
        self.rig, self.fit, self.on, self.out, self.shown, self.zero, self.view, self.rec = rig.name, fit, True, None, None, None, None, None
        self.net = net()
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        from .landmarks import Follow
        from .solver import Live
        F, S, n, t0 = Follow(self.net), Live(solver()), 0, time.time()
        try:
            while self.on:
                ok, im = self.v.read()
                if not ok:
                    time.sleep(.01)
                    continue
                o = F.feed(im[..., ::-1])
                if not o:
                    self.out = None
                    state["note"] = "Looking for a face"
                    continue
                r = S.feed(o[0], o[1], im.shape[1], im.shape[0])
                if not r:
                    F.box = F.old = None
                    continue
                self.out = r
                state["note"] = "Live"
                n += 1
                if n % 10 == 0:
                    state["fps"], t0 = 10 / max(1e-3, time.time() - t0), time.time()
        except Exception as e:
            traceback.print_exc()
            state["error"] = str(e)
        self.v.release()

    def stop(self):
        self.on = False
        self.t.join(2)


def live_tick():
    c = state["live"]
    if not c or not c.on:
        return None
    rig = bpy.data.objects.get(c.rig)
    if not rig:
        stop_live()
        return None
    o = c.out
    if o is None:
        return 1 / 30
    if o is not c.shown:
        c.shown = o
        if o["id"] is not None and c.fit:
            person.apply_shape(rig, o["id"])
    # glide toward the newest frame, so a 15 a second tracker still moves like 60
    new = np.concatenate([o["w"], o["rot"]])
    c.view = new if c.view is None else c.view + (new - c.view) * .55
    s = bpy.context.scene
    rec = s.headcast_record and bpy.context.screen and bpy.context.screen.is_animation_playing
    w, rot = c.view[:-12], c.view[-12:]
    if c.zero is None:
        c.zero = gnm.rodrigues(rot[:3]) @ gnm.rodrigues(rot[3:6])
    from .gnm import axis, rodrigues
    r = rot.copy()
    r[:3], r[3:6] = 0, axis(c.zero.T @ rodrigues(rot[:3]) @ rodrigues(rot[3:6]))
    person.pose(rig, dict(zip(gnm.head().expr, w.tolist())), r, s.headcast_strength, s.frame_current if rec else None)
    return 1 / 60


def start_live(rig, index, fit):
    stop_live()
    state.update(error=None, note="Starting the camera")
    if fit:
        rig.pop("hc_left", None)
    person.quiet_clip(rig)
    state["live"] = Camera(index, rig, fit)
    bpy.app.timers.register(live_tick, first_interval=.1)


def stop_live():
    c, state["live"] = state["live"], None
    if c:
        c.stop()
        state["note"] = ""
        rig = bpy.data.objects.get(c.rig)
        if rig and c.fit:
            person.sync(rig)
