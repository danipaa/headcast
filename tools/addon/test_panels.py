import sys,types,traceback; sys.path.insert(0,'/tmp/pk'); import bpy
bpy.ops.wm.read_factory_settings(use_empty=True); import headcast; headcast.register(); from headcast import person,library,track; library.folder=lambda:'/tmp/hclib2'
bad=[]; count=dict(p=0,o=0)
class L:
    def __getattr__(s,n):
        if n.startswith('__'): raise AttributeError(n)
        return lambda *a,**k: L()
    def prop(s,o,name,**k):
        count['p']+=1
        if name not in o.bl_rna.properties and not hasattr(o,name): bad.append(('prop',o,name))
        ic(k)
    def template_icon_view(s,o,name,**k):
        if not hasattr(o,name): bad.append(('iv',name))
    def operator(s,id,**k):
        count['o']+=1; m,n=id.split('.')
        try: op=getattr(getattr(bpy.ops,m),n); t=op.get_rna_type()
        except Exception as e: bad.append(('op',id)); return types.SimpleNamespace()
        ic(k); P={x.identifier for x in t.properties}
        class O:
            def __setattr__(s,a,v):
                if a not in P: bad.append(('opprop',id,a))
        return O()
    def label(s,**k): ic(k)
    def __setattr__(s,a,v): pass
icons={i.identifier for i in bpy.types.UILayout.bl_rna.functions['prop'].parameters['icon'].enum_items}
def ic(k):
    if 'icon' in k and k['icon'] not in icons: bad.append(('icon',k['icon']))
def draw(tag):
    n=0
    for c in dir(bpy.types):
        k=getattr(bpy.types,c)
        if isinstance(k,type) and issubclass(k,bpy.types.Panel) and k.__module__.startswith('headcast'):
            try:
                if hasattr(k,'poll') and not k.poll(bpy.context): continue
                s=types.SimpleNamespace(layout=L(),bl_label=getattr(k,'bl_label','')); 
                for a in dir(k):
                    if not a.startswith('_') and a not in('draw','layout'):
                        try: setattr(s,a,getattr(k,a))
                        except Exception: pass
                k.draw(s,bpy.context); n+=1
            except Exception as e: traceback.print_exc(); bad.append((tag,c,repr(e)))
    print(tag,'panels',n,count,'problems',bad)
draw('empty scene'); bpy.ops.headcast.new(); draw('with a person'); track.home=lambda:'/tmp/hctrack52'; track.state['error']='x'; draw('error'); 
f=[n for n in dir(library) if 'regist' in n or 'asset' in n]; print(f); print([(l.name,l.path) for l in bpy.context.preferences.filepaths.asset_libraries])
for n in ('register_library','ensure_library','ensure'):
    if hasattr(library,n): getattr(library,n)(); print(n,[(l.name,l.path) for l in bpy.context.preferences.filepaths.asset_libraries])
