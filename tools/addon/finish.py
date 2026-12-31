"""Packs the baked layers three to a picture and turns the baked person into the add-on's starting person."""
import bpy, sys, os, json, numpy as np; from PIL import Image; B='/tmp/bake/'; D='/home/claude/headcast/addon/headcast/data/'; sys.path.insert(0,'/home/claude/headcast/public'); sys.path.insert(0,'/tmp/ad'); import skin_layers as K
os.makedirs(D+'hair',exist_ok=True); PK=[('a',('vascular','cool','melanin')),('b',('wrinkle','pore','grain')),('c',('rough','oil','dry')),('d',('scatter','lip','cavity'))]
NM={'vascular':'vascular_warmth','cool':'cool_undertone','melanin':'melanin_variation','wrinkle':'wrinkle_height','pore':'pore_height','grain':'grain_height','rough':'base_roughness','oil':'oil_mask','dry':'dryness_mask','scatter':'scatter_weight','lip':'lip_mask','cavity':'cavity'}; T='/tmp/bake/pack/'; os.makedirs(T,exist_ok=True)
for o in ('head','body'):
    for n,ks in PK:
        im=np.dstack([np.asarray(Image.open(f'{B}{o}_{NM[k]}.png').convert('RGB'))[...,0] for k in ks]); Image.fromarray(im).save(f'{T}{o}_layers_{n}.jpg',quality=95 if n=='b' else 90,subsampling=0)
bpy.ops.wm.open_mainfile(filepath=B+'base.blend'); C=bpy.context
def imgs(o):
    m={}
    for n,ks in PK:
        i=bpy.data.images.load(f'{T}{o}_layers_{n}.jpg'); i.name=f'HC {o} layers {n}'; i.colorspace_settings.name='Non-Color'; i.pack(); i.filepath=''
        for c,k in enumerate(ks): m[k]=(i,c)
    return m
tone=(.427,.24,.166,1)
for o,slot in (('head','Head'),('body','Body')):
    ob=bpy.data.objects[slot]; mt=ob.material_slots[0].material; print(mt.name); n=K.use_group(mt,K.skin_group(bpy,imgs(o),f'Headcast Skin {o}')); n.inputs['Skin tone'].default_value=tone; at=mt.node_tree.nodes.new('ShaderNodeAttribute'); at.attribute_name='hc_scalp'; at.location=(-260,-300); mt.node_tree.links.new(at.outputs['Fac'],n.inputs['Hair cover']); mt.name='Headcast skin '+o
# the eye: keep its picture, let a colour tint the iris
t=next(s.material for s in bpy.data.objects['Head'].material_slots if s.material.name=='Eye').node_tree; N,L=t.nodes.new,t.links.new; tx=next(n for n in t.nodes if n.type=='TEX_IMAGE'); P=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED')
hs,mr,ir,sc,mx=N('ShaderNodeSeparateColor'),N('ShaderNodeMapRange'),N('ShaderNodeRGB'),N('ShaderNodeVectorMath'),N('ShaderNodeMix'); hs.mode='HSV'; ir.name=ir.label='Iris colour'; ir.outputs[0].default_value=(.1,.05,.02,1); mr.inputs['From Min'].default_value,mr.inputs['From Max'].default_value=.3,.55; ml=N('ShaderNodeMath'); ml.operation='MULTIPLY'; ml.inputs[1].default_value=6.5; sc.operation='SCALE'; mx.data_type='RGBA'
for i,n in enumerate((ir,hs,mr,ml,sc,mx)): n.location=(-650+110*i,-200-90*(i%3))
L(tx.outputs[0],hs.inputs[0]); L(hs.outputs[1],mr.inputs['Value']); L(hs.outputs[2],ml.inputs[0]); L(ir.outputs[0],sc.inputs[0]); L(ml.outputs[0],sc.inputs['Scale']); L(mr.outputs['Result'],mx.inputs['Factor']); q=[x for x in mx.inputs if x.type=='RGBA']; L(tx.outputs[0],q[0]); L(sc.outputs[0],q[1]); L(next(x for x in mx.outputs if x.type=='RGBA'),P.inputs['Base Color'])
for s in bpy.data.objects['Head'].material_slots: print('slot',s.material.name,[x.type for x in s.material.node_tree.nodes])
h=bpy.data.objects['Hair']; c=bpy.data.hair_curves.new('Hair'); [c.materials.append(m) for m in h.data.materials]; old=h.data; h.data=c; bpy.data.hair_curves.remove(old)
rig=bpy.data.objects['Headcast Rig']
for i in (rig,bpy.data.objects['Head'].data.shape_keys): i.animation_data_clear()
for p in rig.pose.bones: p.matrix_basis.identity()
col=bpy.data.collections.new('Person'); C.scene.collection.children.link(col)
for o in [rig]+list(rig.children): [x.objects.unlink(o) for x in list(o.users_collection)]; col.objects.link(o)
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
bpy.data.orphans_purge(do_recursive=True); print([ (i.name,i.size[0],i.users) for i in bpy.data.images])
bpy.data.libraries.write(D+'base.blend',{col},fake_user=True,compress=True); print('base',os.path.getsize(D+'base.blend')/1e6)
mj=json.load(open('/home/claude/headcast/public/blend/template.json'))['parts']; json.dump({k:v['verts'] for k,v in mj.items()},open(D+'cloth.json','w'),separators=(',',':'))
import shutil; shutil.copy('/home/claude/headcast/public/figure/features.json',D+'features.json'); shutil.copy(B+'presets.json',D+'presets.json')
