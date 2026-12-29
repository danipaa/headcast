"""Packs the GNM OpenXR head (Apache-2.0, Google) into compact binaries for the web app."""
import numpy as np, json, os
M=os.environ.get('GNM_MODELS','../models')
o=np.load(M+'/v4_0/gnm_openxr_head.npz'); out='public/data/'
gn=list(o['vertex_group_names']); G={n:o['vertex_groups'][i] for i,n in enumerate(gn)}
V=o['template_vertex_positions']; nV=len(V)
buf=bytearray(); man={}
def add(name,a):
    a=np.ascontiguousarray(a)
    while len(buf)%4: buf.append(0)
    man[name]=dict(o=len(buf),n=int(a.size),t={'float32':'f4','uint16':'u2','int16':'i2','uint8':'u1','int8':'i1','uint32':'u4'}[a.dtype.name],s=list(a.shape)); buf.extend(a.tobytes())
add('base',V.astype('f4')); add('joints',o['template_joint_positions'].astype('f4'))
# render vertices: split at uv seams
q=o['quads']; quv=o['quad_uvs']; comp=list(o['mesh_component_names'])
key=np.c_[q.reshape(-1),np.round(quv.reshape(-1,2)*1e5).astype(int)]
u,first,inv=np.unique(key,axis=0,return_index=True,return_inverse=True); inv=inv.reshape(-1,4)
add('rv',u[:,0].astype('u2')); add('uv',quv.reshape(-1,2)[first].astype('f4'))
def part(c): return (G[c]>0.5)[q].all(1)
eyeext=(G['eye_exteriors']>0.5)[q].all(1); teeth=(G['teeth']>.5)[q].all(1)
mats=dict(skin=part('skin'),eye=(part('left_eye')|part('right_eye'))&~eyeext,cornea=eyeext,teeth=teeth,
  gums=(part('upper_teeth_and_gums')|part('lower_teeth_and_gums'))&~teeth,tongue=part('tongue'))
assert sum(m.sum() for m in mats.values())==len(q), {k:int(v.sum()) for k,v in mats.items()}
order=np.concatenate([np.where(m)[0] for m in mats.values()]); groups=[];s=0
for k,m in mats.items(): groups.append([k,s,int(m.sum())]); s+=int(m.sum())
add('quads',inv[order].astype('u2')); add('vquads',q[order].astype('u2'))
E=o['expression_basis']; idx=[];d=[];off=[0]; es=np.abs(E).max((1,2))/32767
for e,sc in zip(E,es):
    i=np.where(np.abs(e).max(1)>1.5e-5)[0]; idx.append(i); d.append(np.round(e[i]/sc)); off.append(off[-1]+len(i))
add('eOff',np.array(off,'u4')); add('eIdx',np.concatenate(idx).astype('u2')); add('eDel',np.concatenate(d).astype('i2')); add('eScale',es.astype('f4'))
# Fine expression: the part of the full 383-component GNM expression space that the 68 named shapes cannot reach,
# reduced to its strongest directions and scaled to one standard deviation each.
h=np.load(M+'/v4_0/gnm_head.npz'); fw=np.repeat(np.sqrt(G['skin_exterior']*(.15+.85*(G['hockey_mask']>.5))),3); Ef=h['expression_basis'].reshape(383,-1); X=E.reshape(68,-1); A=X*fw
Q=Ef-np.linalg.solve(A@A.T+1e-9*np.eye(68),A@(Ef*fw).T).T@X; w2,U=np.linalg.eigh((Q*fw)@(Q*fw).T); U=U[:,::-1][:,:48]; U*=np.sign(U[np.abs(U).argmax(0),np.arange(48)]); F=(U.T@Q).reshape(48,-1,3)
fi=np.where(np.abs(F).max((0,2))>4e-5)[0]; F=F[:,fi]; fs=np.abs(F).max((1,2))/127; add('fIdx',fi.astype('u2')); add('fDel',np.round(F/fs[:,None,None]).astype('i1')); add('fScale',fs.astype('f4')); print('fine verts',len(fi))
I=o['vertex_identity_basis']; sc=np.abs(I).max((1,2))/127; add('iDel',np.round(I/sc[:,None,None]).astype('i1')); add('iScale',sc.astype('f4'))
add('iJoint',o['joint_identity_basis'].astype('f4'))
add('skin',np.round(o['skinning_weights'].T*255).astype('u1')); add('mirror',o['mirror_indices'].astype('u2'))
lm=json.load(open(M+'/tflite/glr_head_small/metadata.json'))['signatures'][0]['tasks'][0]['landmarks']['landmark_indices']; add('lm',np.array(lm,'u2'))
regs=['skin_exterior','irises','pupils','scleras','ears','upper_lip','lower_lip','mouth_sock','eye_sockets','hockey_mask','nose_region','forehead_region']+[n for n in gn if n.endswith('_region') and n not in('nose_region','forehead_region')]+['teeth','tongue','gums','left','right']
add('regions',np.stack([np.round(G[r]*255) for r in regs]).astype('u1'))
open(out+'head.bin','wb').write(buf)
json.dump(dict(arrays=man,groups=groups,regions=regs,expr=[str(x) for x in o['expression_names']],ident=[str(x) for x in o['identity_names']],nV=nV),open(out+'head.json','w'))
