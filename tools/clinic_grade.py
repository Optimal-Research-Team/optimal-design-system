"""One colour pass and one coat of film grain for the clinic photographs (v1.8.1), run after the relight.

    python3 -I tools/clinic_grade.py IN_DIR OUT_DIR [02 03 ...]     # reads IN_DIR/NN*.jpg or .png, writes OUT_DIR/NN.png

Arithmetic only, so nothing in the room can move. Each frame's own near-neutral surfaces (ceilings, walls, floors, stone)
are measured in bands of lightness and moved to one warm white, so a frame shot in blue daylight and one shot under lamps
come out as the same afternoon. What is still blue after that is turned down. The curve is a gentle print curve: soft
whites, a little depth in the middle, blacks that are not quite black.

grain(image, seed) is the film grain. It goes on last, at the size that will be shown: grain put on a master is averaged
away when the picture is made smaller.

Needs Pillow and NumPy.
"""
import glob
import sys
from multiprocessing import Pool

import numpy as np
from PIL import Image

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
    Image.fromarray(np.clip(out, 0, 255).astype('uint8')).save(f'{dst}/{n}.png', compress_level=1); return n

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
