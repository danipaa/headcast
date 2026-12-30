"""Headcast Link: streams live face motion from the Headcast site into Blender, and builds Headcast kits (skin, wrinkles, hair).

Listens on 127.0.0.1 only, so nothing outside this computer can reach it.
"""
bl_info = {"name": "Headcast Link", "author": "Daxator", "version": (1, 1, 0), "blender": (3, 6, 0),
           "location": "3D View > Sidebar > Headcast", "description": "Drive a GNM or ARKit face rig live from Headcast", "category": "Animation"}
import json, os, tempfile, threading, zipfile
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


# ---------- kit import: skin material, wrinkle drivers and hair curves ----------
# Which shape keys squeeze which wrinkle map. L and R are the two halves of the face.
_CREASE = {
    "forehead": "max(ir, ora) - .4 * bl", "frown": "1.1 * bl + .3 * nw", "crowsfeet": "max(max(1.1 * cr, .5 * lt), .62 * lc)", "nose": "1.2 * nw + .25 * ul",
    "smile": "max(max(.95 * lc, .8 * ul), .6 * nw)", "undereye": "max(max(cr, .7 * lt), .5 * lc)", "chin": "1.1 * ch", "pucker": "pk"}
_KEYS = {"ir": "inner_brow_raiser_%s", "ora": "outer_brow_raiser_%s", "bl": "brow_lowerer_%s", "nw": "nose_wrinkler_%s", "cr": "cheek_raiser_%s", "lt": "lid_tightener_%s",
         "lc": "lip_corner_puller_%s", "ul": "upper_lip_raiser_%s", "ch": "chin_raiser_b", "pk": "lip_pucker_%s"}


def _drive(sock, expr, side, keys):
    d = sock.driver_add("default_value").driver
    for n, k in _KEYS.items():
        k = k % side if "%s" in k else k
        if k not in keys.key_blocks or not any(t == n for t in expr.replace("(", " ").replace(")", " ").replace(",", " ").split()):
            continue
        v = d.variables.new()
        v.name = n
        v.targets[0].id_type = "KEY"
        v.targets[0].id = keys
        v.targets[0].data_path = f'key_blocks["{k}"].value'
    d.expression = f"min(1.1, max(0, {expr}))"


def _skin_material(mat, folder, info, head):
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    N, L = t.nodes.new, t.links.new
    img = lambda f, srgb, x, y: _image(N, folder, f, srgb, x, y)
    out, bsdf = N("ShaderNodeOutputMaterial"), N("ShaderNodeBsdfPrincipled")
    out.location, bsdf.location = (700, 0), (380, 0)
    L(bsdf.outputs[0], out.inputs[0])
    I = bsdf.inputs
    pick = lambda *n: next((I[x] for x in n if x in I), None)
    L(img("skin_color", True, -500, 400).outputs[0], I["Base Color"])
    L(img("skin_roughness", False, -500, 100).outputs[0], I["Roughness"])
    pick("Subsurface Weight", "Subsurface").default_value = .16 if "Subsurface Weight" in I else .08
    I["Subsurface Radius"].default_value = (1, .35, .2)
    if "Subsurface Scale" in I:
        I["Subsurface Scale"].default_value = .0035
    I["IOR"].default_value = 1.4
    cav, m = img("skin_cavity", False, -500, -200), N("ShaderNodeMath")
    m.operation, m.location = "MULTIPLY", (0, -200)
    m.inputs[1].default_value = .5
    L(cav.outputs[0], m.inputs[0])
    L(m.outputs[0], pick("Specular IOR Level", "Specular"))
    nm = N("ShaderNodeNormalMap")
    nm.location = (0, -420)
    L(img("skin_normal", False, -500, -500).outputs[0], nm.inputs["Color"])
    # wrinkles: each map is centred on grey, scaled by its muscles, masked to its half of the face, then summed into one bump
    keys = head.data.shape_keys
    geo, sep = N("ShaderNodeUVMap"), N("ShaderNodeSeparateXYZ")
    geo.location, sep.location = (-1500, -900), (-1320, -900)
    L(geo.outputs[0], sep.inputs[0])
    left = N("ShaderNodeMapRange")
    left.location = (-1140, -900)
    left.inputs["From Min"].default_value, left.inputs["From Max"].default_value = .488, .512
    L(sep.outputs[0], left.inputs["Value"])
    total = None
    for i, c in enumerate(info["creases"]):
        y = -900 - i * 280
        im, mix, sub, mul = img("wrinkle_" + c, False, -900, y), N("ShaderNodeMix"), N("ShaderNodeMath"), N("ShaderNodeMath")
        mix.data_type, sub.operation, mul.operation = "FLOAT", "SUBTRACT", "MULTIPLY"
        mix.location, sub.location, mul.location = (-600, y - 120), (-600, y), (-400, y)
        sub.inputs[1].default_value = .5
        L(left.outputs[0], mix.inputs[0])
        if keys:
            _drive(mix.inputs[2], _CREASE[c], "r", keys)
            _drive(mix.inputs[3], _CREASE[c], "l", keys)
        L(im.outputs[0], sub.inputs[0])
        L(sub.outputs[0], mul.inputs[0])
        L(mix.outputs[0], mul.inputs[1])
        if total is None:
            total = mul
        else:
            a = N("ShaderNodeMath")
            a.location = (-200, y)
            L(total.outputs[0], a.inputs[0])
            L(mul.outputs[0], a.inputs[1])
            total = a
    bump = N("ShaderNodeBump")
    bump.location = (200, -500)
    bump.inputs["Distance"].default_value = info["displacement_mm"] / 1000
    L(total.outputs[0], bump.inputs["Height"])
    L(nm.outputs[0], bump.inputs["Normal"])
    L(bump.outputs[0], I["Normal"])


def _image(new, folder, name, srgb, x, y):
    n = new("ShaderNodeTexImage")
    n.location, n.label = (x, y), name
    n.image = bpy.data.images.load(os.path.join(folder, "maps", name + ".png"), check_existing=True)
    n.image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    n.image.pack()
    return n


def _hair_material(name, color):
    m = bpy.data.materials.new("Headcast " + name)
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    o, h = t.nodes.new("ShaderNodeOutputMaterial"), t.nodes.new("ShaderNodeBsdfHairPrincipled")
    o.location = (300, 0)
    t.links.new(h.outputs[0], o.inputs[0])
    if hasattr(h, "parametrization"):
        h.parametrization = "COLOR"
    h.inputs["Color"].default_value = (*[max(.002, c) for c in color], 1)
    h.inputs["Roughness"].default_value = .28
    h.inputs["Radial Roughness"].default_value = .4
    if "Random Roughness" in h.inputs:
        h.inputs["Random Roughness"].default_value = .15
    return m


def _stick_group():
    """Geometry nodes that carry curves along with the animated skin."""
    g = bpy.data.node_groups.get("Headcast hair on skin")
    if g:
        return g
    g = bpy.data.node_groups.new("Headcast hair on skin", "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    a, d, b = g.nodes.new("NodeGroupInput"), g.nodes.new("GeometryNodeDeformCurvesOnSurface"), g.nodes.new("NodeGroupOutput")
    d.location, b.location = (200, 0), (400, 0)
    g.links.new(a.outputs[0], d.inputs[0])
    g.links.new(d.outputs[0], b.inputs[0])
    return g


def import_kit(context, path):
    import numpy as np
    folder = tempfile.mkdtemp(prefix="headcast_")
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():  # only the names a kit contains, never a path that climbs out
            if n in ("kit.json", "head.glb", "hair.bin") or (n.startswith("maps/") and n.endswith(".png") and "/" not in n[5:] and ".." not in n):
                z.extract(n, folder)
    with open(os.path.join(folder, "kit.json"), encoding="utf-8") as f:
        info = json.load(f)
    if info.get("format") != "headcast-kit":
        raise ValueError("This zip is not a Headcast kit")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, "head.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    head = next(o for o in new if o.type == "MESH" and any(m and m.name.startswith("GNM_Skin") for m in o.data.materials))
    head.name = "Headcast Head"
    rig = next((o for o in new if o.type == "ARMATURE"), None)
    for m in head.data.materials:
        if m and m.name.startswith("GNM_Skin"):
            _skin_material(m, folder, info, head)
        if m and m.name.startswith("GNM_Cornea"):
            m.use_nodes = True
            t = m.node_tree
            t.nodes.clear()
            o, x, a, b, f = (t.nodes.new(n) for n in ("ShaderNodeOutputMaterial", "ShaderNodeMixShader", "ShaderNodeBsdfTransparent", "ShaderNodeBsdfGlossy", "ShaderNodeFresnel"))
            b.inputs["Roughness"].default_value, f.inputs["IOR"].default_value = .03, 1.38
            for u, v in ((f.outputs[0], x.inputs[0]), (a.outputs[0], x.inputs[1]), (b.outputs[0], x.inputs[2]), (x.outputs[0], o.inputs[0])):
                t.links.new(u, v)
    if hasattr(head, "add_rest_position_attribute"):
        head.add_rest_position_attribute = True
    # eyes and teeth reuse the same UV square, so hair roots get a map where only the skin is inside it
    me, src = head.data, head.data.uv_layers.active
    src_name, co = src.name, np.empty(len(me.loops) * 2, "f4")
    src.data.foreach_get("uv", co)
    slot, tot = np.empty(len(me.polygons), "i4"), np.empty(len(me.polygons), "i4")
    me.polygons.foreach_get("material_index", slot)
    me.polygons.foreach_get("loop_total", tot)
    skin = next(i for i, m in enumerate(me.materials) if m and m.name.startswith("GNM_Skin"))
    co = co.reshape(-1, 2)
    co[np.repeat(slot, tot) != skin] += 3
    lay = me.uv_layers.new(name="Hair roots", do_init=False)
    lay.data.foreach_set("uv", co.ravel())
    me.uv_layers.active = me.uv_layers[src_name]
    uvname, raw = "Hair roots", np.fromfile(os.path.join(folder, "hair.bin"), "<f4")
    for h in info["hair"]:
        n, k, at = h["n"], h["k"], h["at"] // 4
        pts, uv, rad = raw[at:at + n * k * 3].reshape(-1, 3), raw[at + n * k * 3:at + n * k * 3 + n * 2].reshape(-1, 2), raw[at + n * k * 3 + n * 2:at + n * k * 3 + n * 2 + n * k]
        p = np.stack([pts[:, 0], -pts[:, 2], pts[:, 1]], 1)  # Y up to Z up
        c = bpy.data.hair_curves.new("Headcast " + h["name"])
        c.add_curves([k] * n)
        c.attributes["position"].data.foreach_set("vector", p.astype("f4").ravel())
        (c.attributes.get("radius") or c.attributes.new("radius", "FLOAT", "POINT")).data.foreach_set("value", rad)
        c.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE").data.foreach_set("vector", uv.astype("f4").ravel())
        c.materials.append(_hair_material(h["name"], h["color"]))
        c.surface, c.surface_uv_map = head, uvname
        o = bpy.data.objects.new("Headcast " + h["name"], c)
        for col in head.users_collection:
            col.objects.link(o)
        o.parent = head
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.modifiers.new("Follow skin", "NODES").node_group = _stick_group()
    r = context.scene.cycles if hasattr(context.scene, "cycles") else None
    if r and hasattr(context.scene, "cycles_curves"):
        context.scene.cycles_curves.shape = "RIBBONS"
    if rig:
        context.scene.headcast_rig = rig
    return head


class HC_OT_kit(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.import_kit", "Import kit", "Build the head, skin, wrinkles and hair from a Headcast Blender kit (.zip)"
    bl_options = {"REGISTER", "UNDO"}
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.zip", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            import_kit(context, self.filepath)
        except (OSError, ValueError, KeyError, StopIteration, zipfile.BadZipFile) as e:
            self.report({"ERROR"}, f"The kit could not be opened: {e}")
            return {"CANCELLED"}
        self.report({"INFO"}, "Headcast kit ready. Use Cycles for the best skin and hair.")
        return {"FINISHED"}


class HC_PT_panel(bpy.types.Panel):
    bl_label, bl_idname, bl_space_type, bl_region_type, bl_category = "Headcast Link", "HC_PT_panel", "VIEW_3D", "UI", "Headcast"

    def draw(self, context):
        c, s = self.layout.column(), context.scene
        on = _state["server"] is not None
        c.operator("headcast.import_kit", icon="IMPORT")
        c.separator()
        c.operator("headcast.stop" if on else "headcast.start", icon="PAUSE" if on else "PLAY")
        c.label(text=f"Frames received: {_state['seen']}" if on else "Not listening")
        c.prop(s, "headcast_rig")
        c.prop(s, "headcast_strength", slider=True)
        c.prop(s, "headcast_record")
        if s.headcast_record:
            c.label(text="Press Space to play and record")


CLS = (HC_OT_start, HC_OT_stop, HC_OT_kit, HC_PT_panel)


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
