import json,numpy as np
J=json.load(open('esp/ev.json')); 
def viseme(p):
    p=p.strip("',"); # shut fv jaw wide round teeth
    b=p.rstrip('#').rstrip('_')
    if b in('m','b','p','B'): return (1,0,.04,0,0,0)
    if b in('f','v'): return (.0,1,.08,.1,0,.2)
    if b in('s','z','s['): return (0,0,.08,.35,0,1)
    if b in('S','Z','tS','dZ'): return (0,0,.1,0,.55,1)
    if b in('T','D'): return (0,0,.16,.1,0,.45)
    if b in('t','d','n','l','n^','t2','d.','t.','n-','r-','*','J','c'): return (0,0,.2,.15,0,.25)
    if b in('k','g','N','h','H','?','R',';'): return (0,0,.25,.1,0,0)
    if b in('w',): return (0,0,.12,0,1,0)
    if b in('r',): return (0,0,.2,0,.5,.1)
    if b in('j',): return (0,0,.15,.7,0,.1)
    if p.startswith('_') or p=='': return (0,0,0,0,0,0)
    v=p.replace(':','').replace('~','')
    T={'i':(.15,1,0),'I':(.25,.65,0),'I2':(.25,.6,0),'e':(.4,.75,0),'eI':(.4,.8,0),'E':(.55,.55,0),'E@':(.55,.5,0),'e@':(.5,.55,0),'a':(.9,.3,0),'aa':(.85,.35,0),'a#':(.45,.2,0),'a-':(.5,.2,0),'aI':(.85,.45,0),'aU':(.85,0,.35),'A':(1,.05,0),'A@':(.95,.05,.05),'0':(.9,0,.15),'V':(.65,.1,0),'@':(.35,.1,.05),'@-':(.25,.1,0),'@2':(.35,.1,0),'@L':(.3,.1,.1),'3':(.35,0,.35),'O':(.7,0,.55),'O2':(.65,0,.5),'O@':(.6,0,.6),'o':(.45,0,.8),'oU':(.45,0,.8),'o@':(.5,0,.7),'U':(.25,0,.65),'U@':(.3,0,.65),'u':(.15,0,1),'y':(.15,0,.95),'i@':(.3,.7,0),'i@3':(.3,.7,0),'I#':(.22,.6,0)}
    t=T.get(v,(.4,.2,.1)); return (0,0,t[0],t[1],t[2],0)
X=[];Y=[];G=[]
OFF=[-9,-6,-4,-2,-1,0,1,2,4,6,9]
for i,j in enumerate(J):
    ev=j['ev']+[]; 
    for a in ('','_a','_b'):
        F=np.fromfile(f'esp/{i}{a}.f','<f4').reshape(-1,5); n=len(F); y=np.zeros((n,6)); 
        for k,(t,p) in enumerate(ev):
            e=ev[k+1][0] if k+1<len(ev) else t+80; y[int(t/10):max(int(t/10)+1,int(e/10))]=viseme(p)
        # light coarticulation on the slow targets
        for c in (2,3,4): 
            w=np.hanning(9 if c==2 else 13); w/=w.sum(); y[:,c]=np.convolve(y[:,c],w,'same')
        P=np.pad(F,((9,9),(0,0)),mode='edge'); X.append(np.concatenate([P[9+o:9+o+n] for o in OFF],1)); Y.append(y); G.append(np.full(n,i))
X=np.concatenate(X).astype('f4');Y=np.concatenate(Y).astype('f4');G=np.concatenate(G); te=G%6==0; print(X.shape,Y[:,0].mean())
rng=np.random.default_rng(1); H=28; W1=rng.normal(0,.12,(X.shape[1],H)).astype('f4');b1=np.zeros(H,'f4');W2=rng.normal(0,.1,(H,6)).astype('f4');b2=np.full(6,-1.5,'f4'); P=[W1,b1,W2,b2]; M=[np.zeros_like(p) for p in P];V=[np.zeros_like(p) for p in P]; pw=np.array([3,4,1.2,1.5,1.5,1.2],'f4'); tr=np.where(~te)[0]; it=0
def fw(x): h=np.tanh(x@W1+b1); return h,1/(1+np.exp(-(h@W2+b2)))
for ep in range(26):
    rng.shuffle(tr); lr=.004*(1-ep/26)+.0002
    for s in range(0,len(tr),512):
        q=tr[s:s+512]; x=X[q]+rng.normal(0,.03,(len(q),X.shape[1])).astype('f4'); y=Y[q]; h,o=fw(x); w=np.where(y>.5,pw,1); d=(o-y)*w/len(q); g=[None]*4; g[2]=h.T@d+1e-5*W2; g[3]=d.sum(0); e=(d@W2.T)*(1-h*h); g[0]=x.T@e+1e-5*W1; g[1]=e.sum(0); it+=1
        for k in range(4): M[k]=.9*M[k]+.1*g[k]; V[k]=.999*V[k]+.001*g[k]**2; P[k]-=lr*(M[k]/(1-.9**it))/(np.sqrt(V[k]/(1-.999**it))+1e-8)
h,o=fw(X[te]); y=Y[te]
for c,n in enumerate(['shut','fv','jaw','wide','round','teeth']): 
    r=np.corrcoef(o[:,c],y[:,c])[0,1]; p=o[:,c]>.5; q=y[:,c]>.5; print(n,'corr %.2f prec %.2f rec %.2f'%(r,(p&q).sum()/max(1,p.sum()),(p&q).sum()/max(1,q.sum())))
json.dump({'w1':[round(float(v),3) for v in W1.ravel()],'b1':[round(float(v),3) for v in b1],'w2':[round(float(v),3) for v in W2.ravel()],'b2':[round(float(v),3) for v in b2]},open('mouth.json','w'),separators=(',',':')); import os; print(os.path.getsize('mouth.json'))
