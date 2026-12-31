import sys,time,os,shutil; sys.path.insert(0,'/tmp/ad'); import bpy, numpy as np
bpy.ops.wm.read_factory_settings(use_empty=True); import headcast; headcast.register(); from headcast import person,track,gnm; C=bpy.context; H='/tmp/hctrack52'; os.makedirs(H,exist_ok=True); track.home=lambda: H
print('python',track.python(), 'ready',track.ready())
if not os.path.exists(H+'/'+track.MODEL): os.symlink('/home/claude/headcast/public/models/'+track.MODEL,H+'/'+track.MODEL)
import subprocess; r=subprocess.run([track.python(),'-m','pip','install','--upgrade','--no-deps','--only-binary=:all:','--disable-pip-version-check','--target',H+'/lib',*track.NEEDS],capture_output=True,text=True); print('pip',r.returncode,r.stderr[-300:]); print('ready',track.ready(), subprocess.run(['du','-sh',H+'/lib'],capture_output=True,text=True).stdout)
bpy.ops.headcast.new(kind='AVERAGE'); rig=person.current(C); C.scene.render.fps=24
def wait(s=500):
    t=time.time(); last=''
    while (track.state['busy'] or track._after) and time.time()-t<s:
        track._pump(); time.sleep(.05)
    track._pump(); print(track.state['note'],'| error:',track.state['error'],'|',round(time.time()-t,1),'s')
print('skip') if 1 else print(bpy.ops.headcast.video(filepath='/tmp/ad/short.mp4',fit=True,careful=False)); wait(); kb=person.part(rig,'Head').data.shape_keys
i0=person.get_id(rig).copy(); print(bpy.ops.headcast.photo(filepath='/tmp/ad/p.png')); wait(); print('shape changed',np.linalg.norm(person.get_id(rig)-i0))
import cv2
# webcam, with a film standing in for the camera
REAL=cv2.VideoCapture
class Fake:
    def __init__(s,*a): s.v=REAL('/tmp/ad/short.mp4')
    def isOpened(s): return True
    def set(s,*a): pass
    def read(s):
        ok,f=s.v.read()
        if not ok: s.v.set(1,0); ok,f=s.v.read()
        return ok,f
    def release(s): pass
real=cv2.VideoCapture; cv2.VideoCapture=Fake; C.scene.headcast_fit=True; bpy.ops.headcast.webcam(); t=time.time(); seen=set()
while time.time()-t<12: track.live_tick(); seen.add(round(kb.key_blocks['jaw_drop'].value if 0 else person.part(rig,'Head').data.shape_keys.key_blocks['jaw_drop'].value,2)); time.sleep(.016)
print('live',track.state['note'],round(track.state['fps'],1),'a second, jaw positions seen',len(seen),track.state['error']); bpy.ops.headcast.webcam(); cv2.VideoCapture=real; print('stopped',track.state['live'])
