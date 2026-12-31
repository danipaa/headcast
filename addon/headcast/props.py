"""Every slider of a Headcast person."""
import bpy
from . import gnm, person

_items = {}


def _rig(self):
    o = self.id_data
    return o if isinstance(o, bpy.types.Object) and person.rig_of(o) is o else None


def _face(n):
    def f(self, _):
        r = _rig(self)
        if r and not self.quiet:
            person.set_feature(r, n, getattr(self, person.prop(n)))
    return f


def _body(self, _):
    r = _rig(self)
    if r and not self.quiet:
        person.apply_shape(r)


def _skin(self, _):
    r = _rig(self)
    if r and not self.quiet:
        person.apply_skin(r)


def _hair(self, _):
    r = _rig(self)
    if r and not self.quiet:
        person.later(r, "restyle", .12)


def _list(k, first):
    def f(self, _):
        if k not in _items:  # Blender needs these strings kept alive
            P = person.data("presets")
            src = {n: v for n, v in P["hairs"].items() if v != "none"} if k == "hair" else {n: n.replace(" ", "_") for n in P["looks"] if n != "Clean shaven"}
            _items[k] = [("none", first, "", 0)] + [(v, n, "", i + 1) for i, (n, v) in enumerate(src.items())]
        return _items[k]
    return f


def _f(name, fn, d=0., lo=0., hi=1., tip=""):
    return bpy.props.FloatProperty(name=name, default=d, soft_min=lo, soft_max=hi, min=min(lo, lo * 2), max=hi * 2 if hi else 1, update=fn, description=tip)


def _c(name, fn, d):
    return bpy.props.FloatVectorProperty(name=name, subtype="COLOR", size=3, min=0, max=1, default=d, update=fn)


class HCPerson(bpy.types.PropertyGroup):
    quiet: bpy.props.BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    sex: _f("Feminine to masculine", _body, 0, -1, 1)
    fat: _f("Body fat", _body, 0, -1, 1.4)
    tone: _f("Melanin", _skin, .8, 0, 3.3)
    blood: _f("Blood", _skin, .56, .1, 1.2)
    yellow: _f("Warmth", _skin, .45, .1, .95)
    redness: _f("Redness", _skin, 1, 0, 2)
    cool: _f("Cool jaw and temples", _skin, .35, 0, 1.5)
    marks: _f("Freckles and moles", _skin, .6, 0, 2)
    wrinkles: _f("Lines and age", _skin, .6, 0, 2.5)
    pores: _f("Pores", _skin, 1, 0, 2.5)
    grain: _f("Fine grain", _skin, 1, 0, 2.5)
    oil: _f("Oily shine", _skin, .45, 0, 1)
    dry: _f("Dry patches", _skin, .15, 0, 1)
    scatter: _f("Light under the skin", _skin, .4, 0, 1)
    cavity: _f("Cavities", _skin, .6, 0, 1)
    eye: _c("Iris", _skin, (.08, .035, .015))
    hair: bpy.props.EnumProperty(name="Hairstyle", items=_list("hair", "None"), update=_hair)
    beard: bpy.props.EnumProperty(name="Beard", items=_list("beard", "Clean shaven"), update=_hair)
    brows: bpy.props.BoolProperty(name="Eyebrows", default=True, update=_hair)
    length: _f("Length", _hair, 1, .15, 1)
    density: _f("Fullness", _hair, 1, .34, 1.7)
    thickness: _f("Strand width", _hair, 1, .5, 2)
    grey: _f("Grey", _hair, 0, 0, 1)
    hair_color: _c("Hair", _hair, (.023, .010, .006))
    beard_color: _c("Beard", _hair, (.023, .010, .006))
    brow_color: _c("Brows", _hair, (.023, .010, .006))
    ombre: _f("Ombre", _hair, 0, 0, 1)
    ombre_from: _f("Ombre starts", _hair, .4, 0, .9)
    ombre_color: _c("Ombre colour", _hair, (.37, .08, .013))
    highlights: _f("Highlights", _hair, 0, 0, 1)
    highlight_color: _c("Highlight colour", _hair, (.39, .26, .13))


for _n in person.features():
    HCPerson.__annotations__[person.prop(_n)] = _f(_n, _face(_n), 0, -4, 4, "In steps of how much people usually differ")
for _n, (_a, _b) in person.data("presets")["range"].items():
    HCPerson.__annotations__[person.prop(_n)] = bpy.props.FloatProperty(name=_n + ("" if _n == "Muscle" else " (cm)"), default=0, soft_min=_a, soft_max=_b, min=_a * 1.5, max=_b * 1.5, update=_body)
