"""Reads a pasted script: which numbers go on screen, the headline, the date strip, and how it should be spoken."""
import math, re
from datetime import datetime, timedelta
from . import lotto

RATE, FAST = 2.6, 3.4  # words per second: comfortable, and the most that stays clear
WORDS = {}


def _tok(t):
    return re.findall(r"[a-zà-ÿñ]+|\d+|\S", t.lower().replace("’", "'"))


def _learn():
    for n in range(59):
        for s in ("spanish", "english", "tagalog"):
            w = lotto.say_number(n, s)
            WORDS[tuple(_tok(w))] = n
            WORDS[tuple(_tok(w.replace(" ", "-")))] = n
    alt = {"zero": 0, "cero": 0, "wala": None, "usa": 1, "duha": 2, "tulo": 3, "upat": 4, "unom": 6, "napulo": 10, "una": None, "cuatro": 4, "kwatro": 4, "quatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "syete": 7, "ocho": 8, "nueve": 9, "nwebe": 9, "nuebe": 9, "nuybe": 9, "dies": 10, "dyes": 10, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
           "disisyete": 17, "disinwebe": 19, "disinuebe": 19}
    for w, n in alt.items():
        if n is not None:
            WORDS[(w,)] = n
    ones = {1: ("uno",), 2: ("dos",), 3: ("tres",), 4: ("kuwatro", "kwatro", "cuatro"), 5: ("singko", "cinco"), 6: ("sais", "seis"), 7: ("siyete", "syete", "siete"), 8: ("otso", "ocho"), 9: ("nuwebe", "nwebe", "nuebe", "nueve")}
    tens = {20: ("baynte", "bente", "beynte", "beinte", "veinte"), 30: ("trenta", "treynta", "treinta", "traynta"), 40: ("kuwarenta", "kwarenta", "cuarenta"), 50: ("singkuwenta", "singkwenta", "cincuenta")}
    for t, names in tens.items():
        for a in names:
            WORDS[(a,)] = t
            for o, forms in ones.items():
                for b in forms:
                    for mid in (("y",), ("i",), (), ("-",)):
                        WORDS[(a, *mid, b)] = t + o


_learn()
LONGEST = max(map(len, WORDS))
MONTH = "|".join(("january february march april may june july august september october november december " + " ".join(lotto.MONTHS).lower() + " jan feb mar apr jun jul aug sept sep oct nov dec").split())
HOUR = {2: 14, 5: 17, 9: 21}
CLOCK = {"dos": 14, "singko": 17, "nuwebe": 21, "nwebe": 21}
DATE = rf"\b(?:{MONTH})\.?\s+\d{{1,2}}(?:\s*(?:-|–|to|hanggang|ug|at|&)\s*\d{{1,2}}\b)?(?:,?\s*20\d\d)?"
SKIP = re.compile("|".join([DATE, r"\b\d{1,2}(?::\d\d)?\s*(?:am|pm)\b", r"\bala(?:s)?[\s-]+(?:una|dos|tres|kuwatro|kwatro|singko|sais|siyete|syete|otso|nuwebe|nwebe|diyes|onse|dose)\b",
                            r"\b20\d\d\b", r"(?:₱|php\s*)\s*[\d,]+", r"\b[\d,]+\s*(?:pesos|piso|k|x|araw|adlaw|days?)\b", r"\b\d+\s*(?:\+|%)", r"\b\d{4,}\b"]), re.I)
SIX = {g.split("/")[1]: g for g in lotto.NIGHT}
GAME = re.compile(r"\b6\s*/\s*(?P<a>42|45|49|55|58)\b|\b(?:six|sais)[\s/]+(?P<b>forty[\s-]two|forty[\s-]five|forty[\s-]nine|fifty[\s-]five|fifty[\s-]eight)\b"
                  r"|(?P<d3>\b(?:3|three|tres)\s*-?\s*d\b|\bswertres\b|\bsuertres\b|\blast\s+three\b)|(?P<d2>\b(?:2|two|dos)\s*-?\s*d\b|\bez\s?2\b|\blast\s+two\b)", re.I)
BIS = set("ug karon naa unsa kini kana nato ninyo kamo mo ni ko adlaw gabii ugma hearing banati molusot molusotay bagdokan unta dili wala kay gyud jud imong atong mao tanan".split())
BIS = set(BIS) | set("atong inyong imong akong nimo naa ania kini kaayo lang karon karong lingaw mo diha pud sab gyud basin andama andam dili nga aron kay hapit pang-noche daghan ug og sa-kadiyot unsa ngano asa kanimo nato mao".split()) - {"nga", "lang", "kay", "mo"}
TAG = set("to atin makalimutan sayo eto nandito tingnan mong huwag may kanina pa baka sana lumusot agad saglit handa maagang pamasko natin yo ng at po ito natin tayo ninyo kayo ngayon araw gabi bukas sana hindi yung iyong ating lang eto ang aking siya tulad".split()) - {"ang", "lang", "pa"}
BIS -= {"hearing"}
BIS |= set("basin mogawas mosabay ganahan imoha walay atoa bayad anang og tay pinaskuhan mohatag ayaw awahi birada dayon palabya bagdokan".split())


def _blocks(run, game):
    """A run of spoken or typed numbers becomes one or more picks."""
    wide = [len(t) == 3 and t.isdigit() for _, t in run]
    vals = [n for n, _ in run]
    if len(run) < 2 and not any(wide):
        return []
    if game == "3D" or (not game and all(wide)) or (not game and len(vals) % 3 == 0 and all(n <= 9 and len(t) != 2 for n, t in run)):
        d = [int(c) for n, t in run for c in (t if t.isdigit() else str(n))]
        return [{"game": "3D", "nums": d[k:k + 3]} for k in range(0, len(d), 3) if len(d[k:k + 3]) == 3]
    if any(wide):
        return [{"game": "3D", "nums": [int(c) for c in t]} for (n, t), w in zip(run, wide) if w]
    size = {"2D": 2, None: 2 if len(vals) == 2 else 6}.get(game, 6)
    name = game or ("2D" if len(vals) == 2 and max(vals) <= 31 else "LOTTO")
    return [{"game": name, "nums": vals[k:k + size]} for k in range(0, len(vals), size) if len(vals[k:k + size]) == size or name == "LOTTO"]


def read(text, style="spanish"):
    return _scan(text, style)[:2]


def _scan(text, style="spanish"):
    """(picks, spoken text). Only numbers said as a group count; dates, times and prices are left alone."""
    marks = []
    for m in SKIP.finditer(text):
        marks.append((m.start(), m.end(), "skip", None))
    taken = lambda a, b: any(a < y and b > x for x, y, *_ in marks)
    for m in GAME.finditer(text):
        if not taken(m.start(), m.end()):
            g = "3D" if m["d3"] else "2D" if m["d2"] else SIX[m["a"] or {"two": "42", "nine": "49"}.get(re.split(r"[\s-]", m["b"].lower())[1]) or ("45" if m["b"].lower().startswith("forty") else "55" if m["b"].lower().endswith("five") else "58")]
            marks.append((m.start(), m.end(), "game", g))
    toks = [(m.start(), m.end(), m.group().lower()) for m in re.finditer(r"[^\W\d_]+|\d+|\S|\n", text) if not taken(m.start(), m.end())] + [(a, b, (k, g)) for a, b, k, g in marks]
    toks.sort(key=lambda t: t[0])
    picks, game, run, swaps, k = [], None, [], [], 0
    at, spans, label = [], [], [None]

    def close():
        got = _blocks(run, game)
        picks.extend(got)
        if got:  # remember where the numbers stood, together with the game name in front of them
            spans.append((label[0][0] if label[0] and not re.search(r"[^\W\d_]", text[label[0][1]:at[0][0]]) else at[0][0], at[-1][1]))
            label[0] = None
        run.clear()
        at.clear()
    while k < len(toks):
        a, b, t = toks[k]
        if isinstance(t, tuple):
            close()
            if t[0] == "game":
                game = t[1]
                label[0] = (a, b)
                swaps.append((a, b, lotto.spoken_game(game)))
        elif t.isdigit():
            if len(t) <= 3:
                n = int(t)
                run.append((n, t))
                at.append((a, b))
                swaps.append((a, b, ", ".join(lotto.say_number(int(c), style) for c in t) if len(t) == 3 else lotto.say_number(n, style) if n < 59 else t))
            else:
                close()
        elif t in (",", "-", "–", "/", "•", "|", "*", ":", "y"):
            pass
        elif t in (".", ";", "\n") and run and not game:
            # "602. 953." stays one list; a fresh group still starts after the stop
            close()
        else:
            for size in range(min(LONGEST, len(toks) - k), 0, -1):
                w = tuple(x[2] for x in toks[k:k + size] if not isinstance(x[2], tuple))
                if len(w) == size and w in WORDS:
                    run.append((WORDS[w], ""))
                    at.append((a, toks[k + size - 1][1]))
                    k += size - 1
                    break
            else:
                if t not in ("ug", "at", "and", "o", "or") or not run:
                    close()
        k += 1
    close()
    out = text
    for a, b, new in sorted(swaps, reverse=True):
        # Separators typed between digits become pauses; a full 3D number gets a longer one.
        tail = re.match(r"\s*[-–/•|,]?\s*(?=\d)", text[b:]) if text[a:b].isdigit() and not SKIP.match(text[b:].lstrip(" -–/•|,")) else None
        out = out[:a] + new + ((". " if b - a == 3 else ", ") + out[b + tail.end():] if tail else out[b:])
    return picks[:6], re.sub(r"\s+", " ", out).strip(), spans


POINT = {"bisaya": "ania ra sa ubos, tan-awa", "tagalog": "nandito sa baba, tingnan ninyo"}


def pointed(text, lang="bisaya"):
    """What he says when he points at the numbers instead of reading them out."""
    spans = _scan(text)[2]
    if not spans:
        return read(text)[1]
    out = text
    for k, (a, b) in reversed(list(enumerate(spans))):
        out = out[:a] + ("\x01" if k == 0 else " ") + out[b:]
    out = re.sub(r"\bTR\b", " ", out)
    # words that only joined one group of numbers to the next
    out = re.sub(r"(\x01)(?:[\s.,;:|•/–-]|\b(?:ug|at|and)\b)*", r"\1. ", out, flags=re.I)
    out = re.sub(r"\s+", " ", out)
    start = not re.search(r"[^\s.!?\n]\s*\x01", out) or bool(re.search(r"[.!?]\s*\x01", out))
    say = POINT[lang if lang in POINT else "bisaya"]
    if re.search(r"\b(ubos|ibaba|baba)\b", out.replace("\x01", ""), re.I):  # the line already sends them below: never say it twice
        out = re.sub(r"(^|[.!?]\s*)\x01\.?\s*", r"\1", re.sub(r"[,\s]*\x01", "\x01", out)).replace("\x01", ". ")
        return re.sub(r"\s+", " ", re.sub(r"\s*\.\s*\.", ".", out)).strip(" .") + ("" if out.strip()[-1:] in "!?" else ".")
    return out.replace("\x01", say[0].upper() + say[1:] if start else say).strip()


def spoken(text, lang, style, point):
    return pointed(text, lang) if point else read(text, style)[1]


def sentences(text):
    return [s.strip(" .,!?-") for s in re.split(r"[.!?\n]+", text) if s.strip(" .,!?-")]


def seconds(spoken, cap):
    """Clip length, or None when the script cannot be said in time."""
    n = len([w for w in re.findall(r"[^\W\d_]+(?:['-][^\W\d_]+)*|\d+", spoken) if w.lower() != "y"])  # "kuwarenta y dos" flows as two
    need = math.ceil(n / RATE)
    return None if n > words_limit(cap) else max(6, min(cap, need + 1))


def words_limit(cap):
    return int(cap * FAST)


def lang(text, default):
    w = re.findall(r"[^\W\d_]+", text.lower())
    b, t = sum(x in BIS for x in w), sum(x in TAG for x in w)
    return default if b == t else "bisaya" if b > t else "tagalog"


def headline(text):
    """The opening line when it is short and has no numbers, split in two rows."""
    s = (sentences(text) or [""])[0]
    w = s.split()
    if not 2 <= len(w) <= 7 or len(s) > 40 or re.search(r"\d", s) or read(s)[0] or GAME.search(s):
        return ""
    return split(w)


def split(w):
    cut = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(" ".join(w[k:]))))
    return " ".join(w[:cut]) + " / " + " ".join(w[cut:])


def rows(line):
    """His own text for the video. A / starts a new row; without one, longer text is split in two by itself."""
    line = " ".join(line.split())[:60]
    if "/" in line:
        a, _, b = line.partition("/")
        return " / ".join(x for x in (a.strip(), b.replace("/", " ").strip()) if x)
    return split(line.split()) if len(line) > 18 and " " in line else line


def closing(text):
    """One short line for the lower part when a script has no numbers."""
    s = [x for x in sentences(text)[1:] if len(x) <= 60]
    return s[-1] if s else ""


def draw_hour(text, picks, now, pick=0):
    """14, 17 or 21. The owner's button wins, then the script's own words, then the next draw. 0 when there is no draw to show."""
    h = re.search(r"\b(2|5|9)(?::00)?\s*pm\b", text, re.I)
    c = re.search(r"\balas[\s-]+(dos|singko|nuwebe|nwebe)\b", text, re.I)
    said = HOUR[int(h[1])] if h else CLOCK[c[1].lower()] if c else 0
    if picks and all(p["game"] not in ("3D", "2D") for p in picks):
        return 21  # six-number games are only drawn at 9 PM
    if not picks:
        return said
    return pick if pick in (14, 17, 21) else said or next((x for x in (14, 17, 21) if now.hour < x), 14)


def strip(text, picks, now, pick=0, on=None):
    """Game, date with year, and draw time for the colored strip. A date he picked wins, then the script's own date."""
    games = list(dict.fromkeys(p["game"] for p in picks))
    six = [g for g in games if "/" in g]
    name = " + ".join([g for g in games if g in ("3D", "2D")] + (["LOTTO " + " + ".join(six)] if six else ["LOTTO"] if "LOTTO" in games else []))
    hour = draw_hour(text, picks, now, pick)
    d = None if on else re.search(DATE, text, re.I)
    if on:
        hour = hour or 21 if picks else hour
        day = f"{on.strftime('%b')} {on.day}, {on.year}"
    elif d:
        day = re.sub(r"\s+", " ", d.group())
        m = re.match(r"[^\W\d_]+", day)[0].lower()
        n = next((k % 12 + 1 for k, x in enumerate("january february march april may june july august september october november december enero pebrero marso abril mayo hunyo hulyo agosto setyembre oktubre nobyembre disyembre".split()) if x.startswith(m)), now.month)
        day = datetime(2000, n, 1).strftime("%b") + re.sub(r"^\.", "", day[len(m):])
        if not re.search(r"20\d\d", day):
            day += f", {now.year + (n < now.month - 6)}"
    else:
        x = now
        if re.search(r"\b(ugma|bukas|tomorrow)\b", text, re.I) or (hour and now.hour >= hour):
            x = now + timedelta(days=1)
        day = f"{x.strftime('%b')} {x.day}, {x.year}" if picks or hour else ""
    when = f"{hour - 12}PM DRAW" if hour else ""
    tr = "TR" if re.search(r"\bTR\b", text) else ""
    return "  •  ".join(x for x in (name, day.upper(), when, tr) if x)
