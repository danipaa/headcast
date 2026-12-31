"""A Headcast person inside Blender: shape, body, skin and hair from sliders, on one rig."""
import json, os, re
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.kdtree import KDTree
from . import gnm, skin_layers

ARM = ("neck", "head", "left_eye", "right_eye")
_cache = {}


def data(name):
    if name not in _cache:
        with open(gnm.path(name + ".json"), encoding="utf-8") as f:
            _cache[name] = json.load(f)
    return _cache[name]


def body():
    if "body" not in _cache:
        _cache["body"] = gnm.Body()
    return _cache["body"]


def lin(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255 if isinstance(h, str) else np.asarray(h, float)
    return skin_layers.to_linear(c) if isinstance(h, str) else c


# ---------------------------------------------------------------- finding the parts
def rig_of(o):
    """The Headcast rig that an object belongs to."""
    while o:
        if o.type == "ARMATURE" and "left_eye" in o.data.bones and "head" in o.data.bones:
            return o
        o = o.parent
    return None


def current(context):
    r = rig_of(context.object) if context.object else None
    return r or next((o for o in context.scene.objects if rig_of(o) is o), None)


def part(rig, name):
    return next((c for c in rig.children if re.match(rf"{name}(\.\d+)?$", c.name)), None)


def cos(coll, n=None):
    a = np.empty(len(coll) * 3, "f4")
    coll.foreach_get("co", a)
    return a.reshape(-1, 3)


# ---------------------------------------------------------------- shape
def lids(m):
    return m.expression(m.ix["eyes_closed_l"]) * .1 + m.expression(m.ix["eyes_closed_r"]) * .1


def get_id(rig):
    """The person's 126 head numbers. A head that came from the website is measured once."""
    if "hc_id" in rig:
        return np.array(rig["hc_id"], "f4")
    m = gnm.head()
    h = part(rig, "Head")
    kb = h.data.shape_keys.key_blocks if h.data.shape_keys else None
    N = gnm.yup_(cos(kb[0].data if kb else h.data.vertices))
    i, left = m.solve_id(N)
    rig["hc_id"], rig["hc_left"] = i.tolist(), left.astype("f4").tobytes()
    return i


def neutral(rig, i):
    m = gnm.head()
    N = m.neutral(i)
    left = rig.get("hc_left")
    return N + (np.frombuffer(left, "f4").reshape(-1, 3) if left else lids(m))


def total(rig):
    P, p = data("presets"), rig.headcast
    o = {k: getattr(p, prop(k)) for k in P["range"]}
    for v, r in ((p.sex, P["sex"]), (p.fat, P["fat"])):
        for k, x in r.items():
            o[k] = o.get(k, 0) + x * v
    o["Muscle"] = max(-.4, o["Muscle"])
    return o


def body_shape(cm, N):
    """Body and joints (metres, Y up) for these measurements, joined to this neck."""
    b, j = body(), body().meta
    v, J = b.rest.reshape(-1, 3).astype("f8"), b.joints.reshape(-1, 3).astype("f8")
    jd = b.jd.reshape(len(j["shapes"]), -1, 3)
    for k, n in enumerate(j["shapes"]):
        x = cm.get(n, 0)
        if x:
            v = v + getattr(b, "d_" + n).reshape(-1, 3) * (j["arrays"]["d_" + n]["k"] * x)
            J = J + jd[k] * x
    o, ring = j["nBody"], b.ring.astype(int)
    D = N[ring] - v[o:o + len(ring)]
    s = D.mean(0)
    f = b.fall.copy()
    f[o:] = 1
    return v + s + (D[b.near.astype(int)] - s) * f[:, None], J + s


def apply_shape(rig, i=None, quick=False):
    m = gnm.head()
    i = get_id(rig) if i is None else np.asarray(i, "f4")
    rig["hc_id"] = i.tolist()
    head = part(rig, "Head")
    N = neutral(rig, i)
    B = gnm.blender_(N).astype("f4")
    kb = head.data.shape_keys.key_blocks
    old = cos(kb[0].data)
    d = B - old
    for k in kb:
        k.data.foreach_set("co", (cos(k.data) + d).ravel())
    head.data.vertices.foreach_set("co", B.ravel())
    head.data.update()
    bo = part(rig, "Body")
    if bo:
        v, J = body_shape(total(rig), N)
        nb, ob = gnm.blender_(v).astype("f4"), cos(bo.data.vertices)
        if len(nb) == len(ob):
            bo.data.vertices.foreach_set("co", nb.ravel())
            bo.data.update()
            for n in ("Top", "Bottoms"):
                c = part(rig, n)
                if c:
                    use = _cloth(n)
                    c.data.vertices.foreach_set("co", (cos(c.data.vertices) + (nb - ob)[use]).astype("f4").ravel())
                    c.data.update()
            J[4:8] = m.joints_for(i)
            rig["hc_joints"] = gnm.blender_(J).ravel().tolist()
            z = -float(nb[:, 2].min())
            if rig.get("hc_floor", True):
                rig.location.z = z * rig.scale.z
    later(rig, "hair", .12)
    later(rig, "bones", .35)


def _cloth(n):
    k = "cloth_" + n
    if k not in _cache:
        _cache[k] = np.array(data("cloth")[n], int)
    return _cache[k]


_todo = {}


def later(rig, what, wait):
    """Slow jobs run once the slider stops."""
    import time
    _todo[(rig.name, what)] = time.time() + wait
    if not bpy.app.timers.is_registered(_run):
        bpy.app.timers.register(_run, first_interval=.05)


def _run(force=False):
    import time
    for k, t in list(_todo.items()):
        if not force and time.time() < t:
            continue
        rig = bpy.data.objects.get(k[0])
        if k[1] == "bones" and rig and not force and bpy.context.mode != "OBJECT":
            continue
        del _todo[k]
        if rig:
            {"hair": follow_hair, "bones": move_bones, "restyle": build_hair}[k[1]](rig)
    return .05 if _todo else None


def flush():
    _run(True)


def move_bones(rig):
    J = rig.get("hc_joints")
    if J is None or bpy.context.mode != "OBJECT":
        return
    J = np.array(J).reshape(-1, 3)
    names = body().meta["joints"]
    if len(rig.data.bones) != len(names):
        return
    vl = bpy.context.view_layer
    was, sel, hid = vl.objects.active, [o for o in vl.objects if o.select_get()], rig.hide_get()
    try:
        rig.hide_set(False)
        vl.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for n, p in zip(names, J):
            b = rig.data.edit_bones.get(n)
            if b:
                t = b.tail - b.head
                b.use_connect = False
                b.head = Vector(p)
                b.tail = b.head + t
        bpy.ops.object.mode_set(mode="OBJECT")
    finally:
        rig.hide_set(hid)
        vl.objects.active = was
        for o in vl.objects:
            o.select_set(o in sel)
    h = part(rig, "Hair")
    if h and h.parent_type == "BONE":
        h.matrix_parent_inverse = bone_inverse(rig)


def bone_inverse(rig):
    b = rig.data.bones["head"]
    return (b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()


# ---------------------------------------------------------------- face sliders
def features():
    return data("features")


def feature_values(i):
    mu = gnm.head().people.mu
    return {n: float(np.dot(f["q"], i - mu) / f["sd"]) for n, f in features().items()}


def set_feature(rig, n, v):
    f, i = features()[n], get_id(rig)
    now = np.dot(f["q"], i - gnm.head().people.mu) / f["sd"]
    apply_shape(rig, i + np.array(f["d"], "f4") * (v - now) * f["sd"])


def prop(n):
    return "m_" + re.sub(r"\W+", "_", n.lower())


# ---------------------------------------------------------------- skin
def tint(tone, blood, yellow):
    """Skin colour and how it answers to melanin and blood, from the website's light transport table."""
    T = data("presets")["tint"]
    a = min(23.999, max(0, tone / 3.6 * 24))
    b = min(9.999, max(0, (blood - .1) / 1.3 * 10))
    V = np.array(T["v"]).reshape(25, 11, 9)
    i, j, u, v = int(a), int(b), a % 1, b % 1
    r = (V[i, j] * (1 - v) + V[i, j + 1] * v) * (1 - u) + (V[i + 1, j] * (1 - v) + V[i + 1, j + 1] * v) * u
    return np.exp(r[:3] + np.array(T["warm"]) * (yellow - .45)), r[3:6], r[6:]


def skin_nodes(rig):
    for n in ("Head", "Body"):
        o = part(rig, n)
        for s in o.material_slots if o else ():
            t = s.material and s.material.use_nodes and s.material.node_tree.nodes.get("Headcast Skin")
            if t:
                yield t


SKIN = {"redness": "Redness", "cool": "Cool tones", "marks": "Melanin marks", "wrinkles": "Wrinkles", "pores": "Pores", "grain": "Fine grain", "oil": "Oily shine", "dry": "Dry patches", "scatter": "Light under the skin", "cavity": "Cavities"}


def apply_skin(rig):
    p = rig.headcast
    c, m, h = tint(p.tone, p.blood, p.yellow)
    for t in skin_nodes(rig):
        t.inputs["Skin tone"].default_value = (*c.tolist(), 1)
        t.inputs["Melanin response"].default_value, t.inputs["Blood response"].default_value = m.tolist(), h.tolist()
        for k, n in SKIN.items():
            t.inputs[n].default_value = getattr(p, k)
    e = part(rig, "Head")
    for s in e.material_slots if e else ():
        n = s.material and s.material.use_nodes and s.material.node_tree.nodes.get("Iris colour")
        if n:
            n.outputs[0].default_value = (*p.eye, 1)


# ---------------------------------------------------------------- hair
def strands(key):
    """Root-to-tip points (metres, Y up) on the average head, how wide, and which lock each belongs to."""
    if ("h", key) not in _cache:
        with np.load(gnm.path("hair", key + ".npz")) as z:
            P = np.cumsum(z["p"].astype("i4"), 1).astype("f4") / 4e4
            k = P.shape[1]
            _cache["r", key] = z["at"].astype(int), np.array([0, k // 3, 2 * k // 3, k - 1])
            _cache["h", key] = P, z["r"].astype("f4") / 2e6, z["l"].astype("f4") / 255
    return _cache["h", key]


def _home():
    """The average head that hair was grown on, for finding which skin point each strand point rides on."""
    if "home" not in _cache:
        m = gnm.head()
        N = m.neutral(m.people.mu)
        use = np.unique(m.vquads[:m.groups[0][2]])
        t = KDTree(len(use))
        for a in use:
            t.insert(N[a], int(a))
        t.balance()
        _cache["home"] = N, t
    return _cache["home"]


def _ride(key, P):
    if ("r", key) not in _cache:
        N, t = _home()
        n, k = P.shape[:2]
        take = [0, k // 3, 2 * k // 3, k - 1]  # four points per strand are looked up, the rest lie between
        at = np.array([[t.find(P[s, q])[1] for q in take] for s in range(n)])
        _cache["r", key] = at, np.array(take)
    return _cache["r", key]


def _moved(rig, key, P):
    N0, _ = _home()
    D = neutral(rig, get_id(rig)) - N0
    at, take = _ride(key, P)
    k = P.shape[1]
    d = D[at]
    x = np.arange(k)
    j = np.clip(np.searchsorted(take, x, "right") - 1, 0, 2)
    u = ((x - take[j]) / (take[j + 1] - take[j]))[None, :, None]
    return P + d[:, j] * (1 - u) + d[:, j + 1] * u


def plan(rig):
    p = rig.headcast
    o = []
    if p.hair != "none":
        o.append(("style_" + p.hair, max(1, round(p.density * 3)), "head"))
    if p.beard != "none":
        o.append(("beard_" + p.beard, 2, "beard"))
    if p.brows:
        o.append(("brows", 1, "brows"))
    o.append(("lashes", 1, "lashes"))
    return [x for x in o if os.path.exists(gnm.path("hair", x[0] + ".npz"))]


def _clones(P, r, lk, times, rng, kind):
    if times == 1:
        return P, r, lk
    out, k = [P], P.shape[1]
    t = np.linspace(0, 1, k)[None, :, None]
    for q in range(times - 1):  # neighbours: same path, a little beside it, wandering slowly
        a, b = rng.normal(0, 1, (len(P), 1, 3)), rng.normal(0, 1, (len(P), 1, 3))
        g = .0012 if kind == "head" else .0008
        out.append(P + (a * (1 - t) + b * t * 1.7) * g)
    return np.concatenate(out), np.tile(r, times), np.tile(lk, times)


def dyes(rig, kind, n, lk, rng):
    p = rig.headcast
    base = np.array({"head": p.hair_color, "beard": p.beard_color, "brows": p.brow_color, "lashes": [c * .35 for c in p.brow_color]}[kind])
    v = np.exp((rng.random(n) - .5) * .4)[:, None]
    root = base * v
    tip = root.copy()
    a, b = np.zeros(n), np.ones(n)
    if kind == "head":
        w = (lk * 91.3 % 1 < p.highlights * .5)[:, None] * (.45 + .5 * rng.random((n, 1)))
        hi = np.array(p.highlight_color) * v
        root += (hi - root) * w * .7
        tip += (hi - tip) * w
        tip += (np.array(p.ombre_color) * v - tip) * p.ombre
        a, b = np.maximum(0, p.ombre_from - .12 + (lk - .5) * .22), np.minimum(1.2, p.ombre_from + .3 + (lk - .5) * .22)
    if kind in ("head", "beard"):
        g = rng.random(n) < p.grey
        root[g] = .34 * v[g]
        tip[g] = root[g]
    f = lambda c, x: np.concatenate([c * .62, x[:, None]], 1).astype("f4")
    return f(root, a), f(tip, b)


def cover(rig, keys):
    """How much hair grows from each point of the skin, so the material can tint the scalp."""
    m, h = gnm.head(), part(rig, "Head")
    N, _ = _home()
    if "area" not in _cache:
        t = m.tri
        a = np.linalg.norm(np.cross(N[t[:, 1]] - N[t[:, 0]], N[t[:, 2]] - N[t[:, 0]]), axis=1) / 6
        _cache["area"] = np.maximum(sum(np.bincount(t[:, c], a, m.nV) for c in range(3)), 1e-7) * 1e6
    c = np.zeros(m.nV)
    for key, kind in keys:
        if kind in ("head", "beard"):
            P, *_r = strands(key)
            d = np.bincount(_ride(key, P)[0][:, 0], minlength=m.nV).astype(float)
            t, w = m.tri, _cache["area"]
            for _ in range(2):  # spread each count over its neighbours
                e = d[t].mean(1)
                n = np.bincount(t.ravel(), minlength=m.nV)
                d = np.where(n > 0, sum(np.bincount(t[:, q], e, m.nV) for q in range(3)) / np.maximum(n, 1), d)
            c = np.maximum(c, np.clip(d / w / .085, 0, 1) if kind == "head" else np.clip(d / w / .5, 0, .55))
    at = h.data.attributes.get("hc_scalp") or h.data.attributes.new("hc_scalp", "FLOAT", "POINT")
    at.data.foreach_set("value", c.astype("f4"))
    for t in skin_nodes(rig):
        t.inputs["Under hair"].default_value = (*[x * 1.1 + .01 for x in rig.headcast.hair_color], 1)


def build_hair(rig):
    o = part(rig, "Hair")
    if not o:
        return
    cover(rig, [(k, q) for k, _, q in plan(rig)])
    rng = np.random.default_rng(3)
    sizes, pos, rad, A, B = [], [], [], [], []
    for key, times, kind in plan(rig):
        P, r, lk = strands(key)
        P, r2, l2 = _clones(_moved(rig, key, P), r, lk, times, rng, kind)
        n, k = P.shape[:2]
        L = rig.headcast.length if kind == "head" else 1
        if L < .999:  # shorter hair: every strand keeps its path and stops sooner
            f = np.linspace(0, 1, k) * L * (k - 1)
            i = np.minimum(k - 2, f.astype(int))
            P = P[:, i] + (P[:, i + 1] - P[:, i]) * (f - i)[None, :, None]
        t = np.clip((np.linspace(0, 1, k) - .45) / .55, 0, 1)
        t = 1 - {"head": .55, "beard": .7, "brows": .84, "lashes": .88}[kind] * t * t * (3 - 2 * t)
        sizes += [k] * n
        pos.append(gnm.blender_(P).reshape(-1, 3))
        rad.append((r2[:, None] * t[None] * rig.headcast.thickness).ravel())
        a, b = dyes(rig, kind, n, l2, rng)
        A.append(a)
        B.append(b)
    old = o.data
    c = bpy.data.hair_curves.new(old.name.split(".")[0])
    if sizes:
        c.add_curves(sizes)
        c.attributes["position"].data.foreach_set("vector", np.concatenate(pos).astype("f4").ravel())
        (c.attributes.get("radius") or c.attributes.new("radius", "FLOAT", "POINT")).data.foreach_set("value", np.concatenate(rad).astype("f4"))
        for n, x in (("dye_root", A), ("dye_tip", B)):
            c.attributes.new(n, "FLOAT_COLOR", "CURVE").data.foreach_set("color", np.concatenate(x).ravel())
    for mt in old.materials:
        c.materials.append(mt)
    o.data = c
    o["hc_made"] = True
    o.hide_render = o.hide_viewport = not sizes
    if o.parent_type == "BONE":
        o.matrix_parent_inverse = bone_inverse(rig)
    if old.users == 0:
        bpy.data.hair_curves.remove(old)


def follow_hair(rig):
    """After a change of face shape. Hair made here is laid again; hair from the website keeps its own strands and shifts with the skin."""
    o = part(rig, "Hair")
    if o and o.get("hc_made"):
        build_hair(rig)


# ---------------------------------------------------------------- making and dressing people
def append(path, context, name=None):
    """Bring a saved person in, as real objects you can change."""
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        cs = [c for c in src.collections]
        if cs:
            dst.collections = cs[:1]
        else:
            dst.objects = [o for o in src.objects if o.split(".")[0] in ("Headcast Rig", "Head", "Body", "Top", "Bottoms", "Hair")]
    if cs:
        col = dst.collections[0]
    else:
        col = bpy.data.collections.new(name or "Headcast person")
        for o in dst.objects:
            if o:
                col.objects.link(o)
    col.name = name or col.name
    if col.asset_data:
        col.asset_clear()
    context.scene.collection.children.link(col)
    rig = next(o for o in col.objects if rig_of(o) is o)
    for o in context.view_layer.objects:
        o.select_set(False)
    context.view_layer.objects.active = rig
    rig.select_set(True)
    return rig


def sync(rig):
    """Fill the sliders from the person, without moving anything."""
    p = rig.headcast
    p.quiet = True
    for n, v in feature_values(get_id(rig)).items():
        setattr(p, prop(n), v)
    p.quiet = False


def new(context, name="Person"):
    rig = append(gnm.path("base.blend"), context, name)
    m = gnm.head()
    rig["hc_id"] = m.people.mu.tolist()
    sync(rig)
    return rig


def dress(rig, look):
    """look: a preset from the website: id, skin, hair, eye, build."""
    P, p = data("presets"), rig.headcast
    p.quiet = True
    s = {**look.get("skin", {})}
    p.tone, p.blood, p.yellow = s.get("tone", p.tone), s.get("blood", p.blood), s.get("yellow", p.yellow)
    p.redness, p.cool, p.marks = .4 + s.get("flush", .55) * 1.1, s.get("cool", .35), .35 + s.get("freckles", .12) * 1.6
    p.oil, p.dry, p.wrinkles, p.pores = s.get("oil", .45), s.get("dry", .15), .25 + s.get("age", .22) * 2, .5 + s.get("pores", .55) * .9
    h = look.get("hair", {})
    p.hair = h.get("style", "none")
    g = lambda k, d="#2a1a12": tuple(lin(h.get(k, d)))
    p.hair_color, p.beard_color, p.brow_color, p.grey, p.brows = g("color"), g("beardColor", h.get("color", "#2a1a12")), g("browColor", h.get("color", "#2a1a12")), h.get("grey", 0), True
    p.ombre, p.highlights = h.get("ombre", 0), h.get("high", 0)
    L = h.get("beardLen", 0) if h.get("beard", 0) > .1 or h.get("stache", 0) > .1 else 0
    p.beard = "none" if not L else {"circle": "Circle_beard", "chin": "Goatee"}.get(h.get("beardStyle"), "Stubble" if L < 2 else "Heavy_stubble" if L < 5 else "Short_beard" if L < 9 else "Trimmed_beard" if L < 14 else "Full_beard")
    if look.get("eye"):
        p.eye = tuple(lin(look["eye"]))
    cm = P["types"].get(look.get("build"), {})
    for k in P["range"]:
        setattr(p, prop(k), cm.get(k, 0))
    p.sex = p.fat = 0
    p.quiet = False
    apply_skin(rig)
    apply_shape(rig, np.array(look["id"], "f4") if "id" in look else None)
    sync(rig)
    build_hair(rig)


def random_look(rng, group=None):
    P, G = data("presets"), gnm.head().people.groups
    g = group if group is not None else int(rng.integers(len(G)))
    kin = G[g]
    man, tones = kin[0] == "m", {"me": ("Light", "Olive", "Tan", "Brown"), "as": ("Porcelain", "Fair", "Light", "Olive"), "wh": ("Porcelain", "Fair", "Light"), "bl": ("Brown", "Deep")}[kin[2:]]
    hair = {"me": "#17100c #2c1c13 #1f1510", "as": "#120d0b #1f1612", "wh": "#7c4a2c #957a60 #3b2618 #5a3a24", "bl": "#0f0b09 #140d0a"}[kin[2:]].split()
    cut = {"fme": "long bob curls pony straight bun sidecurl", "fas": "bangs straight bob pony sleek", "fwh": "long bob straight shag tied pony", "fbl": "afro locs coils curls lush buzz", "mme": "part crop quiff slick curls", "mas": "part crop fringe quiff", "mwh": "crop part quiff receding buzz", "mbl": "coils buzz locs crop"}[kin[0] + kin[2:]].split()
    pick = lambda a: a[int(rng.integers(len(a)))]
    c = pick(hair)
    b = pick(("Slim", "Athletic", "Muscular", "Broad", "Average", "Heavy", "Tall") if man else ("Slim", "Average", "Curvy", "Petite", "Tall", "Athletic"))
    bl = pick((0, 0, 1.4, 3.4, 7, 10)) if man else 0
    t = dict(P["tones"][pick(tones)])
    return dict(id=gnm.head().people.fresh(g, rng), skin={**t, "tone": max(.05, t["tone"] + rng.normal(0, .1)), "flush": .3 + rng.random() * .5, "freckles": float(rng.random() ** 3), "age": float(rng.random() * .5), "oil": .3 + rng.random() * .3},
                hair=dict(style=pick(cut), color=c, browColor=c, beard=1 if bl else 0, stache=1 if bl else 0, beardLen=bl), eye=pick("#4a2f1c #3a2413 #5b3b22 #5f6a45 #5d7f6a #5f86a5".split() if kin[2:] == "wh" else "#4a2f1c #3a2413 #2f1f15 #33200f".split()), build=b)


# ---------------------------------------------------------------- motion
def eul(v):
    """A website rotation vector (Y up) as a Blender quaternion (Z up)."""
    v = Vector((v[0], -v[2], v[1]))
    return Quaternion(v.normalized(), v.length) if v.length > 1e-7 else Quaternion()


def bone_turns(rig, rot):
    """rot: neck, head, left eye, right eye. The body stays; neck and head turn together."""
    q = [eul(rot[k * 3:k * 3 + 3]) for k in range(4)]
    whole = q[0] @ q[1]
    half = Quaternion().slerp(whole, .4)
    q = [half, half.inverted() @ whole, q[2], q[3]]  # the neck takes part of every turn, as real necks do
    out = {}
    for n, x in zip(ARM, q):
        b = rig.pose.bones.get(n) or rig.pose.bones.get({"left_eye": "eye_L", "right_eye": "eye_R"}.get(n, n))
        if b:
            r = b.bone.matrix_local.to_quaternion()
            out[b.name] = r.inverted() @ x @ r
    return out


def pose(rig, weights, rot, strength=1., frame=None):
    """weights: name -> 0..1. With a frame number, keys are set too."""
    h = part(rig, "Head") or next((c for c in rig.children_recursive if c.type == "MESH" and c.data.shape_keys), None)
    if h and h.data.shape_keys:
        kb = h.data.shape_keys.key_blocks
        for n, v in weights.items():
            k = kb.get(n)
            if k:
                k.value = v * strength
                if frame is not None:
                    k.keyframe_insert("value", frame=frame)
    for n, q in bone_turns(rig, rot).items():
        b = rig.pose.bones[n]
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = q
        if frame is not None:
            b.keyframe_insert("rotation_quaternion", frame=frame)


def quiet_clip(rig):
    """Put away motion that would fight a live performance. It is kept, not deleted."""
    h = part(rig, "Head")
    for i in (rig, h and h.data.shape_keys):
        ad = i and i.animation_data
        if ad and ad.action:
            ad.action.use_fake_user = True
            ad.action = None


def curves_of(idb):
    a = idb.animation_data.action
    if hasattr(a, "layers") and len(a.layers):
        for s in a.layers[0].strips:
            for bag in s.channelbags:
                if bag.slot == idb.animation_data.action_slot:
                    return bag.fcurves
    return a.fcurves


def bake(rig, names, rows, rot, start, fps_ratio=1.):
    """A whole performance as keys, one per frame. Fast: one key is set by hand, the rest are written in one go."""
    quiet_clip(rig)
    T = len(rows)
    fr = start + np.arange(T) * fps_ratio
    h = part(rig, "Head")
    keys = h.data.shape_keys
    def write(idb, path, idx, vals):
        for c in curves_of(idb):
            if c.data_path == path and c.array_index == idx:
                c.keyframe_points.add(T - len(c.keyframe_points))
                c.keyframe_points.foreach_set("co", np.stack([fr, vals], 1).astype("f4").ravel())
                c.update()
                return
    for k, n in enumerate(names):
        b = keys.key_blocks.get(n)
        if b:
            b.value = float(rows[0][k])
            b.keyframe_insert("value", frame=float(fr[0]))
            write(keys, f'key_blocks["{n}"].value', 0, rows[:, k])
    Q = [bone_turns(rig, r) for r in rot]
    for n in Q[0]:
        a = np.array([list(q[n]) for q in Q])
        for t in range(1, T):
            if a[t] @ a[t - 1] < 0:
                a[t] = -a[t]
        b = rig.pose.bones[n]
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = a[0]
        b.keyframe_insert("rotation_quaternion", frame=float(fr[0]))
        for c in range(4):
            write(rig, f'pose.bones["{n}"].rotation_quaternion', c, a[:, c])
    return float(fr[-1])
