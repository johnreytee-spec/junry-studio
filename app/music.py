"""Background music for every lotto video: the tracks the owner adds (free-to-use music only)."""
import array, json, math, os, random, subprocess, uuid
from . import db
from .common import EngineError

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "m")
BUILT = []  # the generated starter beats were removed on Dec 19, 2026: only tracks he adds are used
LEVEL = {"soft": -24, "medium": -20, "loud": -16}  # loudness of the music; his voice sits at -14
SECONDS = 150


def tracks(every=False):
    off = db.jget("music_off")
    got = [{**t, "mine": True, "mood": "his own pick"} for t in db.jget("music")] + [{**t, "mine": False} for t in BUILT]
    return [{**t, "on": t["id"] not in off} for t in got if every or t["id"] not in off]


def path(t):
    return os.path.join(db.MEDIA if t["mine"] else HERE, t["file"])


def choices():
    """Up to eight tracks to choose from, without the ones the last videos used."""
    if not db.flag("music_on"):
        return []
    got = [t for t in tracks() if os.path.exists(path(t))]
    last = [r["music"] for r in db.rows("SELECT music FROM videos WHERE music!='' ORDER BY updated DESC LIMIT ?", max(0, min(4, len(got) - 2)))]
    got = [t for t in got if t["id"] not in last] or got
    random.shuffle(got)
    return got[:8]


def bed(t, louder=0):
    """What the final edit needs to mix this track in."""
    return dict(id=t["id"], name=t["name"], path=path(t), start=t.get("start", 0), level=LEVEL.get(db.get("music_level"), -23) + max(-3, min(3, louder)))


def best_start(p):
    """Skip a slow intro: the second where the fullest 12 seconds begin."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, timeout=120).stdout
    a = array.array("h", raw[:len(raw) // 2 * 2])
    e = [math.sqrt(sum(x * x for x in a[k:k + 8000:4]) / 2000) for k in range(0, len(a) - 7999, 8000)]
    if len(e) < 16:
        return 0
    s = [sum(e[k:k + 12]) for k in range(len(e) - 11)]
    return next(k for k, x in enumerate(s) if x >= max(s) * .97)  # the first moment that is about as full as the best one


def add(f):
    """Saves an uploaded song. Returns its name."""
    name = os.path.splitext(os.path.basename(f.filename or ""))[0].replace("_", " ").strip()[:50] or "My track"
    i = uuid.uuid4().hex[:8]
    tmp, out = (os.path.join(db.MEDIA, f"music-{i}.{x}") for x in ("in", "m4a"))
    f.save(tmp)
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-map", "0:a:0", "-t", str(SECONDS), "-ac", "2", "-ar", "48000", "-c:a", "aac", "-b:a", "160k", out], check=True, timeout=180, capture_output=True)
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout or 0)
        if d < 5:
            raise EngineError(f"{name} is too short. Use music of 5 seconds or longer.")
        start = best_start(out)
    except (subprocess.SubprocessError, ValueError):
        if os.path.exists(out):
            os.remove(out)
        raise EngineError(f"{name} could not be read. Use an MP3, M4A or WAV file.")
    except EngineError:
        os.remove(out)
        raise
    finally:
        os.remove(tmp)
    db.put("music", json.dumps([*db.jget("music"), dict(id=i, name=name, file=os.path.basename(out), start=start)]))
    return name


def remove(i):
    got = db.jget("music")
    for t in got:
        if t["id"] == i and os.path.exists(os.path.join(db.MEDIA, t["file"])):
            os.remove(os.path.join(db.MEDIA, t["file"]))
    db.put("music", json.dumps([t for t in got if t["id"] != i]))


class _Got:
    """A downloaded file that looks like an upload to add()."""
    def __init__(self, data, filename):
        self.data, self.filename = data, filename

    def save(self, p):
        with open(p, "wb") as f:
            f.write(self.data)


ALLOWED = ("lookaside.facebook.com", "www.facebook.com", "cdn.pixabay.com")


def add_link(url, name=""):
    """Saves a free track from Meta Sound Collection or Pixabay by its download link. Returns its name."""
    import requests
    from urllib.parse import urlparse
    u = urlparse(url.strip())
    if u.scheme != "https" or u.hostname not in ALLOWED:
        raise EngineError("Use a download link from Meta Sound Collection or Pixabay.")
    try:
        r = requests.get(url.strip(), timeout=60, stream=True, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        data = b""
        for chunk in r.iter_content(1 << 16):
            data += chunk
            if len(data) > 40 << 20:
                raise EngineError("That file is too big.")
    except requests.RequestException:
        raise EngineError("That link could not be downloaded.")
    return add(_Got(data, (name.strip() or "Track")[:50] + ".mp3"))
