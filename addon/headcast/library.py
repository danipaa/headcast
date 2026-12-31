"""The character library: one folder, one .blend and one picture per person, shown in Blender's Asset Browser."""
import json, os, re
import bpy
import bpy.utils.previews
from . import person

NAME = "Headcast"
_pcoll = None


def prefs():
    a = bpy.context.preferences.addons.get(__package__)
    return a.preferences if a else None


def folder():
    p = prefs()
    d = bpy.path.abspath(p.folder) if p and p.folder else os.path.join(os.path.expanduser("~"), "Documents", "Headcast Library")
    os.makedirs(d, exist_ok=True)
    return d


def register_library():
    """Blender's own Asset Browser shows this folder, with drag and drop."""
    L, d = bpy.context.preferences.filepaths.asset_libraries, folder()
    l = next((x for x in L if x.name == NAME), None)
    if l is None:
        try:
            l = L.new(name=NAME, directory=d)
        except (TypeError, RuntimeError):
            bpy.ops.preferences.asset_library_add(directory=d)
            l = L[-1]
            l.name = NAME
    l.path = d
    if hasattr(l, "import_method"):
        l.import_method = "APPEND"
    return l


def safe(n):
    return re.sub(r"[^\w .-]+", "", n).strip()[:60] or "Person"


def people():
    d = folder()
    return sorted((f[:-6] for f in os.listdir(d) if f.endswith(".blend")), key=str.lower)


def picture(n):
    p = os.path.join(folder(), n + ".jpg")
    return p if os.path.exists(p) else None


def previews():
    """Pictures for the panel, read again when a file changes."""
    global _pcoll
    if _pcoll is None:
        _pcoll = bpy.utils.previews.new()
    out = []
    for i, n in enumerate(people()):
        p = picture(n)
        if p:
            k = f"{n}:{os.path.getmtime(p)}"
            ic = (_pcoll.get(k) or _pcoll.load(k, p, "IMAGE")).icon_id
        else:
            ic = "ARMATURE_DATA"
        out.append((n, n, "", ic, i))
    previews.keep = out
    return out or [("", "Nothing here yet", "", "INFO", 0)]


def write(col, name, jpg=None):
    """Save a collection as a person in the library, marked as an asset."""
    d, old = folder(), col.name
    n = safe(name)
    if jpg:
        with open(os.path.join(d, n + ".jpg"), "wb") as f:
            f.write(jpg)
    col.name = n
    col.asset_mark()
    col.asset_data.description = "Made with Headcast"
    if hasattr(col.asset_data, "tags"):
        col.asset_data.tags.new("Headcast", skip_if_exists=True)
    p = picture(n)
    if p:
        with bpy.context.temp_override(id=col):
            try:
                bpy.ops.ed.lib_id_load_custom_preview(filepath=p)
            except RuntimeError:
                pass  # no picture is better than no person
    path = os.path.join(d, n + ".blend")
    try:
        bpy.data.libraries.write(path, {col}, fake_user=True, compress=True)
    finally:
        col.asset_clear()
        col.name = old
    return path


def store_blend(raw, name, jpg=None, keep=True):
    """A .blend from the website becomes a library person. With keep, the person also stands in the open scene."""
    import tempfile
    t = os.path.join(tempfile.mkdtemp(prefix="headcast_"), safe(name) + ".blend")
    with open(t, "wb") as f:
        f.write(raw)
    try:
        rig = person.append(t, bpy.context, safe(name))
    finally:
        os.remove(t)
        os.rmdir(os.path.dirname(t))
    col = rig.users_collection[0]
    write(col, name, jpg)
    refresh()
    if keep:
        return rig
    remove(rig)
    return None


def remove(rig):
    col = rig.users_collection[0]
    for o in [rig, *rig.children_recursive]:
        bpy.data.objects.remove(o)
    if not col.objects and col is not bpy.context.scene.collection:
        bpy.data.collections.remove(col)
    bpy.data.orphans_purge(do_recursive=True)


def add(context, name):
    return person.append(os.path.join(folder(), name + ".blend"), context, name)


def shoot(rig):
    """A small portrait of this person for the library card, drawn with the viewport."""
    import math, tempfile
    from mathutils import Vector
    s = bpy.context.scene
    r, was = s.render, None
    cam = bpy.data.cameras.new("HC card")
    o = bpy.data.objects.new("HC card", cam)
    s.collection.objects.link(o)
    b = rig.matrix_world @ rig.data.bones["head"].head_local
    at = b + Vector((0, 0, .075 * rig.scale.z))
    o.location = at + Vector((.42, -1.15, .06)) * rig.scale.z
    o.rotation_euler = (at - o.location).to_track_quat("-Z", "Y").to_euler()
    cam.lens = 105
    keep = (s.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.image_settings.file_format, r.engine)
    p = os.path.join(tempfile.mkdtemp(prefix="headcast_"), "card.jpg")
    hidden = [x for x in s.objects if x.type in {"MESH", "CURVES"} and person.rig_of(x) is not rig and not x.hide_render]
    try:
        for x in hidden:
            x.hide_render = True
        s.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath = o, 320, 372, 100, p
        r.image_settings.file_format = "JPEG"
        try:
            r.engine = "BLENDER_EEVEE"
        except TypeError:
            r.engine = "BLENDER_EEVEE_NEXT"
        bpy.ops.render.render(write_still=True)
        with open(p, "rb") as f:
            return f.read()
    except (RuntimeError, OSError):
        return None
    finally:
        for x in hidden:
            x.hide_render = False
        s.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, r.image_settings.file_format, r.engine = keep
        bpy.data.objects.remove(o)
        bpy.data.cameras.remove(cam)


def refresh():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "FILE_BROWSER" and a.ui_type == "ASSETS":
                with bpy.context.temp_override(window=w, area=a):
                    try:
                        bpy.ops.asset.library_refresh()
                    except RuntimeError:
                        pass
            a.tag_redraw()


@bpy.app.handlers.persistent
def landed(scene, _=None):
    """A person dropped from the Asset Browser arrives as one locked empty. Swap it for the real rig, so everything can be changed."""
    for o in list(bpy.context.view_layer.objects):
        c = o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection
        if c and any(person.rig_of(x) is x for x in c.objects) and o.name not in _seen:
            _seen.add(o.name)
            bpy.app.timers.register(lambda n=o.name: _free(n), first_interval=.1)


_seen = set()


def _free(n):
    if bpy.context.mode != "OBJECT":
        return .3
    o = bpy.data.objects.get(n)
    _seen.discard(n)
    if not o or not o.instance_collection:
        return None
    c, M = o.instance_collection, o.matrix_world.copy()
    if c.library or c.override_library:
        return None  # linked on purpose: leave it alone
    s = bpy.context.scene
    if any(x.name in s.objects for x in c.objects):  # the same person is already standing here: copy
        c = _copy(c)
    else:
        s.collection.children.link(c)
    rig = next(x for x in c.objects if person.rig_of(x) is x)
    rig.location.x, rig.location.y = M.translation.x, M.translation.y
    rig.location.z += M.translation.z
    bpy.data.objects.remove(o)
    if c.asset_data:
        c.asset_clear()
    for x in bpy.context.view_layer.objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    return None


def _copy(c):
    new, m = bpy.data.collections.new(c.name), {}
    for x in c.objects:
        y = x.copy()
        if x.data:
            y.data = x.data.copy()
        m[x] = y
        new.objects.link(y)
    for x, y in m.items():
        if x.parent in m:
            y.parent = m[x.parent]
            y.matrix_parent_inverse = x.matrix_parent_inverse.copy()
        for md in y.modifiers:
            if md.type == "ARMATURE" and md.object in m:
                md.object = m[md.object]
    bpy.context.scene.collection.children.link(new)
    return new


def close():
    global _pcoll
    if _pcoll is not None:
        bpy.utils.previews.remove(_pcoll)
        _pcoll = None
