import sys,time,os,shutil; sys.path.insert(0,'/tmp/ad'); import bpy, numpy as np
bpy.ops.wm.read_factory_settings(use_empty=True); import headcast; headcast.register(); from headcast import person,library,track,link,gnm; C=bpy.context
LIB='/tmp/hclib'; shutil.rmtree(LIB,ignore_errors=True); os.makedirs(LIB); library.folder=lambda: LIB
t=time.time(); print(bpy.ops.headcast.new()); print('new person',round(time.time()-t,2)); rig=person.current(C); p=rig.headcast; i0=person.get_id(rig).copy()
p.m_nose_width=2.0; print('slider nose', round(person.feature_values(person.get_id(rig))['Nose width'],3)); p.m_height=12; person.flush(); print('height cm', rig.dimensions.z*100 if 0 else (person.part(rig,'Body').matrix_world.translation.z, rig.location.z)); p.hair='afro'; p.ombre=.8; person.flush()
print('names',sorted(o.name for o in C.scene.objects)[:9]); print(bpy.ops.headcast.reroll(), bpy.ops.headcast.preset(name='Viktor'), bpy.ops.headcast.type(name='Heavy'), bpy.ops.headcast.tone(name='Deep')); person.flush()
# library
t=time.time(); path=library.write(rig.users_collection[0],'Test Man',None); print('saved',os.path.getsize(path)/1e6,'MB',round(time.time()-t,2)); print(library.people(), library.previews()); C.window_manager.headcast_pick='Test Man'; print(bpy.ops.headcast.add()); print('people in scene',len([o for o in C.scene.objects if person.rig_of(o) is o])); r2=person.current(C); print('id kept',np.abs(person.get_id(r2)-person.get_id(rig)).max(),'asset',r2.users_collection[0].asset_data, 'hair', r2.headcast.hair)
with bpy.data.libraries.load(path,assets_only=True) as (a,b): print('assets in file',a.collections)
# dropped as instance
e=bpy.data.objects.new('drop',None); e.instance_type='COLLECTION'
with bpy.data.libraries.load(path,link=False) as (a,b): b.collections=a.collections
e.instance_collection=b.collections[0]; e.location=(1.5,0,0); C.scene.collection.objects.link(e); C.view_layer.update(); library.landed(C.scene); library._free('drop'); print('after drop',len([o for o in C.scene.objects if person.rig_of(o) is o]), 'drop' in bpy.data.objects, [tuple(round(x,2) for x in o.location) for o in C.scene.objects if person.rig_of(o) is o])
# import from the website, then adopt
bpy.ops.wm.read_factory_settings(use_empty=True); 
print(bpy.ops.headcast.import_blend(filepath='/tmp/lab/out/c.blend')); rig=person.current(C); t=time.time(); print(bpy.ops.headcast.adopt(), round(time.time()-t,2)); h=person.part(rig,'Head'); a0=person.cos(h.data.shape_keys.key_blocks[0].data); person.apply_shape(rig); print('unchanged mm',np.abs(person.cos(h.data.shape_keys.key_blocks[0].data)-a0).max()*1000, 'body',np.nan)
rig.headcast.m_jaw_width=1.5; person.flush()
# the website link
import threading,urllib.request,json,struct
link.start(); T={}
def ask():
    H={'Origin':'https://headcast.vercel.app'}
    try:
        T['hello']=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8137/',headers=H)).read()
        T['pose']=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8137/pose',data=json.dumps({'w':{'jaw_drop':.7},'rot':[0,0,0,0,.3,0,0,0,0,0,0,0]}).encode(),headers=H)).status
        try: urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8137/pose',data=b'{}',headers={'Origin':'https://evil.vercel.app'}))
        except Exception as e: T['evil']=str(e)
        j=json.dumps({'name':'From Site','jpg':0,'keep':True}).encode(); T['person']=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8137/person',data=struct.pack('<I',len(j))+j+open('/tmp/lab/out/e1.blend','rb').read(),headers=H)).read()
    except Exception as e: T['err']=repr(e)
    T['done']=1
threading.Thread(target=ask).start(); t=time.time()
while 'done' not in T and time.time()-t<60: link.tick(); time.sleep(.02)
print(T); kb=person.part(rig,'Head').data.shape_keys.key_blocks; print('jaw',kb['jaw_drop'].value,'head turn',tuple(round(x,3) for x in rig.pose.bones['head'].rotation_quaternion), library.people()); link.stop(); headcast.unregister(); print('unregistered')
