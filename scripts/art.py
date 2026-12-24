#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The core's pictures: art/banner.png (521 x 165, the platform's page) and art/icon.png (36 x 36). Needs Pillow.

art.py [--check]. The letters are URW Gothic Demi (the package gsfonts; only to draw anew,
build.py takes the PNGs), everything else is drawn here, eight times as large and then made
smaller. bin() is the Pocket's format: a 16-bit word a pixel, ink (black in the PNG) in the first byte, turned a quarter to the left;
the Pocket shows a banner as the PNG has it."""
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]; ART = ROOT / 'art'; S = 8
FONT = '/usr/share/fonts/gsfonts/URWGothic-Demi.otf'


class Canvas:
    """Drawing in the picture's own pixels, with fractions."""
    def __init__(self, w, h, back): self.size = (w, h); self.im = Image.new('L', (w * S, h * S), back); self.d = ImageDraw.Draw(self.im)
    def box(self, x, y, w, h, r, fill, line=None, width=0):
        self.d.rounded_rectangle((x * S, y * S, (x + w) * S - 1, (y + h) * S - 1), r * S, fill=fill, outline=line, width=round(width * S))
    def dot(self, x, y, r, fill): self.d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S - 1, (y + r) * S - 1), fill=fill)
    def path(self, pts, width, fill):
        """A line with round ends and corners."""
        for a, b in zip(pts, pts[1:]): self.d.line((a[0] * S, a[1] * S, b[0] * S, b[1] * S), fill=fill, width=round(width * S))
        for x, y in pts: self.dot(x, y, width / 2, fill)
    def text(self, x, y, s, size, fill, track=0, anchor='ls'):
        f = ImageFont.truetype(FONT, round(size * S))
        if anchor == 'mm': a, b, c, d = f.getbbox(s); self.d.text((x * S - (a + c) / 2, y * S - (b + d) / 2), s, font=f, fill=fill); return x
        for i, c in enumerate(s):
            self.d.text((x * S, y * S), c, font=f, fill=fill, anchor='ls'); x += (f.getlength(s[i:i + 2]) - f.getlength(s[i + 1:i + 2])) / S + track
        return x
    def done(self): return self.im.resize(self.size, Image.BOX)


def switch(c, x, y, w, h, on, fill, knob):
    c.box(x, y, w, h, h / 2, fill)
    c.dot(x + (w - h / 2 if on else h / 2), y + h / 2, h / 2 - h * .15, knob)


def arrow(c, x, y, way, r, width, fill):
    turn = {'u': lambda a, b: (a, b), 'd': lambda a, b: (a, -b), 'l': lambda a, b: (b, a), 'r': lambda a, b: (-b, a)}[way]
    p = lambda a, b: (x + turn(a, b)[0] * r, y + turn(a, b)[1] * r)
    c.path([p(0, 1), p(0, -1)], width, fill); c.path([p(-.82, -.18), p(0, -1), p(.82, -.18)], width, fill)


def cartridge(c, x, y, z, shadow=None):
    """A game cartridge with a star on its label and its contacts at the bottom, 112 x 130 times z. shadow: only its shape, in this grey."""
    box = lambda a, b, w, h, r, grey: c.box(x + a * z, y + b * z, w * z, h * z, r * z, grey if shadow is None else shadow)
    box(0, 0, 112, 122, 9, 236); box(10, 110, 92, 20, 3, 190)
    if shadow is not None: return
    for k in range(8): box(15 + k * 10.6, 116, 7, 11, 1, 60)
    for k in range(4): box(30 + k * 14, 6, 9, 5, 2, 150)
    box(12, 18, 88, 80, 5, 24)
    star = [((30, 14)[k % 2] * z, (k / 5 - .5) * math.pi) for k in range(10)]
    c.d.polygon([((x + 56 * z + r * math.cos(u)) * S, (y + 60 * z + r * math.sin(u)) * S) for r, u in star], fill=255)


SIGNS = 'heart star cross bolt key gem crown skull potion coin pad infinity'.split()


def sign(what, r, tilt):
    """What a small sign covers, about 2 r wide, in the middle of 4 r x 4 r."""
    n = 4 * r; c = Canvas(round(n), round(n), 0); x = y = n / 2; on, off = 255, 0
    def shape(pts, fill=on): c.d.polygon([((x + a * r) * S, (y + b * r) * S) for a, b in pts], fill=fill)
    def box(a, b, w, h, q, fill=on): c.box(x + a * r, y + b * r, w * r, h * r, q * r, fill)
    def dot(a, b, q, fill=on): c.dot(x + a * r, y + b * r, q * r, fill)
    if what == 'heart':
        u = [k * math.pi / 60 for k in range(120)]
        shape([(math.sin(v) ** 3, -(13 * math.cos(v) - 5 * math.cos(2 * v) - 2 * math.cos(3 * v) - math.cos(4 * v)) / 16 - .1) for v in u])
    if what == 'star': shape([((1.12, .5)[k % 2] * math.cos((k / 5 - .5) * math.pi), (1.12, .5)[k % 2] * math.sin((k / 5 - .5) * math.pi) + .06) for k in range(10)])
    if what == 'cross': box(-.36, -1, .72, 2, .16); box(-1, -.36, 2, .72, .16)
    if what == 'bolt': shape([(.25, -1.1), (-.7, .2), (-.08, .2), (-.25, 1.1), (.7, -.2), (.08, -.2)])
    if what == 'key': dot(-.5, 0, .55); dot(-.5, 0, .22, off); box(-.05, -.16, 1.15, .32, 0); box(.5, 0, .2, .5, 0); box(.85, 0, .25, .5, 0)
    if what == 'gem': shape([(-.55, -.8), (.55, -.8), (1.05, -.2), (0, 1), (-1.05, -.2)]); box(-1.05, -.27, 2.1, .16, 0, off)
    if what == 'crown': shape([(-1, -.6), (-.5, 0), (0, -.9), (.5, 0), (1, -.6), (.8, .75), (-.8, .75)])
    if what == 'skull': dot(0, -.2, .85); box(-.5, .3, 1, .65, .12); dot(-.34, -.12, .23, off); dot(.34, -.12, .23, off); box(-.22, .62, .12, .34, 0, off); box(.1, .62, .12, .34, 0, off)
    if what == 'potion': dot(0, .3, .75); box(-.25, -.9, .5, .8, 0); box(-.42, -1.05, .84, .28, .1); dot(.2, .15, .2, off)
    if what == 'coin': dot(0, 0, .95); dot(0, 0, .68, off); box(-.16, -.42, .32, .84, .1)
    if what == 'pad': box(-1.2, -.65, 2.4, 1.3, .65); box(-.85, -.13, .7, .26, 0, off); box(-.63, -.35, .26, .7, 0, off); dot(.35, .15, .17, off); dot(.75, -.15, .17, off)
    if what == 'infinity':
        for k in range(200):
            v = math.pi * k / 100; q = 1 + math.sin(v) ** 2; dot(1.05 * math.cos(v) / q, 1.35 * math.sin(v) * math.cos(v) / q, .2)
    return c.im.rotate(tilt, Image.BICUBIC)


def mixed(rows, columns, seed):
    """A sign for each place of the pattern: none twice among the six around it or the two beside it."""
    rnd = random.Random(seed); at = {}
    for j in range(rows):
        for i in range(columns):
            o = j % 2; near = [(j, i - 1), (j, i - 2), (j - 1, i - 1 + o), (j - 1, i + o), (j - 2, i), (j - 2, i - 1), (j - 2, i + 1)]
            at[j, i] = rnd.choice([s for s in SIGNS if s not in [at[k][0] for k in near if k in at]]), rnd.uniform(-22, 22)
    return at


def banner(back=20, shadow=0, keys=76, drop=3, bright=16, size=7, seed=3, gap=26):
    """The title, the best-known cheat code of all and a cartridge, over a pattern of small signs. They follow the text: a column for each button,
    and the title and the buttons each centred on a row, as far from the middle."""
    def text(s, x, y, size, track=0):                          # what it covers, and where
        m = Canvas(521, 165, 0); m.text(x, y, s, size, 255, track); return m.im, [v / S for v in m.im.getbbox()]
    n, mid, z = 27, 82.5, .74; x0, _, x1, _ = text('Cheat Manager', 28, 90, 43, -1.2)[1]
    left = (521 - (x1 - x0) - gap - 112 * z) / 2; move = left - x0; x0 += move; x1 += move       # title and cartridge in the middle, as one
    step = (x1 - x0 - n) / 9; row = step / 2; top, low = mid - 1.5 * row, mid + 1.5 * row    # the buttons are as wide as the title
    _, a, _, b = text('C', 28, 90, 43)[1]; title = text('Cheat Manager', 28 + move, 90 + top - (a + b) / 2, 43, -1.2)[0]
    c = Canvas(521, 165, back); what = mixed(14, 21, seed)
    for j in range(-6, 8):
        for i in range(-3, 18):
            x, y = x0 + n / 2 + (i + j % 2 / 2) * step, top + j * row; m = sign(what[j + 6, i + 3][0], size, what[j + 6, i + 3][1])
            c.im.paste(back + bright, (round(x * S) - m.width // 2, round(y * S) - m.height // 2), m)
    c.im.paste(shadow, (drop * S, drop * S), title); c.im.paste(255, (0, 0), title)
    for i, k in enumerate('uuddlrlrBA'):
        x = x0 + i * step; at = x + n / 2, low
        if k in 'BA':
            c.dot(*at, n / 2, 255); l, a, r, b = text(k, 100, 100, 19)[1]
            c.text(100 + at[0] - (l + r) / 2, 100 + at[1] - (a + b) / 2, k, 19, 20)
        else: c.box(x, low - n / 2, n, n, 7.5, keys); arrow(c, *at, k, 5.4, 2.3, 255)
    x, y = x1 + gap, mid - 65 * z; cartridge(c, x + drop, y + drop, z, shadow); cartridge(c, x, y, z)
    return c.done()


def icon():
    """Two switches, one on and one off."""
    c = Canvas(36, 36, 255)
    switch(c, 1, 2, 34, 15, 1, 0, 255); c.box(1, 19, 34, 15, 7.5, 255, 0, 2); c.dot(8.5, 26.5, 3.5, 0)
    return c.done()


def picture(name): return Image.open(ART / f'{name}.png').convert('L')


def bin(im): return bytes(b for v in ImageChops.invert(im).transpose(Image.ROTATE_90).tobytes() for b in (v, 0))


if __name__ == '__main__':
    for n, im in (('banner', banner()), ('icon', icon())):
        f = ART / f'{n}.png'
        if sys.argv[1:] == ['--check']:
            if Image.open(f).convert('L').tobytes() != im.tobytes(): sys.exit(f'{f} is not what art.py draws')
        else: im.save(f, optimize=True)
