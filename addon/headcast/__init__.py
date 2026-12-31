"""Headcast for Blender: create people, track faces, and trade characters and live motion with the Headcast website."""
import os, webbrowser
import bpy
import numpy as np
from . import gnm, library, link, person, props, skin_layers, solver, track

SITE = "https://headcast.vercel.app"


class HCPrefs(bpy.types.AddonPreferences):
    bl_idname = __package__
    folder: bpy.props.StringProperty(name="Character library", subtype="DIR_PATH", description="Empty means Documents / Headcast Library", update=lambda s, c: library.register_library())
    listen: bpy.props.BoolProperty(name="Start the website link when Blender opens", default=False)

    def draw(self, context):
        c = self.layout.column()
        c.prop(self, "folder")
        c.prop(self, "listen")


def said(op, e):
    op.report({"ERROR"}, str(e) or type(e).__name__)
    return {"CANCELLED"}


class Op:
    bl_options = {"REGISTER", "UNDO"}


class OnPerson(Op):
    @classmethod
    def poll(cls, context):
        return person.current(context) is not None


class HC_OT_new(Op, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.new", "New person", "Add a rigged person with skin, hair, body and expressions"
    kind: bpy.props.EnumProperty(items=[("RANDOM", "Someone new", "A different person every time"), ("AVERAGE", "Average", "A neutral start")], default="RANDOM", options={"SKIP_SAVE"})

    def execute(self, context):
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        rig = person.new(context)
        rng = np.random.default_rng()
        person.dress(rig, person.random_look(rng) if self.kind == "RANDOM" else {"build": "Average", "hair": {"style": "crop"}, "skin": {}})
        person.flush()
        context.scene.headcast_rig = rig
        view(context)
        return {"FINISHED"}


def view(context):
    for a in context.screen.areas if context.screen else ():
        if a.type == "VIEW_3D" and a.spaces.active.shading.type == "SOLID":
            a.spaces.active.shading.type = "MATERIAL"


class HC_OT_reroll(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.reroll", "Someone else", "Turn this person into a different one, keeping the rig and its motion"

    def execute(self, context):
        person.dress(person.current(context), person.random_look(np.random.default_rng()))
        return {"FINISHED"}


class HC_OT_preset(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.preset", "Use a ready person", "Give this rig the look of a ready-made person"
    name: bpy.props.StringProperty()

    def execute(self, context):
        person.dress(person.current(context), person.data("presets")["people"][self.name])
        return {"FINISHED"}


class HC_MT_people(bpy.types.Menu):
    bl_idname, bl_label = "HC_MT_people", "Ready people"

    def draw(self, context):
        for n in person.data("presets")["people"]:
            self.layout.operator("headcast.preset", text=n).name = n


class HC_OT_tone(OnPerson, bpy.types.Operator):
    bl_idname, bl_label = "headcast.tone", "Skin tone"
    name: bpy.props.StringProperty()

    def execute(self, context):
        p, t = person.current(context).headcast, person.data("presets")["tones"][self.name]
        p.quiet = True
        p.tone, p.blood, p.yellow = t["tone"], t["blood"], t["yellow"]
        p.quiet = False
        person.apply_skin(person.current(context))
        return {"FINISHED"}


class HC_OT_type(OnPerson, bpy.types.Operator):
    bl_idname, bl_label = "headcast.type", "Body type"
    name: bpy.props.StringProperty()

    def execute(self, context):
        r, P = person.current(context), person.data("presets")
        r.headcast.quiet = True
        for k in P["range"]:
            setattr(r.headcast, person.prop(k), P["types"][self.name].get(k, 0))
        r.headcast.sex = r.headcast.fat = 0
        r.headcast.quiet = False
        person.apply_shape(r)
        return {"FINISHED"}


class HC_OT_adopt(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.adopt", "Make sliders work", "This person came from the website. Measure the face so the sliders below can change it"

    def execute(self, context):
        r = person.current(context)
        person.get_id(r)
        person.sync(r)
        return {"FINISHED"}


# ---- library
class HC_OT_save(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.save", "Save to library", "Keep this person in the Headcast library, ready to drag into any scene"
    name: bpy.props.StringProperty(name="Name")

    def invoke(self, context, event):
        r = person.current(context)
        self.name = r.users_collection[0].name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        r = person.current(context)
        person.flush()
        library.register_library()
        col = r.users_collection[0]
        if col is context.scene.collection:
            return said(self, "Move this person into a collection of their own first.")
        library.write(col, self.name, library.shoot(r))
        library.refresh()
        self.report({"INFO"}, f"{library.safe(self.name)} is in your library")
        return {"FINISHED"}


class HC_OT_add(Op, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.add", "Add to scene", "Bring the chosen person in as real, editable objects"

    def execute(self, context):
        n = context.window_manager.headcast_pick
        if not n:
            return said(self, "The library is empty. Save a person first, or send one from the website.")
        try:
            context.scene.headcast_rig = library.add(context, n)
        except (OSError, StopIteration) as e:
            return said(self, f"{n} could not be opened: {e}")
        view(context)
        return {"FINISHED"}


class HC_OT_browser(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.browser", "Open library to drag from", "Show the Headcast library in Blender's Asset Browser. Drag a person into the 3D view"

    def execute(self, context):
        library.register_library()
        win = context.window
        a = next((x for x in win.screen.areas if x.type == "FILE_BROWSER" and x.ui_type == "ASSETS"), None)
        if a is None:
            v = context.area if context.area and context.area.type == "VIEW_3D" else next(x for x in win.screen.areas if x.type == "VIEW_3D")
            was = set(win.screen.areas)
            with context.temp_override(area=v, region=next(r for r in v.regions if r.type == "WINDOW")):
                bpy.ops.screen.area_split(direction="HORIZONTAL", factor=.3)
            a = next(iter(set(win.screen.areas) - was), None) or v
            a.ui_type = "ASSETS"

        def pick():
            s = a.spaces.active
            if s.params is None:
                return .1
            for k in ("asset_library_reference", "asset_library_ref"):
                if hasattr(s.params, k):
                    setattr(s.params, k, library.NAME)
            if hasattr(s.params, "import_method"):
                s.params.import_method = "APPEND"
            library.refresh()
            return None
        bpy.app.timers.register(pick, first_interval=.1)
        return {"FINISHED"}


class HC_OT_import(Op, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.import_blend", "Import a Headcast file", "Bring in a .blend that you exported from the website"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.blend", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            context.scene.headcast_rig = person.append(self.filepath, context, os.path.splitext(os.path.basename(self.filepath))[0])
        except (OSError, StopIteration):
            return said(self, "That file holds no Headcast person.")
        view(context)
        return {"FINISHED"}


# ---- website link
class HC_OT_link(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.link", "Website link", "Listen for motion and people sent from the Headcast website on this computer"

    def execute(self, context):
        on = link.state["server"] is not None
        try:
            link.stop() if on else link.start()
        except OSError:
            return said(self, "Another Blender window is already listening. Stop the link there first.")
        p = library.prefs()
        if p:
            p.listen = not on
        return {"FINISHED"}


class HC_OT_site(bpy.types.Operator):
    bl_idname, bl_label = "headcast.site", "Open Headcast"

    def execute(self, context):
        webbrowser.open(SITE)
        return {"FINISHED"}


# ---- tracking
class HC_OT_setup(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.setup", "Get the tracking parts", "Downloads the face model and two Python packages, once, about 80 MB"

    def execute(self, context):
        if not getattr(bpy.app, "online_access", True):
            return said(self, "Turn on Allow Online Access in Preferences, System first.")
        track.job("Getting the tracking parts", track.install)
        return {"FINISHED"}


class HC_OT_video(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.video", "Track a video", "Follow the face in a video and write the performance to this person as keyframes"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.mp4;*.mov;*.avi;*.mkv;*.webm;*.m4v", options={"HIDDEN"})
    fit: bpy.props.BoolProperty(name="Also copy the face shape", description="Give this person the head shape seen in the video", default=False)
    smooth: bpy.props.FloatProperty(name="Smoothing", default=1, min=0, max=3)
    careful: bpy.props.BoolProperty(name="Look twice at every frame", description="Steadier lips, half the speed", default=True)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        s = context.scene
        track.stop_live()
        track.video_job(person.current(context), bpy.path.abspath(self.filepath), s.frame_current, self.fit, self.smooth, s.render.fps / s.render.fps_base, self.careful)
        return {"FINISHED"}


class HC_OT_photo(OnPerson, bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.photo", "Face from a photo", "Shape this person's head like the face in a photo"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_image: bpy.props.BoolProperty(default=True, options={"HIDDEN"})
    filter_folder: bpy.props.BoolProperty(default=True, options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        track.photo_job(person.current(context), bpy.path.abspath(self.filepath))
        return {"FINISHED"}


class HC_OT_webcam(bpy.types.Operator):
    bl_idname, bl_label, bl_description = "headcast.webcam", "Webcam", "Your face drives this person live"

    @classmethod
    def poll(cls, context):
        return track.state["live"] is not None or person.current(context) is not None

    def execute(self, context):
        if track.state["live"]:
            track.stop_live()
            return {"FINISHED"}
        track.libs()
        try:
            track.start_live(person.current(context), context.scene.headcast_camera, context.scene.headcast_fit)
        except Exception as e:
            return said(self, e)
        return {"FINISHED"}


class HC_OT_stop(bpy.types.Operator):
    bl_idname, bl_label = "headcast.stop", "Stop"

    def execute(self, context):
        track.state["stop"] = True
        return {"FINISHED"}


# ---------------------------------------------------------------- panels
class Panel:
    bl_space_type, bl_region_type, bl_category = "VIEW_3D", "UI", "Headcast"


class HC_PT_main(Panel, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_main", "Headcast"

    def draw(self, context):
        c, r = self.layout.column(align=False), person.current(context)
        c.scale_y = 1.15
        q = c.row(align=True)
        q.operator("headcast.new", icon="ADD").kind = "RANDOM"
        q.operator("headcast.new", text="", icon="USER").kind = "AVERAGE"
        if r:
            c.label(text=r.users_collection[0].name if r.users_collection else r.name, icon="OUTLINER_OB_ARMATURE")
            q = c.row(align=True)
            q.operator("headcast.reroll", icon="FILE_REFRESH")
            q.menu("HC_MT_people", text="Ready people")
        c.operator("headcast.site", icon="URL")


class HC_PT_library(Panel, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_library", "Library"

    def draw(self, context):
        c, w = self.layout.column(), context.window_manager
        c.template_icon_view(w, "headcast_pick", show_labels=True, scale=6, scale_popup=5)
        c.prop(w, "headcast_pick", text="")
        c.operator("headcast.add", icon="IMPORT")
        c.operator("headcast.browser", icon="ASSET_MANAGER")
        c.separator()
        c.operator("headcast.save", icon="FILE_TICK")
        c.operator("headcast.import_blend", icon="FILE_FOLDER")


class HC_PT_link(Panel, bpy.types.Panel):
    bl_idname, bl_label, bl_options = "HC_PT_link", "Live from the website", {"DEFAULT_CLOSED"}

    def draw(self, context):
        c, s = self.layout.column(), context.scene
        on = link.state["server"] is not None
        c.operator("headcast.link", text="Stop link" if on else "Start link", icon="PAUSE" if on else "PLAY", depress=on)
        c.label(text=f"Frames received: {link.state['seen']}" if on else "Not listening")
        perform(c, s)


def perform(c, s):
    c.prop(s, "headcast_rig")
    c.prop(s, "headcast_strength", slider=True)
    c.prop(s, "headcast_record")
    if s.headcast_record:
        c.label(text="Press Space to play and record")


class HC_PT_track(Panel, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_track", "Face tracking"

    def draw(self, context):
        c, s, t = self.layout.column(), context.scene, track.state
        if t["busy"]:
            c.label(text=t["note"])
            if hasattr(c, "progress"):
                c.progress(factor=max(0., min(1., t["p"])), text=f"{t['p'] * 100:.0f}%")
            c.operator("headcast.stop", icon="X")
            return
        if t["error"]:
            b = c.box().column(align=True)
            for l in wrap(t["error"]):
                b.label(text=l)
        if not track.ready():
            c.operator("headcast.setup", icon="IMPORT")
            c.label(text="Once, about 80 MB")
            return
        live = t["live"] is not None
        c.operator("headcast.webcam", text="Stop webcam" if live else "Start webcam", icon="PAUSE" if live else "OUTLINER_OB_CAMERA", depress=live)
        if live:
            c.label(text=f"{t['note']}, {t['fps']:.0f} a second" if t["fps"] else t["note"])
        q = c.row()
        q.enabled = not live
        q.prop(s, "headcast_fit")
        q.prop(s, "headcast_camera")
        c.separator()
        c.operator("headcast.video", icon="FILE_MOVIE")
        c.operator("headcast.photo", icon="IMAGE_DATA")
        if t["note"] and not live:
            c.label(text=t["note"])
        if live:
            perform(c, s)


def wrap(s, n=38):
    out = [""]
    for w in s.split():
        if len(out[-1]) + len(w) > n:
            out.append("")
        out[-1] = (out[-1] + " " + w).strip()
    return out[:6]


class Of(Panel):
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return person.current(context) is not None


class HC_PT_face(Of, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_face", "Face"

    def draw(self, context):
        r = person.current(context)
        if "hc_id" not in r:
            self.layout.operator("headcast.adopt", icon="CON_SIZELIKE")
            return
        g = None
        for n, f in person.features().items():
            if f["group"] != g:
                g = f["group"]
                c = self.layout.column(align=True)
                c.label(text=g)
            c.prop(r.headcast, person.prop(n), slider=True)


class HC_PT_body(Of, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_body", "Body"

    def draw(self, context):
        r, P = person.current(context), person.data("presets")
        if "hc_id" not in r:
            self.layout.operator("headcast.adopt", icon="CON_SIZELIKE")
            return
        g = self.layout.grid_flow(columns=3, align=True)
        for n in P["types"]:
            g.operator("headcast.type", text=n).name = n
        c = self.layout.column(align=True)
        c.prop(r.headcast, "sex", slider=True)
        c.prop(r.headcast, "fat", slider=True)
        c = self.layout.column(align=True)
        for n in P["range"]:
            c.prop(r.headcast, person.prop(n), slider=True)


class HC_PT_skin(Of, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_skin", "Skin and eyes"

    def draw(self, context):
        r = person.current(context)
        p = r.headcast
        if next(iter(person.skin_nodes(r)), None) is None:
            self.layout.label(text="Skin painted on the website")
            return
        g = self.layout.grid_flow(columns=3, align=True)
        for n in person.data("presets")["tones"]:
            g.operator("headcast.tone", text=n).name = n
        for ks in (("tone", "blood", "yellow"), ("redness", "cool", "marks"), ("wrinkles", "pores", "grain"), ("oil", "dry", "scatter", "cavity")):
            c = self.layout.column(align=True)
            for k in ks:
                c.prop(p, k, slider=True)
        self.layout.prop(p, "eye")


class HC_PT_hair(Of, bpy.types.Panel):
    bl_idname, bl_label = "HC_PT_hair", "Hair and beard"

    def draw(self, context):
        p = person.current(context).headcast
        c = self.layout.column()
        for k in ("hair", "beard", "brows"):
            c.prop(p, k)
        c = self.layout.column(align=True)
        for k in ("length", "density", "thickness", "grey"):
            c.prop(p, k, slider=True)
        c = self.layout.column()
        for k in ("hair_color", "beard_color", "brow_color"):
            c.prop(p, k)
        c = self.layout.column(align=True)
        c.prop(p, "ombre", slider=True)
        if p.ombre:
            c.prop(p, "ombre_from", slider=True)
            c.prop(p, "ombre_color")
        c.prop(p, "highlights", slider=True)
        if p.highlights:
            c.prop(p, "highlight_color")


CLS = (HCPrefs, props.HCPerson, HC_OT_new, HC_OT_reroll, HC_OT_preset, HC_MT_people, HC_OT_tone, HC_OT_type, HC_OT_adopt, HC_OT_save, HC_OT_add, HC_OT_browser, HC_OT_import, HC_OT_link, HC_OT_site,
       HC_OT_setup, HC_OT_video, HC_OT_photo, HC_OT_webcam, HC_OT_stop, HC_PT_main, HC_PT_library, HC_PT_track, HC_PT_link, HC_PT_face, HC_PT_body, HC_PT_skin, HC_PT_hair)


def _late():
    """Things Blender does not allow while add-ons are still loading."""
    try:
        library.register_library()
        p = library.prefs()
        if p and p.listen:
            link.start()
    except (OSError, RuntimeError, AttributeError) as e:
        print("Headcast:", e)
    return None


def register():
    for x in CLS:
        bpy.utils.register_class(x)
    S, W = bpy.types.Scene, bpy.types.WindowManager
    bpy.types.Object.headcast = bpy.props.PointerProperty(type=props.HCPerson)
    S.headcast_rig = bpy.props.PointerProperty(name="Who", type=bpy.types.Object, poll=lambda _, o: person.rig_of(o) is o)
    S.headcast_strength = bpy.props.FloatProperty(name="Strength", default=1, min=0, max=2)
    S.headcast_record = bpy.props.BoolProperty(name="Record keyframes", description="While the timeline plays, live motion is written as keys")
    S.headcast_camera = bpy.props.IntProperty(name="Camera", default=0, min=0, max=9)
    S.headcast_fit = bpy.props.BoolProperty(name="Copy my face", description="The person also takes the shape of your head, and keeps learning as you turn", default=False)
    W.headcast_pick = bpy.props.EnumProperty(name="Person", items=lambda s, c: library.previews())
    bpy.app.handlers.depsgraph_update_post.append(library.landed)
    bpy.app.timers.register(_late, first_interval=.5)


def unregister():
    track.stop_live()
    track.state["stop"] = True
    link.stop()
    if library.landed in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(library.landed)
    library.close()
    for n in ("rig", "strength", "record", "camera", "fit"):
        delattr(bpy.types.Scene, "headcast_" + n)
    del bpy.types.WindowManager.headcast_pick
    del bpy.types.Object.headcast
    for x in reversed(CLS):
        bpy.utils.unregister_class(x)
