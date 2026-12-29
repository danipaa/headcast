"""Headcast Link: streams live face motion from the Headcast site into Blender.

Listens on 127.0.0.1 only, so nothing outside this computer can reach it.
"""
bl_info = {"name": "Headcast Link", "author": "Daxator", "version": (1, 0, 0), "blender": (3, 6, 0),
           "location": "3D View > Sidebar > Headcast", "description": "Drive a GNM or ARKit face rig live from Headcast", "category": "Animation"}
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import bpy
from mathutils import Matrix, Quaternion, Vector

PORT = 8137
_state = {"server": None, "pose": None, "seen": 0}
_lock = threading.Lock()


def _allowed(origin):
    return origin is None or origin.startswith(("http://localhost", "http://127.0.0.1")) or (origin.startswith("https://") and origin.endswith(".vercel.app"))


class Handler(BaseHTTPRequestHandler):
    def _head(self, code):
        o = self.headers.get("Origin")
        self.send_response(code)
        if o and _allowed(o):
            self.send_header("Access-Control-Allow-Origin", o)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):
        self._head(204 if _allowed(self.headers.get("Origin")) else 403)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not _allowed(self.headers.get("Origin")) or n > 65536:
            return self._head(403)
        try:
            d = json.loads(self.rfile.read(n))
            pose = ({str(k): float(v) for k, v in d["w"].items()}, [float(x) for x in d["rot"]][:12])
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._head(400)
        with _lock:
            _state["pose"] = pose
            _state["seen"] += 1
        self._head(204)

    def log_message(self, *_):
        pass


# glTF bones arrive with their own rest axes; rotate in armature space instead.
_Y2Z = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))


def _set_bone(arm, name, v, key, frame):
    b = arm.pose.bones.get(name)
    if not b:
        return
    v = _Y2Z @ Vector(v)
    q = Quaternion(v.normalized(), v.length) if v.length > 1e-6 else Quaternion()
    rest = b.bone.matrix_local.to_quaternion()
    b.rotation_mode = "QUATERNION"
    b.rotation_quaternion = rest.inverted() @ q @ rest
    if key:
        b.keyframe_insert("rotation_quaternion", frame=frame)


def apply_pose(scene, weights, rot):
    key, frame, s = scene.headcast_record, scene.frame_current, scene.headcast_strength
    for o in scene.objects:
        if o.type == "MESH" and o.data.shape_keys:
            kb = o.data.shape_keys.key_blocks
            for n, v in weights.items():
                k = kb.get(n)
                if k:
                    k.value = v * s
                    if key:
                        k.keyframe_insert("value", frame=frame)
    arm = scene.headcast_rig or next((o for o in scene.objects if o.type == "ARMATURE" and "eye_L" in o.pose.bones), None)
    if arm:
        for n, i in (("head", 0), ("eye_L", 6), ("eye_R", 9)):
            _set_bone(arm, n, rot[i:i + 3], key, frame)


def tick():
    if not _state["server"]:
        return None
    with _lock:
        pose, _state["pose"] = _state["pose"], None
    if pose:
        apply_pose(bpy.context.scene, *pose)
    return 1 / 60


class HC_OT_start(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.start", "Start link", "Listen for motion from the Headcast site"

    def execute(self, context):
        if _state["server"]:
            return {"CANCELLED"}
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
        except OSError:
            self.report({"ERROR"}, f"Port {PORT} is in use. Close other Blender windows running Headcast Link.")
            return {"CANCELLED"}
        srv.daemon_threads = True
        _state["server"] = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        # The imported clip would fight the live pose, so mute it rather than delete it.
        for o in context.scene.objects:
            for idb in (o, getattr(getattr(o, "data", None), "shape_keys", None)):
                ad = getattr(idb, "animation_data", None)
                if ad and (o.type == "ARMATURE" or idb is not o) and ("head" in getattr(getattr(o, "pose", None), "bones", {}) or idb is not o):
                    for t in ad.nla_tracks:
                        t.mute = True
                    if ad.action and not context.scene.headcast_record:
                        ad.action.use_fake_user = True
                        ad.action = None
        bpy.app.timers.register(tick)
        return {"FINISHED"}


def stop():
    s, _state["server"] = _state["server"], None
    if s:
        threading.Thread(target=lambda: (s.shutdown(), s.server_close()), daemon=True).start()


class HC_OT_stop(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.stop", "Stop link", "Stop listening"

    def execute(self, context):
        stop()
        return {"FINISHED"}


class HC_PT_panel(bpy.types.Panel):
    bl_label, bl_idname, bl_space_type, bl_region_type, bl_category = "Headcast Link", "HC_PT_panel", "VIEW_3D", "UI", "Headcast"

    def draw(self, context):
        c, s = self.layout.column(), context.scene
        on = _state["server"] is not None
        c.operator("headcast.stop" if on else "headcast.start", icon="PAUSE" if on else "PLAY")
        c.label(text=f"Frames received: {_state['seen']}" if on else "Not listening")
        c.prop(s, "headcast_rig")
        c.prop(s, "headcast_strength", slider=True)
        c.prop(s, "headcast_record")
        if s.headcast_record:
            c.label(text="Press Space to play and record")


CLS = (HC_OT_start, HC_OT_stop, HC_PT_panel)


def register():
    for x in CLS:
        bpy.utils.register_class(x)
    bpy.types.Scene.headcast_rig = bpy.props.PointerProperty(name="Rig", type=bpy.types.Object, poll=lambda _, o: o.type == "ARMATURE")
    bpy.types.Scene.headcast_strength = bpy.props.FloatProperty(name="Strength", default=1, min=0, max=2)
    bpy.types.Scene.headcast_record = bpy.props.BoolProperty(name="Record keyframes", description="Key every shape and bone on the current frame while motion arrives")


def unregister():
    stop()
    for n in ("headcast_rig", "headcast_strength", "headcast_record"):
        delattr(bpy.types.Scene, n)
    for x in reversed(CLS):
        bpy.utils.unregister_class(x)
