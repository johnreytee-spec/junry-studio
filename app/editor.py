"""GPT Astra as the video editor, through the owner's own ChatGPT plan (official Codex CLI).

Astra looks at stills from the clip and returns a small edit plan plus anything that looks wrong. It gets no shell and no files.
It never writes the numbers. If it is unavailable, the clip still gets the standard edit."""
import json, logging, os, re, shutil, subprocess, tempfile, time
from . import db, lotto
from .common import EngineError

log = logging.getLogger("editor")
BIN = os.environ.get("CODEX_BIN", "codex")
LIMITS = {"trim_start": (0, 2), "trim_end": (0, 2), "zoom": (0, .12), "brightness": (-.06, .06), "contrast": (.92, 1.12), "saturation": (.88, 1.18)}
SCHEMA = {"type": "object", "additionalProperties": False, "required": [*LIMITS, "problems", "summary"],
          "properties": {**{k: {"type": "number"} for k in LIMITS}, "problems": {"type": "array", "items": {"type": "string"}}, "summary": {"type": "string"}}}
_login = {}


def env():
    home = os.path.join(db.DATA, "codex")
    os.makedirs(home, mode=0o700, exist_ok=True)
    e = {k: v for k, v in os.environ.items() if k != "ADMIN_PASSWORD"}
    e.update(HOME=home, CODEX_HOME=home)
    return e


def login_start():
    login_cancel()
    f = tempfile.TemporaryFile("w+")
    try:
        p = subprocess.Popen([BIN, "login", "--device-auth"], env=env(), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        raise EngineError("Wala ang Codex sa server. I-build ulit ang app.")
    _login.update(p=p)
    for _ in range(60):
        time.sleep(.25)
        f.seek(0)
        t = re.sub(r"\x1b\[[0-9;]*m", "", f.read())
        url, code = re.search(r"https://(?:[\w-]+\.)*(?:openai|chatgpt)\.com/\S+", t), re.search(r"\b[A-Z0-9]{4,5}-[A-Z0-9]{4,6}\b", t)
        if url and code:
            _login.update(url=url.group(), code=code.group())
            return
        if p.poll() is not None:
            break
    login_cancel()
    raise EngineError("Hindi nabuksan ang ChatGPT sign-in. I-on muna ang device code login sa ChatGPT security settings, tapos subukan ulit.")


def login_cancel():
    p = _login.get("p")
    _login.clear()
    if p and p.poll() is None:
        p.terminate()


def login_check():
    """Called while the settings page is open."""
    p = _login.get("p")
    if p and p.poll() is not None:
        ok = p.returncode == 0
        login_cancel()
        db.put("gpt_ok", "1" if ok else "")


def plan(v, avatar):
    """Returns (edit, note). Never raises: a missing editor must not cost a finished clip."""
    src = os.path.join(db.MEDIA, v["raw"])
    head, tail, dur = lotto.quiet_edges(src)
    base = {"trim_start": min(head, 2), "trim_end": min(tail, 2), "zoom": .04}
    if v["is_test"] or not db.flag("gpt_on") or not db.get("gpt_ok"):
        return base, ""
    d = tempfile.mkdtemp(prefix="edit-", dir=db.DATA)
    try:
        shots = []
        for k in range(8):
            t = min(dur - .1, .1 + k * (dur - .2) / 7)
            f = os.path.join(d, f"frame{k + 1}.jpg")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-vf", "scale=640:-2", f], check=True, timeout=60)
            shots.append((f, t))
        ref = os.path.join(db.MEDIA, avatar["images"][0])
        with open(os.path.join(d, "schema.json"), "w") as f:
            json.dump(SCHEMA, f)
        look = f"a wide clip in the middle of a bright {v['theme'].partition('/')[0]} lotto-color page" if v["layout"] == "sample" else "a full-screen vertical clip with the numbers over the bottom third"
        ask = f"""You are the video editor for a short social clip. Final look: {look}. Style: elegant, warm, expensive, never cheap or oversaturated.
Image 1 is the real person. Images 2 to 9 are stills from the clip at {", ".join(f"{t:.1f}s" for _, t in shots)}. Clip length {dur:.2f}s.
Measured silence that is safe to cut: {head:.2f}s at the start, {tail:.2f}s at the end. Never trim more than that.
Return the edit:
trim_start, trim_end: seconds to cut.
zoom: extra slow push-in over the clip, 0 to 0.12. Use little or none if the camera already moves in.
brightness -0.06 to 0.06, contrast 0.92 to 1.12, saturation 0.88 to 1.18: correct only what the stills need.
problems: in short Taglish, only real defects a viewer would notice: the face stops matching image 1, broken hands or mouth, a sudden change of place or clothes, stray text. Empty if none.
summary: one short Taglish sentence on what you changed. You cannot hear the clip, so say nothing about the audio."""
        out = os.path.join(d, "out.json")
        imgs = [x for f in [ref] + [s for s, _ in shots] for x in ("-i", f)]
        r = subprocess.run([BIN, "exec", "-", "-m", db.get("gpt_model"), "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "--disable", "shell_tool",
                            "--color", "never", "-C", d, "--output-schema", os.path.join(d, "schema.json"), "-o", out, *imgs], input=ask, capture_output=True, text=True, timeout=420, env=env())
        if r.returncode:
            if re.search(r"not logged in|log ?in again|401|unauthorized", r.stderr, re.I):
                db.put("gpt_ok", "")
                return base, "Na-log out si Astra. Pindutin ang Reconnect sa Setup. Standard na edit ang ginamit."
            log.warning("astra: %s", r.stderr[-400:])
            return base, "Hindi sumagot si Astra. Standard na edit ang ginamit."
        j = json.load(open(out))
        e = {k: max(lo, min(hi, float(j[k]))) for k, (lo, hi) in LIMITS.items()}
        e["trim_start"], e["trim_end"] = min(e["trim_start"], head), min(e["trim_end"], tail)
        bad = [str(x)[:140] for x in j["problems"]][:4]
        return e, "Astra: " + str(j["summary"])[:200] + ("\n⚠️ " + "; ".join(bad) if bad else "")
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as x:
        log.warning("astra: %s", type(x).__name__)
        return base, "Hindi sumagot si Astra. Standard na edit ang ginamit."
    finally:
        shutil.rmtree(d, ignore_errors=True)
