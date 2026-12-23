"""Blue sky in the lounge skylight (v1.8.4). The last step on the masters, before they are resized.

    python3 tools/clinic_sky.py GRADED_DIR OUT_DIR      # NN-<view>.jpg in; the masters and every web size out

The skylight is a real window in the ceiling. In the untouched photograph of the lounge window it shows a clear blue sky;
the relight and the warm grade had turned it cream. This puts the sky back inside the panes and touches nothing else: the
glass is traced by hand in full-size pixels, and the frame, the ledge and the ceiling stay as they are.

SKY is that photograph's own blue, a little deeper so that it holds beside warm walls: darker at the top of the picture,
paler lower down, as it was. Web sizes are written the way the rest of the set was: Lanczos, grain(seed = width + 10 x
frame number), WebP 86 (88 under 1000 px).

Needs Pillow and NumPy.
"""
import glob
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from clinic_grade import grain, ss

SKY = np.array([[84, 172, 250], [126, 201, 255]], 'float32')
# the glass, clockwise from the top left (or the top)
GLASS = {
    '04': [(1636.3, 591.4), (1732.2, 659.8), (1608.8, 701.1), (1504.7, 643.5)],
    '05': [(1939.7, 330.6), (2016.2, 385.7), (1918.8, 418.4), (1835.1, 371.9)],
    '06': [(760.9, 186.5), (993.6, 186.0), (972.1, 416.1), (794.1, 417.1)],
    '07': [(1242.2, 9.2), (1427.4, 8.7), (1410.6, 191.8), (1269.3, 192.3)],
    '08': [(853.8, 251.4), (1078.8, 481.5), (951.2, 541.7), (715.0, 354.5)],
    '09': [(1315.7, 58.3), (1495.3, 243.0), (1393.3, 290.9), (1206.5, 141.9)],
}
WIDTHS = {'wide': (2400, 1400, 800), 'tall': (1600, 1000, 560)}


def sky(im, n):
    q = np.array(GLASS[n]); x0, y0 = np.floor(q.min(0)-6).astype(int).clip(0); x1, y1 = np.ceil(q.max(0)+6).astype(int); s = 8
    m = Image.new('L', ((x1-x0)*s, (y1-y0)*s)); ImageDraw.Draw(m).polygon([((x-x0+.5)*s, (y-y0+.5)*s) for x, y in q], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(.45*s)).resize((x1-x0, y1-y0), Image.BOX); m = np.asarray(m, 'float32')[..., None]/255
    t = ss((np.arange(y0, y1, dtype='float32')-q[:, 1].min())/np.ptp(q[:, 1]), -.15, 1.15)[:, None, None]
    a = np.asarray(im.convert('RGB'), 'float32').copy(); p = a[y0:y1, x0:x1]
    a[y0:y1, x0:x1] = p+(SKY[0]+(SKY[1]-SKY[0])*t-p)*m
    return Image.fromarray(np.clip(a+.5, 0, 255).astype('uint8'))


def web(im, name, out):
    n, view = name[:2], name[3:]
    for w in WIDTHS[view.rsplit('-', 1)[1]]:
        s = im.resize((w, round(im.height*w/im.width)), Image.LANCZOS)
        grain(s, w+10*int(n)).save(f'{out}/{view}-{w}.webp', quality=88 if w < 1000 else 86, method=4)


if __name__ == '__main__':
    src, out = sys.argv[1:3]; os.makedirs(f'{out}/full', exist_ok=True); os.makedirs(f'{out}/web', exist_ok=True)
    for n in sys.argv[3:] or GLASS:
        f = glob.glob(f'{src}/{n}-*.jpg')[0]; name = os.path.basename(f)[:-4]; im = sky(Image.open(f), n)
        im.save(f'{out}/full/{name}.jpg', quality=95, subsampling=0); web(im, name, f'{out}/web'); print(name, flush=True)
