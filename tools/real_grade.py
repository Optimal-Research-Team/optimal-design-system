"""Finish a realistic render (v1.7): grade and grain a generated photograph, cut its engraved twin, or clean up a
3-D object render onto the brand cream.

    python3 -I tools/real_grade.py photo  master.png out.webp [--width 2000]   # people in real life
    python3 -I tools/real_grade.py ink    twin.png   out.webp [--width 2000] [--like master.png]
    python3 -I tools/real_grade.py object master.png out.webp [--width 1080] [--aspect 1.5]

Needs Pillow. The grain is random, so regrade only the file you changed and leave the others byte for byte.

photo   The lander grade: a little lift (gamma .94), a touch warm (red 1.02, blue .975), contrast 1.12, colour 1.10,
        then film grain (sigma 4.5, softened .45 px). Saved as WebP quality 76.
ink     Green ink on white paper: only the engraved lines survive, so it multiplies cleanly onto cream. --like resizes
        the twin to its photograph's exact pixel size first, so the two lie on each other line for line.
object  Matches the render's near-cream background to exact #FFFCF7, frames the subject at --aspect with an 8% margin
        and feathers the frame's edge so it sits on a cream card with no seam. Saved as WebP quality 86.
"""
import argparse
import os
import sys

sys.path.append(os.path.expanduser('~/Library/Python/3.9/lib/python/site-packages'))
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps  # noqa: E402

CREAM, FOREST = (255, 252, 247), (44, 78, 37)
GAMMA, RED, GREEN, BLUE, CONTRAST, COLOUR = 0.94, 1.02, 1.00, 0.975, 1.12, 1.10


def grade(im):
    def lut(gain):
        return [min(255, round(255 * ((i / 255) ** GAMMA) * gain)) for i in range(256)]
    r, g, b = im.split()
    im = Image.merge('RGB', (r.point(lut(RED)), g.point(lut(GREEN)), b.point(lut(BLUE))))
    return ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(CONTRAST)).enhance(COLOUR)


def grain(im, sigma=4.5):
    n = Image.effect_noise(im.size, sigma).filter(ImageFilter.GaussianBlur(0.45)).convert('RGB')
    return ImageChops.add(im, n, 1, -128)


def ink(im):
    g = ImageOps.autocontrast(im.convert('L'), cutoff=(1, 0))
    g = g.point([min(255, round(255 * min(1.0, (i / 255) / 0.90) ** 1.15)) for i in range(256)])
    return ImageOps.colorize(g, FOREST, (255, 255, 255))


def fit(im, w):
    return im if im.width <= w else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)


def paper(im):
    """Shift the render's background (sampled at the corners) to exact cream."""
    px = [im.getpixel(p) for p in ((4, 4), (im.width - 5, 4), (4, im.height - 5), (im.width - 5, im.height - 5))]
    bg = tuple(sorted(c[i] for c in px)[2] for i in range(3))
    lut = []
    for ch in range(3):
        k = CREAM[ch] / max(1, bg[ch])
        lut += [min(255, round(i * k)) if i < bg[ch] else CREAM[ch] for i in range(256)]
    return im.point(lut)


def subject(im, tol=7):
    diff = ImageChops.difference(im, Image.new('RGB', im.size, CREAM)).convert('L').point(lambda v: 255 if v > tol else 0)
    return diff.getbbox() or (0, 0, im.width, im.height)


def frame(im, aspect=1.5, pad=.08, out_w=1080, feather=.05):
    x0, y0, x1, y1 = subject(im)
    w, h = (x1 - x0) * (1 + 2 * pad), (y1 - y0) * (1 + 2 * pad)
    w, h = max(w, h * aspect), max(h, w / aspect)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    canvas = Image.new('RGB', (round(w), round(h)), CREAM)
    canvas.paste(im, (round(w / 2 - cx), round(h / 2 - cy)))
    out = canvas.resize((out_w, round(out_w / aspect)), Image.LANCZOS)
    f = max(1, round(out.width * feather))
    m = Image.new('L', out.size, 0)
    m.paste(255, (f, f, out.width - f, out.height - f))
    return Image.composite(out, Image.new('RGB', out.size, CREAM), m.filter(ImageFilter.GaussianBlur(f / 2)))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('mode', choices=['photo', 'ink', 'object'])
    a.add_argument('src')
    a.add_argument('out')
    a.add_argument('--width', type=int)
    a.add_argument('--like')
    a.add_argument('--aspect', type=float, default=1.5)
    o = a.parse_args()
    im = Image.open(o.src).convert('RGB')
    if o.mode == 'photo':
        res, q = grain(fit(grade(im), o.width or 2000)), 76
    elif o.mode == 'ink':
        if o.like:
            im = im.resize(Image.open(o.like).size, Image.LANCZOS)
        res, q = fit(ink(im), o.width or 2000), 68
    else:
        res, q = frame(paper(im), o.aspect, out_w=o.width or 1080), 86
    res.save(o.out, 'WEBP', quality=q, method=6)
    print(o.out, res.size, os.path.getsize(o.out) // 1024, 'KB')


if __name__ == '__main__':
    main()
