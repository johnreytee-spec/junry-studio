"""The owner's own Higgsfield account, through Higgsfield's official CLI. Uses plan credits."""
import glob, html, json, os, re, subprocess, time
from urllib.parse import parse_qs, urlparse
import requests
from . import db
from .common import EngineError

BIN = os.environ.get("HF_BIN", "higgsfield")
PORT = 8765
# Display name -> fallback id. The real ids are read from the account's own model list on connect.
WANT = {"image": ("Nano Banana Pro", "nano_banana_pro"), "video": ("MAGI-2", "magi_2"), "swap": ("Higgsfield Isekai", "cameo")}
GENJUTSU = {"motion": "hf_mult_motion_control", "object": "hf_mult_replace_object"}  # Motion transfer and Objects swap
_login = {}


def env():
    home = os.path.join(db.DATA, "higgsfield")
    os.makedirs(home, mode=0o700, exist_ok=True)
    e = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config"), "TMPDIR": home, "BROWSER": "/bin/false",
         "HIGGSFIELD_DISABLE_TELEMETRY": "1", "HIGGSFIELD_NO_UPDATE_CHECK": "1"}
    for k in ("ADMIN_PASSWORD",):
        e.pop(k, None)
    if db.get("hf_workspace"):
        e["HIGGSFIELD_WORKSPACE_ID"] = db.get("hf_workspace")
    return e


def cli(*a, timeout=300):
    try:
        r = subprocess.run([BIN, *a, "--json", "--no-color"], capture_output=True, text=True, timeout=timeout, env=env(), stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise EngineError("The Higgsfield CLI is missing on the server. Rebuild the app.")
    except subprocess.TimeoutExpired:
        raise EngineError("No answer from Higgsfield. Check your account before trying again, it may have gone through.")
    if r.returncode:
        msg = re.sub(r"\s+", " ", (r.stderr or r.stdout)).strip()[:300]
        if re.search(r"not authenticated|session expired|auth login", msg, re.I):
            db.put("hf_ok", "")
            msg = "Higgsfield was signed out. Press Reconnect in Setup."
        # A hiccup while sending the pictures happens before any job exists, so trying again later never pays twice.
        safe = bool(re.search(r"failed to (PUT|upload)|upload_url", msg, re.I)) or (a[:2] != ("generate", "create") and bool(re.search(r"HTTP 5\d\d|timed? ?out|temporarily", msg, re.I)))
        raise EngineError("Higgsfield: " + msg + (" Trying again by itself in a few minutes." if safe else ""), retry=safe)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return r.stdout


def walk(o):
    if isinstance(o, dict):
        yield o
        o = list(o.values())
    if isinstance(o, list):
        for x in o:
            yield from walk(x)


def login_start():
    """Starts the CLI's sign-in and returns the Higgsfield URL to open."""
    login_cancel()
    home = env()["HOME"]
    for f in glob.glob(home + "/higgsfield-auth-*/sign-in.html"):
        os.remove(f)
    _login["p"] = subprocess.Popen([BIN, "auth", "login", "--port", str(PORT)], env=env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        for f in glob.glob(home + "/higgsfield-auth-*/sign-in.html"):
            m = re.search(r'href="([^"]+)"', open(f).read())
            if m:
                u = html.unescape(m.group(1))
                if (urlparse(u).hostname or "").endswith(".higgsfield.ai"):
                    _login["url"] = u
                    return u
        time.sleep(0.25)
    login_cancel()
    raise EngineError("The Higgsfield sign-in did not open. Try again.")


def login_cancel():
    p = _login.pop("p", None)
    _login.pop("url", None)
    if p and p.poll() is None:
        p.terminate()


def login_finish(pasted):
    """The browser ends on a localhost page that cannot load; its address holds the one-time code the CLI is waiting for."""
    p = _login.get("p")
    q = parse_qs(urlparse(pasted.strip()).query)
    if not p or p.poll() is not None:
        raise EngineError("The sign-in expired. Press Connect again.")
    if not q.get("code") or not q.get("state"):
        raise EngineError("That is not the right address. Copy the whole address that starts with http://localhost:8765/callback")
    requests.get(f"http://localhost:{PORT}/callback", params={"code": q["code"][0], "state": q["state"][0]}, timeout=60)
    try:
        p.wait(60)
    except subprocess.TimeoutExpired:
        pass
    ok = p.returncode == 0
    login_cancel()
    if not ok:
        raise EngineError("The sign-in did not finish. Press Connect again.")
    setup()


def setup():
    ws = next((str(d["id"]) for d in walk(cli("workspace", "list")) if d.get("id")), "")
    db.put("hf_workspace", ws)
    found = {}
    for d in walk([cli("model", "list", "--image"), cli("model", "list", "--video")]):
        mid = d.get("job_set_type") or d.get("job_type") or d.get("id")
        if mid and (d.get("name") or d.get("display_name")):
            found.setdefault(d.get("name") or d.get("display_name"), mid)
    db.put("hf_models", json.dumps({k: found.get(n, fb) for k, (n, fb) in WANT.items()}))
    db.put("hf_ok", "1")


def balance():
    for d in walk(cli("account", "status", timeout=40)):
        for k in ("credits", "available_credits", "balance", "credits_balance"):
            if isinstance(d.get(k), (int, float)):
                return d[k]


def model(kind):
    if kind in GENJUTSU:
        return GENJUTSU[kind]
    got = db.jget("hf_models").get(kind) if db.get("hf_models") not in ("", "{}") else ""
    if kind == "video" and got in ("", "gemini_omni_flash_1_2"):  # saved before MAGI-2 became the video model
        return WANT["video"][1]
    return got or WANT[kind][1]


def price(args):
    r = cli("generate", "cost", *args)
    for d in walk(r):
        for k in ("credits_exact", "credits", "cost", "total_credits", "total"):
            try:
                return float(d[k])
            except (KeyError, TypeError, ValueError):
                pass
    m = re.search(r"([\d.]+)\s*credits?", str(r))
    if m:
        return float(m.group(1))
    raise EngineError("I could not read the price from Higgsfield, so I did not continue.")


def run(kind, args, v, out, on_paid, resume=""):
    """Quote, enforce the owner's limit, submit once, wait, download."""
    if not resume:
        full = [model(kind), *args]
        c = price(full)
        if c > float(db.get("max_credits")):
            raise EngineError(f"This costs {c:g} credits, over your limit of {db.get('max_credits')}. Raise it in Autopilot, More settings, if you want to continue.")
        on_paid(c)
        r = cli("generate", "create", *full, timeout=600)
        resume = next((str(d[k]) for d in walk(r) for k in ("job_id", "id") if d.get(k)), "")
        if not resume and isinstance(r, list) and r and isinstance(r[0], str):
            resume = r[0]
        if not resume:
            raise EngineError("Higgsfield returned no job ID. Check your account before trying again.")
        if kind != "image":
            db.upd(v["id"], request_id=resume)
    end, poll = time.time() + 5400, float(os.environ.get("POLL_SECONDS", "10"))
    while time.time() < end:
        j = next((d for d in walk(cli("generate", "get", resume)) if d.get("status")), {})
        st = str(j.get("status", "")).lower()
        if st == "completed":
            url = j.get("result_url") or next((d[k] for d in walk(j) for k in ("result_url", "url") if str(d.get(k, "")).startswith("http")), "")
            if not url:
                raise EngineError("Higgsfield finished but gave no result link.")
            with requests.get(url, timeout=300, stream=True) as g:
                g.raise_for_status()
                with open(out, "wb") as f:
                    for b in g.iter_content(1 << 16):
                        f.write(b)
            return
        if st in ("failed", "nsfw", "canceled", "cancelled", "ip_detected"):
            raise EngineError("Blocked by Higgsfield moderation." if st in ("nsfw", "ip_detected") else f"Higgsfield: {st}")
        time.sleep(poll)
    raise EngineError("Higgsfield took too long.")
