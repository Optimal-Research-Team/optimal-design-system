"""One colour pass and one coat of film grain for the clinic photographs (v1.8.3), run after the relight.

    python3 -I tools/clinic_grade.py IN_DIR OUT_DIR [02 03 ...]     # reads IN_DIR/NN*.jpg or .png, writes OUT_DIR/NN.png

Arithmetic only, so nothing in the room can move. Each frame's own near-neutral surfaces (ceilings, walls, floors, stone)
are measured in bands of lightness and moved to one warm white, so a frame shot in blue daylight and one shot under lamps
come out as the same afternoon. What is still blue after that is turned down. The curve is a gentle print curve: soft
whites, a little depth in the middle, blacks that are not quite black.

evening(image, n) is the second step: a little warmer, oak and lamplight kept on the apricot side of yellow, warm greys,
a soft glow at the lamps and panes, and the street behind the glass exposed brighter. Since v1.8.3 it also sets the
exposure: medium bright, about six points of L* under v1.8.2, with cream whites instead of near-white ones. go() runs both.

grain(image, seed) is the film grain. It goes on last, at the size that will be shown: grain put on a master is averaged
away when the picture is made smaller.

Needs Pillow and NumPy.
"""
import glob
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageFilter

np.seterr(all='ignore')  # NumPy on Apple silicon warns about matmul on clean input

M = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]], 'float32')
WP = np.array([.95047, 1, 1.08883], 'float32'); MI = np.linalg.inv(M).astype('float32')

def to_lab(rgb):
    c = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4) @ M.T / WP
    f = np.where(c > .008856, np.cbrt(c), 7.787*c+16/116).astype('float32')
    return np.stack([116*f[..., 1]-16, 500*(f[..., 0]-f[..., 1]), 200*(f[..., 1]-f[..., 2])], -1)

def to_rgb(lab):
    fy = (lab[..., 0]+16)/116; f = np.stack([fy+lab[..., 1]/500, fy, fy-lab[..., 2]/200], -1)
    c = np.where(f**3 > .008856, f**3, (f-16/116)/7.787)*WP @ MI.T
    c = np.clip(c, 0, None); return np.clip(np.where(c <= .0031308, 12.92*c, 1.055*c**(1/2.4)-.055), 0, 1)

def ss(x, a, b):
    t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)

# the warm white, by lightness (L*, a*, b*), measured from the reference photographs
KNOT = np.array([0, 20, 40, 60, 78, 90, 97, 100])
A_ = np.array([.5, 1.3, 2.3, 3.0, 2.9, 2.3, 1.0, .4])
B_ = np.array([2.5, 6.0, 10.5, 14.0, 14.0, 12.0, 7.5, 4.5])
# the print curve
CX = np.array([0, 8, 25, 50, 75, 90, 100]); CY = np.array([3.5, 9.5, 24.5, 50.5, 76.5, 90.5, 97.5])
# lift: midtones, for the frames that were shot dark (1 = as relit). warm: how much of the move a frame takes
LIFT = {'06': .93, '07': .90, '08': .90, '09': .90, '10': .92, '11': .92, '13': .95}
WARM = {'10': .55, '11': .55}

def smooth(x, xs, ys):
    """a monotone cubic through the knots, so the curve has no corners"""
    h = np.diff(xs); d = np.diff(ys)/h; m = np.concatenate([[d[0]], (d[:-1]+d[1:])/2, [d[-1]]])
    i = np.clip(np.searchsorted(xs, x, 'right')-1, 0, len(h)-1); t = (x-xs[i])/h[i]
    return ys[i]*(2*t**3-3*t**2+1)+h[i]*m[i]*(t**3-2*t**2+t)+ys[i+1]*(3*t**2-2*t**3)+h[i]*m[i+1]*(t**3-t**2)

# --- the second step ---
K2=np.array([0,20,40,60,78,90,97,100]); DA=np.array([.7,1.5,2.0,2.1,1.8,1.1,.5,.2]); DB=np.array([1.2,3.2,4.8,5.4,4.7,3.4,1.9,1.1])
# the exposure: medium bright. Walls and ceilings come down most, shadows hardly at all, so a room gets calmer, not murky
SX=np.array([0,12,30,55,75,85,93,100.]); SY=np.array([1,10,26.5,50,69.5,78.5,85.5,93])
def blur(x,r):
    s=max(1,int(r/3)); h,w=x.shape; m=Image.fromarray(np.clip(x*255,0,255).astype('uint8')).resize((max(1,w//s),max(1,h//s)),Image.BOX)
    return np.asarray(m.filter(ImageFilter.GaussianBlur(r/s)).resize((w,h),Image.BICUBIC),'float32')/255
# the street behind the glass, exposed a stop and a half brighter, the way a camera set for the room would see it.
# panes in full-size pixels; frames, plants and blinds are left alone
PANE={'09':((2720,1530),[[(140,384),(625,482),(625,815),(140,815)],[(648,490),(980,556),(980,815),(648,815)]]),
      '08':((1817,2272),[[(14,792),(436,877),(436,1200),(14,1200)]]),
      '03':((2720,1530),[[(249,670),(268,690),(386,722),(386,1138),(249,1290)]])}
OPEN={'09':.60,'08':.56,'03':.38}
# the lounge is the darkest room: a little more light there, so it sits beside reception
LIFT2={'06':.93,'07':.90,'08':.92,'09':.92}
def street(lab,n):
    if n not in PANE: return lab
    from PIL import ImageDraw
    (W,H),P=PANE[n]; h,w=lab.shape[:2]; m=Image.new('L',(w,h),0); d=ImageDraw.Draw(m)
    for q in P: d.polygon([(x*w/W,y*h/H) for x,y in q],fill=255)
    m=np.asarray(m.filter(ImageFilter.GaussianBlur(max(.6,1.3*w/W))),'float32')/255
    L,a,b=lab[...,0],lab[...,1],lab[...,2]; y=np.arange(h,dtype='float32')[:,None]*H/h
    if n in('09','08'):    # the ferns stand in front of the glass
        top=768 if n=='09' else 1142; low=ss(y,top-6,top+10); fg=low*np.maximum(ss(-a,5,10)*(1-ss(L,68,82)),1-ss(L,26,44))
        m=m*(1-np.clip(blur(fg,9*w/W)*2.6+fg,0,1))*(1-ss(y,top+22,top+46))
    k=OPEN[n]*m; return np.stack([L+(97-L)*k,a*(1-.75*k)+.6*k,b*(1-.6*k)+3.4*k],-1)
def evening(im,n='05',k=.65,glow=.5):
    k=k*{'10':.6,'11':.55}.get(n,1)
    lab=to_lab(np.asarray(im.convert('RGB'),'float32')/255); lab=street(lab,n); L,a,b=100*(np.clip(lab[...,0],0,100)/100)**LIFT2.get(n,1),lab[...,1],lab[...,2]; C=np.hypot(a,b)
    green=ss(-a,1.5,7); f=k*(1-.6*ss(C,20,50))
    a2=a+f*(1-.8*green)*np.interp(L,K2,DA); b2=b+f*(1-.15*green)*np.interp(L,K2,DB)
    # grey cloth, stone and steel: warm greys, or they look blue beside the oak
    b2=b2+k*3.0*(1-ss(b2,7,14))*(1-ss(-a2,1,3))*ss(L,30,48)*(1-ss(L,90,96)); a2=a2+k*.5*(1-ss(a2,.5,2.5))*(1-ss(-a2,1,3))
    # the last cold greens in the glazed tile: to sage, by hue, whatever their strength
    hue=np.degrees(np.arctan2(b2,a2))%360; teal=ss(hue,120,136)*(1-ss(hue,215,250))*(1-ss(np.hypot(a2,b2),17,27))*(1-(1-ss(L,40,52))*ss(np.hypot(a2,b2),11,16))
    want=np.radians(118.); c=np.hypot(a2,b2)*(1-.12*teal); a2=a2*(1-teal)+c*np.cos(want)*teal; b2=b2*(1-teal)+c*np.sin(want)*teal
    if n in('08','09'):    # the wall at the right mirrors the green screen: beside oak it reads as mint
        x=np.linspace(0,1,L.shape[1],dtype='float32')[None,:]; g2=ss(x,.66,.74)*ss(-a2,1.5,4)*(1-ss(np.hypot(a2,b2),23,32))*ss(L,48,62); a2=a2*(1-.45*g2)
    wood=ss(np.degrees(np.arctan2(b2,a2)),40,58)*(1-ss(np.degrees(np.arctan2(b2,a2)),88,104))*ss(np.hypot(a2,b2),14,22)*(1-ss(np.hypot(a2,b2),30,44)); a2=a2*(1+.05*k*wood); b2=b2*(1+.05*k*wood)
    # oak and lamplight stay on the apricot side: nothing on the wall may turn lemon
    h3=np.degrees(np.arctan2(b2,a2)); c3=np.hypot(a2,b2); lem=ss(h3,71,79)*(1-ss(h3,97,108))*ss(c3,9,16)*ss(L,40,55); h4=np.radians(h3-lem*np.clip(h3-73.5,0,12)*.62); a2,b2=c3*np.cos(h4),c3*np.sin(h4)
    rgb=to_rgb(np.stack([smooth(L,SX,SY),a2,b2],-1)); H,W=L.shape
    # lamps and panes: a soft warm bloom, near and wide, and very weak
    hot=ss(L,93,98.5); g=.62*blur(hot,W*.009)+.38*blur(hot,W*.045); tint=np.array([1,.80,.56],'float32')
    rgb=1-(1-rgb)*(1-glow*.17*(g*(1-hot))[...,None]*tint)
    y,x=np.mgrid[0:H,0:W].astype('float32'); r=np.hypot((x/W-.5)/.5,(y/H-.5)/.5)/1.414; rgb=rgb*(1-.07*ss(r,.5,1.0))[...,None]
    o=rgb*255+np.random.default_rng(int(n)).random(rgb.shape); return Image.fromarray(np.clip(o,0,255).astype('uint8'))

def go(job):
    src, dst, n = job
    im = np.asarray(Image.open(sorted(glob.glob(f'{src}/{n}*'))[0]).convert('RGB'), 'float32')/255
    lab = to_lab(im); L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]; C = np.hypot(a, b)
    L = 100*(L/100)**LIFT.get(n, 1)
    # where this frame's own neutrals sit, band by band
    ma, mb = [], []
    for k in KNOT:
        w = np.exp(-((L-k)/9)**2)*(C < 14)*(a > -3); w = w[::4, ::4]; s = w.sum()+40
        ma.append((w*a[::4, ::4]).sum()/s); mb.append((w*b[::4, ::4]).sum()/s)
    k = WARM.get(n, 1)*(1-.62*ss(C, 16, 46))           # strong colour (screens, signs, plants) moves less
    green = ss(-a, 1.5, 7)                             # tile, ceiling, plants: warmer by yellow alone, or they turn mauve
    a2 = a+k*(1-.85*green)*(np.interp(L, KNOT, A_)-np.interp(L, KNOT, ma)); b2 = b+k*(np.interp(L, KNOT, B_)-np.interp(L, KNOT, mb))
    # what is still blue or cyan is daylight, not paint: turn it down
    hue = np.degrees(np.arctan2(b2, a2)) % 360; cool = ss(hue, 138, 178)*(1-ss(hue, 300, 330))*(1-ss(np.hypot(a2, b2), 26, 44))
    a2 = a2*(1-.45*cool); b2 = np.where(b2 < 0, b2*(1-.85*cool), b2)+5*cool*(1-.5*ss(L, 80, 95))
    # glossy tile mirrors the sky: whatever is still a cold green goes to sage
    cold = ss(-a2, 1, 4)*(1-ss(b2, 5, 13))*(1-ss(np.hypot(a2, b2), 20, 34)); a2, b2 = a2*(1-.25*cold), b2+6*cold
    pane = ss(L, 88, 95)*(1-ss(b2, 1, 4)); a2, b2 = a2*(1-.6*pane), b2+(4.2-b2)*.8*pane      # windows and ceiling lights
    # grey cloth and steel must not go lilac
    lilac = (1-ss(b2, 3, 8))*ss(a2, -1, 1.5)*(1-ss(L, 88, 96)); a2, b2 = a2*(1-.55*lilac), b2+2.2*lilac
    # lamp-lit oak keeps its colour but does not go orange
    C2 = np.hypot(a2, b2); h2 = np.degrees(np.arctan2(b2, a2)); wood = ss(h2, 35, 55)*(1-ss(h2, 95, 112)); f = np.where(C2 > 20, (20+(C2-20)*.62)/np.maximum(C2, 1), 1)
    f = 1-wood*(1-f); a2, b2 = a2*f, b2*f
    out = to_rgb(np.stack([smooth(L, CX, CY), a2, b2], -1))
    out = out*255+np.random.default_rng(int(n)).random(out.shape)   # dithered, so walls do not band
    evening(Image.fromarray(np.clip(out, 0, 255).astype('uint8')), n).save(f'{dst}/{n}.png', compress_level=1); return n

def grain(im, seed=0, amount=.7):
    """fine monochrome grain, strongest in the middle tones, nearly none in the whites and blacks"""
    g = np.asarray(im.convert('RGB'), float); r = np.random.default_rng(seed); s = min(1.0, max(.55, im.width/1600))
    def layer(sd):
        x = r.normal(0, 1, g.shape[:2]).astype('float32'); k = np.exp(-np.arange(-3, 4)**2/(2*sd*sd)); k /= np.sqrt((k**2).sum())
        for ax in (0, 1): x = sum(float(v)*np.roll(x, d, ax) for v, d in zip(k, range(-3, 4)) if v > .01)
        return x
    n = .95*layer(.5*s+.08)+.3*layer(1.0*s)
    y = (g @ [.2126, .7152, .0722])/255; w = .35+.65*np.clip(4*y*(1-y), 0, 1)
    return Image.fromarray(np.clip(g+(amount*4.2*n*w)[..., None]+.5, 0, 255).astype('uint8'))

if __name__ == '__main__':
    src, dst = sys.argv[1:3]; ns = sys.argv[3:] or ['%02d' % i for i in range(2, 18)]
    with Pool(4) as p: print(*p.imap_unordered(go, [(src, dst, n) for n in ns]))
