"""Random lotto hints matched to the PCSO draw they are for, the spoken script, and the on-screen numbers."""
import os, random, subprocess
from datetime import datetime, timedelta
from PIL import Image, ImageDraw, ImageFilter, ImageFont

R = random.SystemRandom()
FONT = os.path.join(os.path.dirname(__file__), "static", "Inter-Bold.otf")
DRAWS = ((14, 0), (17, 0), (21, 0))
# weekday 0 = Monday. Schedule checked 16 Dec 2026.
NIGHT = {"6/42": (42, (1, 3, 5)), "6/45": (45, (0, 2, 4)), "6/49": (49, (1, 3, 6)), "6/55": (55, (0, 2, 5)), "6/58": (58, (1, 4, 6))}
DISCLAIMER = "Random na hint. Pang-libangan lang, walang garantiya. 18+"
MONTHS = "Enero Pebrero Marso Abril Mayo Hunyo Hulyo Agosto Setyembre Oktubre Nobyembre Disyembre".split()
HOURS = {14: "alas dos ng hapon", 17: "alas singko ng hapon", 21: "alas nuwebe ng gabi"}
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}
TL = "sero isa dalawa tatlo apat lima anim pito walo siyam sampu".split()
TL_TENS = {2: "dalawampu", 3: "tatlumpu", 4: "apatnapu", 5: "limampu"}


ES = "sero uno dos tres kuwatro singko sais siyete otso nuwebe diyes onse dose trese katorse kinse disisais disisiyete disiotso disinuwebe".split()
ES_TENS = {2: "baynte", 3: "trenta", 4: "kuwarenta", 5: "singkuwenta"}


def say_number(n, style):
    if style == "spanish":
        if n < 20:
            return ES[n]
        t, o = divmod(n, 10)
        return ES_TENS[t] + (f" y {ES[o]}" if o else "")
    if style == "tagalog":
        if n <= 10:
            return TL[n]
        if n < 20:
            o = n - 10
            return {1: "labing-isa", 2: "labindalawa", 3: "labintatlo", 4: "labing-apat", 5: "labinlima", 6: "labing-anim", 7: "labimpito", 8: "labingwalo", 9: "labinsiyam"}[o]
        t, o = divmod(n, 10)
        return TL_TENS[t] + (f"'t {TL[o]}" if o else "")
    if n < 20:
        return ONES[n]
    t, o = divmod(n, 10)
    return TENS[t] + (" " + ONES[o] if o else "")


def next_draw(ts, tz):
    """First draw at least 30 minutes after the posting time."""
    d = datetime.fromtimestamp(ts, tz)
    for add in (0, 1):
        for h, m in DRAWS:
            t = (d + timedelta(days=add)).replace(hour=h, minute=m, second=0, microsecond=0)
            if t >= d + timedelta(minutes=30):
                return t


def pick(draw, layout="red"):
    """Every draw (2 PM, 5 PM, 9 PM): one 3D and one 2D. He only does 3D and 2D, never the six-number games."""
    return [{"game": "3D", "nums": [R.randrange(10) for _ in range(3)]}, {"game": "2D", "nums": [R.randint(1, 31) for _ in range(2)]}]


def spoken_game(g):
    return {"3D": "three D", "2D": "two D"}.get(g) or "six " + say_number(int(g.split("/")[1]), "english")


TALK = {
    "bisaya": dict(
        hours={14: "alas dos sa hapon", 17: "alas singko sa hapon", 21: "alas nuwebe sa gabii"}, also="Ug",
        open=("Oy boss, naa na ang guide!", "Maayong adlaw, mga boss!", "Andam na mo, mga boss?", "Guide hearing ta karon, boss!"),
        close=("Kita-kits sunod, boss!", "Good luck, mga boss!", "Tan-awa sa ubos, boss!")),
    "tagalog": dict(
        hours=HOURS, also="At",
        open=("Boss, eto na ang guide!", "Magandang araw, mga boss!", "Handa na ba kayo, mga boss?", "Hint of the day, boss!"),
        close=("Good luck, mga boss!", "Tingnan sa ibaba, boss!", "Kita-kits ulit, boss!"))}


def script(draw, picks, style, lang="bisaya"):
    t, out, prev = TALK[lang], [], None
    for p in picks:
        nums = ", ".join(say_number(n, style) for n in p["nums"])
        out.append(nums if p["game"] == prev else f"{spoken_game(p['game'])}: {nums}")
        prev = p["game"]
    if len(picks) > 1:  # several games: no room in ten seconds for the draw time, which is on screen anyway
        return f"{R.choice(t['open'])} " + ". ".join(out) + f". {R.choice(t['close'])}"
    return f"{R.choice(t['open'])} Para sa {t['hours'][draw.hour]}, " + f". {t['also']} ".join(out) + f". {R.choice(t['close'])}"


def label(draw):
    return f"{MONTHS[draw.month - 1]} {draw.day}, {draw.year}, {draw.strftime('%I:%M %p').lstrip('0')} draw"


def show(p):
    return "-".join(str(n) if p["game"] == "3D" else f"{n:02d}" for n in p["nums"])


def caption(draw, picks):
    lines = [f"{p['game']}: {show(p)}" for p in picks]
    return f"Hint para sa {label(draw)}\n" + "\n".join(lines) + f"\n\n{DISCLAIMER}\n#LottoHint #PCSO"


def short(draw):
    return f"{draw.strftime('%b')} {draw.day}, {draw.year}  •  {draw.strftime('%I%p').lstrip('0')} draw"


_S = os.path.join(os.path.dirname(__file__), "static")
VIDEO_Y = 500  # top of the wide clip in the colored-page layout
B_, R_, Y_, G_, W_ = (0, 62, 196), (226, 0, 24), (255, 220, 0), (0, 138, 62), (255, 255, 255)
O_, P_, N_ = (255, 112, 0), (112, 24, 168), (0, 34, 112)
# Each look uses several lotto colors: top half, bottom half, stripe between, two headline colors, date strip
THEMES = {"blue": dict(top=B_, low=R_, line=Y_, one=Y_, two=W_, bar=Y_, bar_ink=(0, 38, 130)),
          "red": dict(top=R_, low=B_, line=Y_, one=Y_, two=W_, bar=Y_, bar_ink=(160, 0, 14)),
          "yellow": dict(top=Y_, low=G_, line=R_, one=R_, two=(0, 44, 150), bar=R_, bar_ink=W_),
          "green": dict(top=G_, low=Y_, line=R_, one=Y_, two=W_, bar=Y_, bar_ink=(0, 84, 36)),
          "purple": dict(top=P_, low=O_, line=Y_, one=Y_, two=W_, bar=Y_, bar_ink=(84, 10, 130)),
          "orange": dict(top=O_, low=B_, line=Y_, one=Y_, two=W_, bar=Y_, bar_ink=(160, 50, 0)),
          "gold": dict(top=Y_, low=R_, line=B_, one=R_, two=(0, 44, 150), bar=B_, bar_ink=W_),
          "navy": dict(top=N_, low=G_, line=R_, one=Y_, two=W_, bar=R_, bar_ink=W_),
          "pasko": dict(top=R_, low=G_, line=Y_, one=Y_, two=W_, bar=Y_, bar_ink=(160, 0, 14)),
          "sunset": dict(top=B_, low=P_, line=O_, one=Y_, two=W_, bar=O_, bar_ink=W_)}
PATTERNS = ("rays", "dots", "stripes", "confetti", "rings")


def split_theme(theme):
    """Stored as color/pattern, e.g. blue/rays."""
    c, _, p = theme.partition("/")
    return (c if c in THEMES else "blue"), (p if p in PATTERNS else "rays")
BALLS = {"red": (226, 16, 30), "blue": (0, 92, 224), "green": (0, 150, 64), "orange": (255, 122, 0), "purple": (126, 40, 180), "yellow": (255, 206, 0)}


def head(n):
    return ImageFont.truetype(os.path.join(_S, "Headline.ttf"), n)


def black(n):
    """Heaviest sans, for every number."""
    f = ImageFont.truetype(os.path.join(_S, "Montserrat.ttf"), n)
    f.set_variation_by_axes([900])
    return f


def fit(text, make, size, room):
    while size > 24 and make(size).getlength(text) > room:
        size -= 2
    return make(size)


def ball(size, color, text):
    """Glossy lotto ball: colored rim, white face, black number."""
    k = 3
    n = size * k
    disc = Image.new("L", (n, n), 0)
    ImageDraw.Draw(disc).ellipse((0, 0, n - 1, n - 1), fill=255)
    im = Image.new("RGBA", (n, n), (*[int(c * .62) for c in color], 255))
    lit = Image.new("L", (n, n), 0)
    ImageDraw.Draw(lit).ellipse((-n * .06, -n * .12, n * .92, n * .86), fill=255)
    im.paste(Image.new("RGBA", (n, n), (*color, 255)), (0, 0), lit.filter(ImageFilter.GaussianBlur(n * .05)))
    d = ImageDraw.Draw(im)
    m = n * .135
    d.ellipse((m, m, n - m, n - m), fill="white")
    shine = Image.new("RGBA", (n, n), (255, 255, 255, 0))
    ImageDraw.Draw(shine).ellipse((n * .2, n * .025, n * .62, n * .12), fill=(255, 255, 255, 190))
    im.alpha_composite(shine.filter(ImageFilter.GaussianBlur(n * .012)))
    f = fit(text, black, int(n * .56), n * .66)
    d.text((n / 2, n / 2), text, font=f, fill=(12, 12, 14), anchor="mm")
    # anchor "mm" centers the line box; recenter on the digits themselves
    x0, y0, x1, y1 = d.textbbox((n / 2, n / 2), text, font=f, anchor="mm")
    d.ellipse((m, m, n - m, n - m), fill="white")
    d.text((n - (x0 + x1) / 2, n - (y0 + y1) / 2), text, font=f, fill=(12, 12, 14), anchor="mm")
    im.putalpha(disc)
    return im.resize((size, size), Image.LANCZOS)


def backdrop(w, h, color, cy, kind, seed=0):
    """Flat color with a quiet pattern in lighter shades of itself."""
    import math
    im = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(im)
    tint = lambda a: tuple(int(c + (255 - c) * a) for c in color)
    if kind == "rays":
        for k in range(0, 36, 2):
            p = [(w / 2 + 2600 * math.cos(math.radians(x)), cy + 2600 * math.sin(math.radians(x))) for x in (k * 10, k * 10 + 10)]
            d.polygon([(w / 2, cy), *p], fill=tint(.13))
    elif kind == "dots":
        # Halftone: dots grow away from the clip.
        for j, y in enumerate(range(-20, h + 40, 46)):
            r = 5 + 13 * min(1, abs(y - cy) / max(1, h))
            for x in range(-20 + (j % 2) * 23, w + 40, 46):
                d.ellipse((x - r, y - r, x + r, y + r), fill=tint(.17))
    elif kind == "stripes":
        for x in range(-h, w + h, 132):
            d.polygon([(x, 0), (x + 66, 0), (x + 66 - h, h), (x - h, h)], fill=tint(.12))
    elif kind == "rings":
        for r in range(1500, 60, -90):
            d.ellipse((w / 2 - r, cy - r, w / 2 + r, cy + r), fill=tint(.14) if (r // 90) % 2 else color)
    else:
        q = random.Random(seed + w + h)
        for _ in range(int(w * h / 9000)):
            x, y, r = q.randrange(w), q.randrange(h), q.randint(6, 15)
            f = q.choice((tint(.2), tint(.32), tint(.14)))
            if q.random() < .5:
                d.ellipse((x - r, y - r, x + r, y + r), fill=f)
            else:
                t = q.random() * 3.14
                c, n = math.cos(t) * r * 1.4, math.sin(t) * r * 1.4
                d.polygon([(x + c, y + n), (x - n * .45, y + c * .45), (x - c, y - n), (x + n * .45, y - c * .45)], fill=f)
    return im


def done(im, path):
    if path:
        im.save(path)
    return im


class Page:
    def __init__(self, theme, clear=False):
        name, self.pattern = split_theme(theme)
        self.t = THEMES[name]
        self.im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        mid = VIDEO_Y + 304
        if not clear:
            self.im.paste(backdrop(1080, mid, self.t["top"], mid, self.pattern), (0, 0))
            self.im.paste(backdrop(1080, 1920 - mid, self.t["low"], 0, self.pattern), (0, mid))
            d = ImageDraw.Draw(self.im)
            d.rectangle((0, VIDEO_Y - 14, 1080, VIDEO_Y + 608 + 13), fill=self.t["line"])
        self.colors = [c for c in BALLS.values() if sum(abs(x - y) for x, y in zip(c, self.t["low"])) > 90]

    def text(self, y, t, font, fill):
        dark = sum(fill) > 420  # light letters get a dark edge, dark letters stay clean
        d = ImageDraw.Draw(self.im)
        if dark:
            d.text((540, y + 5), t, font=font, fill=(0, 0, 0, 255), anchor="ms", stroke_width=5, stroke_fill=(10, 10, 24))
        d.text((540, y), t, font=font, fill=fill, anchor="ms", stroke_width=1, stroke_fill=fill)

    def bar(self, y, t, size=46):
        """Draw date on a solid strip."""
        f = fit(t, black, size, 860)
        w, h = f.getlength(t), size * 1.62
        d = ImageDraw.Draw(self.im)
        d.rounded_rectangle((540 - w / 2 - 34, y, 540 + w / 2 + 34, y + h), 16, fill=self.t["bar"])
        d.text((540, y + h / 2), t, font=f, fill=self.t["bar_ink"], anchor="mm")

    def balls(self, y, groups, size, gap=14, apart=46, start=0):
        """One centered row. groups: [[text, ...], ...]"""
        n = sum(map(len, groups))
        total = n * size + (n - len(groups)) * gap + (len(groups) - 1) * apart
        x = 540 - total / 2
        for k, g in enumerate(groups):
            for t in g:
                c = self.colors[start % len(self.colors)]
                sh = Image.new("RGBA", (size + 60, size + 60), (0, 0, 0, 0))
                ImageDraw.Draw(sh).ellipse((30, 38, 30 + size, 38 + size), fill=(0, 0, 0, 120))
                sh = sh.filter(ImageFilter.GaussianBlur(9))
                sh.alpha_composite(ball(size, c, t), (30, 30))
                designs.place(self.im, sh, int(x) - 30, int(y) - 30)
                x += size + gap
                start += 1
            x += apart - gap
        return start


def items(p):
    return [f"{n:02d}" for n in p["nums"]] if p["game"] != "3D" else [str(n) for n in p["nums"]]


def info(draw, picks):
    if isinstance(draw, str):  # ready-made strip from a pasted script
        return draw
    g = list(dict.fromkeys(p["game"] for p in picks))
    return f"{'LOTTO ' + g[0] if len(g) == 1 and '/' in g[0] else ' + '.join(g)}  •  {short(draw).upper()}"


def grid(picks):
    """Rows for any mix of numbers. Each row is a list of groups."""
    g = [items(p) for p in picks]
    if len(g) == 1:
        n = g[0]
        return [[[t] for t in n]] if len(n) <= 3 else [[[t] for t in n[:(len(n) + 1) // 2]], [[t] for t in n[(len(n) + 1) // 2:]]]
    if len(g) > 2 and max(map(len, g)) <= 3:
        return [g[k:k + 2] for k in range(0, len(g), 2)]
    return [[x] for x in g]


def fill(pg, picks, top, bottom):
    rows, k = grid(picks), 0
    gap = 16
    size = int(min(200, (bottom - top - gap * (len(rows) - 1)) / len(rows), min((980 - 12 * (sum(map(len, r)) - len(r)) - 46 * (len(r) - 1)) / sum(map(len, r)) for r in rows)))
    y = top + (bottom - top - len(rows) * size - (len(rows) - 1) * gap) // 2
    for r in rows:
        pg.balls(y, r, size, gap=12, apart=26 if max(map(len, r)) == 1 else 46, start=k)
        k += sum(map(len, r))
        y += size + gap


def words(pg, text, top, bottom):
    """Big wrapped text where the numbers would be."""
    size = 124
    while size > 40:
        f, out = head(size), [""]
        for w in text.upper().split():
            if out[-1] and f.getlength(out[-1] + " " + w) > 940:
                out.append(w)
            else:
                out[-1] = (out[-1] + " " + w).strip()
        if len(out) * size * 1.08 <= bottom - top and max(f.getlength(x) for x in out) <= 960:
            break
        size -= 6
    y = top + (bottom - top - len(out) * size * 1.08) / 2 + size * .86
    for k, x in enumerate(out):
        pg.text(int(y + k * size * 1.08), x, f, W_ if sum(pg.t["low"]) < 420 else (0, 44, 150))


def frame(path, draw, picks, hook, theme="blue", say=""):
    """Multi-color lotto page: headline, wide clip, then two big rows of balls."""
    pg = Page(theme)
    a, _, b = [x.strip() for x in hook.partition("/")]
    if b:
        pg.text(236, a.upper(), fit(a.upper(), head, 118, 940), pg.t["one"])
        pg.text(362, b.upper(), fit(b.upper(), head, 124, 960), pg.t["two"])
    else:
        pg.text(320, a.upper(), fit(a.upper(), head, 140, 960), pg.t["two"])
    if info(draw, picks):
        pg.bar(392, info(draw, picks))
    if isinstance(draw, str):
        if picks:
            fill(pg, picks, 1150, 1550)
        elif say:
            words(pg, say, 1150, 1550)
    elif len(picks) > 2 or sum(len(p["nums"]) > 3 for p in picks) and len(picks) > 1:
        fill(pg, picks, 1150, 1550)
    elif len(picks) == 1:
        n = items(picks[0])
        rows = [n[:3], n[3:]]
        for k, r in enumerate(rows):
            pg.balls(1150 + k * 204, [[t] for t in r], 190, apart=26, start=k * 3)
    else:
        for k, p in enumerate(picks):
            pg.balls(1150 + k * 204, [items(p)], 190, gap=26, start=k * 3)
            if len({q["game"] for q in picks}) > 1:
                ImageDraw.Draw(pg.im).text((56, 1150 + k * 204 + 95), p["game"], font=black(64), fill="white", anchor="lm", stroke_width=5, stroke_fill=(10, 10, 24))
    pg.im.paste((0, 0, 0, 0), (0, VIDEO_Y, 1080, VIDEO_Y + 608))
    return done(pg.im, path)


def red(path, draw, picks, tag, theme="red", say=""):
    """Full-screen clip with a solid color fade at the bottom."""
    g = Image.new("L", (1, 1920), 0)
    for y in range(860, 1920):  # starts below his chin: the face is never covered
        t = min(1, (y - 860) / 200)
        g.putpixel((0, y), int(250 * t * t * (3 - 2 * t)))
    pg = Page(theme, clear=True)
    pg.im = backdrop(1080, 1920, pg.t["low"], 1180, pg.pattern).convert("RGBA")
    pg.im.putalpha(g.resize((1080, 1920)))
    d = ImageDraw.Draw(pg.im)
    d.rectangle((0, 1556, 1080, 1920), fill=pg.t["top"])
    d.rectangle((0, 1544, 1080, 1568), fill=pg.t["line"])
    tag = tag.replace(" / ", " ")
    if tag:
        light = sum(pg.t["low"]) < 420
        pg.text(1046, tag.upper(), fit(tag.upper(), head, 112, 960), Y_ if light else R_)
    if isinstance(draw, str):
        y = 1428
        if picks:
            fill(pg, picks, 1084, 1410)
        elif say:
            words(pg, say, 1084, 1410)
    elif sum(len(p["nums"]) for p in picks) > 12 or len(picks) > 1 and max(len(p["nums"]) for p in picks) > 3:
        fill(pg, picks, 1084, 1410)
        y = 1428
    elif len(picks) == 4:
        for k in (0, 1):
            pg.balls(1080 + k * 166, [items(p) for p in picks[k * 2:k * 2 + 2]], 152, gap=8, apart=52, start=k * 6)
        y = 1424
    else:
        n = [t for p in picks for t in items(p)]
        pg.balls(1102, [[t] for t in n], min(160, (1010 - 10 * (len(n) - 1)) // len(n)), apart=10)
        y = 1296
    if pg.t["bar"] == pg.t["low"]:
        pg.t = {**pg.t, "bar": pg.t["line"], "bar_ink": W_}
    t = info(draw, picks) + ("  •  TR" if not isinstance(draw, str) and picks[0]["game"] == "3D" else "")
    if t:
        pg.bar(y, t)
    return done(pg.im, path)


def probe(path):
    """(width, height, seconds)."""
    import json
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                                   "-of", "json", path], capture_output=True, text=True, timeout=60, check=True).stdout)
    s = j["streams"][0]
    return s["width"], s["height"], float(j["format"]["duration"])


def quiet_edges(src):
    """Seconds of silence at the start and end, so trimming never cuts a word."""
    import re
    _, _, dur = probe(src)
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-vn", "-af", "silencedetect=n=-34dB:d=0.2", "-f", "null", "-"], capture_output=True, text=True, timeout=120).stderr
    spans, start = [], None
    for k, v in re.findall(r"silence_(start|end): (-?[\d.]+)", e):
        if k == "start":
            start = max(0, float(v))
        elif start is not None:
            spans.append((start, float(v)))
            start = None
    if start is not None:
        spans.append((start, dur))
    head = next((b for a, b in spans if a < .05), 0)
    tail = next((dur - a for a, b in spans if b > dur - .08 and a > .05), 0)
    return max(0, head - .15), max(0, tail - .3), dur


def pauses(src, shortest=.3):
    """[(start, end)] where nobody is talking, even with waves or traffic underneath. Measured against this clip's own background level."""
    import array, math
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vn", "-af", "highpass=f=180,lowpass=f=3600", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, timeout=120).stdout
    pcm = array.array("h", raw[:len(raw) // 2 * 2])
    step = 160  # 20 ms
    lv = [10 * math.log10(sum(x * x for x in pcm[k:k + step]) / step + 1) for k in range(0, len(pcm) - step, step)]
    if len(lv) < 50:
        return []
    lv = [sum(lv[max(0, k - 2):k + 3]) / len(lv[max(0, k - 2):k + 3]) for k in range(len(lv))]
    rank = sorted(lv)
    floor, top = rank[len(rank) // 12], rank[int(len(rank) * .92)]
    if top - floor < 9:  # an even level: music, or someone talking without a break
        return []
    line = floor + (top - floor) * .42
    out, start = [], None
    for k, v in enumerate([*lv, 1e9]):
        if v < line and start is None:
            start = k
        elif v >= line and start is not None:
            if (k - start) * .02 >= shortest:
                out.append((start * .02, min(k, len(lv)) * .02))
            start = None
    return blips(out, len(lv) * .02)


def blips(gaps, dur, short=.6, wide=.5):
    """A sound shorter than `short` with long quiet on both sides is a stray noise or a mumble, not a word: it goes with the quiet."""
    out = []
    for a, b in gaps:
        if out and a - out[-1][1] < short and out[-1][1] - out[-1][0] >= wide and b - a >= wide:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    if out and dur - out[-1][1] < short and out[-1][1] - out[-1][0] >= wide:
        out[-1] = (out[-1][0], dur)
    return out


def tighten(src, keep=(), least=5.0):
    """Parts of the clip to play, with the dead air taken out. A little breath stays around every word.
    keep: numbers of the pauses the editor wants to leave alone."""
    dur = probe(src)[2]
    cut = []
    for k, (a, b) in enumerate(pauses(src)):
        first, last = a < .06, b > dur - .12
        a2, b2 = (0 if first else a + .1), (dur if last else b - .09)
        if last:
            a2 = a + .35  # let the last word and the smile land
        if k not in keep and b2 - a2 > .12:
            cut.append([a2, b2])
    gone = sum(b - a for a, b in cut)
    if cut and dur - gone < least and cut[-1][1] >= dur - .01:  # too short to read the numbers: first let the end run on, unbroken
        back = min(least - (dur - gone), cut[-1][1] - cut[-1][0])
        cut[-1][0] += back
        cut = [c for c in cut if c[1] - c[0] > .12]
        gone = sum(b - a for a, b in cut)
    if cut and dur - gone < least:  # still too short: give some back, evenly
        f = max(0, dur - least) / gone
        cut = [[a, a + (b - a) * f] if a > 0 else [a, b * f] for a, b in cut]
    parts, t = [], 0
    for a, b in cut:
        if a - t > .05:
            parts.append((t, a))
        t = b
    if dur - t > .05:
        parts.append((t, dur))
    return parts or [(0, dur)]


# The voice made clear and present like a good phone mic: rumble and boxiness out, presence and air up, even level, soft s-sounds.
CRISP = ("aresample=48000,highpass=f=90,lowpass=f=17000,equalizer=f=250:t=q:w=1.3:g=-3.5,equalizer=f=500:t=q:w=1.5:g=-1.5,"
         "equalizer=f=3500:t=q:w=1.2:g=4,equalizer=f=10000:t=h:w=4000:g=3.5,"
         "acompressor=threshold=-20dB:ratio=3:attack=6:release=80:makeup=3,deesser=i=0.35,alimiter=limit=0.95")


# Phones (iPhone, Android, the Facebook app) refuse H.264 above level 5.2; x264 picked 6.2 for these, so the videos would not play.
PLAYABLE = ["-pix_fmt", "yuv420p", "-profile:v", "high", "-level:v", "4.2", "-maxrate", "14M", "-bufsize", "28M", "-tag:v", "avc1"]


def playable(path):
    """Re-encodes a finished video that phones cannot play (H.264 level above 5.2). True when it changed it."""
    try:
        lv = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=level", "-of", "csv=p=0", path],
                            capture_output=True, text=True, timeout=30).stdout.strip()
        if not lv.isdigit() or int(lv) <= 52:
            return False
        tmp = path + ".fix.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-map", "0", "-c:v", "libx264", "-preset", "medium", "-crf", "18", *PLAYABLE,
                        "-c:a", "copy", "-movflags", "+faststart", tmp], check=True, timeout=600)
        os.replace(tmp, path)
        return True
    except (subprocess.SubprocessError, OSError):
        return False


def run(cmd, total, on=None):
    """ffmpeg, reporting how much of the video is written."""
    import tempfile, threading
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True)
        guard = threading.Timer(900, p.kill)
        guard.start()
        try:
            for x in p.stdout:
                if on and x.startswith("out_time_us=") and x[12:].strip().isdigit():
                    on(int(x[12:]) / 1e6 / max(total, .1))
        finally:
            guard.cancel()
        if p.wait():
            err.seek(0)
            raise subprocess.CalledProcessError(p.returncode, "ffmpeg", stderr=err.read()[-2000:])


def has_audio(src):
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", src], capture_output=True, text=True).stdout.strip())


def burn(src, out, draw, picks, hook="", layout="red", edit=None, theme="red", say="", small=False, on=None, music=None):
    """Final edit. `edit` comes from the AI editor and only touches trim, zoom and color; numbers are always drawn here."""
    e = {"trim_start": 0, "trim_end": 0, "zoom": 0, "brightness": 0, "contrast": 1, "saturation": 1, **(edit or {})}
    w, h, dur = probe(src)
    parts_in = e.get("parts") or [(e["trim_start"], dur - e["trim_end"])]
    total = sum(b - a for a, b in parts_in)
    sound = has_audio(src)
    png = out + ".png"
    boxed, y0 = designs.wide(layout), designs.clip_top(layout)
    W, H = (1080, 608) if boxed else (1080, 1920)
    base, parts = designs.compose(layout, draw, picks, hook, theme, say)
    base.save(png, compress_level=1)
    files, seen = [png], {}
    for k, it in enumerate(parts):
        files.append(f"{png}{k}.png")
        it["im"].save(files[-1], compress_level=1)
    fc, n = "", len(parts_in)
    fx, fy = e.get("face_x", .5), e.get("face_y", .33 if h > w else .4)  # where his face is, from the AI editor when it looked
    for k, (a, b) in enumerate(parts_in):
        fc += f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS"
        if k % 2:  # every other piece sits a touch closer, so a cut reads as a new angle and not as a jump
            fc += ",crop=trunc(iw/1.06/2)*2:trunc(ih/1.06/2)*2:(iw-ow)/2:(ih-oh)*0.3,scale=%d:%d:flags=lanczos" % (w, h)
        fc += f",setsar=1[v{k}];"
        if sound:
            fc += f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.015,afade=t=out:st={max(0, b - a - .015):.3f}:d=0.015[a{k}];"
    fc += "".join(f"[v{k}]" + (f"[a{k}]" if sound else "") for k in range(n)) + f"concat=n={n}:v=1:a={int(sound)}[cut]" + ("[snd];" if sound else ";")
    fc += (f"[cut]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H}:'clip(iw*{fx:.3f}-ow/2,0,iw-ow)':'clip(ih*{fy:.3f}-oh*0.48,0,ih-oh)',"
          f"eq=brightness={e['brightness']:.3f}:contrast={e['contrast']:.3f}:saturation={e['saturation']:.3f}")
    # a quick punch-in on the first frames, then the editor's slow push
    fc += f",scale=w='2*trunc({W}*(1+0.06*exp(-7*t)+{e['zoom']:.3f}*t/{total:.3f})/2)':h=-2:eval=frame:flags=lanczos,crop={W}:{H}"
    if not small:  # Flow gives 720p: bring back the edges a 1.5x enlargement softens, gently
        fc += ",unsharp=5:5:0.55:5:5:0"
    if boxed:
        fc += ",pad=1080:1920:0:%d:0x%02x%02x%02x" % (y0, *designs.edge(layout, theme))
    fc += "[b];[b][1:v]overlay=0:0[o0]"
    for k, it in enumerate(parts):
        n = seen[it["kind"]] = seen.get(it["kind"], -1) + 1
        x, y, when = designs.motion(it, n)
        fc += f";[o{k}][{k + 2}:v]overlay=x='{x}':y='{y}'" + (f":enable='{when}'" if when else "") + f"[o{k + 1}]"
    fc += f";[o{len(parts)}]" + ("scale=432:768," if small else "") + "setsar=1,format=yuv420p[v]"
    maps = ["-map", "[v]"]
    out_fade = lambda d: f"afade=t=out:st={max(0, total - d):.3f}:d={d}"
    if sound:
        fc += f";[snd]{CRISP},loudnorm=I=-14:TP=-1.5:LRA=11,{out_fade(.2)},aresample=48000,aformat=channel_layouts=stereo" + ("[say]" if music else "[a]")
    if music:  # under the voice: it dips a little while he talks and comes back up between words
        fc += (f";[{len(parts) + 2}:a]atrim=start={music['start']},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,aloop=loop=-1:size=20000000,atrim=0:{total:.3f},highpass=f=110,"
               f"loudnorm=I={music['level']}:TP=-3:LRA=11,aresample=48000,afade=t=in:d=0.15,{out_fade(.6)}" + ("[bed];[say]asplit[say1][key];[bed][key]sidechaincompress=threshold=0.08:ratio=3:attack=15:release=250[low];[say1][low]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=0[a]" if sound else "[a]"))
        files_in = [*files, music["path"]]
    else:
        files_in = files
    if sound or music:
        maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    try:
        run(["ffmpeg", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats", "-i", src, *[x for f in files_in for x in ("-i", f)], "-filter_complex", fc, *maps, "-c:v", "libx264", "-preset", "ultrafast" if small else "slow", "-crf", "24" if small else "17",
                        *PLAYABLE, "-movflags", "+faststart", out], total, on)
    finally:
        for f in files:
            os.remove(f)


from . import designs  # noqa: E402  designs draws with the helpers above
