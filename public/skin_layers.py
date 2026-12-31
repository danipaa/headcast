"""Headcast skin layers: how separate skin maps become one believable skin. MIT licence, Daxator.

Two halves that follow the same order of operations:
  compose(...)         NumPy. Bakes the layers into albedo, normal, roughness, scatter weight and cavity.
  build_material(...)  Blender (4.2 or newer). Wires the layers live into Principled BSDF, one slider per layer.

Put this file beside the pictures from Export > Skin layers, then in Blender's Text editor:
  import sys; sys.path.append(r"C:/path/to/folder"); import skin_layers
  bpy.context.object.active_material = skin_layers.build_material(r"C:/path/to/folder")
"""
import os
import numpy as np

# name: file, how to turn a 0..1 picture into real units (value = (pixel - zero) * unit)
LAYERS = {
    "vascular": ("02_vascular_warmth", .25, 3.0), "cool": ("03_cool_undertone", 0, 1.0), "melanin": ("04_melanin_variation", .25, 2.0),
    "wrinkle": ("05_wrinkle_height", .5, 1.2), "pore": ("06_pore_height", .5, .4), "grain": ("07_grain_height", .5, .4),
    "rough": ("08_base_roughness", 0, 1.0), "oil": ("09_oil_mask", 0, 1.0), "dry": ("10_dryness_mask", 0, 1.0),
    "scatter": ("11_scatter_weight", 0, 1.0), "lip": ("12_lip_mask", 0, 1.0), "scar": ("13_scar_mask", 0, 1.0), "cavity": ("14_cavity", 0, 1.0)}
# How strongly each layer counts. The defaults look like bare, healthy skin in soft light.
STRENGTH = dict(vascular=1., cool=.35, melanin=1., wrinkle=1., pore=1., grain=1., oil=.45, dry=.15, scatter=.5, cavity=.6, scar=1.)
# What one unit of melanin or blood does to the logarithm of red, green and blue on medium skin.
MELANIN, BLOOD, COOL = (-.64, -.81, -.98), (-.15, -.41, -.28), (-.2, -.055, -.04)
SCATTER_RADIUS = (1.0, .32, .16)  # red travels furthest under skin


# ---------------------------------------------------------------- NumPy half
def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def to_linear(c):
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - .055)


def normal_from_height(mm, mm_per_pixel):
    """Add heights first and take ONE normal at the end: slopes then add up the way real relief does."""
    gy, gx = np.gradient(mm, mm_per_pixel)
    n = np.dstack([-gx, gy, np.ones_like(mm)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def reoriented(base, detail):
    """Reoriented Normal Mapping, for when only normal maps exist. Both -1..1. Detail follows the base instead of flattening it, as overlay does."""
    t, u = base + (0, 0, 1), detail * (-1, -1, 1)
    r = t * (t * u).sum(2, keepdims=True) / np.maximum(t[..., 2:], 1e-4) - u
    return r / np.linalg.norm(r, axis=2, keepdims=True)


def lip_blend(edge_mm, y_lower, noise):
    """edge_mm: distance from the lip border, plus on the lip. The colour crosses 4 to 6 mm, wider below, and noise keeps it from being a line.
    Returns colour mask and a wider mask for the vertical lip lines, which run on past the border."""
    d = edge_mm + noise * .6
    return smooth(-1.5 - 1.2 * y_lower, 2.1 + 1.1 * y_lower, d), smooth(-3.4, 2.2, d) ** 2


def compose(L, base_rgb, k=None, mm_per_pixel=.15, scar_fresh=None):
    """L: layers in real units (see load). base_rgb: linear skin tone. Everything happens in this order, and the order matters."""
    k = {**STRENGTH, **(k or {})}
    scar, scar_h = L["scar"] * k["scar"], L.get("scar_height", 0) * k["scar"]
    fresh = L.get("scar_fresh", 0) if scar_fresh is None else scar_fresh
    bare = 1 - .94 * np.clip(scar, 0, 1)  # scar tissue has no pores, grain or hair
    # 1. colour. Pigments absorb light, so they multiply (add in the exponent). Never mix() toward a flat red or brown.
    mel, blood = L["melanin"] * k["melanin"], L["vascular"] * k["vascular"]
    mel, blood = mel * (1 - .38 * scar * (1 - .6 * fresh)), blood + scar * (fresh * 1.15 - .3 * (1 - fresh))
    a = lambda x, r: np.asarray(x)[..., None] * np.asarray(r)
    col = np.asarray(base_rgb) * np.exp(a(mel, MELANIN) + a(blood, BLOOD) + a(L["cool"] * k["cool"], COOL))
    pale = (scar * (1 - fresh) * .55)[..., None]
    col = col * (1 - pale) + (col * 1.1 + .035) * pale
    # 2. relief in millimetres: wrinkles, then pores, then grain, then scars
    height = L["wrinkle"] * k["wrinkle"] * bare + (L["pore"] * k["pore"] + L["grain"] * k["grain"]) * bare + scar_h
    # 3. cavity darkens a little and mostly removes shine; pure black pores look like dirt
    cav = 1 - (1 - L["cavity"]) * k["cavity"]
    col = col * (.7 + .3 * cav)[..., None]
    # 4. roughness: oil takes away, dryness and folds add, scars are smoother
    r = L["rough"] - (k["oil"] - .45) * .28 * L["oil"] + L["dry"] * k["dry"] * .26 + (1 - cav) * .08
    r = r * (1 - .2 * scar)
    # 5. fine relief that is smaller than a pixel must not vanish: it becomes roughness
    n = normal_from_height(height, mm_per_pixel)
    sss = np.clip(L["scatter"] * k["scatter"] * 2 * (.75 + .25 * cav) + .06 * scar * fresh, 0, 1)
    return dict(albedo=np.clip(col, 0, 1), normal=n * .5 + .5, roughness=np.clip(r, .22, .9), scatter=sss, cavity=cav, coat=np.clip(.05 + .3 * L["oil"] * k["oil"] + .22 * L["lip"], 0, 1) * cav, height=height)


# ---------------------------------------------------------------- Blender half
def _tint_group(bpy):
    """colour * exp(amount * response), one channel at a time: what a pigment does to light."""
    g = bpy.data.node_groups.get("HC Pigment")
    if g:
        return g
    g = bpy.data.node_groups.new("HC Pigment", "ShaderNodeTree")
    for n, t in (("Color", "NodeSocketColor"), ("Amount", "NodeSocketFloat"), ("Response", "NodeSocketVector")):
        g.interface.new_socket(n, in_out="INPUT", socket_type=t)
    g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    N, L = g.nodes.new, g.links.new
    i, o, r, c, j, v = N("NodeGroupInput"), N("NodeGroupOutput"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeSeparateColor"), N("ShaderNodeCombineColor"), None
    i.location, r.location, c.location, j.location, o.location = (-700, 0), (-500, -150), (-500, 100), (300, 0), (480, 0)
    L(i.outputs["Response"], r.inputs[0])
    L(i.outputs["Color"], c.inputs[0])
    for q in range(3):
        a, e, m = N("ShaderNodeMath"), N("ShaderNodeMath"), N("ShaderNodeMath")
        a.operation, e.operation, m.operation = "MULTIPLY", "EXPONENT", "MULTIPLY"
        for x, n in enumerate((a, e, m)):
            n.location = (-300 + 190 * x, 160 - 170 * q)
        L(r.outputs[q], a.inputs[0]); L(i.outputs["Amount"], a.inputs[1]); L(a.outputs[0], e.inputs[0]); L(e.outputs[0], m.inputs[0]); L(c.outputs[q], m.inputs[1]); L(m.outputs[0], j.inputs[q])
    L(j.outputs[0], o.inputs[0])
    return g


SLIDERS = [("Melanin marks", "melanin", 0, 2), ("Redness", "vascular", 0, 2), ("Cool tones", "cool", 0, 1.5), ("Wrinkles", "wrinkle", 0, 2.5), ("Pores", "pore", 0, 2.5), ("Fine grain", "grain", 0, 2.5),
           ("Oily shine", "oil", 0, 1), ("Dry patches", "dry", 0, 1), ("Light under the skin", "scatter", 0, 1), ("Cavities", "cavity", 0, 1), ("Scars", "scar", 0, 1), ("Roughness", None, -.3, .3)]


def skin_group(bpy, maps, name="Headcast Skin"):
    """The whole stack in one node, with a slider for each layer. maps: layer -> (image, channel 0..2)."""
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    add = lambda n, t, d=None, lo=None, hi=None: _sock(g, n, t, d, lo, hi)
    add("Skin tone", "NodeSocketColor", (.52, .29, .19, 1))
    add("Melanin response", "NodeSocketVector", MELANIN)
    add("Blood response", "NodeSocketVector", BLOOD)
    for n, k, lo, hi in SLIDERS:
        add(n, "NodeSocketFloat", STRENGTH.get(k, 0), lo, hi)
    add("Under hair", "NodeSocketColor", (.02, .012, .008, 1))  # scalp seen between hairs takes the hair's colour
    add("Hair cover", "NodeSocketFloat", 0, 0, 1)
    g.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    T, link = g.nodes, g.links.new
    I, O = T.new("NodeGroupInput"), T.new("NodeGroupOutput")
    I.location, O.location = (-1500, 0), (1700, 0)
    src, got = {}, {}

    def layer(k):
        """A layer in real units."""
        if k in got:
            return got[k]
        if k not in maps:
            return None
        im, ch = maps[k]
        if im.name not in src:
            t = T.new("ShaderNodeTexImage")
            t.image, t.location, t.label = im, (-1500, -300 - 280 * len(src)), im.name
            s = T.new("ShaderNodeSeparateColor")
            s.location = (-1200, t.location[1])
            link(t.outputs[0], s.inputs[0])
            src[im.name] = s
        _, zero, unit = LAYERS[k]
        v = src[im.name].outputs[ch]
        if zero:
            v = m("SUBTRACT", v, zero)
        if unit != 1:
            v = m("MULTIPLY", v, unit)
        got[k] = v
        return v

    def m(op, a, b=None, c=None, clamp=False):
        n = T.new("ShaderNodeMath")
        n.operation, n.use_clamp = op, clamp
        n.location = (-900 + 23 * (len(T) % 60), 500 - 37 * (len(T) % 40))
        for i, x in enumerate((a, b, c)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                link(x, n.inputs[i])
        return n.outputs[0]

    s = {k: I.outputs[n] for n, k, *_ in SLIDERS}
    mul, addm = lambda a, b: m("MULTIPLY", a, b), lambda a, b: m("ADD", a, b)
    scar = mul(layer("scar"), s["scar"]) if "scar" in maps else None
    bare = m("SUBTRACT", 1, mul(scar, .94)) if scar else None

    def pigment(c, amount, response):
        n = T.new("ShaderNodeGroup")
        n.node_tree, n.location = _tint_group(bpy), (300, 700 - 160 * len([x for x in T if x.type == "GROUP"]))
        link(c, n.inputs[0]); link(amount, n.inputs[1])
        if isinstance(response, tuple):
            n.inputs[2].default_value = response
        else:
            link(response, n.inputs[2])
        return n.outputs[0]

    # 1. colour: tone, marks, blood, cool tones
    c = pigment(I.outputs["Skin tone"], mul(layer("melanin"), s["melanin"]), I.outputs["Melanin response"])
    blood = mul(layer("vascular"), s["vascular"])
    if scar and "scar_fresh" in maps:
        blood = addm(blood, mul(scar, m("MULTIPLY_ADD", src_channel(link, T, src, maps["scar_fresh"]), 1.45, -.3)))
    c = pigment(c, blood, I.outputs["Blood response"])
    c = pigment(c, mul(layer("cool"), s["cool"]), COOL)
    cav = m("SUBTRACT", 1, mul(m("SUBTRACT", 1, layer("cavity")), s["cavity"])) if "cavity" in maps else None
    if cav:
        n = T.new("ShaderNodeVectorMath")
        n.operation, n.location = "SCALE", (900, 500)
        link(c, n.inputs[0]); link(m("MULTIPLY_ADD", cav, .3, .7), n.inputs["Scale"])
        c = n.outputs[0]
    n = T.new("ShaderNodeMix")
    n.data_type, n.location = "RGBA", (1050, 500)
    q = [x for x in n.inputs if x.type == "RGBA"]
    link(m("MULTIPLY", I.outputs["Hair cover"], .8), n.inputs["Factor"]); link(c, q[0]); link(I.outputs["Under hair"], q[1])
    c = next(x for x in n.outputs if x.type == "RGBA")
    # 2. relief: heights in millimetres, added, then one Bump
    fine = addm(mul(layer("pore"), s["pore"]), mul(layer("grain"), s["grain"]))
    wr = mul(layer("wrinkle"), s["wrinkle"])
    h = addm(mul(wr, bare), mul(fine, bare)) if bare else addm(wr, fine)
    if scar and "scar_height" in maps:
        h = addm(h, mul(m("SUBTRACT", src_channel(link, T, src, maps["scar_height"]), .5), s["scar"]))
    bump = T.new("ShaderNodeBump")
    bump.location, bump.label = (1100, -500), "one millimetre"
    bump.inputs["Distance"].default_value = .001
    link(h, bump.inputs["Height"])
    # 3. roughness, second lobe, scatter
    oil, dry = layer("oil"), mul(layer("dry"), s["dry"])
    r = addm(addm(layer("rough"), I.outputs["Roughness"]), mul(dry, .26))
    r = m("SUBTRACT", r, mul(mul(m("SUBTRACT", s["oil"], .45), .28), oil))
    if cav:
        r = addm(r, mul(m("SUBTRACT", 1, cav), .08))
    if scar:
        r = mul(r, m("SUBTRACT", 1, mul(scar, .2)))
    r = m("MAXIMUM", m("MINIMUM", r, .9), .22)
    P = T.new("ShaderNodeBsdfPrincipled")
    P.location = (1350, 100)
    link(c, P.inputs["Base Color"]); link(r, P.inputs["Roughness"]); link(bump.outputs[0], P.inputs["Normal"]); link(P.outputs[0], O.inputs[0])
    P.inputs["IOR"].default_value = 1.4
    if cav:
        link(mul(cav, .5), P.inputs["Specular IOR Level"])
    coat = addm(mul(mul(oil, s["oil"]), .3), .05)
    if "lip" in maps:
        coat = addm(coat, mul(layer("lip"), .22))
    link(mul(coat, cav) if cav else coat, P.inputs["Coat Weight"])  # the oily film: tighter and weaker than the skin's own shine
    link(m("SUBTRACT", .36, mul(oil, .1)), P.inputs["Coat Roughness"])
    if "Coat Normal" in P.inputs:  # the film fills the finest grain, so its highlight is calmer
        b2 = T.new("ShaderNodeBump")
        b2.location = (1100, -750)
        b2.inputs["Distance"].default_value = .0006
        link(h, b2.inputs["Height"]); link(b2.outputs[0], P.inputs["Coat Normal"])
    w = m("MULTIPLY", mul(layer("scatter"), s["scatter"]), 2, clamp=True)
    link(w, P.inputs["Subsurface Weight"])
    P.inputs["Subsurface Radius"].default_value, P.inputs["Subsurface Scale"].default_value = SCATTER_RADIUS, .0032
    if hasattr(P, "subsurface_method"):
        P.subsurface_method = "RANDOM_WALK_SKIN"
        if "Subsurface IOR" in P.inputs:
            P.inputs["Subsurface IOR"].default_value = 1.4
    return g


def src_channel(link, T, src, ref):
    im, ch = ref
    if im.name not in src:
        t, s = T.new("ShaderNodeTexImage"), T.new("ShaderNodeSeparateColor")
        t.image, t.location, s.location = im, (-1500, -300 - 280 * len(src)), (-1200, -300 - 280 * len(src))
        link(t.outputs[0], s.inputs[0])
        src[im.name] = s
    return src[im.name].outputs[ch]


def _sock(g, n, t, d, lo, hi):
    s = g.interface.new_socket(n, in_out="INPUT", socket_type=t)
    if d is not None:
        s.default_value = d
    if lo is not None:
        s.min_value, s.max_value = lo, hi
    return s


def use_group(mat, group):
    """Make a material that is only this node."""
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    o, n = t.nodes.new("ShaderNodeOutputMaterial"), t.nodes.new("ShaderNodeGroup")
    n.node_tree, n.location, o.location, n.width, n.name = group, (0, 0), (320, 0), 240, "Headcast Skin"
    t.links.new(n.outputs[0], o.inputs[0])
    return n


def load(folder):
    """Layer pictures as arrays in real units, for compose(). Needs Pillow."""
    from PIL import Image
    out = {}
    for k, (f, zero, unit) in LAYERS.items():
        a = np.asarray(Image.open(os.path.join(folder, f + ".png")).convert("RGB"), "f4") / 255
        out[k] = (a[..., 0] - zero) * unit
        if k == "scar":
            out["scar_height"], out["scar_fresh"] = a[..., 1] - .5, a[..., 2]
    return out


def build_material(folder, tone=None, name="Headcast Skin"):
    import bpy
    maps = {}
    for k, (f, *_) in LAYERS.items():
        p = os.path.join(folder, f + ".png")
        if not os.path.exists(p):
            continue
        im = bpy.data.images.load(p, check_existing=True)
        im.colorspace_settings.name = "Non-Color"
        maps[k] = (im, 0)
        if k == "scar":
            maps["scar_height"], maps["scar_fresh"] = (im, 1), (im, 2)
    mat = bpy.data.materials.new(name)
    n = use_group(mat, skin_group(bpy, maps, name))
    if tone is None:  # the first layer is one flat colour: read it
        p = os.path.join(folder, "01_base_tone.png")
        if os.path.exists(p):
            im = bpy.data.images.load(p, check_existing=True)
            w, h = im.size
            i = 4 * (h // 2 * w + w // 2)
            tone = to_linear(np.array(im.pixels[i:i + 3]))
    if tone is not None:
        n.inputs["Skin tone"].default_value = (*[float(x) for x in tone], 1)
    return mat
