"""Premium video templates. Each one draws a 1080x1920 overlay with a clear window for the clip, recolored by the chosen theme."""
import functools, math, os, random
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from . import lotto

W, H, CLIP = 1080, 1920, 608
_S = os.path.join(os.path.dirname(__file__), "static")
GOLD = ((0, (255, 246, 196)), (.28, (247, 196, 64)), (.48, (255, 234, 150)), (.54, (196, 130, 18)), (.8, (250, 206, 84)), (1, (150, 92, 8)))
STEEL = ((0, (255, 255, 255)), (.45, (214, 224, 240)), (.55, (150, 164, 190)), (1, (240, 244, 252)))
INK, CREAM, WHITE = (24, 18, 44), (255, 247, 224), (255, 255, 255)


# ---------- toolkit ----------

@functools.lru_cache(96)
def font(name, size):
    if name == "Montserrat":
        return lotto.black(size)
    return ImageFont.truetype(os.path.join(_S, name + ".ttf"), size)


def shade(c, f):
    if f < 0 and c[0] > 200 and c[1] > 170 and c[2] < 90:
        c = (c[0], int(c[1] * (1 + max(f, -.8) * .55)), c[2] // 3)  # yellow darkens to amber, never to olive
    return tuple(int(x * (1 + f)) if f < 0 else int(x + (255 - x) * f) for x in c)


def lum(c):
    return .3 * c[0] + .59 * c[1] + .11 * c[2]


def ink_on(c):
    return INK if lum(c) > 140 else WHITE


def grad(w, h, stops, flat=False):
    """Vertical (or horizontal) color ramp."""
    n = 256
    im = Image.new("RGB", (1, n))
    for k in range(n):
        t = k / (n - 1)
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if t <= b:
                u = (t - a) / (b - a) if b > a else 0
                im.putpixel((0, k), tuple(int(x + (y - x) * u) for x, y in zip(ca, cb)))
                break
    if flat:
        return im.transpose(Image.ROTATE_90).resize((w, h), Image.BILINEAR).transpose(Image.FLIP_LEFT_RIGHT)
    return im.resize((w, h), Image.BILINEAR)


def glow_bg(w, h, inner, outer, cx=.5, cy=.5, reach=1.0):
    """Soft spotlight."""
    n = 96
    m = Image.new("L", (n, n))
    for y in range(n):
        for x in range(n):
            d = math.hypot((x / n - cx), (y / n - cy) * h / w) / (.75 * reach)
            m.putpixel((x, y), int(255 * max(0, 1 - d) ** 1.4))
    return Image.composite(Image.new("RGB", (w, h), inner), Image.new("RGB", (w, h), outer), m.resize((w, h), Image.BICUBIC))


def rr(w, h, r):
    """Smooth rounded-rectangle mask."""
    m = Image.new("L", (int(w) * 2, int(h) * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, int(w) * 2 - 1, int(h) * 2 - 1), int(r * 2), fill=255)
    return m.resize((int(w), int(h)), Image.LANCZOS)


def paint(size, fill):
    """fill: a color, gradient stops or an image."""
    if isinstance(fill, Image.Image):
        return fill.resize(size)
    return grad(*size, fill) if isinstance(fill[0], tuple) else Image.new("RGB", size, fill)


def stamp(im, mask, xy, fill, alpha=1.0):
    p = paint(mask.size, fill).convert("RGBA")
    p.putalpha(mask if alpha == 1 else mask.point(lambda v: int(v * alpha)))
    x, y = int(xy[0]), int(xy[1])
    sx, sy = max(0, -x), max(0, -y)
    im.alpha_composite(p.crop((sx, sy, *p.size)), (x + sx, y + sy))


def soft(im, mask, xy, color, blur, alpha=1.0, grow=0):
    """Blurred copy of a mask, for shadows and glows. Worked at quarter size."""
    q, pad = 4, blur * 3 + grow
    m = Image.new("L", (mask.width + pad * 2, mask.height + pad * 2), 0)
    m.paste(mask, (pad, pad))
    s = m.resize((m.width // q + 1, m.height // q + 1), Image.BILINEAR)
    if grow:
        s = s.filter(ImageFilter.MaxFilter(max(3, grow // q * 2 + 1)))
    stamp(im, s.filter(ImageFilter.GaussianBlur(blur / q)).resize(m.size, Image.BICUBIC), (xy[0] - pad, xy[1] - pad), color, alpha)


def panel(im, box, r, fill, edge=None, ew=0, shadow=.45, drop=14, blur=20, alpha=1.0):
    x, y, x2, y2 = map(int, box)
    m = rr(x2 - x, y2 - y, r)
    if shadow:
        soft(im, m, (x, y + drop), (0, 0, 0), blur, shadow)
    if edge:
        stamp(im, m, (x, y), edge)
        x, y, x2, y2 = x + ew, y + ew, x2 - ew, y2 - ew
        m = rr(x2 - x, y2 - y, max(2, r - ew))
    stamp(im, m, (x, y), fill, alpha)


def fitted(t, name, size, room):
    while size > 22 and font(name, size).getlength(t) > room:
        size -= 2
    return font(name, size)


def text(im, y, t, f, fill, x=540, line=0, lc=INK, drop=0, dc=(0, 0, 0), da=.5, blur=0, glow=None, gr=16, tilt=0, anchor="m"):
    """Text centered on x with its baseline at y."""
    if not t:
        return
    pad = line + 12
    w, up, dn = int(f.getlength(t)) + pad * 2, f.getmetrics()[0] + pad, f.getmetrics()[1] + pad
    a, b = Image.new("L", (w, up + dn), 0), Image.new("L", (w, up + dn), 0)
    ImageDraw.Draw(a).text((pad, up), t, font=f, fill=255, anchor="ls")
    ImageDraw.Draw(b).text((pad, up), t, font=f, fill=255, anchor="ls", stroke_width=line)
    # gradients follow the letters, not the whole line box
    ink = a.getbbox() or (0, 0, w, up + dn)
    col = Image.new("RGB", a.size, fill if not isinstance(fill[0], tuple) else fill[-1][1])
    if isinstance(fill[0], tuple):
        col.paste(grad(w, ink[3] - ink[1], fill), (0, ink[1]))
    ox = {"m": x - w / 2, "l": x - pad, "r": x - w + pad}[anchor]
    oy = y - up
    if tilt:
        a, b = (m.rotate(tilt, Image.BICUBIC, expand=True) for m in (a, b))
        c2 = col.rotate(tilt, Image.BICUBIC, expand=True, fillcolor=fill[-1][1] if isinstance(fill[0], tuple) else fill)
        ox, oy, col = ox - (a.width - w) / 2, oy - (a.height - up - dn) / 2, c2
    if glow:
        soft(im, b, (ox, oy), glow, gr * 2, .75, 4)
        soft(im, b, (ox, oy), glow, gr, .9)
    if drop:
        if blur:
            soft(im, b, (ox, oy + drop), dc, blur, da)
        else:
            stamp(im, b, (ox, oy + drop), dc)
    if line:
        stamp(im, b, (ox, oy), lc)
    stamp(im, a, (ox, oy), col)


def window(im, y, r=0):
    """Opens the clip area in a wide template."""
    m = Image.new("L", (W, H), 255)
    if r:
        m.paste(ImageChops.invert(rr(W - 2 * r, CLIP, r)), (r, y))
    else:
        m.paste(0, (0, y, W, y + CLIP))
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))


def fade(h, color_top, color_low, start, solid):
    """Full-screen templates: the clip melts into a colored lower part."""
    im = grad(W, H, ((0, color_top), (solid / H, color_top), (1, color_low))).convert("RGBA")
    g = Image.new("L", (1, H), 0)
    for y in range(start, H):
        t = min(1, (y - start) / (solid - start))
        g.putpixel((0, y), int(255 * t * t * (3 - 2 * t)))
    im.putalpha(g.resize((W, H)))
    return im


def bokeh(im, box, colors, n, seed=3, big=46, alpha=.5):
    q = random.Random(seed)
    for _ in range(n):
        r = q.randint(big // 4, big)
        x, y = q.randint(box[0], box[2]), q.randint(box[1], box[3])
        m = Image.new("L", (r * 2, r * 2), 0)
        ImageDraw.Draw(m).ellipse((1, 1, r * 2 - 2, r * 2 - 2), fill=170, outline=255, width=2)
        stamp(im, m.filter(ImageFilter.GaussianBlur(r / 12)), (x - r, y - r), q.choice(colors), alpha * q.uniform(.3, 1))


def rays(w, h, a, b, cx, cy, n=18, turn=0):
    im = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(im)
    for k in range(n):
        p = [(cx + 3000 * math.cos(math.radians(v)), cy + 3000 * math.sin(math.radians(v))) for v in (turn + k * 360 / n, turn + (k + .5) * 360 / n)]
        d.polygon([(cx, cy), *p], fill=b)
    return im


def sparkle(im, x, y, r, color=(255, 255, 255)):
    m = Image.new("L", (r * 4, r * 4), 0)
    c, i = r * 2, r * .22
    ImageDraw.Draw(m).polygon([(c, c - r * 2), (c + i, c - i), (c + r * 2, c), (c + i, c + i), (c, c + r * 2), (c - i, c + i), (c - r * 2, c), (c - i, c - i)], fill=255)
    m = m.resize((r * 2, r * 2), Image.LANCZOS)
    soft(im, m, (x - r, y - r), color, 8, .8)
    stamp(im, m, (x - r, y - r), color)


# ---------- numbers: each template has its own kind of ball ----------

def _num(im, s, t, name, k, fill, line=0, lc=INK, dy=0):
    f = fitted(t, name, int(s * k), s * .74)
    b = f.getbbox(t, anchor="ls")
    text(im, s / 2 - (b[1] + b[3]) / 2 + dy, t, f, fill, x=s / 2 - (b[0] + b[2]) / 2 + f.getlength(t) / 2, line=line, lc=lc)


def _disc(n):
    m = Image.new("L", (n * 2, n * 2), 0)
    ImageDraw.Draw(m).ellipse((0, 0, n * 2 - 1, n * 2 - 1), fill=255)
    return m.resize((n, n), Image.LANCZOS)


def _shine(im, s, a=.75):
    m = Image.new("L", (s, s), 0)
    ImageDraw.Draw(m).ellipse((s * .22, s * .05, s * .7, s * .32), fill=255)
    stamp(im, m.filter(ImageFilter.GaussianBlur(s * .035)), (0, 0), WHITE, a)


def pearl(s, c, t):
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), GOLD)
    e = int(s * .07)
    stamp(im, _disc(s - 2 * e), (e, e), glow_bg(120, 120, (255, 255, 255), (214, 204, 190), .4, .32, .9))
    _num(im, s, t, "Montserrat", .54, shade(c, -.45) if lum(c) > 90 else shade(c, -.15))
    return im


def jewel(s, c, t):
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), glow_bg(120, 120, shade(c, .42), shade(c, -.45), .36, .28, 1.05))
    _shine(im, s)
    _num(im, s, t, "Montserrat", .5, WHITE, max(2, s // 40), shade(c, -.65))
    return im


def tube(s, c, t):
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), shade(c, -.82))
    w = max(5, s // 20)
    ring = ImageChops.subtract(_disc(s), Image.new("L", (s, s)))
    cut = Image.new("L", (s, s), 0)
    cut.paste(_disc(s - 2 * w), (w, w))
    ring = ImageChops.subtract(ring, cut)
    soft(im, ring, (0, 0), c, max(6, s // 12), .9)
    stamp(im, ring, (0, 0), shade(c, .55))
    _num(im, s, t, "Bebas", .74, WHITE)
    return im


def chip(s, c, t):
    k = 2
    n = s * k
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, n - 1, n - 1), fill=(*shade(c, -.1), 255))
    for a in range(0, 360, 45):
        d.pieslice((0, 0, n - 1, n - 1), a - 10, a + 10, fill=WHITE)
    e = n * .13
    d.ellipse((e, e, n - e, n - e), fill=shade(c, -.3))
    e = n * .155
    d.ellipse((e, e, n - e, n - e), fill=CREAM)
    im = im.resize((s, s), Image.LANCZOS)
    _num(im, s, t, "Montserrat", .46, INK)
    return im


def tile(s, c, t):
    im = Image.new("RGBA", (s, s))
    r = s * .2
    stamp(im, rr(s, s, r), (0, 0), shade(c, -.5))
    stamp(im, rr(s, int(s * .92), r), (0, 0), ((0, shade(c, .45)), (.5, c), (1, shade(c, -.12))))
    _num(im, s, t, "Anton", .62, WHITE, max(2, s // 36), shade(c, -.6), -s * .04)
    return im


def flap(s, c, t):
    """Split-flap scoreboard digit."""
    im = Image.new("RGBA", (s, s))
    m = rr(s, s, s * .13)
    stamp(im, m, (0, 0), ((0, (74, 76, 92)), (.49, (44, 45, 58)), (.5, (26, 27, 36)), (1, (40, 41, 54))))
    _num(im, s, t, "Bebas", .92, ((0, (255, 236, 130)), (1, (255, 190, 30))))
    ImageDraw.Draw(im).rectangle((0, s * .488, s, s * .512), fill=(10, 10, 16, 255))
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    return im


def seal(s, c, t):
    """Ink circle on paper."""
    k = 2
    n = s * k
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    c = c if lum(c) < 165 else shade(c, -.25)
    d.ellipse((0, 0, n - 1, n - 1), fill=(*c, 255))
    e = n * .055
    d.ellipse((e, e, n - e, n - e), outline=(255, 247, 224, 255), width=int(n * .022))
    im = im.resize((s, s), Image.LANCZOS)
    _num(im, s, t, "Anton", .52, CREAM)
    return im


def pop(s, c, t):
    k = 2
    n = s * k
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, n - 1, n - 1), fill=(*INK, 255))
    e = n * .05
    d.ellipse((e, e, n - e, n - e), fill=c)
    d.ellipse((n * .16, n * .12, n * .42, n * .3), fill=shade(c, .65))
    im = im.resize((s, s), Image.LANCZOS)
    _num(im, s, t, "Bangers", .66, WHITE, max(4, s // 22), INK)
    return im


def ornament(s, c, t):
    im = Image.new("RGBA", (s, s))
    b = int(s * .9)
    g = int(s * .22)
    stamp(im, rr(g, int(s * .16), 5), ((s - g) / 2, 0), GOLD)
    stamp(im, _disc(b), ((s - b) / 2, s - b), glow_bg(120, 120, shade(c, .45), shade(c, -.4), .36, .28, 1.05))
    one = Image.new("RGBA", (b, b))
    _shine(one, b, .7)
    _num(one, b, t, "Montserrat", .52, WHITE, max(2, b // 34), shade(c, -.6))
    im.alpha_composite(one, ((s - b) // 2, s - b))
    return im


def paper(s, c, t):
    """White disc with a colored ring, flat and modern."""
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), ((0, shade(c, .25)), (1, shade(c, -.2))))
    e = int(s * .075)
    stamp(im, _disc(s - 2 * e), (e, e), WHITE)
    _num(im, s, t, "Montserrat", .5, shade(c, -.35) if lum(c) < 170 else shade(c, -.6))
    return im


def numbers(im, picks, top, bottom, make, colors, room=980, gap=14, biggest=200, shadow=.45, apart=46):
    rows, k = lotto.grid(picks), 0
    lead = max(14, gap)
    def width(r, s):
        n = sum(map(len, r))
        return n * s + (n - len(r)) * gap + (len(r) - 1) * (gap * 1.6 if max(map(len, r)) == 1 else apart)
    size = int(min(biggest, (bottom - top - lead * (len(rows) - 1)) / len(rows)))
    while size > 40 and max(width(r, size) for r in rows) > room:
        size -= 2
    y = top + (bottom - top - len(rows) * size - (len(rows) - 1) * lead) // 2
    for r in rows:
        x = 540 - width(r, size) / 2
        for g in r:
            for t in g:
                b = make(size, colors[k % len(colors)], t)
                if shadow:
                    soft(im, b.getchannel("A"), (x, y + size * .07), (0, 0, 0), max(8, size // 14), shadow)
                im.alpha_composite(b, (int(x), int(y)))
                x += size + gap
                k += 1
            x += (gap * 1.6 if max(map(len, r)) == 1 else apart) - gap
        y += size + lead


def message(im, say, top, bottom, name, fill, **k):
    """Wrapped text in place of numbers."""
    size = 124
    while size > 40:
        f, out = font(name, size), [""]
        for w in say.upper().split():
            if out[-1] and f.getlength(out[-1] + " " + w) > 900:
                out.append(w)
            else:
                out[-1] = (out[-1] + " " + w).strip()
        if len(out) * size * 1.12 <= bottom - top:
            break
        size -= 6
    y = top + (bottom - top - len(out) * size * 1.12) / 2 + size * .9
    for j, x in enumerate(out):
        text(im, int(y + j * size * 1.12), x, f, fill, **k)


class Job:
    """What a template needs to know."""
    def __init__(self, bar, picks, hook, theme, say):
        name, self.pattern = lotto.split_theme(theme)
        self.t = lotto.THEMES[name]
        self.top, self.low, self.line = self.t["top"], self.t["low"], self.t["line"]
        self.a, _, self.b = [x.strip().upper() for x in hook.partition("/")]
        self.one = (self.a + " " + self.b).strip()
        parts = [x for x in bar.split("  •  ") if x]
        self.draw = next((x for x in parts if x.endswith("DRAW")), "")
        self.info = "  •  ".join(x for x in parts if x != self.draw)
        self.bar, self.picks, self.say = bar, picks, say
        self.deep = min((self.top, self.low, self.line), key=lum)  # darkest color of the theme
        self.hot = max((self.top, self.low, self.line), key=lum)
        self.balls = [c for c in lotto.BALLS.values()]

    def body(self, im, top, bottom, make, name="Montserrat", fill=WHITE, colors=None, textkw=None, **k):
        if self.picks:
            numbers(im, self.picks, top, bottom, make, colors or self.balls, **k)
        elif self.say:
            message(im, self.say, top, bottom, name, fill, **(textkw or {}))


def two(im, j, y1, y2, name, size, f1, f2, room=930, **k):
    """Headline in two rows, or one bigger row."""
    if j.b:
        text(im, y1, j.a, fitted(j.a, name, size, room), f1, **k)
        text(im, y2, j.b, fitted(j.b, name, size, room), f2, **k)
    else:
        text(im, (y1 + y2) // 2 + 20, j.a, fitted(j.a, name, int(size * 1.15), room), f2, **k)


def plate(im, j, y, fill, ink, name="Montserrat", size=42, edge=None, ew=0, r=None, room=900, shadow=.4, whole=None):
    """Game, date and draw time in one pill."""
    t = whole if whole is not None else j.bar
    if not t:
        return
    f = fitted(t, name, size, room)
    w, h = f.getlength(t) + 68, int(size * 1.75)
    panel(im, (540 - w / 2, y, 540 + w / 2, y + h), h / 2 if r is None else r, fill, edge, ew, shadow, 8, 12)
    b = f.getbbox("H0", anchor="ls")
    text(im, y + h / 2 - b[1] / 2, t, f, ink)


# ---------- wide templates: clip in the middle ----------

def luxe(j, y):
    base = j.deep
    im = glow_bg(W, H, shade(base, .08), shade(base, -.78), .5, .42, 1.1).convert("RGBA")
    d = Image.new("L", (W, H), 0)
    q = ImageDraw.Draw(d)
    for x in range(-H, W, 54):
        q.line((x, H, x + H, 0), fill=26, width=2)
        q.line((x, 0, x + H, H), fill=26, width=2)
    stamp(im, d, (0, 0), GOLD[1][1])
    for e, w in ((30, 5), (44, 2)):
        m = ImageChops.subtract(rr(W - 2 * e, H - 2 * e, 46), ImageChops.offset(Image.new("L", (W - 2 * e, H - 2 * e)), 0))
        c = Image.new("L", m.size, 0)
        c.paste(rr(m.width - 2 * w, m.height - 2 * w, 46 - w), (w, w))
        stamp(im, ImageChops.subtract(m, c), (e, e), GOLD)
    m = Image.new("L", (W, 16), 255)
    for yy in (y - 16, y + CLIP):
        stamp(im, m, (0, yy), GOLD)
    two(im, j, 290, 416, "Playfair", 116, GOLD, STEEL, 880, drop=8, blur=8, da=.8)
    for s in (-1, 1):
        stamp(im, Image.new("L", (210, 3), 255), (540 + s * 180 - 105, 160), GOLD)
    sparkle(im, 540, 161, 26, (255, 232, 150))
    plate(im, j, y - 112, GOLD, (74, 40, 0), size=42)
    j.body(im, y + CLIP + 60, 1650, pearl, "Playfair", GOLD, gap=18, room=900)
    sparkle(im, 100, 130, 20, (255, 240, 190)), sparkle(im, 980, 110, 14, (255, 240, 190)), sparkle(im, 930, 1720, 24, (255, 240, 190))
    return im


def neon(j, y, full=False):
    a, b = (c if lum(c) > 60 else shade(c, .3) for c in (j.top, j.low))
    night = shade(min(a, b, key=lum), -.86)
    if full:
        im = fade(0, night, shade(night, -.3), 980, 1230)
    else:
        im = glow_bg(W, H, shade(min(a, b, key=lum), -.55), night, .5, .45, 1.0).convert("RGBA")
        g = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(g)
        for k in range(-16, 17):
            d.line((540 + k * 46, y + CLIP, 540 + k * 210, H), fill=90, width=3)
        for k in range(12):
            yy = y + CLIP + int((k / 11) ** 2.1 * (H - y - CLIP))
            d.line((0, yy, W, yy), fill=90, width=3)
        stamp(im, g, (0, 0), shade(b, .15), .8)
    hot = [shade(c, .25) for c in (a, b, j.line)]
    def frame(box, r, c, w=8):
        x, yy, x2, y2 = box
        m = rr(x2 - x, y2 - yy, r)
        k = Image.new("L", m.size, 0)
        k.paste(rr(m.width - 2 * w, m.height - 2 * w, r - w), (w, w))
        m = ImageChops.subtract(m, k)
        soft(im, m, (x, yy), c, 34, .9, 8), soft(im, m, (x, yy), c, 12, 1)
        stamp(im, m, (x, yy), shade(c, .72))
    pink = max(hot[:2], key=lambda c: max(c) - min(c))
    if full:
        frame((34, 60, W - 34, H - 60), 60, pink)
        text(im, 1236, j.one, fitted(j.one, "Bebas", 150, 900), WHITE, glow=pink, gr=18)
        j.body(im, 1268, 1560, tube, "Bebas", WHITE, gap=14, shadow=0, room=900, textkw=dict(glow=hot[2], gr=16))
        text(im, 1640, j.bar, fitted(j.bar, "Montserrat", 46, 860), WHITE, glow=hot[2], gr=14)
        return im
    for yy in (y - 12, y + CLIP + 2):
        m = Image.new("L", (W, 10), 255)
        soft(im, m, (0, yy), hot[2], 34, 1, 8)
        stamp(im, m, (0, yy), shade(hot[2], .6))
    two(im, j, 284, 432, "Bebas", 168, WHITE, WHITE, 900, glow=pink, gr=20)
    text(im, y - 52, j.bar, fitted(j.bar, "Montserrat", 44, 900), WHITE, glow=hot[2], gr=14)
    j.body(im, y + CLIP + 60, 1650, tube, "Bebas", WHITE, gap=20, shadow=0, textkw=dict(glow=pink, gr=18))
    return im


def bulbs(im, box, step=58, r=13):
    """Marquee lights around a box."""
    x, y, x2, y2 = box
    pts = []
    nx, ny = round((x2 - x) / step), round((y2 - y) / step)
    pts += [(x + k * (x2 - x) / nx, yy) for k in range(nx + 1) for yy in (y, y2)]
    pts += [(xx, y + k * (y2 - y) / ny) for k in range(1, ny) for xx in (x, x2)]
    dot = _disc(r * 2)
    halo = Image.new("L", (r * 10, r * 10), 0)
    halo.paste(dot, (r * 4, r * 4))
    halo = halo.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(r))
    for k, (px, py) in enumerate(pts):
        on = k % 2 == 0
        stamp(im, halo, (px - r * 5, py - r * 5), (255, 214, 92), 1 if on else .45)
        stamp(im, dot, (px - r, py - r), (255, 252, 226) if on else (255, 206, 84))


def jackpot(j, y):
    red = j.top if lum(j.top) < 150 else j.low
    f = []
    for k in range(13):  # velvet folds
        f += [(k / 13, shade(red, -.62)), ((k + .45) / 13, shade(red, .04)), ((k + .6) / 13, shade(red, -.12))]
    im = grad(W, H, (*f, (1, shade(red, -.62))), flat=True).convert("RGBA")
    stamp(im, grad(W, H, ((0, (120, 120, 120)), (.3, (0, 0, 0)), (.7, (0, 0, 0)), (1, (170, 170, 170)))).convert("L"), (0, 0), (0, 0, 0))
    panel(im, (70, 150, W - 70, 478), 46, CREAM, GOLD, 34, .6)
    bulbs(im, (87, 167, W - 87, 461))
    two(im, j, 302, 416, "Rye", 100, shade(red, -.12), INK, 820)
    for yy in (y - 34, y + CLIP):
        stamp(im, Image.new("L", (W, 34), 255), (0, yy), GOLD)
        for k in range(19):
            stamp(im, _disc(18), (k * 59 + 0, yy + 8), (255, 252, 226))
    plate(im, j, y - 136, (255, 252, 240), shade(red, -.2), size=40, edge=GOLD, ew=6)
    j.body(im, y + CLIP + 74, 1650, chip, "Rye", CREAM, gap=18, shadow=.6, textkw=dict(drop=6))
    return im


def ticket_mask(w, h, r=34, bite=30, ys=()):
    m = rr(w, h, r)
    k = Image.new("L", (bite * 2, bite * 2), 255)
    k.paste(0, (0, 0), _disc(bite * 2))
    for yy in ys:
        for x in (-bite, w - bite):
            part = m.crop((x, yy - bite, x + bite * 2, yy + bite))
            m.paste(ImageChops.multiply(part, k), (x, yy - bite))
    return m


def dashes(im, x, x2, y, c):
    d = ImageDraw.Draw(im)
    while x < x2:
        d.rounded_rectangle((x, y - 3, min(x + 22, x2), y + 3), 3, fill=c)
        x += 38


def barcode(im, x, y, w, h, c, seed=7):
    q, d, x2 = random.Random(seed), ImageDraw.Draw(im), x + w
    while x < x2:
        b = q.choice((3, 3, 5, 8))
        d.rectangle((x, y, min(x + b, x2), y + h), fill=c)
        x += b + q.choice((4, 5, 8))


def ticket(j, y, full=False):
    ink = j.deep if lum(j.deep) < 130 else shade(j.deep, -.35)
    if full:
        im = Image.new("RGBA", (W, H))
        x, t, x2, b = 50, 1130, W - 50, 1730
        m = ticket_mask(x2 - x, b - t, 34, 28, (168,))
        soft(im, m, (x, t + 18), (0, 0, 0), 26, .6)
        stamp(im, m, (x, t), CREAM)
        head = Image.new("L", m.size, 0)
        head.paste(m.crop((0, 0, m.width, 168)), (0, 0))
        stamp(im, head, (x, t), ink)
        text(im, t + 122, j.one, fitted(j.one, "Anton", 100, 860), j.hot if lum(j.hot) > 120 else WHITE)
        j.body(im, t + 190, b - 112, seal, "Anton", ink, gap=14, room=860, shadow=.25, biggest=170)
        dashes(im, x + 40, x2 - 40, b - 92, shade(ink, .45))
        text(im, b - 34, j.bar, fitted(j.bar, "Montserrat", 40, 860), ink)
        return im
    im = lotto.backdrop(W, H, j.top, y + 304, j.pattern).convert("RGBA")
    stamp(im, grad(W, H, ((0, (0, 0, 0)), (.5, (0, 0, 0)), (1, (110, 110, 110)))).convert("L"), (0, 0), (0, 0, 0))
    x, t, x2, b = 44, 150, W - 44, 1740
    m = ticket_mask(x2 - x, b - t, 40, 34, (y - t - 34, y + CLIP - t + 34))
    soft(im, m, (x, t + 20), (0, 0, 0), 30, .55)
    stamp(im, m, (x, t), CREAM)
    two(im, j, 288, 412, "Anton", 118, ink, j.low if lum(j.low) < 150 else shade(ink, .1), 860)
    dashes(im, x + 60, x2 - 60, y - 34, shade(ink, .35))
    dashes(im, x + 60, x2 - 60, y + CLIP + 34, shade(ink, .35))
    plate(im, j, y - 128, ink, CREAM, size=38, r=14, room=820, shadow=0)
    j.body(im, y + CLIP + 60, 1600, seal, "Anton", ink, gap=20, room=880, shadow=.25)
    barcode(im, 250, 1638, 580, 62, INK)
    return im


def headline_news(j, y):
    blue = j.deep if lum(j.deep) < 120 else shade(j.deep, -.4)
    hot = j.top if j.top != j.deep else j.low
    im = grad(W, H, ((0, shade(blue, .12)), (.5, shade(blue, -.45)), (1, shade(blue, -.75)))).convert("RGBA")
    g = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(g)
    for k in range(-6, 14):
        d.polygon([(k * 170, 0), (k * 170 + 70, 0), (k * 170 - 630, H), (k * 170 - 700, H)], fill=20 + (k % 3) * 10)
    stamp(im, g, (0, 0), WHITE)
    def slab(y1, y2, x1, x2, fill, lean=36):
        m = Image.new("L", (W * 2, (y2 - y1) * 2), 0)
        ImageDraw.Draw(m).polygon([(x1 * 2 + lean * 2, 0), (x2 * 2, 0), (x2 * 2 - lean * 2, (y2 - y1) * 2), (x1 * 2, (y2 - y1) * 2)], fill=255)
        m = m.resize((W, y2 - y1), Image.LANCZOS)
        soft(im, m, (0, y1 + 10), (0, 0, 0), 14, .5)
        stamp(im, m, (0, y1), fill)
    a, b = (j.a, j.b) if j.b else ("", j.a)
    if a:
        slab(206, 316, 60, 60 + int(fitted(a, "Anton", 92, 820).getlength(a)) + 110, ((0, shade(hot, .2)), (1, shade(hot, -.15))))
        text(im, 296, a, fitted(a, "Anton", 92, 820), ink_on(hot), x=112, anchor="l")
    slab(328, 472, 30, W - 30, ((0, WHITE), (1, (222, 228, 240))))
    text(im, 448, b, fitted(b, "Anton", 128, 900), blue)
    stamp(im, Image.new("L", (W, 12), 255), (0, y - 12), hot)
    if j.bar:
        slab(y - 92, y - 16, 120, W - 120, ((0, shade(j.hot, .1)), (1, shade(j.hot, -.12))), 24)
        text(im, y - 38, j.bar, fitted(j.bar, "Montserrat", 40, 720), ink_on(j.hot))
    stamp(im, Image.new("L", (W, 12), 255), (0, y + CLIP), hot)
    j.body(im, y + CLIP + 66, 1640, tile, "Anton", WHITE, gap=18, textkw=dict(drop=6))
    return im


def comic(j, y):
    im = Image.new("RGBA", (W, H))
    im.paste(rays(W, y + 304, j.top, shade(j.top, .22), 540, 360, 16), (0, 0))
    im.paste(rays(W, H - y - 304, j.low, shade(j.low, .2), 540, 440, 16, 8), (0, y + 304))
    d = ImageDraw.Draw(im)
    for yy, c in ((y - 20, j.line), (y + CLIP, j.line)):
        d.rectangle((0, yy - 8, W, yy + 28), fill=INK)
        d.rectangle((0, yy, W, yy + 20), fill=c)
    k = 2
    burst = Image.new("L", (W * k, 460 * k), 0)
    q = random.Random(4)
    pts = []
    for n in range(44):
        r = (1, .84 + q.random() * .06)[n % 2]
        an = math.tau * n / 44
        pts.append((540 * k + math.cos(an) * 530 * r * k, 230 * k + math.sin(an) * 225 * r * k))
    ImageDraw.Draw(burst).polygon(pts, fill=255)
    burst = burst.resize((W, 460), Image.LANCZOS)
    big = burst.filter(ImageFilter.MaxFilter(15))
    stamp(im, big, (0, 100), INK)
    white = lum(j.top) > 170
    stamp(im, burst, (0, 96), (255, 255, 255) if white else (255, 226, 30))
    c1, c2 = (226, 0, 24), (0, 72, 210)
    two(im, j, 312, 440, "Bangers", 136, c1, c2, 780, line=9, lc=WHITE, drop=7, dc=INK, tilt=3)
    if j.bar:
        f = fitted(j.bar, "Bangers", 54, 840)
        w = f.getlength(j.bar) + 60
        d.rectangle((540 - w / 2 - 7, y - 100, 540 + w / 2 + 13, y - 16), fill=INK)
        d.rectangle((540 - w / 2, y - 107, 540 + w / 2, y - 29), fill=WHITE)
        text(im, y - 50, j.bar, f, INK)
    j.body(im, y + CLIP + 66, 1650, pop, "Bangers", WHITE, gap=18, shadow=0, textkw=dict(line=10, drop=8, dc=INK))
    return im


def fiesta(j, y):
    im = Image.new("RGBA", (W, H))
    im.paste(glow_bg(W, y + 304, shade(j.top, .3), shade(j.top, -.18), .5, .6), (0, 0))
    im.paste(glow_bg(W, H - y - 304, shade(j.low, .3), shade(j.low, -.2), .5, .55), (0, y + 304))
    colors = [c for c in lotto.BALLS.values()]
    q, d = random.Random(9), ImageDraw.Draw(im)
    for _ in range(170):
        x, yy, r, c = q.randint(0, W), q.choice((q.randint(150, y - 30), q.randint(y + CLIP + 30, H))), q.randint(7, 15), q.choice([*colors, WHITE])
        a = q.random() * 3.14
        p, s = math.cos(a) * r, math.sin(a) * r
        d.polygon([(x + p, yy + s), (x - s * .5, yy + p * .5), (x - p, yy - s), (x + s * .5, yy - p * .5)], fill=c)
    flags = Image.new("RGBA", (W * 2, 560), (0, 0, 0, 0))
    g = ImageDraw.Draw(flags)
    for row, (sag, base, off) in enumerate(((150, 10, 0), (130, 170, 1))):
        line = lambda x: base + sag * (1 - ((x / W - 1) ** 2)) if row == 0 else base + sag * (1 - abs(((x / (W * .5)) % 2) - 1) ** 2)
        g.line([(x, line(x)) for x in range(0, W * 2, 12)], fill=(255, 255, 255, 255), width=6)
        for n, x in enumerate(range(20, W * 2, 148)):
            c = colors[(n + off * 2) % len(colors)]
            yy = line(x + 54)
            g.polygon([(x, line(x)), (x + 108, line(x + 108)), (x + 54, yy + 132)], fill=(*c, 255))
            g.polygon([(x, line(x)), (x + 108, line(x + 108)), (x + 96, yy + 28), (x + 12, yy + 28)], fill=(*shade(c, .35), 255))
    flags = flags.resize((W, 280), Image.LANCZOS)
    soft(im, flags.getchannel("A"), (0, 10), (0, 0, 0), 8, .4)
    im.alpha_composite(flags, (0, 0))
    edge = (150, 0, 26) if lum(j.top) > 150 else INK
    two(im, j, 330, 452, "Lilita", 126, WHITE if lum(j.top) < 190 else (255, 255, 255), (255, 226, 40), 940, line=10, lc=edge, drop=9, dc=edge)
    for yy in (y - 18, y + CLIP):
        for k in range(18):
            d.rectangle((k * 60, yy, k * 60 + 60, yy + 18), fill=colors[k % len(colors)])
    plate(im, j, y - 106, WHITE, edge, "Lilita", 46)
    j.body(im, y + CLIP + 66, 1650, lotto.ball, "Lilita", WHITE, gap=18, textkw=dict(line=10, lc=edge, drop=8, dc=edge))
    return im


def pasko(j, y):
    im = Image.new("RGBA", (W, H))
    a, b = j.deep if lum(j.top) > 150 else j.top, j.low
    im.paste(glow_bg(W, H, shade(a, -.1), shade(a, -.72), .5, .2, 1.1), (0, 0))
    im.paste(glow_bg(W, H - y - 304, shade(b, .02), shade(b, -.7), .5, .4, 1.1), (0, y + 304))
    bokeh(im, (0, 0, W, H), [(255, 214, 110), (255, 250, 220), shade(j.line, .3)], 60, alpha=.34, big=60)
    q = random.Random(2)
    for _ in range(120):
        r = q.randint(2, 6)
        stamp(im, _disc(r * 2), (q.randint(0, W), q.randint(0, H)), WHITE, q.uniform(.4, .95))
    wire = Image.new("L", (W, 260), 0)
    f = lambda x: 70 + 74 * (1 - abs(((x / 270) % 2) - 1) ** 2)
    ImageDraw.Draw(wire).line([(x, f(x)) for x in range(0, W + 6, 6)], fill=255, width=5)
    stamp(im, wire, (0, 0), (20, 60, 34))
    lights = [(255, 60, 60), (255, 214, 60), (70, 220, 110), (80, 170, 255), (255, 140, 40)]
    for n, x in enumerate(range(24, W, 79)):
        c, m = lights[n % 5], rr(30, 44, 15)
        soft(im, m, (x - 15, f(x) + 4), c, 20, 1, 4)
        stamp(im, m, (x - 15, f(x) + 4), ((0, shade(c, .7)), (1, c)))
    two(im, j, 318, 440, "Playfair", 116, WHITE, GOLD, 920, drop=8, blur=8, da=.8)
    for yy in (y - 26, y + CLIP):
        stamp(im, Image.new("L", (W, 26), 255), (0, yy), GOLD)
        g = Image.new("L", (W, 26), 0)
        d = ImageDraw.Draw(g)
        for k in range(-1, 30):
            d.polygon([(k * 44, 26), (k * 44 + 20, 26), (k * 44 + 40, 0), (k * 44 + 20, 0)], fill=255)
        stamp(im, g, (0, yy), (196, 14, 30))
    plate(im, j, y - 120, (255, 252, 244), (150, 8, 22), size=40, edge=GOLD, ew=5)
    j.body(im, y + CLIP + 66, 1650, ornament, "Playfair", GOLD, gap=16)
    return im


# ---------- full-screen templates ----------

def glass(j, y):
    im = Image.new("RGBA", (W, H))
    c = j.top if lum(j.top) < 170 else j.deep
    stamp(im, grad(W, 900, ((0, (0, 0, 0)), (1, (190, 190, 190)))).convert("L"), (0, H - 900), shade(c, -.7))
    m = rr(W - 100, 560, 56)
    soft(im, m, (50, 1170), (0, 0, 0), 34, .5)
    stamp(im, m, (50, 1150), ((0, WHITE), (1, (240, 242, 250))), .94)
    tab = rr(W - 100, 560, 56)
    tab.paste(0, (0, 14, W, 560))
    stamp(im, tab, (50, 1150), grad(W, 8, ((0, j.top), (.5, j.line), (1, j.low)), flat=True))
    text(im, 1278, j.one, fitted(j.one, "Montserrat", 84, 860), shade(c, -.25))
    j.body(im, 1306, 1590, jewel, "Montserrat", INK, gap=14, room=880, shadow=.3, biggest=170)
    if j.bar:
        plate(im, j, 1610, ((0, shade(c, .12)), (1, shade(c, -.18))), WHITE, size=38, room=820, shadow=.25)
    return im


def royal(j, y):
    base = shade(j.deep, -.6)
    im = fade(0, base, shade(base, -.4), 960, 1230)
    w = 26
    m = ImageChops.invert(Image.new("L", (W, H), 255))
    ImageDraw.Draw(m).rectangle((0, 0, W, H), fill=255)
    hole = Image.new("L", (W, H), 0)
    hole.paste(rr(W - 2 * w, H - 2 * w, 60), (w, w))
    stamp(im, ImageChops.subtract(m, hole), (0, 0), (*GOLD, ))
    i, t = rr(W - 92, H - 92, 42), Image.new("L", (W - 92, H - 92), 0)
    t.paste(rr(W - 98, H - 98, 40), (3, 3))
    stamp(im, ImageChops.subtract(i, t), (46, 46), GOLD)
    text(im, 1252, j.one, fitted(j.one, "Playfair", 118, 880), GOLD, drop=7, blur=8, da=.9)
    for s in (-1, 1):
        stamp(im, Image.new("L", (300, 3), 255), (540 + s * 200 - 150, 1290), GOLD)
    sparkle(im, 540, 1291, 22, (255, 232, 150))
    j.body(im, 1320, 1610, pearl, "Playfair", STEEL, gap=16, room=880)
    plate(im, j, 1634, GOLD, (74, 40, 0), size=40, room=820)
    return im


def ribbon(j, y):
    im = fade(0, j.low, shade(j.low, -.35), 1010, 1260)
    r = rays(W, 900, j.low, shade(j.low, .16), 540, 420, 18).convert("RGBA")
    r.putalpha(im.crop((0, H - 900, W, H)).getchannel("A"))
    im.paste(r, (0, H - 900))
    c = j.top
    s = 2
    back = Image.new("RGBA", (W * s, 300 * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(back)
    P = lambda *p: [(a * s, b * s) for a, b in p]
    for m in (0, 1):
        f = (lambda a: W - a) if m else (lambda a: a)
        d.polygon(P((f(0), 88), (f(150), 88), (f(150), 238), (f(0), 238), (f(44), 163)), fill=(*shade(c, -.3), 255))
        d.polygon(P((f(90), 206), (f(150), 206), (f(150), 238)), fill=(*shade(c, -.62), 255))
    back = back.resize((W, 300), Image.LANCZOS)
    soft(im, back.getchannel("A"), (0, 1090), (0, 0, 0), 14, .5)
    im.alpha_composite(back, (0, 1076))
    panel(im, (88, 1122, W - 88, 1284), 8, ((0, shade(c, .3)), (.5, c), (1, shade(c, -.16))), shadow=.45)
    for yy in (1136, 1266):
        stamp(im, Image.new("L", (W - 200, 4), 255), (100, yy), shade(j.line, .2) if j.line != c else WHITE)
    text(im, 1238, j.one, fitted(j.one, "Lilita", 100, 820), ink_on(c) if lum(c) > 170 else WHITE, drop=0 if lum(c) > 170 else 5, dc=shade(c, -.6))
    j.body(im, 1312, 1600, lotto.ball, "Lilita", ink_on(j.low), gap=14)
    b = j.line if j.line != j.low else j.top
    plate(im, j, 1622, ((0, shade(b, .25)), (1, shade(b, -.08))), ink_on(b), size=42)
    return im


def scoreboard(j, y):
    im = Image.new("RGBA", (W, H))
    c = j.top if lum(j.top) < 190 else j.deep
    stamp(im, grad(W, 1000, ((0, (0, 0, 0)), (.6, (200, 200, 200)), (1, (255, 255, 255)))).convert("L"), (0, H - 1000), shade(c, -.72))
    for x in (170, W - 170 - 36):
        panel(im, (x, 1640, x + 36, H + 20), 4, STEEL, shadow=.4)
    panel(im, (40, 1120, W - 40, 1716), 34, ((0, (38, 40, 54)), (1, (18, 19, 28))), STEEL, 12, .6)
    panel(im, (64, 1144, W - 64, 1282), 20, ((0, shade(c, .14)), (1, shade(c, -.22))), shadow=.3, drop=4, blur=8)
    text(im, 1254, j.one, fitted(j.one, "Anton", 100, 860), ink_on(c), drop=0)
    j.body(im, 1302, 1608, flap, "Bebas", (255, 214, 60), gap=12, room=900, biggest=176)
    text(im, 1682, j.bar, fitted(j.bar, "Bebas", 62, 880), (255, 214, 60), glow=(255, 150, 0), gr=8)
    for x in (66, W - 66):
        for yy in (1600, 1690):
            stamp(im, _disc(18), (x - 9 + (6 if x < 540 else -6), yy), STEEL)
    return im


# id: (name, wide clip?, top of the clip, painter). "sample" and "red" are the two original looks, drawn in lotto.py.
ALL = {"sample": ("Classic", True, 570, None), "red": ("Classic full", False, 0, None),
       "luxe": ("Gold luxe", True, 600, luxe), "jackpot": ("Jackpot", True, 640, jackpot), "neon": ("Neon night", True, 600, neon), "ticket": ("Lucky ticket", True, 590, ticket),
       "news": ("Big news", True, 590, headline_news), "comic": ("Comic pop", True, 640, comic), "fiesta": ("Fiesta", True, 600, fiesta), "pasko": ("Pasko", True, 610, pasko),
       "royal": ("Royal frame", False, 0, royal), "glass": ("Clean glass", False, 0, glass), "ribbon": ("Ribbon", False, 0, ribbon), "score": ("Scoreboard", False, 0, scoreboard),
       "neonfull": ("Neon frame", False, 0, lambda j, y: neon(j, y, True)), "ticketfull": ("Ticket stub", False, 0, lambda j, y: ticket(j, y, True))}
SEASONAL = {"pasko": 12}  # left out of the automatic rotation in other months


def wide(i):
    return ALL.get(i, ALL["sample"])[1]


def clip_top(i):
    return ALL.get(i, ALL["sample"])[2]


def edge(i, theme):
    """Color behind the clip while the overlay is laid on top."""
    return lotto.THEMES[lotto.split_theme(theme)[0]]["low"]


def render(i, path, bar, picks, hook, theme="blue/rays", say=""):
    i = i if i in ALL else "sample"
    name, w, y, paint_ = ALL[i]
    if not paint_:
        return (lotto.frame if w else lotto.red)(path, bar, picks, hook, theme, say)
    j = Job(bar if isinstance(bar, str) else lotto.info(bar, picks), picks, hook, theme, say)
    im = paint_(j, y)
    if w:
        window(im, y)
    im.save(path, compress_level=1)
