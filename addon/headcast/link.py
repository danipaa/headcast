"""The wire between the Headcast website and Blender on this computer: live motion, and whole people. Listens on 127.0.0.1 only."""
import json, re, struct, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import bpy
from . import library, person, track

PORT, VERSION = 8137, 2
state = {"server": None, "pose": None, "seen": 0, "zero": None}
_lock = threading.Lock()
_ours = re.compile(r"https://headcast(-[a-z0-9-]+-daniyals-projects-[a-z0-9]+)?\.vercel\.app|http://(localhost|127\.0\.0\.1)(:\d+)?")


class Handler(BaseHTTPRequestHandler):
    timeout = 120

    def _ok(self):
        o = self.headers.get("Origin")
        return bool(o and _ours.fullmatch(o))

    def _say(self, code, body=None):
        b = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        if self._ok():
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
        for k, v in (("Access-Control-Allow-Headers", "Content-Type"), ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"), ("Access-Control-Allow-Private-Network", "true"), ("Cross-Origin-Resource-Policy", "cross-origin"), ("Content-Type", "application/json"), ("Content-Length", str(len(b)))):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self._say(204 if self._ok() else 403)

    def do_GET(self):
        if not self._ok():
            return self._say(403)
        self._say(200, {"app": "headcast", "version": VERSION, "blender": bpy.app.version_string})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not self._ok() or n <= 0:
            return self._say(403)
        if self.path == "/pose" and n < 65536:
            try:
                d = json.loads(self.rfile.read(n))
                p = ({str(k): float(v) for k, v in d["w"].items()}, [float(x) for x in d["rot"]][:12])
                if len(p[1]) != 12:
                    raise ValueError
            except (ValueError, KeyError, TypeError, AttributeError):
                return self._say(400)
            with _lock:
                state["pose"] = p
                state["seen"] += 1
            return self._say(204)
        if self.path == "/person" and n < 5e8:
            return self._person(n)
        self._say(404)

    def _person(self, n):
        raw = bytearray()
        while len(raw) < n:
            b = self.rfile.read(min(1 << 20, n - len(raw)))
            if not b:
                return self._say(400)
            raw += b
        try:
            k, = struct.unpack_from("<I", raw)
            d = json.loads(raw[4:4 + k])
            j = int(d.get("jpg") or 0)
            jpg, blend = bytes(raw[4 + k:4 + k + j]), bytes(raw[4 + k + j:])
            name = str(d.get("name") or "Person")
            if blend[:7] != b"BLENDER":
                raise ValueError
        except (ValueError, KeyError, TypeError, struct.error):
            return self._say(400, {"error": "This is not a Headcast person."})
        done, res = threading.Event(), {}

        def main():
            try:
                rig = library.store_blend(blend, name, jpg or None, bool(d.get("keep", True)))
                if rig and d.get("id"):
                    rig["hc_id"] = [float(x) for x in d["id"]]
                    rig["hc_floor"] = bool(d.get("body"))
                res["ok"] = True
            except Exception as e:
                res["error"] = str(e)
                raise
            finally:
                done.set()
        track.on_main(main)
        done.wait(110)
        self._say(200 if res.get("ok") else 500, {"ok": bool(res.get("ok")), "error": res.get("error")})

    def log_message(self, *_):
        pass


def tick():
    if not state["server"]:
        return None
    track._pump()  # work handed over by the server thread
    with _lock:
        p, state["pose"] = state["pose"], None
    if p:
        c = bpy.context
        rig = c.scene.headcast_rig if c.scene.headcast_rig else person.current(c)
        if rig:
            rec = c.scene.headcast_record and c.screen and c.screen.is_animation_playing
            person.pose(rig, p[0], p[1], c.scene.headcast_strength, c.scene.frame_current if rec else None)
    return 1 / 60


def start():
    if state["server"]:
        return
    s = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    s.daemon_threads = True
    state["server"] = s
    threading.Thread(target=s.serve_forever, daemon=True).start()
    rig = person.current(bpy.context)
    if rig and not bpy.context.scene.headcast_record:
        person.quiet_clip(rig)
    bpy.app.timers.register(tick, first_interval=.1, persistent=True)


def stop():
    s, state["server"] = state["server"], None
    if s:
        threading.Thread(target=lambda: (s.shutdown(), s.server_close()), daemon=True).start()
