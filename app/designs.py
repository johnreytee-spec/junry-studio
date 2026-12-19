"""Premium video templates. Each one draws a 1080x1920 overlay with a clear window for the clip, recolored by the chosen theme."""
import functools, math, os, random, threading
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from . import lotto

W, H, CLIP = 1080, 1920, 608
CHIN = 845  # nothing goes above this line in the middle of the frame: his face is up there
_S = os.path.join(os.path.dirname(__file__), "static")
GOLD = ((0, (255, 246, 196)), (.28, (247, 196, 64)), (.48, (255, 234, 150)), (.54, (196, 130, 18)), (.8, (250, 206, 84)), (1, (150, 92, 8)))
STEEL = ((0, (255, 255, 255)), (.45, (214, 224, 240)), (.55, (150, 164, 190)), (1, (240, 244, 252)))
INK, CREAM, WHITE = (24, 18, 44), (255, 247, 224), (255, 255, 255)


# ---------- moving parts ----------
# A template paints its still base and hands every moving piece to the stage. The same pieces make the preview picture and the animated video.

_stage = threading.local()


def place(im, sprite, x, y, kind="num", **k):
    items = getattr(_stage, "items", None)
    if items is not None:
        items.append(dict(im=sprite, x=int(x), y=int(y), kind=kind, **k))
    elif not k.get("off"):
        im.alpha_composite(sprite, (max(0, int(x)), max(0, int(y))))


def lift(im, draw, kind="head", **k):
    """Runs a drawing on its own layer and stages just that piece."""
    lay = Image.new("RGBA", (W, H))
    draw(lay)
    b = lay.getbbox()
    if b:
        place(im, lay.crop(b), b[0], b[1], kind, **k)


def motion(it, n):
    """ffmpeg overlay expressions (x, y, enable) for the n-th piece of its kind."""
    x, y, kind = it["x"], it["y"], it["kind"]
    room = max(0, y - CHIN)  # how far a piece may jump up before it would cover his face
    if kind == "num":
        t0 = .2 + .085 * n
        u = f"mod(max(t-{2.1 + .085 * n:.3f},0),3.1)"
        return f"{x}", f"{y}-if(lt(t,{t0:.3f}),0,{min(430, room)}*exp(-5.5*(t-{t0:.3f}))*abs(cos(8.5*(t-{t0:.3f}))))-if(lt({u},0.42),{min(52, room)}*sin(PI*{u}/0.42),0)", f"gte(t,{t0:.3f})"
    if kind == "head":
        return f"{x}", f"{y}-{min(38, room)}*exp(-6*t)*cos(13*t)+{min(4, room)}*sin(2.6*t)", ""
    if kind == "flicker":
        return f"{x}", f"{y}", "not(between(mod(t,2.9),0.08,0.14)+between(mod(t,2.9),0.22,0.27)+between(mod(t,4.7),3.1,3.16))"
    if kind == "blink":
        return f"{x}", f"{y}", f"{'gte' if it.get('off') else 'lt'}(mod(t,0.64),0.32)"
    if kind == "fall":
        return f"{x}+{it['sway']}*sin(1.7*t+{n})", f"mod({y}+{it['h'] if 'h' in it else 260}+t*{it['speed']},{H + 400})-{it['h'] if 'h' in it else 260}", ""
    if kind == "rise":
        return f"{x}", f"{y}+{it.get('amp', 16)}*sin({6 + n % 3}*t+{n * 2.1:.2f})", ""
    if kind == "twinkle":
        return f"{x}", f"{y}", f"lt(mod(t+{n * .37:.2f},1.3),0.95)"
    if kind == "slide":
        t0 = .05 + .2 * n
        return f"{x}-if(lt(t,{t0:.2f}),0,{it.get('frm', 700)}*exp(-13*(t-{t0:.2f})))", f"{y}", f"gte(t,{t0:.2f})"
    return f"{x}", f"{y}", ""


# ---------- toolkit ----------

@functools.lru_cache(96)
def font(name, size):
    if name == "Montserrat":
        return lotto.black(size)
    p = os.path.join(_S, name + ".ttf")
    return ImageFont.truetype(p if os.path.exists(p) else os.path.join(_S, name + ".otf"), size)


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
    lift(im, lambda lay: _sparkle(lay, x, y, r, color), "twinkle")


def _sparkle(im, x, y, r, color):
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


tube.halo = True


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
                pad = size // 3
                one = Image.new("RGBA", (size + pad * 2, b.height + pad * 2))
                halo = getattr(make, "halo", None)
                if halo:
                    soft(one, b.getchannel("A"), (pad, pad), halo if isinstance(halo, tuple) else colors[k % len(colors)], size // 10, .9)
                if shadow:
                    soft(one, b.getchannel("A"), (pad, pad + size * .07), (0, 0, 0), max(8, size // 14), shadow)
                one.alpha_composite(b, (pad, pad))
                place(im, one, x - pad, y - pad)
                x += size + gap
                k += 1
            x += (gap * 1.6 if max(map(len, r)) == 1 else apart) - gap
        y += size + lead


def message(im, say, top, bottom, name, fill, room=900, **k):
    """Wrapped text in place of numbers."""
    size = 124
    while size > 40:
        f, out = font(name, size), [""]
        for w in say.upper().split():
            if out[-1] and f.getlength(out[-1] + " " + w) > room:
                out.append(w)
            else:
                out[-1] = (out[-1] + " " + w).strip()
        if len(out) * size * 1.12 <= bottom - top and max(map(f.getlength, out)) <= room:
            break
        size -= 6
    y = top + (bottom - top - len(out) * size * 1.12) / 2 + size * .9
    lift(im, lambda lay: [text(lay, int(y + j * size * 1.12), x, f, fill, **k) for j, x in enumerate(out)])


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
            message(im, self.say, top, bottom, name, fill, min(900, k.get("room", 900) - 30), **(textkw or {}))


def two(im, j, y1, y2, name, size, f1, f2, room=930, kind="head", **k):
    """Headline in two rows, or one bigger row."""
    lift(im, lambda lay: _two(lay, j, y1, y2, name, size, f1, f2, room, **k), kind)


def _two(im, j, y1, y2, name, size, f1, f2, room, **k):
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
    lift(im, lambda lay: _plate(lay, t, y, fill, ink, name, size, edge, ew, r, room, shadow), "still")


def _plate(im, t, y, fill, ink, name, size, edge, ew, r, room, shadow):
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
    two(im, j, 214, 338, "Playfair", 116, GOLD, STEEL, 880, drop=8, blur=8, da=.8)
    for s in (-1, 1):
        stamp(im, Image.new("L", (210, 3), 255), (540 + s * 180 - 105, 96), GOLD)
    sparkle(im, 540, 97, 22, (255, 232, 150))
    plate(im, j, y - 112, GOLD, (74, 40, 0), size=42)
    j.body(im, y + CLIP + 60, 1545, pearl, "Playfair", GOLD, gap=18, room=900)
    sparkle(im, 100, 104, 18, (255, 240, 190)), sparkle(im, 980, 96, 12, (255, 240, 190)), sparkle(im, 930, 1720, 24, (255, 240, 190))
    return im


def neon(j, y, full=False):
    a, b = (c if lum(c) > 60 else shade(c, .3) for c in (j.top, j.low))
    night = shade(min(a, b, key=lum), -.86)
    if full:
        im = fade(0, night, shade(night, -.3), 860, 1110)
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
        lift(im, lambda lay: text(lay, 1116, j.one, fitted(j.one, "Bebas", 150, 900), WHITE, glow=pink, gr=18), "flicker")
        j.body(im, 1148, 1440, tube, "Bebas", WHITE, gap=14, shadow=0, room=900, textkw=dict(glow=hot[2], gr=16))
        text(im, 1520, j.bar, fitted(j.bar, "Montserrat", 46, 860), WHITE, glow=hot[2], gr=14)
        return im
    for yy in (y - 12, y + CLIP + 2):
        m = Image.new("L", (W, 10), 255)
        soft(im, m, (0, yy), hot[2], 34, 1, 8)
        stamp(im, m, (0, yy), shade(hot[2], .6))
    two(im, j, 204, 352, "Bebas", 168, WHITE, WHITE, 900, "flicker", glow=pink, gr=20)
    text(im, y - 52, j.bar, fitted(j.bar, "Montserrat", 44, 900), WHITE, glow=hot[2], gr=14)
    j.body(im, y + CLIP + 60, 1545, tube, "Bebas", WHITE, gap=20, shadow=0, textkw=dict(glow=pink, gr=18))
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
    for px, py in pts:
        stamp(im, dot, (px - r, py - r), (236, 170, 50))
    for phase in (0, 1):
        def lit(lay):
            for k, (px, py) in enumerate(pts):
                if k % 2 == phase:
                    stamp(lay, halo, (px - r * 5, py - r * 5), (255, 214, 92))
                    stamp(lay, dot, (px - r, py - r), (255, 252, 226))
        lift(im, lit, "blink", off=bool(phase))


def jackpot(j, y):
    red = j.top if lum(j.top) < 150 else j.low
    f = []
    for k in range(13):  # velvet folds
        f += [(k / 13, shade(red, -.62)), ((k + .45) / 13, shade(red, .04)), ((k + .6) / 13, shade(red, -.12))]
    im = grad(W, H, (*f, (1, shade(red, -.62))), flat=True).convert("RGBA")
    stamp(im, grad(W, H, ((0, (120, 120, 120)), (.3, (0, 0, 0)), (.7, (0, 0, 0)), (1, (170, 170, 170)))).convert("L"), (0, 0), (0, 0, 0))
    panel(im, (70, 70, W - 70, 398), 46, CREAM, GOLD, 34, .6)
    bulbs(im, (87, 87, W - 87, 381))
    two(im, j, 222, 336, "Rye", 100, shade(red, -.12), INK, 820)
    for yy in (y - 34, y + CLIP):
        stamp(im, Image.new("L", (W, 34), 255), (0, yy), GOLD)
        for k in range(19):
            stamp(im, _disc(18), (k * 59 + 0, yy + 8), (255, 252, 226))
    plate(im, j, y - 136, (255, 252, 240), shade(red, -.2), size=40, edge=GOLD, ew=6)
    j.body(im, y + CLIP + 74, 1550, chip, "Rye", CREAM, gap=18, shadow=.6, textkw=dict(drop=6))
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
        x, t, x2, b = 50, 1010, W - 50, 1610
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
    x, t, x2, b = 44, 70, W - 44, 1640
    m = ticket_mask(x2 - x, b - t, 40, 34, (y - t - 34, y + CLIP - t + 34))
    soft(im, m, (x, t + 20), (0, 0, 0), 30, .55)
    stamp(im, m, (x, t), CREAM)
    two(im, j, 208, 332, "Anton", 118, ink, j.low if lum(j.low) < 150 else shade(ink, .1), 860)
    dashes(im, x + 60, x2 - 60, y - 34, shade(ink, .35))
    dashes(im, x + 60, x2 - 60, y + CLIP + 34, shade(ink, .35))
    plate(im, j, y - 128, ink, CREAM, size=38, r=14, room=820, shadow=0)
    j.body(im, y + CLIP + 58, 1530, seal, "Anton", ink, gap=20, room=880, shadow=.25)
    barcode(im, 250, 1550, 580, 54, INK)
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
        slab(126, 236, 60, 60 + int(fitted(a, "Anton", 92, 820).getlength(a)) + 110, ((0, shade(hot, .2)), (1, shade(hot, -.15))))
        text(im, 216, a, fitted(a, "Anton", 92, 820), ink_on(hot), x=112, anchor="l")
    slab(248, 392, 30, W - 30, ((0, WHITE), (1, (222, 228, 240))))
    text(im, 368, b, fitted(b, "Anton", 128, 900), blue)
    stamp(im, Image.new("L", (W, 12), 255), (0, y - 12), hot)
    if j.bar:
        slab(y - 92, y - 16, 120, W - 120, ((0, shade(j.hot, .1)), (1, shade(j.hot, -.12))), 24)
        text(im, y - 38, j.bar, fitted(j.bar, "Montserrat", 40, 720), ink_on(j.hot))
    stamp(im, Image.new("L", (W, 12), 255), (0, y + CLIP), hot)
    j.body(im, y + CLIP + 66, 1545, tile, "Anton", WHITE, gap=18, textkw=dict(drop=6))
    return im


def comic(j, y):
    im = Image.new("RGBA", (W, H))
    im.paste(rays(W, y + 304, j.top, shade(j.top, .22), 540, 280, 16), (0, 0))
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
    stamp(im, big, (0, 20), INK)
    white = lum(j.top) > 170
    stamp(im, burst, (0, 16), (255, 255, 255) if white else (255, 226, 30))
    c1, c2 = (226, 0, 24), (0, 72, 210)
    two(im, j, 232, 360, "Bangers", 136, c1, c2, 780, line=9, lc=WHITE, drop=7, dc=INK, tilt=3)
    if j.bar:
        f = fitted(j.bar, "Bangers", 54, 840)
        w = f.getlength(j.bar) + 60
        d.rectangle((540 - w / 2 - 7, y - 100, 540 + w / 2 + 13, y - 16), fill=INK)
        d.rectangle((540 - w / 2, y - 107, 540 + w / 2, y - 29), fill=WHITE)
        text(im, y - 50, j.bar, f, INK)
    j.body(im, y + CLIP + 66, 1550, pop, "Bangers", WHITE, gap=18, shadow=0, textkw=dict(line=10, drop=8, dc=INK))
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
    two(im, j, 292, 400, "Lilita", 112, WHITE if lum(j.top) < 190 else (255, 255, 255), (255, 226, 40), 940, line=10, lc=edge, drop=9, dc=edge)
    for yy in (y - 18, y + CLIP):
        for k in range(18):
            d.rectangle((k * 60, yy, k * 60 + 60, yy + 18), fill=colors[k % len(colors)])
    plate(im, j, y - 100, WHITE, edge, "Lilita", 46)
    j.body(im, y + CLIP + 66, 1550, lotto.ball, "Lilita", WHITE, gap=18, textkw=dict(line=10, lc=edge, drop=8, dc=edge))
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
        stamp(im, rr(30, 44, 15), (x - 15, f(x) + 4), shade(lights[n % 5], -.35))
    for phase in (0, 1):
        def lit(lay):
            for n, x in enumerate(range(24, W, 79)):
                if n % 2 == phase:
                    c, m = lights[n % 5], rr(30, 44, 15)
                    soft(lay, m, (x - 15, f(x) + 4), c, 20, 1, 4)
                    stamp(lay, m, (x - 15, f(x) + 4), ((0, shade(c, .7)), (1, c)))
        lift(im, lit, "blink", off=bool(phase))
    two(im, j, 290, 394, "Playfair", 102, WHITE, GOLD, 920, drop=8, blur=8, da=.8)
    for yy in (y - 26, y + CLIP):
        stamp(im, Image.new("L", (W, 26), 255), (0, yy), GOLD)
        g = Image.new("L", (W, 26), 0)
        d = ImageDraw.Draw(g)
        for k in range(-1, 30):
            d.polygon([(k * 44, 26), (k * 44 + 20, 26), (k * 44 + 40, 0), (k * 44 + 20, 0)], fill=255)
        stamp(im, g, (0, yy), (196, 14, 30))
    plate(im, j, y - 112, (255, 252, 244), (150, 8, 22), size=40, edge=GOLD, ew=5)
    j.body(im, y + CLIP + 66, 1550, ornament, "Playfair", GOLD, gap=16)
    return im


# ---------- full-screen templates ----------

def glass(j, y):
    im = Image.new("RGBA", (W, H))
    c = j.top if lum(j.top) < 170 else j.deep
    stamp(im, grad(W, 900, ((0, (0, 0, 0)), (1, (190, 190, 190)))).convert("L"), (0, H - 900), shade(c, -.7))
    m = rr(W - 100, 560, 56)
    soft(im, m, (50, 1050), (0, 0, 0), 34, .5)
    stamp(im, m, (50, 1030), ((0, WHITE), (1, (240, 242, 250))), .94)
    tab = rr(W - 100, 560, 56)
    tab.paste(0, (0, 14, W, 560))
    stamp(im, tab, (50, 1030), grad(W, 8, ((0, j.top), (.5, j.line), (1, j.low)), flat=True))
    text(im, 1158, j.one, fitted(j.one, "Montserrat", 84, 860), shade(c, -.25))
    j.body(im, 1186, 1470, jewel, "Montserrat", INK, gap=14, room=880, shadow=.3, biggest=170)
    if j.bar:
        plate(im, j, 1490, ((0, shade(c, .12)), (1, shade(c, -.18))), WHITE, size=38, room=820, shadow=.25)
    return im


def royal(j, y):
    base = shade(j.deep, -.6)
    im = fade(0, base, shade(base, -.4), 840, 1110)
    w = 26
    m = ImageChops.invert(Image.new("L", (W, H), 255))
    ImageDraw.Draw(m).rectangle((0, 0, W, H), fill=255)
    hole = Image.new("L", (W, H), 0)
    hole.paste(rr(W - 2 * w, H - 2 * w, 60), (w, w))
    stamp(im, ImageChops.subtract(m, hole), (0, 0), (*GOLD, ))
    i, t = rr(W - 92, H - 92, 42), Image.new("L", (W - 92, H - 92), 0)
    t.paste(rr(W - 98, H - 98, 40), (3, 3))
    stamp(im, ImageChops.subtract(i, t), (46, 46), GOLD)
    lift(im, lambda lay: text(lay, 1132, j.one, fitted(j.one, "Playfair", 118, 880), GOLD, drop=7, blur=8, da=.9))
    for s in (-1, 1):
        stamp(im, Image.new("L", (300, 3), 255), (540 + s * 200 - 150, 1170), GOLD)
    sparkle(im, 540, 1171, 22, (255, 232, 150))
    j.body(im, 1200, 1490, pearl, "Playfair", STEEL, gap=16, room=880)
    plate(im, j, 1514, GOLD, (74, 40, 0), size=40, room=820)
    return im


def ribbon(j, y):
    im = fade(0, j.low, shade(j.low, -.35), 890, 1140)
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
    soft(im, back.getchannel("A"), (0, 970), (0, 0, 0), 14, .5)
    im.alpha_composite(back, (0, 956))
    panel(im, (88, 1002, W - 88, 1164), 8, ((0, shade(c, .3)), (.5, c), (1, shade(c, -.16))), shadow=.45)
    for yy in (1016, 1146):
        stamp(im, Image.new("L", (W - 200, 4), 255), (100, yy), shade(j.line, .2) if j.line != c else WHITE)
    text(im, 1118, j.one, fitted(j.one, "Lilita", 100, 820), ink_on(c) if lum(c) > 170 else WHITE, drop=0 if lum(c) > 170 else 5, dc=shade(c, -.6))
    j.body(im, 1192, 1480, lotto.ball, "Lilita", ink_on(j.low), gap=14)
    b = j.line if j.line != j.low else j.top
    plate(im, j, 1502, ((0, shade(b, .25)), (1, shade(b, -.08))), ink_on(b), size=42)
    return im


def scoreboard(j, y):
    im = Image.new("RGBA", (W, H))
    c = j.top if lum(j.top) < 190 else j.deep
    stamp(im, grad(W, 1000, ((0, (0, 0, 0)), (.6, (200, 200, 200)), (1, (255, 255, 255)))).convert("L"), (0, H - 1000), shade(c, -.72))
    for x in (170, W - 170 - 36):
        panel(im, (x, 1520, x + 36, H + 20), 4, STEEL, shadow=.4)
    panel(im, (40, 1000, W - 40, 1596), 34, ((0, (38, 40, 54)), (1, (18, 19, 28))), STEEL, 12, .6)
    panel(im, (64, 1024, W - 64, 1162), 20, ((0, shade(c, .14)), (1, shade(c, -.22))), shadow=.3, drop=4, blur=8)
    text(im, 1134, j.one, fitted(j.one, "Anton", 100, 860), ink_on(c), drop=0)
    j.body(im, 1182, 1488, flap, "Bebas", (255, 214, 60), gap=12, room=900, biggest=176)
    text(im, 1562, j.bar, fitted(j.bar, "Bebas", 62, 880), (255, 214, 60), glow=(255, 150, 0), gr=8)
    for x in (66, W - 66):
        for yy in (1480, 1570):
            stamp(im, _disc(18), (x - 9 + (6 if x < 540 else -6), yy), STEEL)
    return im


# ---------- scroll stoppers ----------

def cell(s, c, t):
    """Huge flat number block."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .1), (0, 0), ((0, shade(c, .18)), (1, shade(c, -.12))))
    _num(im, s, t, "Anton", .86, WHITE, 0, INK)
    return im


def planet(s, c, t):
    im = Image.new("RGBA", (s, s))
    d = _disc(s)
    e = 0
    m = _disc(s - 2 * e)
    stamp(im, m, (e, e), glow_bg(120, 120, shade(c, .6), shade(c, -.7), .32, .26, 1.1))
    band = Image.new("L", m.size, 0)
    q = ImageDraw.Draw(band)
    for k, yy in enumerate((.22, .4, .66, .82)):
        q.ellipse((-s * .2, m.height * yy, m.width + s * .2, m.height * yy + s * (.05 + .03 * (k % 2))), fill=70)
    stamp(im, ImageChops.multiply(band.filter(ImageFilter.GaussianBlur(3)), m), (e, e), WHITE)
    _num(im, s, t, "Orbitron", .5, WHITE, max(3, s // 30), shade(c, -.75))
    return im


def ember(s, c, t):
    im = Image.new("RGBA", (s, s))
    e = 0
    stamp(im, _disc(s - 2 * e), (e, e), glow_bg(120, 120, (255, 236, 120), (214, 30, 0), .5, .62, 1.15))
    _num(im, s, t, "Anton", .56, WHITE, max(4, s // 22), (110, 8, 0))
    return im


planet.halo = True
ember.halo = (255, 120, 0)


def coin(s, c, t):
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), GOLD)
    for e, f in ((.05, ((0, (190, 122, 14)), (1, (255, 236, 150)))), (.09, ((0, (255, 226, 112)), (1, (232, 162, 26))))):
        k = int(s * e)
        stamp(im, _disc(s - 2 * k), (k, k), f)
    if t:
        _num(im, s, t, "Montserrat", .52, (112, 60, 0))
    else:
        m = Image.new("L", (s, s), 0)
        ImageDraw.Draw(m).polygon([(s / 2 + s * (.27 if n % 2 == 0 else .115) * math.sin(math.tau * n / 10), s / 2 - s * (.27 if n % 2 == 0 else .115) * math.cos(math.tau * n / 10)) for n in range(10)], fill=255)
        stamp(im, m, (0, 0), (186, 112, 8))
    _shine(im, s, .5)
    return im


def chalk(s, c, t):
    im = Image.new("RGBA", (s, s))
    m = Image.new("L", (s * 2, s * 2), 0)
    q, d = random.Random(sum(map(ord, t)) + c[0]), ImageDraw.Draw(m)
    for k in range(3):
        e = 14 + q.randint(-6, 8)
        d.arc((e, e, s * 2 - e + q.randint(-8, 4), s * 2 - e + q.randint(-8, 4)), q.randint(0, 60), q.randint(330, 420), fill=190, width=7)
    stamp(im, m.resize((s, s), Image.LANCZOS), (0, 0), shade(c, .5))
    _num(im, s, t, "Marker", .62, WHITE)
    return im


def reel(s, c, t):
    """Slot-machine window with the neighbours peeking in."""
    im = Image.new("RGBA", (s, s))
    m = rr(s, s, s * .1)
    stamp(im, m, (0, 0), ((0, (150, 150, 160)), (.22, (246, 246, 250)), (.5, WHITE), (.78, (246, 246, 250)), (1, (140, 140, 152))))
    n = int(t)
    for off, v in ((-.72, n - 1), (.72, n + 1)):
        g = str(v % 10) if len(t) == 1 else f"{v % 60:02d}"
        lay = Image.new("RGBA", (s, s))
        _num(lay, s, g, "Anton", .56, (176, 176, 190), dy=s * off)
        im.alpha_composite(lay)
    _num(im, s, t, "Anton", .68, shade(c, -.1) if lum(c) < 170 else shade(c, -.3))
    d = ImageDraw.Draw(im)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    return im


def sticker(s, c, t):
    """Die-cut sticker."""
    im = Image.new("RGBA", (s, s))
    stamp(im, _disc(s), (0, 0), WHITE)
    e = int(s * .07)
    stamp(im, _disc(s - 2 * e), (e, e), ((0, shade(c, .2)), (1, shade(c, -.1))))
    _num(im, s, t, "Lucky", .62, WHITE, max(3, s // 28), shade(c, -.55), s * .03)
    return im


def rain(im, make, n, size=(70, 130), seed=5, sides=True, speed=(260, 520)):
    """Pieces that keep falling down the edges of the frame."""
    q = random.Random(seed)
    for k in range(n):
        s = q.randint(*size)
        x = q.choice((q.randint(-40, 40), q.randint(W - 150, W - 70))) if sides else q.randint(0, W - s)  # down the edges, clear of his face
        spr = make(s).rotate(q.randint(-25, 25), Image.BICUBIC)
        if s < sum(size) / 2:
            spr = spr.filter(ImageFilter.GaussianBlur(2))
        place(im, spr, x, int((k + q.random() * .6) * (H + 300) / n) - 150, "fall", speed=q.randint(*speed), sway=q.randint(8, 34))


def tongues(im, y, h, n, seed=1, kind="rise"):
    """A row of flames standing on y."""
    q = random.Random(seed)
    for layer, (c, k) in enumerate((((226, 26, 0), 1), ((255, 122, 0), .74), ((255, 226, 90), .46))):
        def draw(lay):
            m = Image.new("L", (W // 2, int(h / 2) + 60), 0)
            d, b = ImageDraw.Draw(m), m.height - 10
            for j in range(n):
                cx, w2, hh = (j + .5 + q.uniform(-.3, .3)) * W / 2 / n, W / 2 / n * q.uniform(.75, 1.15) * (.6 + .4 * k), h / 2 * k * q.uniform(.55, 1)
                lean = q.uniform(-.5, .5) * w2
                pts = [(cx + (u * w2 * (1 - abs(u)) ** .0) * 1.0, b) for u in (-1, 1)]
                L = [(cx - w2 * (1 - v) ** .8 * (1 + .25 * math.sin(v * 7 + j)) + lean * v ** 2, b - hh * v) for v in [i / 14 for i in range(15)]]
                R = [(cx + w2 * (1 - v) ** .8 * (1 + .25 * math.sin(v * 6 + j * 2)) + lean * v ** 2, b - hh * v) for v in [i / 14 for i in range(14, -1, -1)]]
                d.polygon(L + R, fill=255)
            d.rectangle((0, b - 8, W, m.height), fill=255)
            m = m.filter(ImageFilter.GaussianBlur(2.2)).resize((W, m.height * 2), Image.BICUBIC)
            soft(lay, m, (0, y - m.height + 20), (255, 90, 0), 26, .6) if layer == 0 else None
            stamp(lay, m, (0, y - m.height + 20), c)
        lift(im, draw, kind, amp=(10, 14, 12)[layer])


def mega(j, y):
    im = Image.new("RGBA", (W, H), (*j.deep, 255))
    stamp(im, grad(W, H, ((0, (0, 0, 0)), (.6, (0, 0, 0)), (1, (120, 120, 120)))).convert("L"), (0, 0), (0, 0, 0))
    a, b = fitted(j.a, "Anton", 190, 1000), fitted(j.b, "Anton", 210, 1000)
    hot = j.hot if lum(j.hot) > 110 else (255, 220, 0)
    two(im, j, 200 if j.b else 260, 372 if j.b else 340, "Anton", 190 if max(len(j.a), len(j.b)) < 12 else 170, WHITE, hot, 1000)
    d = ImageDraw.Draw(im)
    d.rectangle((0, y - 14, W, y), fill=hot)
    if j.bar:
        panel(im, (0, y + CLIP, W, y + CLIP + 92), 1, hot, shadow=0)
        f = fitted(j.bar, "Anton", 58, 1000)
        text(im, y + CLIP + 68, j.bar, f, ink_on(hot))
    j.body(im, y + CLIP + 116, 1530 if len(j.picks) < 3 else 1520, cell, "Anton", WHITE, gap=14, room=1040, biggest=330, shadow=.3, apart=34)
    return im


def alert(j, y):
    red = (214, 0, 22)
    im = glow_bg(W, H, (255, 46, 40), (120, 0, 12), .5, .4, 1.2).convert("RGBA")
    def tape(yy, h=64, turn=0):
        m = Image.new("L", (W, h), 255)
        stamp(im, m, (0, yy), (255, 214, 0))
        g = Image.new("L", (W, h), 0)
        d = ImageDraw.Draw(g)
        for k in range(-2, 16):
            d.polygon([(k * 96, h), (k * 96 + 48, h), (k * 96 + 48 + h, 0), (k * 96 + h, 0)], fill=255)
        stamp(im, g, (0, yy), INK)
    tape(36), tape(y - 64), tape(y + CLIP), tape(1660)
    for phase, x in ((0, 110), (1, W - 110)):
        stamp(im, rr(96, 26, 8), (x - 48, 180), (60, 62, 76))
        dome = rr(76, 120, 38).crop((0, 0, 76, 62))
        stamp(im, dome, (x - 38, 120), (170, 0, 10))
        def lit(lay):
            soft(lay, dome, (x - 38, 120), (255, 120, 60), 60, 1, 24)
            stamp(lay, dome, (x - 38, 120), ((0, (255, 240, 200)), (1, (255, 70, 40))))
        lift(im, lit, "blink", off=bool(phase))
    two(im, j, 302, 438, "Anton", 138, WHITE, (255, 222, 0), 940, drop=8, dc=(90, 0, 8))
    if j.bar:
        plate(im, j, y + CLIP + 84, WHITE, red, "Anton", 50, r=12)
    j.body(im, y + CLIP + 184, 1560, paper, "Anton", WHITE, gap=18, textkw=dict(drop=8, dc=(90, 0, 8)))
    return im


def galaxy(j, y):
    a, b = (c if lum(c) < 190 else shade(c, -.25) for c in (j.top, j.low))
    hot = j.hot if lum(j.hot) > 140 else shade(j.hot, .45)
    im = glow_bg(W, H, shade(a, -.42), (8, 6, 26), .25, .14, .9).convert("RGBA")
    g = glow_bg(W, H, shade(b, -.3), (0, 0, 0), .8, .84, .9)
    im = Image.merge("RGBA", (*ImageChops.screen(im.convert("RGB"), g).split(), im.getchannel("A")))
    q = random.Random(8)
    for _ in range(260):
        r = q.choice((1, 1, 1, 2, 2, 3))
        stamp(im, _disc(r * 2 + 1), (q.randint(0, W), q.randint(0, H)), q.choice((WHITE, (190, 214, 255), (255, 230, 190))), q.uniform(.4, 1))
    for x, yy, r in ((120, 190, 20), (960, 140, 26), (985, 440, 14), (90, 1700, 24), (990, 1640, 18), (560, 1790, 16)):
        sparkle(im, x, yy, r)
    for yy in (y - 8, y + CLIP):
        m = Image.new("L", (W, 8), 255)
        soft(im, m, (0, yy), shade(j.hot, .2), 26, 1, 6)
        stamp(im, m, (0, yy), shade(j.hot, .5))
    two(im, j, 216, 348, "Orbitron", 112, WHITE, ((0, shade(hot, .6)), (1, hot)), 940, glow=shade(a, .25), gr=20)
    plate(im, j, y - 116, (12, 10, 34), WHITE, size=40, edge=shade(j.hot, .2), ew=4)
    j.body(im, y + CLIP + 56, 1550, planet, "Orbitron", WHITE, gap=18, shadow=0, textkw=dict(glow=shade(b, .25), gr=18))
    return im


def fire(j, y, full=False):
    if full:
        im = fade(0, (34, 4, 2), (10, 0, 0), 880, 1180)
        tongues(im, H + 30, 300, 10, 3)
        lift(im, lambda lay: text(lay, 1132, j.one, fitted(j.one, "Lucky", 120, 960), ((0, (255, 250, 190)), (.5, (255, 190, 20)), (1, (255, 70, 0))), line=9, lc=(90, 8, 0), glow=(255, 90, 0), gr=16))
        j.body(im, 1170, 1460, ember, "Lucky", WHITE, gap=14, room=940, shadow=0, biggest=170, textkw=dict(line=8, lc=(90, 8, 0)))
        plate(im, j, 1496, (255, 226, 90), (120, 10, 0), size=42)
        return im
    im = glow_bg(W, H, (150, 22, 0), (26, 2, 2), .5, .62, 1.0).convert("RGBA")
    bokeh(im, (0, 60, W, H), [(255, 130, 20), (255, 200, 60)], 46, alpha=.5, big=14)
    tongues(im, y + 2, 170, 13, 6)
    tongues(im, H + 30, 420, 9, 3)
    d = ImageDraw.Draw(im)
    for yy in (y - 10, y + CLIP):
        d.rectangle((0, yy, W, yy + 10), fill=(255, 206, 60, 255))
    two(im, j, 190, 324, "Lucky", 132, ((0, (255, 252, 210)), (.55, (255, 200, 30)), (1, (255, 110, 0))), WHITE, 940, line=10, lc=(96, 8, 0), glow=(255, 80, 0), gr=18)
    if j.bar:
        plate(im, j, y + CLIP + 30, (255, 226, 90), (120, 10, 0), size=42)
    j.body(im, y + CLIP + 130, 1560, ember, "Lucky", WHITE, gap=18, shadow=0, textkw=dict(line=10, lc=(96, 8, 0)))
    return im


def money(j, y, full=False):
    c = j.top if lum(j.top) < 150 else j.low if lum(j.low) < 150 else j.deep
    one = lambda s: coin(s, None, "")
    if full:
        im = fade(0, shade(c, -.45), shade(c, -.75), 860, 1140)
        rain(im, one, 12, (80, 150), 4)
        lift(im, lambda lay: text(lay, 1126, j.one, fitted(j.one, "Lilita", 116, 900), GOLD, line=8, lc=shade(c, -.8), drop=7, dc=shade(c, -.8)))
        j.body(im, 1160, 1470, coin, "Lilita", GOLD, gap=14, room=900, biggest=176)
        plate(im, j, 1500, WHITE, shade(c, -.5), size=42)
        return im
    im = Image.new("RGBA", (W, H))
    im.paste(rays(W, H, shade(c, -.28), shade(c, -.1), 540, y + 304, 20), (0, 0))
    stamp(im, glow_bg(W, H, (0, 0, 0), (150, 150, 150), .5, .5, 1.3).convert("L"), (0, 0), (0, 0, 0))
    for yy in (y - 16, y + CLIP):
        stamp(im, Image.new("L", (W, 16), 255), (0, yy), GOLD)
    rain(im, one, 14, (84, 160), 4)
    two(im, j, 210, 344, "Lilita", 128, WHITE, GOLD, 860, line=9, lc=shade(c, -.75), drop=9, dc=shade(c, -.75))
    plate(im, j, y - 116, WHITE, shade(c, -.45), size=42, edge=GOLD, ew=6, room=800)
    j.body(im, y + CLIP + 64, 1545, coin, "Lilita", GOLD, gap=20, room=880, textkw=dict(line=9, lc=shade(c, -.75)))
    return im


def retro(j, y):
    a, b = (c if lum(c) > 70 else shade(c, .35) for c in (j.top, j.low))
    im = grad(W, H, ((0, (24, 8, 58)), (.3, shade(a, -.35)), (.55, shade(b, -.15)), (.56, (20, 6, 48)), (1, (10, 2, 30)))).convert("RGBA")
    sun = _disc(700)
    cut = Image.new("L", (700, 700), 255)
    d = ImageDraw.Draw(cut)
    for k in range(9):
        d.rectangle((0, 330 + k * 42, 700, 330 + k * 42 + 6 + k * 3), fill=0)
    sun = ImageChops.multiply(sun, cut)
    soft(im, sun, (190, -10), (255, 120, 60), 60, .7)
    stamp(im, sun, (190, -10), ((0, (255, 240, 110)), (.5, (255, 140, 40)), (1, (255, 40, 130))))
    g = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(g)
    base = y + CLIP
    for k in range(-16, 17):
        d.line((540 + k * 40, base, 540 + k * 230, H), fill=200, width=4)
    for k in range(13):
        yy = base + int((k / 12) ** 2 * (H - base))
        d.line((0, yy, W, yy), fill=200, width=4)
    soft(im, g, (0, 0), (255, 40, 180), 10, .8)
    stamp(im, g, (0, 0), (255, 120, 220), .8)
    two(im, j, 244, 382, "Righteous", 142, STEEL, ((0, WHITE), (.5, (120, 230, 255)), (1, (255, 60, 180))), 960, line=8, lc=(40, 6, 80), drop=8, dc=(255, 40, 150))
    plate(im, j, y - 100, (40, 6, 80), (130, 240, 255), "Righteous", 46, edge=(255, 80, 200), ew=5)
    for yy in (y - 8, base):
        m = Image.new("L", (W, 8), 255)
        soft(im, m, (0, yy), (80, 220, 255), 24, 1, 6)
        stamp(im, m, (0, yy), (200, 250, 255))
    j.body(im, base + 60, 1550, tube, "Righteous", WHITE, gap=20, shadow=.3, textkw=dict(glow=(255, 40, 180), gr=16))
    return im


def board(j, y):
    """Chalkboard."""
    im = glow_bg(W, H, (46, 92, 72), (22, 50, 40), .5, .4, 1.2).convert("RGBA")
    q = random.Random(3)
    dust = Image.new("L", (W // 2, H // 2), 0)
    d = ImageDraw.Draw(dust)
    for _ in range(70):
        x, yy = q.randint(-60, W // 2), q.randint(0, H // 2)
        d.line((x, yy, x + q.randint(60, 260), yy + q.randint(-30, 30)), fill=q.randint(12, 34), width=q.randint(10, 44))
    stamp(im, dust.filter(ImageFilter.GaussianBlur(12)).resize((W, H)), (0, 0), WHITE, .8)
    wood = ((0, (214, 150, 84)), (.5, (166, 102, 46)), (1, (112, 64, 24)))
    for box in ((0, 34, W, 68), (0, y - 26, W, y), (0, y + CLIP, W, y + CLIP + 26), (0, 1640, W, 1674)):
        stamp(im, Image.new("L", (box[2], box[3] - box[1]), 255), box[:2], wood)
    tint = [shade(c, .55) for c in (j.hot, j.top)]
    two(im, j, 196, 328, "Marker", 128, WHITE, tint[0], 940)
    d = ImageDraw.Draw(im)
    for k in range(2):
        d.line([(x, 360 + k * 10 + 5 * math.sin(x / 40 + k)) for x in range(200 + k * 40, 880 - k * 30, 8)], fill=(*tint[0], 230), width=6)
    if j.bar:
        f = fitted(j.bar, "Marker", 50, 900)
        text(im, y - 60, j.bar, f, WHITE)
    j.body(im, y + CLIP + 60, 1555, chalk, "Marker", WHITE, gap=18, shadow=0)
    return im


def chat(j, y, full=False):
    """Message bubbles: the headline asks, the numbers answer."""
    c = j.deep if lum(j.deep) < 120 else shade(j.deep, -.3)
    if full:
        im = Image.new("RGBA", (W, H))
        stamp(im, grad(W, 900, ((0, (0, 0, 0)), (1, (200, 200, 200)))).convert("L"), (0, H - 900), (10, 10, 24))
        y1, y2, y3 = 970, 1140, 1500
    else:
        im = grad(W, H, ((0, shade(j.top, .78)), (.5, (244, 244, 252)), (1, shade(j.low, .78)))).convert("RGBA")
        y1, y2, y3 = 210, y + CLIP + 50, 0
    def bubble(lay, box, fill, right):
        x, t, x2, b = box
        m = Image.new("L", (W, H), 0)
        m.paste(rr(x2 - x, b - t, 54), (x, t))
        d = ImageDraw.Draw(m)
        d.polygon([(x2 - 70, b - 40), (x2 + 26, b + 8), (x2 - 6, b - 70)] if right else [(x + 70, b - 40), (x - 26, b + 8), (x + 6, b - 70)], fill=255)
        bb = m.getbbox()
        m = m.crop(bb)
        soft(lay, m, (bb[0], bb[1] + 10), (0, 0, 0), 18, .3)
        stamp(lay, m, bb[:2], fill)
    grey = (255, 255, 255)
    if full:
        f = fitted(j.one, "Montserrat", 66, 800)
        w = int(f.getlength(j.one)) + 90
        lift(im, lambda lay: (bubble(lay, (50, y1, 50 + w, y1 + 124), grey, False), text(lay, y1 + 86, j.one, f, INK, x=50 + w / 2)))
        lift(im, lambda lay: bubble(lay, (110, y2, W - 50, y2 + 350), ((0, shade(c, .22)), (1, c)), True), "slide", frm=-900)
        j.body(im, y2 + 26, y2 + 324, sticker, "Lucky", WHITE, gap=12, room=840, shadow=.25, biggest=160)
        plate(im, j, y3 + 26, WHITE, c, size=40)
        return im
    lines = [x for x in (j.a, j.b) if x]
    f = min((fitted(t, "Montserrat", 92, 800) for t in lines), key=lambda f: f.size)
    w = int(max(f.getlength(t) for t in lines)) + 110
    h = int(len(lines) * f.size * 1.18) + 66
    top = y - 130 - h - 14
    def ask(lay):
        bubble(lay, (60, top, 60 + w, top + h), grey, False)
        for k, t in enumerate(lines):
            text(lay, int(top + 33 + f.size * (.95 + 1.18 * k)), t, f, INK if k else shade(c, .05), x=116, anchor="l")
    lift(im, ask)
    plate(im, j, y - 102, c, WHITE, size=42)
    lift(im, lambda lay: bubble(lay, (90, y2, W - 60, 1580), ((0, shade(c, .22)), (1, c)), True), "slide", frm=-900)
    j.body(im, y2 + 30, 1550, sticker, "Lucky", WHITE, gap=16, room=860, shadow=.25)
    return im


def slot(j, y):
    c = j.top if lum(j.top) < 190 else j.deep
    im = glow_bg(W, H, shade(c, .1), shade(c, -.7), .5, .5, 1.2).convert("RGBA")
    bokeh(im, (0, 0, W, H), [(255, 220, 120), WHITE], 30, alpha=.3, big=50)
    panel(im, (60, 70, W - 60, 390), 60, ((0, shade(c, .3)), (1, shade(c, -.25))), GOLD, 22, .6)
    bulbs(im, (71, 81, W - 71, 379), 62, 10)
    two(im, j, 216, 332, "Lucky", 112, WHITE, (255, 226, 60), 820, line=7, lc=shade(c, -.7), drop=6, dc=shade(c, -.7))
    for yy in (y - 18, y + CLIP):
        stamp(im, Image.new("L", (W, 18), 255), (0, yy), GOLD)
    plate(im, j, y - 112, (255, 252, 240), shade(c, -.3), size=42)
    t, b = y + CLIP + 46, 1600
    panel(im, (40, t, W - 100, b), 44, ((0, (70, 72, 90)), (1, (24, 25, 36))), GOLD, 18, .6)
    panel(im, (W - 92, t + 170, W - 62, b - 60), 14, STEEL, shadow=.5)
    stamp(im, rr(26, 190, 12), (W - 90, t + 60), STEEL)
    soft(im, _disc(84), (W - 118, t + 12), (0, 0, 0), 12, .5)
    stamp(im, _disc(84), (W - 119, t), glow_bg(100, 100, (255, 130, 120), (170, 0, 10), .35, .3))
    lot = Image.new("RGBA", (W, H))
    if j.picks:  # centered on the machine, which leaves room for the lever
        hold, _stage.items = getattr(_stage, "items", None), []
        numbers(lot, j.picks, t + 40, b - 40, reel, j.balls, room=800, gap=14, shadow=.4)
        mine, _stage.items = _stage.items, hold
        for it in mine:
            place(im, it["im"], it["x"] - 30, it["y"], "num")
    elif j.say:
        j.body(im, t + 40, b - 40, reel, "Lucky", (255, 226, 60), room=820)
    return im


def scratch(j, y):
    c = j.top if lum(j.top) < 190 else j.low
    im = Image.new("RGBA", (W, H))
    im.paste(rays(W, H, c, shade(c, .16), 540, 270, 22), (0, 0))
    two(im, j, 204, 340, "Lucky", 136, (255, 232, 60), WHITE, 940, line=11, lc=shade(c, -.7), drop=9, dc=shade(c, -.7))
    plate(im, j, y - 112, WHITE, shade(c, -.25), size=44)
    for yy in (y - 14, y + CLIP):
        stamp(im, Image.new("L", (W, 14), 255), (0, yy), STEEL)
    x, t, x2, b = 50, y + CLIP + 46, W - 50, 1612
    panel(im, (x, t, x2, b), 40, CREAM, GOLD, 12, .5)
    w, h = x2 - x - 48, b - t - 48
    foil = grad(w, h, ((0, (196, 200, 212)), (.3, (236, 238, 246)), (.5, (176, 180, 194)), (.75, (226, 230, 240)), (1, (160, 164, 180))), flat=True)
    m = rr(w, h, 26)
    q = random.Random(11)
    k = Image.new("L", (w // 2, h // 2), 255)
    d = ImageDraw.Draw(k)
    px, n = 56, 0
    pts = []
    while px < w // 2 - 50:  # one long zig-zag scratch
        pts.append((px + q.randint(-6, 6), (40 if n % 2 else h // 2 - 40) + q.randint(-8, 8)))
        px += 19
        n += 1
    d.line(pts, fill=0, width=30, joint="curve")
    for p in pts:
        d.ellipse((p[0] - 15, p[1] - 15, p[0] + 15, p[1] + 15), fill=0)
    stamp(im, ImageChops.multiply(m, k.resize((w, h), Image.BICUBIC)), (x + 24, t + 24), foil)
    for _ in range(60):
        r = q.randint(2, 6)
        stamp(im, _disc(r * 2), (q.randint(x + 20, x2 - 20), q.randint(b - 70, b + 50)), (186, 190, 204))
    j.body(im, t + 50, b - 50, sticker, "Lucky", shade(c, -.2), gap=18, room=880, textkw=dict(line=10, lc=WHITE))
    return im


def viral(j, y):
    """Caption style: huge words straight on the video."""
    im = Image.new("RGBA", (W, H))
    stamp(im, grad(W, 760, ((0, (0, 0, 0)), (1, (190, 190, 190)))).convert("L"), (0, H - 760), (0, 0, 0))
    hot = j.hot if lum(j.hot) > 110 else (255, 220, 0)
    lines = [x for x in (j.a, j.b) if x]
    def words(lay):
        yy = 1000 if len(lines) > 1 else 1080  # tops of the letters stay below his chin
        for k, t in enumerate(lines):
            f = fitted(t, "Lucky", 150, 960)
            if k == len(lines) - 1:
                w = f.getlength(t) + 70
                panel(lay, (540 - w / 2, yy - f.size * .86, 540 + w / 2, yy + f.size * .2), 18, hot, shadow=.4)
                text(lay, yy, t, f, ink_on(hot))
            else:
                text(lay, yy, t, f, WHITE, line=14, lc=INK, drop=8, dc=INK)
            yy += int(f.size * 1.02) + 20
    lift(im, words)
    j.body(im, 1200, 1470, sticker, "Lucky", WHITE, gap=12, room=980, shadow=.5, textkw=dict(line=12))
    plate(im, j, 1492, WHITE, INK, "Montserrat", 44)
    return im


# ---------- feed-safe templates: big face on top, everything that matters between y 300 and 1480 ----------
# Facebook covers the bottom of a Reel (likes, caption, buttons) and the newsfeed crops a Reel to 4:5, so the
# headline, numbers and date all sit in the band both of them leave visible.

def shadow_bottom(im, h=980, strength=215):
    stamp(im, grad(W, h, ((0, (0, 0, 0)), (1, (strength, strength, strength)))).convert("L"), (0, H - h), (0, 0, 0))


def outlined(s, c, t):
    """Bare number: white, thick black outline, colored drop. Reads on any background."""
    im = Image.new("RGBA", (s, s))
    f = fitted(t, "Anton", int(s * .98), s * .96)
    b = f.getbbox(t, anchor="ls")
    y = s / 2 - (b[1] + b[3]) / 2
    x = s / 2 - (b[0] + b[2]) / 2 + f.getlength(t) / 2
    text(im, y, t, f, WHITE, x=x, line=max(5, s // 16), lc=(0, 0, 0), drop=max(6, s // 18), dc=shade(c, -.1))
    return im


def newsbox(s, c, t):
    """TV graphics box: white, a colored strip, a black number."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .08), (0, 0), (18, 18, 22))
    e = max(4, s // 28)
    stamp(im, rr(s - 2 * e, s - 2 * e, s * .06), (e, e), WHITE)
    stamp(im, Image.new("L", (s - 2 * e, max(6, s // 11)), 255), (e, s - e - max(6, s // 11)), c)
    _num(im, s, t, "Anton", .66, (18, 18, 22), dy=-s * .03)
    return im


def handwritten(s, c, t):
    """Marker ink, like numbers written on a note."""
    im = Image.new("RGBA", (s, s))
    _num(im, s, t, "Marker", .8, shade(c, -.45) if lum(c) > 90 else c)
    return im


def bold(j, y):
    """The caption look that leads Reels now: huge white words with a black outline, one accent row."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im)
    accent = (255, 222, 0)
    lines = [x for x in (j.a, j.b) if x]
    def words(lay):
        yy = 965 if len(lines) > 1 else 1000  # tops of the letters stay below his chin
        for k, t in enumerate(lines):
            f = fitted(t, "Anton", 120, 980)
            text(lay, yy, t, f, accent if k == len(lines) - 1 else WHITE, line=12, lc=(0, 0, 0), drop=8, dc=(0, 0, 0))
            yy += int(f.size * 1.0) + 6
    lift(im, words)
    j.body(im, 1115, 1395, outlined, "Anton", WHITE, gap=22, room=960, shadow=0, biggest=160, textkw=dict(line=10))
    plate(im, j, 1405, (0, 0, 0), WHITE, size=40, shadow=0)
    return im


def breaking(j, y):
    """TV news lower third: a red tag that blinks, a white headline bar and a ticker."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 200)
    red, navy = (214, 18, 32), (14, 28, 74)
    tag = "BAGONG HINT"
    ft = font("Anton", 58)
    tw = int(ft.getlength(tag)) + 110
    def tagbox(lay):
        panel(lay, (40, 850, 40 + tw, 940), 6, red, shadow=.35, drop=6, blur=10)
        text(lay, 918, tag, ft, WHITE, x=40 + tw / 2 + 20)
    lift(im, tagbox, "slide", frm=900)
    dot = Image.new("RGBA", (40, 40))
    stamp(dot, _disc(26), (7, 7), WHITE)
    place(im, dot, 52, 875, "blink")
    lines = [x for x in (j.a, j.b) if x]
    f = min((fitted(t, "Anton", 84, 940) for t in lines), key=lambda f: f.size)
    h = int(len(lines) * f.size * 1.08) + 40
    def bar(lay):
        panel(lay, (40, 940, W - 40, 940 + h), 4, WHITE, shadow=.4, drop=8, blur=14)
        stamp(lay, Image.new("L", (14, h), 255), (40, 940), red)
        for k, t in enumerate(lines):
            text(lay, int(940 + 20 + f.size * (.9 + 1.08 * k)), t, f, (16, 16, 20), x=80, anchor="l")
    lift(im, bar, "slide", frm=-900)
    top = 940 + h + 34
    j.body(im, top, 1392, newsbox, "Anton", WHITE, gap=12, room=980, shadow=.35, biggest=150, textkw=dict(line=8))
    plate(im, j, 1405, navy, WHITE, size=38, r=6, shadow=.3)
    return im


def notes(j, y):
    """A phone note, the way people share tips: headline in bold, numbers in marker."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 820, 150)
    def card(lay):
        panel(lay, (70, 900, W - 70, 1475), 44, (255, 253, 245), shadow=.45, drop=16, blur=24)
        stamp(lay, rr(W - 140, 96, 44), (70, 900), (255, 204, 0))
        stamp(lay, Image.new("L", (W - 140, 48), 255), (70, 948), (255, 204, 0))
        fh = font("Montserrat", 40)
        text(lay, 965, "‹ Notes", fh, (120, 84, 0), x=118, anchor="l")
        lines = [x for x in (j.a, j.b) if x]
        f = min((fitted(t, "Montserrat", 70, 860) for t in lines), key=lambda f: f.size)
        for k, t in enumerate(lines):
            text(lay, int(1062 + f.size * 1.12 * k), t, f, (20, 20, 24), x=118, anchor="l")
        for k in range(4):
            yy = 1190 + k * 70
            stamp(lay, Image.new("L", (W - 236, 3), 255), (118, yy), (226, 222, 205))
    lift(im, card, "rise", amp=6)
    j.body(im, 1160, 1400, handwritten, "Marker", (20, 20, 24), gap=6, room=880, shadow=0, biggest=150, colors=[(28, 60, 160), (200, 30, 40)])
    plate(im, j, 1412, (20, 20, 24), WHITE, size=36, shadow=.2)
    return im


def giant(j, y):
    """Only the numbers, as big as they can be: the numbers are the hook."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 1000, 225)
    f = fitted(j.one, "Montserrat", 56, 900)
    w = int(f.getlength(j.one)) + 80
    lift(im, lambda lay: (panel(lay, (540 - w / 2, 880, 540 + w / 2, 980), 50, (255, 222, 0), shadow=.4, drop=8, blur=12), text(lay, 950, j.one, f, (16, 16, 20))))
    j.body(im, 1005, 1385, outlined, "Anton", WHITE, gap=20, room=1000, shadow=0, biggest=230, apart=44, textkw=dict(line=12))
    plate(im, j, 1400, WHITE, (16, 16, 20), size=40, shadow=.3)
    return im


def _marker_circle(lay, box, color, width=9, seed=1):
    """A hand-drawn loop around a box, like a marker circling a number."""
    import random as _r
    rnd = _r.Random(seed)
    x, y, x2, y2 = box
    cx, cy, rx, ry = (x + x2) / 2, (y + y2) / 2, (x2 - x) / 2 + 16, (y2 - y) / 2 + 12
    pts = []
    for k in range(48):
        a = 2 * math.pi * k / 44 - .6
        r = 1 + .05 * math.sin(3 * a + rnd.random())
        pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
    ImageDraw.Draw(lay).line(pts, fill=color, width=width, joint="curve")


def whiteboard(j, y):
    """The board the hint pages film: a marker grid with today's numbers circled in red."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 860, 150)
    blue, red = (24, 52, 150), (214, 26, 34)
    def board(lay):
        panel(lay, (40, 860, W - 40, 1478), 18, (196, 200, 206), shadow=.5, drop=14, blur=22)
        panel(lay, (58, 878, W - 58, 1460), 10, (250, 251, 252), shadow=0)
        f = fitted(j.one, "Marker", 76, 900)
        text(lay, 960, j.one, f, blue, x=540)
        d = ImageDraw.Draw(lay)
        d.line((110, 990, W - 110, 990), fill=red, width=6)
    lift(im, board, "still")
    j.body(im, 1010, 1380, handwritten, "Marker", blue, gap=26, room=820, shadow=0, biggest=150, colors=[blue])
    def loops(lay):
        rows = lotto.grid(j.picks) if j.picks else []
        if not rows:
            return
        _marker_circle(lay, (170, 1020, W - 170, 1375), red, 8, 4)
    lift(im, loops, "head")
    plate(im, j, 1395, blue, WHITE, name="Montserrat", size=34, shadow=.2)
    return im


def sticky(j, y):
    """Yellow sticky notes slapped on the screen, one per game."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 860, 170)
    f = fitted(j.one, "Anton", 96, 960)
    lift(im, lambda lay: text(lay, 935, j.one, f, WHITE, line=10, lc=(0, 0, 0), drop=7, dc=(0, 0, 0)))
    colors = [(255, 226, 64), (255, 160, 190), (140, 230, 255), (170, 240, 140)]
    groups = j.picks or []
    n = max(1, len(groups))
    w = min(470, (W - 80 - 30 * (n - 1)) // n)
    for k, g in enumerate(groups[:4]):
        note = Image.new("RGBA", (w + 60, 470), (0, 0, 0, 0))
        nl = Image.new("RGBA", (w, 400))
        stamp(nl, rr(w, 400, 10), (0, 0), colors[k % 4])
        stamp(nl, Image.new("L", (w, 46), 255), (0, 0), shade(colors[k % 4], -.12))
        game = g.get("game", "")
        text(nl, 34, game, font("Montserrat", 30), (60, 40, 0), x=w / 2)
        fmt = (lambda x: str(x)) if game in ("3D", "4D") else (lambda x: "%02d" % int(x))
        g = {**g, "nums": [fmt(x) for x in g.get("nums", [])]}
        nums = " ".join(g["nums"])
        fn = fitted(nums, "Marker", 150, w - 40)
        if fn.size < 70 and len(g.get("nums", [])) > 3:
            half = (len(g["nums"]) + 1) // 2
            a, b = " ".join(map(str, g["nums"][:half])), " ".join(map(str, g["nums"][half:]))
            fn = fitted(max(a, b, key=len), "Marker", 120, w - 40)
            text(nl, 210, a, fn, (20, 20, 30), x=w / 2); text(nl, 210 + fn.size + 10, b, fn, (20, 20, 30), x=w / 2)
        else:
            text(nl, 270, nums, fn, (20, 20, 30), x=w / 2)
        soft(note, nl.getchannel("A"), (30, 50), (0, 0, 0), 18, .45)
        note.alpha_composite(nl, (30, 30))
        note = note.rotate((-4, 3, -2, 4)[k % 4], Image.BICUBIC, expand=True)
        x = 540 - (n * w + 30 * (n - 1)) / 2 + k * (w + 30) - (note.width - w) / 2
        place(im, note, x, 990)
    plate(im, j, 1415, (0, 0, 0), WHITE, size=36, shadow=0)
    return im


def calendar(j, y):
    """A tear-off calendar page for the draw day: the date is the hook."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 880, 180)
    red = (210, 30, 40)
    when = j.draw or ""
    day = ""
    for part in j.bar.split("  •  "):
        bits = part.split()
        if len(bits) == 3 and bits[1].rstrip(",").isdigit():
            day = (bits[0][:3], bits[1].rstrip(","))
    def page(lay):
        panel(lay, (60, 852, 420, 1212), 26, WHITE, shadow=.5, drop=14, blur=22)
        stamp(lay, rr(360, 112, 26), (60, 852), red)
        stamp(lay, Image.new("L", (360, 40), 255), (60, 924), red)
        for k in range(4):
            stamp(lay, _disc(20), (110 + k * 78, 864), (255, 255, 255))
        if day:
            text(lay, 944, day[0].upper(), font("Montserrat", 58), WHITE, x=240)
            text(lay, 1137, day[1], font("Anton", 190), (20, 20, 26), x=240)
        text(lay, 1190, when, fitted(when, "Montserrat", 34, 320), red, x=240)
        f = fitted(j.a or j.one, "Anton", 92, 580)
        text(lay, 990, j.a or j.one, f, WHITE, x=750, line=8, lc=(0, 0, 0))
        if j.b:
            f2 = fitted(j.b, "Anton", 92, 580)
            text(lay, 990 + f.size + 10, j.b, f2, (255, 222, 0), x=750, line=8, lc=(0, 0, 0))
    lift(im, page, "still")
    j.body(im, 1225, 1460, outlined, "Anton", WHITE, gap=18, room=980, shadow=0, biggest=150, apart=40, textkw=dict(line=8))
    return im


def sms(j, y):
    """A text message on a lock screen, from Boss James."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 170)
    def card(lay):
        panel(lay, (50, 880, W - 50, 1470), 48, (245, 245, 248), shadow=.45, drop=14, blur=24, alpha=.96)
        stamp(lay, rr(72, 72, 18), (90, 915), (52, 199, 89))
        text(lay, 965, "✉", font("Montserrat", 40), WHITE, x=126) if False else None
        ImageDraw.Draw(lay).rounded_rectangle((104, 935, 148, 967), 6, outline=WHITE, width=5)
        ImageDraw.Draw(lay).line((104, 937, 126, 954, 148, 937), fill=WHITE, width=5)
        text(lay, 950, "MESSAGES", font("Montserrat", 30), (110, 110, 118), x=186, anchor="l")
        text(lay, 950, "now", font("Montserrat", 30), (110, 110, 118), x=W - 100, anchor="r")
        text(lay, 1030, "Boss James", font("Montserrat", 50), (20, 20, 24), x=100, anchor="l")
        f = fitted(j.one.title(), "Montserrat", 44, 860)
        text(lay, 1095, j.one.title(), f, (60, 60, 68), x=100, anchor="l")
    lift(im, card, "slide", frm=-900)
    j.body(im, 1125, 1390, tile, "Anton", (20, 20, 24), gap=14, room=880, shadow=.25, biggest=140)
    plate(im, j, 1400, (52, 199, 89), WHITE, size=34, shadow=0)
    return im


def redtype(s, c, t):
    """Heavy red number with a white edge, the editorial look."""
    im = Image.new("RGBA", (s, s))
    f = fitted(t, "Anton", int(s * .98), s * .96)
    b = f.getbbox(t, anchor="ls")
    text(im, s / 2 - (b[1] + b[3]) / 2, t, f, (228, 30, 38), x=s / 2 - (b[0] + b[2]) / 2 + f.getlength(t) / 2, line=max(4, s // 22), lc=WHITE, drop=max(5, s // 22), dc=(0, 0, 0), da=.35, blur=6)
    return im


def serifnum(s, c, t):
    """Big serif number in the accent color, softly shadowed."""
    im = Image.new("RGBA", (s, s))
    f = fitted(t, "Playfair", int(s * .9), s * .96)
    b = f.getbbox(t, anchor="ls")
    text(im, s / 2 - (b[1] + b[3]) / 2, t, f, (206, 255, 70), x=s / 2 - (b[0] + b[2]) / 2 + f.getlength(t) / 2, drop=max(4, s // 26), dc=(0, 0, 0), da=.55, blur=8)
    return im


def editorial(j, y):
    """CapCut-style typography: a small serif line, one giant word, then the numbers in the same red."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 820, 120)
    red = (228, 30, 38)
    lines = [x for x in (j.a, j.b) if x]
    small, big = (lines[0].lower(), lines[1]) if len(lines) > 1 else ("", lines[0])
    def words(lay):
        if small:
            text(lay, 880, small, fitted(small, "Playfair", 66, 900), red, line=4, lc=WHITE, drop=5, dc=(0, 0, 0), da=.35, blur=6)
        fb = fitted(big, "Anton", 200, 1000)
        text(lay, 880 + (fb.size if small else 120) + 10, big, fb, red, line=7, lc=WHITE, drop=8, dc=(0, 0, 0), da=.4, blur=8)
    lift(im, words)
    j.body(im, 1120, 1390, redtype, "Anton", red, gap=16, room=960, shadow=0, biggest=150, apart=36, textkw=dict(line=6, lc=WHITE))
    plate(im, j, 1405, red, WHITE, size=36, shadow=.25)
    return im


def podcast(j, y):
    """Podcast caption: quiet white words, one line in a lime serif, numbers in the same lime."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 760, 235)
    lime = (206, 255, 70)
    lines = [x for x in (j.a, j.b) if x]
    first, key = (lines[0].title(), lines[1].title()) if len(lines) > 1 else ("", lines[0].title())
    def words(lay):
        if first:
            text(lay, 935, first, fitted(first, "Inter-Bold", 58, 900), WHITE, drop=4, dc=(0, 0, 0), da=.6, blur=6)
        text(lay, 1050, key, fitted(key, "Playfair", 104, 960), lime, drop=5, dc=(0, 0, 0), da=.6, blur=8)
    lift(im, words)
    j.body(im, 1090, 1385, serifnum, "Playfair", lime, gap=26, room=940, shadow=0, biggest=140, apart=50, textkw=dict(drop=4, dc=(0, 0, 0), da=.6, blur=6))
    plate(im, j, 1405, (18, 18, 20), lime, size=34, shadow=.2)
    return im



# ---------- Dec 19, 2026 round 2: more full-screen choices ----------
def ybox(s, c, t):
    """CapCut-style caption box: yellow rounded square, black number."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), (255, 214, 0))
    _num(im, s, t, "Anton", .78, (14, 14, 16))
    return im


def capcut(j, y):
    """The caption boxes everyone uses in CapCut: white boxes, black words, yellow number boxes."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 150)
    def boxes(lay):
        yy = 905
        for k, t in enumerate([x for x in (j.a, j.b) if x]):
            f = fitted(t, "Montserrat", 70, 880)
            w = f.getlength(t) + 60
            fill = WHITE if k == 0 else (255, 214, 0)
            panel(lay, (540 - w / 2, yy, 540 + w / 2, yy + 100), 22, fill, shadow=.35, drop=6, blur=10)
            b = f.getbbox("H", anchor="ls")
            text(lay, yy + 50 - b[1] / 2, t, f, (14, 14, 16))
            yy += 112
    lift(im, boxes)
    j.body(im, 1140, 1400, ybox, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, WHITE, (14, 14, 16), size=36, shadow=.3)
    return im


def lottoballs(j, y):
    """Real-looking lotto balls, like the draw on TV."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 880, 230)
    two(im, j, 960, 1060, "Anton", 112, WHITE, (255, 214, 0), line=10, lc=(0, 0, 0), drop=8, dc=(0, 0, 0))
    j.body(im, 1110, 1390, jewel, gap=16, room=980, shadow=.55, biggest=170, apart=46)
    plate(im, j, 1405, (255, 214, 0), (14, 14, 16), size=36, shadow=.3)
    return im


















# ---------- Dec 19, 2026 round 3: more like CapCut boxes and Lotto balls ----------
def redbox(s, c, t):
    """Red rounded square, white number."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), (222, 20, 36))
    _num(im, s, t, "Anton", .78, WHITE)
    return im


def darkbox(j, y):
    """CapCut boxes, dark version: black boxes, white words, numbers in red boxes."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 150)
    def boxes(lay):
        yy = 905
        for k, t in enumerate([x for x in (j.a, j.b) if x]):
            f = fitted(t, "Montserrat", 70, 880)
            w = f.getlength(t) + 60
            panel(lay, (540 - w / 2, yy, 540 + w / 2, yy + 100), 22, (14, 14, 16), shadow=.35, drop=6, blur=10)
            b = f.getbbox("H", anchor="ls")
            text(lay, yy + 50 - b[1] / 2, t, f, WHITE if k == 0 else (255, 214, 0))
            yy += 112
    lift(im, boxes)
    j.body(im, 1140, 1400, redbox, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, (14, 14, 16), WHITE, size=36, shadow=.3)
    return im


def pastel(s, c, t):
    """Bright pill in the ball's color, white number with a dark edge."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .5), (0, 0), shade(c, .15))
    _num(im, s, t, "Anton", .7, WHITE, max(2, s // 36), shade(c, -.55))
    return im


def colorbox(j, y):
    """CapCut boxes in color: each number its own bright round box."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 150)
    def boxes(lay):
        yy = 905
        cols = [(255, 255, 255), (255, 92, 160)]
        for k, t in enumerate([x for x in (j.a, j.b) if x]):
            f = fitted(t, "Montserrat", 70, 880)
            w = f.getlength(t) + 60
            panel(lay, (540 - w / 2, yy, 540 + w / 2, yy + 100), 50, cols[k], shadow=.35, drop=6, blur=10)
            b = f.getbbox("H", anchor="ls")
            text(lay, yy + 50 - b[1] / 2, t, f, (14, 14, 16) if k == 0 else WHITE)
            yy += 112
    lift(im, boxes)
    j.body(im, 1140, 1400, pastel, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, WHITE, (14, 14, 16), size=36, shadow=.3)
    return im












# ---------- Dec 19, 2026 round 4: more in the CapCut boxes / Lotto balls family ----------
def _capboxes(lay, j, fills, inks, r=22, size=70, top=905):
    """Headline rows as caption boxes; fills and inks per row."""
    yy = top
    for k, t in enumerate([x for x in (j.a, j.b) if x]):
        f = fitted(t, "Montserrat", size, 880)
        w = f.getlength(t) + 60
        panel(lay, (540 - w / 2, yy, 540 + w / 2, yy + 100), r, fills[k % len(fills)], shadow=.35, drop=6, blur=10)
        b = f.getbbox("H", anchor="ls")
        text(lay, yy + 50 - b[1] / 2, t, f, inks[k % len(inks)])
        yy += 112


def wbox(s, c, t):
    """White box, red number, thin black edge."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), (14, 14, 16))
    e = max(3, s // 30)
    stamp(im, rr(s - 2 * e, s - 2 * e, s * .16), (e, e), WHITE)
    _num(im, s, t, "Anton", .78, (214, 18, 32))
    return im




def gboxnum(s, c, t):
    """Gold box, black number."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), ((0, (255, 236, 160)), (.5, (238, 186, 56)), (1, (176, 112, 14))))
    _num(im, s, t, "Anton", .78, (14, 14, 16))
    return im


def blackgold(j, y):
    """Black caption boxes with gold words, numbers in gold boxes."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 170)
    lift(im, lambda lay: _capboxes(lay, j, [(14, 14, 16)], [(246, 200, 80), WHITE]))
    j.body(im, 1140, 1400, gboxnum, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, (14, 14, 16), (246, 200, 80), size=36, shadow=.3)
    return im


def greenbox(s, c, t):
    """Money-green box, white number."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), (18, 150, 70))
    _num(im, s, t, "Anton", .78, WHITE)
    return im


def moneybox(j, y):
    """CapCut boxes in money green and white."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 160)
    lift(im, lambda lay: _capboxes(lay, j, [WHITE, (18, 150, 70)], [(14, 14, 16), WHITE]))
    j.body(im, 1140, 1400, greenbox, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, WHITE, (14, 14, 16), size=36, shadow=.3)
    return im


def whitebox(j, y):
    """CapCut boxes, red title box, numbers in white boxes with red numbers."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 170)
    lift(im, lambda lay: _capboxes(lay, j, [(214, 18, 32), WHITE], [WHITE, (214, 18, 32)]))
    j.body(im, 1140, 1400, wbox, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, (214, 18, 32), WHITE, size=36, shadow=.3)
    return im


def goldball(s, c, t):
    """Shiny gold lotto ball."""
    return jewel(s, (226, 168, 30), t)


def goldballs(j, y):
    """Lotto balls, all gold, black outlined title."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 880, 230)
    two(im, j, 960, 1060, "Anton", 112, WHITE, (255, 214, 0), line=10, lc=(0, 0, 0), drop=8, dc=(0, 0, 0))
    j.body(im, 1110, 1390, goldball, gap=16, room=980, shadow=.55, biggest=170, apart=46)
    plate(im, j, 1405, (14, 14, 16), (246, 200, 80), size=36, shadow=.3)
    return im


def tiltbox(j, y):
    """CapCut boxes tipped a little, like stickers slapped on."""
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 160)
    def boxes(lay):
        yy = 905
        for k, t in enumerate([x for x in (j.a, j.b) if x]):
            f = fitted(t, "Montserrat", 70, 860)
            w = int(f.getlength(t) + 60)
            one = Image.new("RGBA", (w + 60, 160))
            panel(one, (30, 30, 30 + w, 130), 22, WHITE if k == 0 else (255, 214, 0), shadow=.35, drop=6, blur=10)
            b = f.getbbox("H", anchor="ls")
            text(one, 80 - b[1] / 2, t, f, (14, 14, 16), x=30 + w / 2)
            one = one.rotate(3 if k == 0 else -3, Image.BICUBIC, expand=True)
            lay.alpha_composite(one, (int(540 - one.width / 2), int(yy - (one.height - 160) / 2 - 30)))
            yy += 114
    lift(im, boxes)
    j.body(im, 1140, 1400, ybox, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, WHITE, (14, 14, 16), size=36, shadow=.3)
    return im


# ---------- Dec 19, 2026 round 5 ----------


def _boxes_tpl(j, fills, inks, make, plate_fill, plate_ink):
    im = Image.new("RGBA", (W, H))
    shadow_bottom(im, 900, 165)
    lift(im, lambda lay: _capboxes(lay, j, fills, inks))
    j.body(im, 1140, 1400, make, "Anton", WHITE, gap=18, room=960, shadow=.45, biggest=150, apart=40, textkw=dict(line=10))
    plate(im, j, 1415, plate_fill, plate_ink, size=36, shadow=.3)
    return im


def outlinebox(s, c, t):
    """See-through dark box with a thick white edge."""
    im = Image.new("RGBA", (s, s))
    stamp(im, rr(s, s, s * .18), (0, 0), WHITE)
    e = max(4, s // 18)
    stamp(im, rr(s - 2 * e, s - 2 * e, s * .15), (e, e), (14, 14, 16), .72)
    _num(im, s, t, "Anton", .76, WHITE)
    return im


def outlined_boxes(j, y):
    """White caption boxes, numbers in dark boxes with white edges."""
    return _boxes_tpl(j, [WHITE, (255, 214, 0)], [(14, 14, 16)], outlinebox, WHITE, (14, 14, 16))











# id: (name, wide clip?, top of the clip, painter). "sample" and "red" are the two original looks, drawn in lotto.py.
ALL = {"sample": ("Classic", True, 500, None), "red": ("Classic full", False, 0, None),
       "ticket": ("Lucky ticket", True, 510, ticket), "news": ("Big news", True, 510, headline_news), "fiesta": ("Fiesta", True, 540, fiesta), "pasko": ("Pasko", True, 545, pasko),
       "ribbon": ("Ribbon", False, 0, ribbon),
       "mega": ("Mega numbers", True, 430, mega), "alert": ("Red alert", True, 545, alert), "fire": ("On fire", True, 500, fire), "money": ("Gold rain", True, 520, money), "chat": ("Boss chat", True, 520, chat),
       "slot": ("Slot machine", True, 530, slot),
       "viral": ("Viral caption", False, 0, viral), "firefull": ("Fire full", False, 0, lambda j, y: fire(j, y, True)), "moneyfull": ("Gold rain full", False, 0, lambda j, y: money(j, y, True)),
       "chatfull": ("Boss chat full", False, 0, lambda j, y: chat(j, y, True)),
       "bold": ("Bold caption", False, 0, bold), "breaking": ("Breaking news", False, 0, breaking), "notes": ("Phone notes", False, 0, notes), "giant": ("Giant numbers", False, 0, giant),
       "whiteboard": ("Whiteboard", False, 0, whiteboard), "sticky": ("Sticky notes", False, 0, sticky), "calendar": ("Calendar", False, 0, calendar), "sms": ("Text message", False, 0, sms),
       "capcut": ("CapCut boxes", False, 0, capcut), "lottoballs": ("Lotto balls", False, 0, lottoballs),
       "darkbox": ("CapCut dark", False, 0, darkbox), "colorbox": ("CapCut color", False, 0, colorbox),
       "blackgold": ("Black and gold", False, 0, blackgold), "moneybox": ("Money green", False, 0, moneybox),
       "whitebox": ("CapCut red", False, 0, whitebox), "goldballs": ("Gold balls", False, 0, goldballs), "tiltbox": ("Tilted boxes", False, 0, tiltbox),
       "outlinebox": ("Outlined boxes", False, 0, outlined_boxes)}
# Taken out on Dec 19, 2026: hard to read in the newsfeed (thin or dim numbers, small text, busy). Old videos that used them get Classic.
RETIRED = ("luxe", "neon", "galaxy", "scratch", "comic", "jackpot", "board", "retro", "royal", "glass", "neonfull", "ticketfull", "score", "jackpot", "editorial", "podcast")
# Dec 19, 2026: every video is full-screen 9:16 now, so the boxed 16:9 looks are taken out too.
BOXED = tuple(k for k, v in ALL.items() if v[1])
for k in BOXED:
    ALL.pop(k)
RETIRED += BOXED
SEASONAL = {"pasko": 12}  # left out of the automatic rotation in other months


def wide(i):
    return ALL.get(i, ALL["red"])[1]


def clip_top(i):
    return ALL.get(i, ALL["red"])[2]


def edge(i, theme):
    """Color behind the clip while the overlay is laid on top."""
    return lotto.THEMES[lotto.split_theme(theme)[0]]["low"]


def compose(i, bar, picks, hook, theme="blue/rays", say=""):
    """(base picture, moving pieces)."""
    i = i if i in ALL else "red"
    name, w, y, paint_ = ALL[i]
    if (w or i == "viral") and "/" not in hook and len(hook) > 20 and " " in hook.strip():  # one long line would end up tiny, so it becomes two even rows
        ws = hook.split()
        n = min(range(1, len(ws)), key=lambda n: abs(len(" ".join(ws[:n])) - len(" ".join(ws[n:]))))
        hook = " ".join(ws[:n]) + " / " + " ".join(ws[n:])
    _stage.items = []
    try:
        if paint_:
            im = paint_(Job(bar if isinstance(bar, str) else lotto.info(bar, picks), picks, hook, theme, say), y)
            if w:
                window(im, y)
        else:
            im = (lotto.frame if w else lotto.red)(None, bar, picks, hook, theme, say)
        return im, _stage.items
    finally:
        _stage.items = None


def render(i, path, bar, picks, hook, theme="blue/rays", say=""):
    """Still version, everything in its resting place."""
    im, items = compose(i, bar, picks, hook, theme, say)
    for it in items:
        if not it.get("off"):
            lay, x, y = it["im"], it["x"], it["y"]
            if -lay.width < x < W and -lay.height < y < H:
                im.alpha_composite(lay.crop((max(0, -x), max(0, -y), *lay.size)), (max(0, x), max(0, y)))
    im.save(path, compress_level=1)


_first = ("bold", "breaking", "giant", "notes", "viral", "firefull", "moneyfull", "chatfull", "ribbon", "mega", "fire", "money", "chat")  # the newsfeed-safe ones lead the gallery
ALL = {k: ALL[k] for k in (*(k for k in _first if k in ALL), *(k for k in ALL if k not in _first))}
