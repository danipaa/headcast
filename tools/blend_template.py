"""Builds the Blender file that Headcast fills in: head, body and clothes on one armature, 68 shape keys plus 16 fine ones, packed textures, strands and lights.
Run with Blender's Python (bpy 5.0). Writes public/blend/template.bin (big arrays zeroed, gzip) and template.json (where everything is)."""
import warnings; warnings.simplefilter('ignore')
import bpy, json, sys, gzip, numpy as np, os, struct
R = '/home/claude/headcast/public/data/'; OUT = '/home/claude/headcast/public/blend/'; os.makedirs(OUT, exist_ok=True); T = {'f4': 'f4', 'i2': 'i2', 'u2': 'u2', 'u1': 'u1', 'i1': 'i1', 'u4': 'u4'}
def load(n):
    j = json.load(open((R if n == 'head' else R.replace('/data/', '/figure/')) + n + '.json')); b = open((R if n == 'head' else R.replace('/data/', '/figure/')) + n + '.bin', 'rb').read(); return j, lambda k: np.frombuffer(b, T[j['arrays'][k]['t']], j['arrays'][k]['n'], j['arrays'][k]['o'])
hj, H = load('head'); fj, F = load('figure'); bz = lambda a: np.stack([a[..., 0], -a[..., 2], a[..., 1]], -1) # three's Y up to Blender's Z up
nV = hj['nV']; hp = bz(H('base').reshape(-1, 3)); hq = H('vquads').reshape(-1, 4).astype(int); hr = H('quads').reshape(-1, 4).astype(int); huv = H('uv').reshape(-1, 2); bp = bz(F('rest').reshape(-1, 3)); bq = F('quads').reshape(-1, 4).astype(int); buv = F('uv').reshape(-1, 2) / 65535.
bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene; C = S.collection; S.name = 'Headcast'
rng = np.random.default_rng(1); mark = lambda n: (rng.random((n, 3)) * .01).astype('f4')
# ---- bones
J = bz(F('joints').reshape(-1, 3)); names = fj['joints']; par = fj['parent']; arm = bpy.data.armatures.new('Headcast Rig'); rig = bpy.data.objects.new('Headcast Rig', arm); C.objects.link(rig); bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode='EDIT'); arm.display_type = 'STICK'; rig.show_in_front = True
kid = {}; 
for i, p in enumerate(par): kid.setdefault(p, []).append(i)
main = {'hips': 'spine_1', 'spine_3': 'neck', 'head': None, 'left_hand': 'left_hand_middle_1', 'right_hand': 'right_hand_middle_1'}
for i, n in enumerate(names):
    b = arm.edit_bones.new(n); b.head = J[i]; k = kid.get(i, []); t = main[n] if n in main else (names[k[0]] if k else None); d = J[names.index(t)] - J[i] if t else None
    if n == 'head': d = np.array([0, 0, .16])
    elif 'eye' in n: d = np.array([0, -.03, 0])
    elif d is None: q = J[i] - J[par[i]]; d = q / np.linalg.norm(q) * .022
    b.tail = J[i] + d
    if par[i] >= 0: b.parent = arm.edit_bones[names[par[i]]]
bpy.ops.object.mode_set(mode='OBJECT')
# ---- pictures, packed as tiny stand-ins
IM = {}
def pic(n, space, col):
    i = bpy.data.images.new(n, 4, 4); i.colorspace_settings.name = space; i.generated_color = (*col, 1); p = f'/tmp/{n}.png'; i.filepath_raw = p; i.file_format = 'PNG'; i.save(); i.source = 'FILE'; i.reload(); i.pack(); IM[n] = i; return i
for k in ('head', 'body'): pic(k + '_color', 'sRGB', (.8, .6, .5)); pic(k + '_normal', 'Non-Color', (.5, .5, 1)); pic(k + '_roughness', 'Non-Color', (.5, .5, .5))
pic('eye_color', 'sRGB', (.4, .5, .6))
V3 = {}
def mat(n, col=None, rough=.5, pics=None, sss=0, **kw):
    m = bpy.data.materials.new(n); m.use_nodes = True; t = m.node_tree; P = next(x for x in t.nodes if x.type == 'BSDF_PRINCIPLED'); P.inputs['Roughness'].default_value = rough
    if col: P.inputs['Base Color'].default_value = (*col, 1); V3[n] = (*col, 1)
    if sss: P.inputs['Subsurface Weight'].default_value = sss; P.inputs['Subsurface Radius'].default_value = (1, .32, .16); P.inputs['Subsurface Scale'].default_value = .006
    for k, v in kw.items(): P.inputs[k].default_value = v
    for q, (k, sock) in enumerate((pics or {}).items()):
        i = t.nodes.new('ShaderNodeTexImage'); i.image = IM[k]; i.location = (-700, 300 - 300 * q)
        if sock == 'Normal': nm = t.nodes.new('ShaderNodeNormalMap'); nm.location = (-300, -300); t.links.new(i.outputs[0], nm.inputs['Color']); t.links.new(nm.outputs[0], P.inputs['Normal'])
        else: t.links.new(i.outputs[0], P.inputs[sock])
    return m
MH = {'skin': mat('Skin', pics={'head_color': 'Base Color', 'head_roughness': 'Roughness', 'head_normal': 'Normal'}, sss=.35, **{'Coat Weight': .08, 'Coat Roughness': .38}), 'eye': mat('Eye', rough=.18, pics={'eye_color': 'Base Color'}), 'cornea': mat('Cornea', (.99, .98, .97), 0.02, **{'Transmission Weight': 1, 'IOR': 1.376}), 'teeth': mat('Teeth', (.72, .63, .48), .22, sss=.1), 'gums': mat('Gums', (.39, .061, .049), .3, sss=.2), 'tongue': mat('Tongue', (.398, .081, .069), .4, sss=.2)}
MB = mat('Body skin', pics={'body_color': 'Base Color', 'body_roughness': 'Roughness', 'body_normal': 'Normal'}, sss=.35); MT = mat('Top cloth', (.391, .402, .379), .92, **{'Sheen Weight': .3}); ML = mat('Bottom cloth', (.0241, .0343, .0514), .92, **{'Sheen Weight': .3})
hm = bpy.data.materials.new('Hair'); hm.use_nodes = True; t = hm.node_tree; t.nodes.remove(next(x for x in t.nodes if x.type == 'BSDF_PRINCIPLED')); hb = t.nodes.new('ShaderNodeBsdfHairPrincipled'); hb.inputs['Color'].default_value = (.0233, .0101, .0061, 1); V3['Hair'] = (.0233, .0101, .0061, 1); hb.inputs['Roughness'].default_value = .28; t.links.new(hb.outputs[0], next(x for x in t.nodes if x.type == 'OUTPUT_MATERIAL').inputs[0]); hm.diffuse_color = (.05, .03, .02, 1)
# each strand carries its own colours: root, tip, and where one turns into the other (kept in the two alphas)
a0 = t.nodes.new('ShaderNodeAttribute'); a0.attribute_name = 'dye_root'; a1 = t.nodes.new('ShaderNodeAttribute'); a1.attribute_name = 'dye_tip'; hi_ = t.nodes.new('ShaderNodeHairInfo'); rg = t.nodes.new('ShaderNodeMapRange'); rg.interpolation_type = 'SMOOTHSTEP'; mx = t.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
for q, l in ((a0, (-900, 300)), (a1, (-900, 80)), (hi_, (-900, -160)), (rg, (-650, -100)), (mx, (-400, 150))): q.location = l
t.links.new(hi_.outputs['Intercept'], rg.inputs['Value']); t.links.new(a0.outputs['Alpha'], rg.inputs['From Min']); t.links.new(a1.outputs['Alpha'], rg.inputs['From Max']); t.links.new(rg.outputs['Result'], mx.inputs['Factor']); t.links.new(a0.outputs['Color'], next(x for x in mx.inputs if x.name == 'A' and x.type == 'RGBA')); t.links.new(a1.outputs['Color'], next(x for x in mx.inputs if x.name == 'B' and x.type == 'RGBA')); t.links.new(next(x for x in mx.outputs if x.type == 'RGBA'), hb.inputs['Color'])
# ---- meshes
def mesh(n, P, Q, uv, mats, mi=None):
    me = bpy.data.meshes.new(n); me.vertices.add(len(P)); me.vertices.foreach_set('co', P.ravel()); me.loops.add(Q.size); me.loops.foreach_set('vertex_index', Q.ravel()); me.polygons.add(len(Q)); me.polygons.foreach_set('loop_start', np.arange(len(Q)) * 4); me.update(calc_edges=True)
    l = me.uv_layers.new(name='UVMap'); l.data.foreach_set('uv', uv.ravel().astype('f4')); [me.materials.append(m) for m in mats]; 
    if mi is not None: me.polygons.foreach_set('material_index', mi)
    me.shade_smooth(); o = bpy.data.objects.new(n, me); C.objects.link(o); o.parent = rig; a = o.modifiers.new('Rig', 'ARMATURE'); a.object = rig; return o
mi = np.zeros(len(hq), 'i4'); 
for i, (g, s, c) in enumerate(hj['groups']): mi[s:s + c] = i
head = mesh('Head', hp, hq, huv[hr], [MH[g[0]] for g in hj['groups']], mi); sk = H('skin').reshape(-1, 4) / 255.; sk = sk / sk.sum(1, keepdims=True)
for j, n in enumerate(['neck', 'head', 'left_eye', 'right_eye']):
    g = head.vertex_groups.new(name=n); w = sk[:, j]
    for x in np.unique(np.round(w[w > .002], 3)): g.add([int(i) for i in np.where(np.abs(np.round(w, 3) - x) < 1e-6)[0]], float(x), 'REPLACE')
ctl = np.array(fj['ctl']); wi = ctl[F('wi').reshape(-1, 4)]; ww = F('ww').reshape(-1, 4) / 255.
def weights(o):
    for j, n in enumerate(names):
        w = np.where(wi == j, ww, 0).sum(1)
        if w.max() < .004: continue
        g = o.vertex_groups.new(name=n); r = np.round(w * 64) / 64
        for x in np.unique(r[r > 0]): g.add([int(i) for i in np.where(r == x)[0]], float(x), 'REPLACE')
body = mesh('Body', bp, bq, buv, [MB]); weights(body)
# joints that would pinch are smoothed after posing, and get their own detail back
nb = [set() for _ in range(len(bp))]
for q in bq:
    for k in range(4): nb[q[k]].update((q[(k + 1) % 4], q[(k + 3) % 4]))
fall = F('fall'); hw = F('wi').reshape(-1, 4); hwt = F('ww').reshape(-1, 4).astype(float); no = np.array([any(z in n for z in ('thumb', 'index', 'middle', 'ring', 'pinky', 'toe', 'eye', 'head')) for n in fj['helpers']]); lock = (fall > .01) | (np.arange(len(bp)) >= fj['nBody']); bw = np.clip((246 - hwt.max(1)) / 60, 0, 1); bw[(no[hw] * hwt).sum(1) > 20] = 0; bw[lock] = 0
for _ in range(5): bw = np.where(lock, 0, np.maximum(bw, .9 * np.array([bw[list(s)].mean() if s else 0 for s in nb])))
def bend(o, w):
    g = o.vertex_groups.new(name='Bend'); r_ = np.round(w * 32) / 32
    for x in np.unique(r_[r_ > 0]): g.add([int(i) for i in np.where(r_ == x)[0]], float(x), 'REPLACE')
    cm = o.modifiers.new('Soft bends', 'CORRECTIVE_SMOOTH'); cm.factor = .6; cm.iterations = 9; cm.smooth_type = 'LENGTH_WEIGHTED'; cm.rest_source = 'ORCO'; cm.vertex_group = 'Bend'
bend(body, bw); fit = F('fit').reshape(-1, 4); hip = F('joints').reshape(-1, 3)[names.index('hips')][1]
# clothes: only faces a garment can ever cover, so the mesh stays small; Headcast pulls spare points up to the hem
tk = (np.minimum(fit[:, 2] - .05, np.minimum(fit[:, 3] - (hip - .09) + np.maximum(0, fit[:, 0]) * 10, .56 - fit[:, 0])) > -.02); lk = (np.minimum(np.minimum(hip + .1 - fit[:, 3], .84 - fit[:, 1]), (-.03 - fit[:, 0]) * 3) > -.02); PARTS = {}
def cloth(n, keep, m):
    q = keep[bq].any(1); use = np.unique(bq[q]); re = -np.ones(len(bp), int); re[use] = np.arange(len(use)); o = mesh(n, bp[use], re[bq[q]], buv.reshape(-1, 4, 2)[q], [m]); global wi, ww; a, b = wi, ww; wi, ww = wi[use], ww[use]; weights(o); bend(o, bw[use]); wi, ww = a, b; PARTS[n] = dict(verts=use.tolist(), quads=re[bq[q]].ravel().tolist()); g = o.vertex_groups.new(name='Cloth'); g.add(list(range(len(use))), 1.0, 'REPLACE'); k = o.modifiers.new('Hem', 'MASK'); k.vertex_group = 'Cloth'; k.threshold = .5; bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_move_to_index(modifier='Hem', index=2); s = o.modifiers.new('Thickness', 'SOLIDIFY'); s.thickness = .0016; s.offset = -1; return o
top = cloth('Top', tk, MT); low = cloth('Bottoms', lk, ML)
# ---- shape keys
head.shape_key_add(name='Basis'); keys = list(hj['expr']) + [f'fine_{i + 1:02d}' for i in range(16)]
for n in keys: head.shape_key_add(name=n).slider_min = 0 if not n.startswith('fine') else -1
K = head.data.shape_keys; K.name = 'Headcast shapes'
# ---- motion: two stand-in frames on every channel
for n in keys:
    for f in (1, 2): K.key_blocks[n].value = 0; K.key_blocks[n].keyframe_insert('value', frame=f)
for b in ('neck', 'head', 'left_eye', 'right_eye'):
    p = rig.pose.bones[b]; p.rotation_mode = 'QUATERNION'
    for f in (1, 2): p.keyframe_insert('rotation_quaternion', frame=f)
for p in rig.pose.bones: p.rotation_mode = 'QUATERNION'
# ---- strands
NS, KS = 44000, 16; cu = bpy.data.hair_curves.new('Hair'); cu.add_curves([KS] * NS); hair = bpy.data.objects.new('Hair', cu); C.objects.link(hair); cu.materials.append(hm); hair.parent = rig; hair.parent_type = 'BONE'; hair.parent_bone = 'head'
at = cu.attributes.get('radius') or cu.attributes.new('radius', 'FLOAT', 'POINT'); cu.attributes.new('dye_root', 'FLOAT_COLOR', 'CURVE'); cu.attributes.new('dye_tip', 'FLOAT_COLOR', 'CURVE'); at = cu.attributes['radius']
# ---- room
def lamp(n, loc, e, size, col):
    from mathutils import Vector
    l = bpy.data.lights.new(n, 'AREA'); l.energy = e; l.size = size; l.color = col; o = bpy.data.objects.new(n, l); C.objects.link(o); o.location = loc; o.rotation_euler = (Vector((0, 0, .2)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler(); o.parent = root
root = bpy.data.objects.new('Studio', None); C.objects.link(root); lamp('Key', (-.9, -1.3, 1.1), 26, .7, (1, .94, .88)); lamp('Fill', (1.5, -1, .4), 5, 1.2, (.84, .91, 1)); lamp('Rim', (1.2, 1.3, .9), 26, .5, (1, 1, 1)); lamp('Rim 2', (-1.3, 1.1, .5), 12, .4, (1, .92, .85))
W = bpy.data.worlds.new('Room'); S.world = W; W.use_nodes = True; W.node_tree.nodes['Background'].inputs[0].default_value = (.02, .024, .026, 1)
from mathutils import Vector
cam = bpy.data.cameras.new('Camera'); cam.lens = 85; co = bpy.data.objects.new('Camera', cam); C.objects.link(co); co.parent = root; co.location = (.42, -1.5, .3); co.rotation_euler = (Vector((0, 0, .22)) - co.location).to_track_quat('-Z', 'Y').to_euler(); S.camera = co
S.render.engine = 'CYCLES'; S.cycles.samples = 128; S.view_settings.view_transform = 'AgX'; S.render.resolution_x = 1080; S.render.resolution_y = 1350; S.frame_start = 1; S.frame_end = 2; S.render.fps = 30
# unique values so every array can be found again in the saved file
MK = {}
def tag(n, coll, prop, count, dim): a = (rng.random(count * dim) * .01 + .5).astype('f4'); coll.foreach_set(prop, a); MK[n] = a.tobytes()
for n, o in (('body', body), ('top', top), ('low', low)): tag(n, o.data.vertices, 'co', len(o.data.vertices), 3)
for i, k in enumerate(K.key_blocks): tag('key_' + k.name, k.data, 'co', nV, 3)
MK['head'] = None; tag('head', head.data.vertices, 'co', nV, 3); tag('hair', cu.attributes['position'].data, 'vector', NS * KS, 3); tag('hair_r', at.data, 'value', NS * KS, 1); [tag(k, cu.attributes[k].data, 'color', NS, 4) for k in ('dye_root', 'dye_tip')]
tmp = '/tmp/headcast_template.blend'; bpy.ops.wm.save_as_mainfile(filepath=tmp, compress=False)
# ---- read the file back as blocks and note where things are
D = open(tmp, 'rb').read(); print('header', D[:20], len(D)); assert D[:7] == b'BLENDER'; big = D[7:9].isdigit(); pos = int(D[7:9]) if big else 12; B = []
while pos < len(D):
    if big: code, dna, old, ln, nr = D[pos:pos + 4], *struct.unpack_from('<iQqq', D, pos + 4); hs = 32
    else: code, ln, old, dna, nr = D[pos:pos + 4], *struct.unpack_from('<iQii', D, pos + 4); hs = 24
    B.append(dict(at=pos, data=pos + hs, code=code.rstrip(b'\0').decode(), len=ln, old=old, dna=dna, nr=nr)); pos += hs + ln
    if code == b'ENDB': break
dn = next(b for b in B if b['code'] == 'DNA1'); d = D[dn['data']:dn['data'] + dn['len']]; p = 4
def names_(p):
    n, = struct.unpack_from('<i', d, p + 4); p += 8; o = []
    for _ in range(n): e = d.index(b'\0', p); o.append(d[p:e].decode()); p = e + 1
    return o, (p + 3) & ~3
nm, p = names_(p); ty, p = names_(p); p += 4; tl = struct.unpack_from(f'<{len(ty)}H', d, p); p = (p + 2 * len(ty) + 3) & ~3; ns, = struct.unpack_from('<i', d, p + 4); p += 8; ST = []
for _ in range(ns):
    t, c = struct.unpack_from('<HH', d, p); p += 4; fl = {}; off = 0
    for _ in range(c):
        a, b = struct.unpack_from('<HH', d, p); p += 4; q = nm[b]; dim = 1
        for x in q.split('[')[1:]: dim *= int(x[:-1])
        sz = (8 if q[0] in '*(' else tl[a]) * dim; fl[q.split('[')[0]] = (off, ty[a], dim); off += sz
    ST.append((ty[t], fl, tl[t]))
byold = {b['old']: b for b in B}; of = lambda s: [b for b in B if ST[b['dna']][0] == s and b['code'] not in ('DNA1', 'ENDB')]; F_ = lambda s, f: next(x for x in ST if x[0] == s)[1][f]
M = dict(arrays={}, ns=NS, ks=KS, keys=keys, parts=PARTS, joints=names, parent=par, big=big, size=len(D)); hold = bytearray(D)
for k, v in MK.items(): i = D.find(v); assert i > 0, k; assert D.find(v, i + 4) < 0, ('twice', k); M['arrays'][k] = [i, len(v)]; hold[i:i + len(v)] = bytes(len(v))
rp = lambda a: struct.unpack_from('<Q', D, a)[0]; cs = lambda a: D[a:D.index(b'\0', a)].decode()
# bones
bo = {}; L = tl[ty.index('Bone')]
for b in of('Bone'):
    for i in range(b['nr']): a = b['data'] + i * L; bo[cs(a + F_('Bone', 'name')[0])] = {f: a + F_('Bone', f)[0] for f in ('head', 'tail', 'arm_head', 'arm_tail', 'arm_mat', 'bone_mat', 'length')}
M['bones'] = [bo[n] for n in names]; M['boneM'] = [[round(x, 7) for x in struct.unpack_from('<16f', D, bo[n]['arm_mat'])] for n in names]
pc = {}; L = tl[ty.index('bPoseChannel')]
for b in of('bPoseChannel'):
    for i in range(b['nr']): a = b['data'] + i * L; pc[cs(a + F_('bPoseChannel', 'name')[0])] = a + F_('bPoseChannel', 'quat')[0]
M['pose'] = [pc[n] for n in names]
# curves of motion: where the key array sits, and where its length is written
M['curves'] = []; L = tl[ty.index('FCurve')]
for b in of('FCurve'):
    for i in range(b['nr']):
        a = b['data'] + i * L; path = cs(byold[rp(a + F_('FCurve', '*rna_path')[0])]['data']); bz_ = byold[rp(a + F_('FCurve', '*bezt')[0])]; M['curves'].append(dict(path=path, i=struct.unpack_from('<i', D, a + F_('FCurve', 'array_index')[0])[0], tot=a + F_('FCurve', 'totvert')[0], block=bz_['at'], data=bz_['data'], len=bz_['len'], act=(a + F_('FCurve', 'active_keyframe_index')[0]) if 'active_keyframe_index' in next(x for x in ST if x[0] == 'FCurve')[1] else 0))
M['bezt'] = dict(size=tl[ty.index('BezTriple')], vec=F_('BezTriple', 'vec')[0], sample=D[M['curves'][0]['data']:M['curves'][0]['data'] + tl[ty.index('BezTriple')]].hex())
# packed pictures
M['pics'] = {}; imL = {b['old']: b for b in B if b['code'] == 'IM'}
for b in B:
    if b['code'] != 'IM': continue
    nme = cs(b['data'] + F_('ID', 'name')[0])[2:]; lb = rp(b['data'] + F_('Image', 'packedfiles')[0]); ip = byold[lb]; pf = byold[rp(ip['data'] + F_('ImagePackedFile', '*packedfile')[0])]; dt = byold[rp(pf['data'] + F_('PackedFile', '*data')[0])]; M['pics'][nme] = dict(size=pf['data'] + F_('PackedFile', 'size')[0], block=dt['at'], data=dt['data'], len=dt['len'])
# single values

def spots(v):
    x = struct.pack('<3f', *v[:3]); o = []; i = D.find(x)
    while i >= 0: o.append(i); i = D.find(x, i + 1)
    return o
M['colors'] = {k: spots(v) for k, v in V3.items() if k in ('Top cloth', 'Bottom cloth', 'Hair')}
sc = next(b for b in B if b['code'] == 'SC'); r = F_('Scene', 'r')[0]; M['scene'] = dict(efra=sc['data'] + r + F_('RenderData', 'efra')[0], fps=sc['data'] + r + F_('RenderData', 'frs_sec')[0])
print([k for k in next(x for x in ST if x[0]=='Object')[1] if 'vis' in k or 'rest' in k]); VF = next(k for k in next(x for x in ST if x[0] == 'Object')[1] if k in ('visibility_flag', 'restrictflag', 'visibility'))
M['obj'] = {}
for b in B:
    if b['code'] == 'OB': n = cs(b['data'] + F_('ID', 'name')[0])[2:]; M['obj'][n] = dict(loc=b['data'] + F_('Object', 'loc')[0], vis=b['data'] + F_('Object', VF)[0]) | ({'inv': b['data'] + F_('Object', 'parentinv')[0]} if n == 'Hair' else {})
M['acts'] = [b['data'] for b in B if b['code'] == 'AC']; print('colors', M['colors'], 'curves', len(M['curves']), 'pics', M['pics'].keys(), 'bezt', M['bezt'], 'obj', M['obj'])
# the share of each cloth point in the 'Cloth' group, so points beyond the hem can be switched off
L = tl[ty.index('MDeformVert')]; dw, tw = F_('MDeformVert', '*dw')[0], F_('MDeformVert', 'totweight')[0]; M['mask'] = {}
for k, o in (('Top', top), ('Bottoms', low)):
    n = len(o.data.vertices); gi = o.vertex_groups['Cloth'].index; b = [x for x in of('MDeformVert') if x['nr'] == n]; assert len(b) == 1, (k, len(b)); out = []
    for i in range(n):
        a = b[0]['data'] + i * L; c = struct.unpack_from('<i', D, a + tw)[0]; q = byold[rp(a + dw)]['data']; out.append(next(q + 8 * z + 4 for z in range(c) if struct.unpack_from('<I', D, q + 8 * z)[0] == gi))
    M['mask'][k] = [out[0]] + [out[i] - out[i - 1] for i in range(1, n)]
g = gzip.compress(bytes(hold), 9); open(OUT + 'template.bin', 'wb').write(g); json.dump(M, open(OUT + 'template.json', 'w'), separators=(',', ':')); print('template', len(D), '->', len(g), 'json', os.path.getsize(OUT + 'template.json'))
