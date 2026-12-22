"""One colour pass for the clinic photographs (v1.8), run after the relight.

    python3 -I tools/clinic_grade.py IN_DIR OUT_DIR [02 03 ...]     # reads IN_DIR/NN.png, writes OUT_DIR/NN.png

Arithmetic only, so nothing in the room can move: midtones up and shadows opened, some of the orange taken off the oak
and the yellow off the lamp-lit tile, and near-neutral surfaces (ceilings, walls, floors) brought to one warm white. That
is what makes sixteen frames read as one shoot. SET holds the lift and the wood correction for each frame.

Needs Pillow and NumPy.
"""
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

np.seterr(all='ignore')  # NumPy on Apple silicon warns about matmul on clean input

M = np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]])
WP = np.array([.95047,1,1.08883]); MI = np.linalg.inv(M)

def to_lab(rgb):
    c = np.where(rgb<=.04045, rgb/12.92, ((rgb+.055)/1.055)**2.4) @ M.T / WP
    f = np.where(c>.008856, np.cbrt(c), 7.787*c+16/116)
    return np.stack([116*f[...,1]-16, 500*(f[...,0]-f[...,1]), 200*(f[...,1]-f[...,2])],-1)

def to_rgb(lab):
    fy=(lab[...,0]+16)/116; f=np.stack([fy+lab[...,1]/500, fy, fy-lab[...,2]/200],-1)
    c=np.where(f**3>.008856, f**3, (f-16/116)/7.787)*WP@MI.T
    c=np.clip(c,0,None); return np.clip(np.where(c<=.0031308, 12.92*c, 1.055*c**(1/2.4)-.055),0,1)

# lift: how far the midtones rise; wood: how much orange comes off
SET = {'02':(.86,.24),'03':(.87,.24),'04':(.86,.24),'05':(.80,.24),'06':(.86,.20),'07':(.84,.20),'08':(.78,.24),'09':(.80,.26),
       '10':(.80,.34),'11':(.80,.34),'12':(.86,.16),'13':(.84,.16),'14':(.90,.20),'15':(.86,.30),'16':(.92,.22),'17':(.92,.26)}

def ss(x,a,b):
    t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)

def go(job):
    src,dst,n=job; lift,wood=SET[n]
    im=np.asarray(Image.open(f'{src}/{n}.png').convert('RGB'),float)/255
    lab=to_lab(im); L,a,b=lab[...,0]/100,lab[...,1],lab[...,2]
    # midtones up, whites and blacks where they were
    L2=L**lift; L2=L2+.03*(1-ss(L2,0,.35))*ss(L2,.01,.12)
    C=np.hypot(a,b); hue=np.degrees(np.arctan2(b,a))
    warm=ss(hue,38,60)*(1-ss(hue,112,128))*ss(C,10,24)          # oak, and lamp-lit tile
    k=1-wood*warm; a2=a*k*(1-.12*warm); b2=b*k
    neutral=(1-ss(C,5,12))*ss(L,.45,.75)                        # ceilings, walls, floor
    a2=a2*(1-.75*neutral)+.6*.75*neutral; b2=b2*(1-.45*neutral)+4.2*.45*neutral
    out=to_rgb(np.stack([L2*100,a2,b2],-1))
    Image.fromarray((out*255+.5).astype('uint8')).save(f'{dst}/{n}.png',compress_level=1); return n

if __name__=='__main__':
    src,dst=sys.argv[1:3]; ns=sys.argv[3:] or list(SET)
    with Pool(4) as p: print(*p.imap_unordered(go,[(src,dst,n) for n in ns]))
