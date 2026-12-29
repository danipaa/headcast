"""Full-body companion mesh from the GNM Body preview: 3 stances x (base + 6 shape sliders)."""
import numpy as np, json, os
M=os.environ.get('GNM_MODELS','../models')
from scipy.spatial import cKDTree
from gnm.shape import gnm_numpy
B=gnm_numpy.GNM.from_remote(version=gnm_numpy.GNMMajorVersion.V4,variant=gnm_numpy.GNMVariant.BODY)
h=np.load(M+'/v4_0/gnm_head.npz'); eh=h['expression_basis'].transpose(1,0,2).reshape(17821,-1); eb=B.expression_basis.transpose(1,0,2).reshape(37105,-1)
gi=np.where(B.vertex_group('head')>.5)[0]; assert len(gi)==17821
P=np.random.default_rng(0).normal(size=(eh.shape[1],24)).astype('f4'); mv=np.linalg.norm(eh,axis=1)>1e-5
off=(B.template_vertex_positions[gi]).mean(0)-h['template_vertex_positions'].mean(0)
# head vertex -> body vertex: moving ones by expression signature, the rest by position
m=np.zeros(17821,int); T=B.template_vertex_positions
m[mv]=cKDTree(eb@P).query((eh@P)[mv])[1]; off=np.median(T[m[mv]]-h['template_vertex_positions'][mv],0)
# same quad topology on both sides: flood-fill the match outward from the face
def emap(Q): return {(int(f[k]),int(f[(k+1)%4])):(int(f[(k+2)%4]),int(f[(k+3)%4])) for f in Q for k in range(4)}
eh_,eb_=emap(h['quads']),emap(B.quads); M=-np.ones(17821,int); M[mv]=m[mv]
hq=h['quads']; todo=[e for f in hq for k in range(4) for e in [(int(f[k]),int(f[(k+1)%4]))] if M[e[0]]>=0 and M[e[1]]>=0]; seen=set(todo); bad=0
while todo:
    x,y=todo.pop()
    if (M[x],M[y]) not in eb_: bad+=1; continue
    (c,d),(c2,d2)=eh_[(x,y)],eb_[(M[x],M[y])]
    for u,w in ((c,c2),(d,d2)):
        if M[u]<0: M[u]=w
        elif M[u]!=w: bad+=1
    loop=[x,y,c,d]
    for k in range(4):
        e=(loop[(k+1)%4],loop[k])
        if e in eh_ and e not in seen: seen.add(e); todo.append(e)
print('flood unmatched',int((M<0).sum()),'conflicts',bad)
left=np.where(M<0)[0]
if len(left):  # separate shells with no moving verts (upper teeth, eyeballs): same vertex order inside the shell
    free=np.setdiff1d(gi,M[M>=0]); d,i=cKDTree(T[free]).query(h['template_vertex_positions'][left]+off); M[left]=free[i]
m=M
print('offset',off,'max pos err mm',np.linalg.norm(T[m]-off-h['template_vertex_positions'],axis=1).max()*1000,'unique',len(set(m)))
inv=-np.ones(37105,int); inv[m]=np.arange(17821)
q=B.quads; keep=~(inv[q]>=0).all(1); q=q[keep]; used=np.unique(q); ring=used[inv[used]>=0]; body=used[inv[used]<0]; print('body quads',len(q),'verts',len(body),'ring',len(ring))
remap=-np.ones(37105,int); order=np.concatenate([body,ring]); remap[order]=np.arange(len(order))
J=list(B.joint_names); N=B.num_joints
def stance(a,elbow,leg):
    r=np.zeros((N,3),'f4')
    for s,sg in(('right',1),('left',-1)): r[J.index(s+'_arm'),2]=sg*a; r[J.index(s+'_elbow'),1]=-sg*elbow; r[J.index(s+'_leg'),2]=-sg*leg
    return r
w2b=lambda r:B.world_aligned_to_bone_aligned_rotations(r) if str(B.rotation_frame)=='bone_aligned' else r
st=dict(T=w2b(stance(-.78,0,0)),A=w2b(stance(0,0,0)),Relaxed=w2b(stance(.42,.12,0)))
print(B.rotation_frame)
names=[str(x) for x in B.identity_names]; 
ids=[np.zeros(B.identity_dim,'f4')]
span=np.array([np.ptp((T+0*T+B.vertex_identity_basis[k])[:,1]) for k in range(B.identity_dim)])
mag=np.linalg.norm(B.vertex_identity_basis[:,body],axis=2).mean(1); joint=np.linalg.norm(B.joint_identity_basis,axis=2).mean(1)
top=['Height','Build','Frame','Shape 3','Shape 4','Shape 5']
e=None; ids.append(e)
for q_ in range(5): e=np.zeros(B.identity_dim,'f4'); e[names.index(f'body_00{q_}')]=1.; ids.append(e)
out=bytearray(); man={}
def add(n,a):
    while len(out)%4: out.append(0)
    man[n]=dict(o=len(out),n=int(a.size),t={'float32':'f4','int16':'i2','uint16':'u2'}[a.dtype.name]); out.extend(np.ascontiguousarray(a).tobytes())
hr=inv[ring]; anchor=np.where(np.linalg.norm(h['template_vertex_positions']-np.array([0,.2,0]),axis=1)<.05)[0]
for n,r in st.items():
    base=None
    for i,e in enumerate(ids):
        if e is None: # leg length: stretch everything below the hips
            v=base.copy(); dv=np.zeros_like(base); hip=-.50; lo=base[:,1]<hip; mid=np.abs(base[:,0])<.3; dv[lo&mid,1]=(base[lo&mid,1]-hip)*.07
            s=np.abs(dv).max()/32767; add(f'{n}_{i-1}',np.round(dv/s).astype('i2')); man[f'{n}_{i-1}']['k']=float(s); continue
        v=B(identity=e,rotations=r)
        # keep the neck glued to the head model: align on the ring
        v=v-(v[ring]-(h['template_vertex_positions'][hr])).mean(0); v=v[order].astype('f4')
        if i==0: base=v; add(n,v)
        else:
            dv=v-base; s=np.abs(dv).max()/32767; add(f'{n}_{i-1}',np.round(dv/s).astype('i2')); man[f'{n}_{i-1}']['k']=float(s)
    print(n,'height',np.ptp(base[:,1]))
tr=remap[q]; add('quads',tr.astype('u2')); add('ring',hr.astype('u2'))
t2=cKDTree(st and h['template_vertex_positions'][hr]); d,i=t2.query(np.frombuffer(out,dtype='f4',count=len(order)*3,offset=man['A']['o']).reshape(-1,3)); add('near',i.astype('u2')); add('fall',np.exp(-(d/.035)**2).astype('f4'))
open('public/data/body.bin','wb').write(out); json.dump(dict(arrays=man,nBody=len(body),nRing=len(ring),stances=list(st),shapes=top),open('public/data/body.json','w')); print(len(out)/1e6,'MB')
