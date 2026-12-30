import ctypes,espeakng_loader as L,json,numpy as np,random
lib=ctypes.CDLL(L.get_library_path())
class EV(ctypes.Structure): _fields_=[('type',ctypes.c_int),('uid',ctypes.c_uint),('text_pos',ctypes.c_int),('length',ctypes.c_int),('audio',ctypes.c_int),('sample',ctypes.c_int),('user',ctypes.c_void_p),('id',ctypes.c_char*8)]
sr=lib.espeak_Initialize(1,0,L.get_data_path().encode(),1); buf=[];ev=[]
CB=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.POINTER(ctypes.c_short),ctypes.c_int,ctypes.POINTER(EV))
def cb(w,n,e):
    if n>0: buf.append(np.ctypeslib.as_array(w,(n,)).copy())
    i=0
    while e[i].type:
        if e[i].type==7: ev.append((e[i].audio,e[i].id.decode('utf8','ignore')))
        i+=1
    return 0
c=CB(cb); lib.espeak_SetSynthCallback(c)
en="""My mother bought a big blue balloon for Bob.|Please bring me the paper map, papa.|She stops at the open window and asks about the moon.|We need to talk about the next project before Monday morning.|Fine wine improves with age, but very few vines survive.|Can you hear me now, or should I speak a little louder?|The quick brown fox jumps over the lazy dog.|Peter Piper picked a peck of pickled peppers.|I think that this thing is rather thin.|Everybody loves a good story with a happy ending.|Do not touch the red button under any circumstances.|How much wood would a woodchuck chuck?|Welcome back to the channel, my name is Danny.|Today we are building a robot from the ground up.|Never give up on something you really want.|Tomorrow it will rain across most of the country.|A simple habit can completely change your life.|Look at this picture and tell me what you see.|People who read more books become better writers.|Zoe was zipping up her yellow jacket.|Five hundred and forty seven thousand dollars.|Move the camera a bit closer to his face.|Good evening ladies and gentlemen, thank you for coming.|You should have been there, it was amazing.""".split('|')
other={'ur':['میرا نام دانیال ہے اور میں کراچی میں رہتا ہوں','آج ہم ایک نیا کام شروع کر رہے ہیں','پانی بہت ٹھنڈا ہے مگر مجھے پسند ہے'],'hi':['मेरा नाम दानियाल है और मैं काम करता हूँ','आज मौसम बहुत अच्छा है','पापा बाजार से फल और बादाम लाए'],'es':['Mi mamá me dio un beso muy bonito por la mañana','Por favor pon el pan en la mesa'],'ar':['مرحبا بكم في برنامجنا الجديد','ذهب محمد إلى المكتبة صباحا'],'de':['Mein Bruder baut ein Boot am Bodensee','Wir müssen morgen früh aufstehen'],'fr':['Papa a mis le pain sur la table pour ma mère','Bonjour tout le monde, comment allez vous']}
out=[]; random.seed(4)
def say(v,t,rate,pitch):
    buf.clear(); ev.clear(); lib.espeak_SetVoiceByName(v.encode()); lib.espeak_SetParameter(1,rate,0); lib.espeak_SetParameter(3,pitch,0); b=t.encode('utf8'); lib.espeak_Synth(b,len(b)+1,0,0,0,1,None,None); lib.espeak_Synchronize()
    if not buf: return
    a=np.concatenate(buf)/32768; n=np.interp(np.arange(0,len(a),sr/22050),np.arange(len(a)),a).astype('<f4'); k=len(out); n.tofile(f'esp/{k}.raw'); out.append({'v':v,'ev':list(ev)})
import os; os.makedirs('esp',exist_ok=True)
vs=['en-us','en-gb','en-us+f2','en-us+m3','en-gb+f4','en-us+m7','en+f1','en-us+m1']
for i,t in enumerate(en):
    for v in random.sample(vs,4): say(v,t,random.randint(135,215),random.randint(25,75))
for l,ts in other.items():
    for t in ts:
        for x in ['','+f2','+m3']: say(l+x,t,random.randint(140,200),random.randint(30,70))
json.dump(out,open('esp/ev.json','w')); print(len(out), sorted({e[1] for o in out for e in o['ev']}))
