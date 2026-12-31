import sys,json,os,numpy as np; sys.path.insert(0,'/tmp/ad'); import bpy, headcast.person as P, headcast.gnm as G
B='/tmp/bake/'; D='/home/claude/headcast/addon/headcast/data/hair/'; j=json.load(open(B+'hair.json')); tot=0
for k,v in j.items():
    n,K=v['n'],v['k']; p=np.fromfile(f'{B}h_{k}.p','<i2').reshape(n,K,3); r=np.fromfile(f'{B}h_{k}.r','u1'); l=np.fromfile(f'{B}h_{k}.l','u1')
    if K==14: keep=9000; s=np.linspace(0,n-1,min(n,keep)).astype(int); p,r,l=p[s],r[s],l[s]
    at,_=P._ride(k,p.astype('f4')/4e4); q=p.copy(); q[:,1:]=np.diff(p,axis=1); np.savez_compressed(D+k+'.npz',p=q,r=r,l=l,at=at.astype('u2')); tot+=os.path.getsize(D+k+'.npz')
print(len(j),tot/1e6,'MB', {k:v['full'] for k,v in list(j.items())[-3:]})
