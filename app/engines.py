"""Stills, videos and reel downloads."""
import base64, json, mimetypes, os, subprocess, time, uuid
from urllib.parse import urlparse
import requests
from . import db, designs, hf
from .common import EngineError

GEMINI = os.environ.get("GEMINI_BASE", "https://generativelanguage.googleapis.com")
POLL = float(os.environ.get("POLL_SECONDS", "8"))
USD_SECOND, USD_STILL = 0.07, 0.134  # approximate, December 2026; for the on-screen estimate only
ENGINES = {"pc": "Google Flow on my PC: the runner on my computer makes it in Flow by itself",
           "omni": "Google API: Nano Banana Pro and Omni Flash (the Google Flow model)",
           "hf": "My Higgsfield account: Nano Banana Pro and Omni Flash",
           "flow": "Google Flow, manual: the bot sends the picture and prompt, I make it in Flow"}
HOSTS = ("facebook.com", "fb.watch", "fb.com")


def wide(v):
    return designs.wide(v["layout"])


def ratio(v):
    return "16:9" if wide(v) else "9:16"


def new(i, ext, tag=""):
    n = f"{tag or 'v'}{i}-{uuid.uuid4().hex[:8]}.{ext}"
    return n, os.path.join(db.MEDIA, n)


def path(n):
    return os.path.join(db.MEDIA, n)


def first_look(clip):
    """A frame from an uploaded video, for the progress card and the preview."""
    n, p = new(0, "jpg", "still")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", path(clip), "-frames:v", "1", p], timeout=60)
    return n if os.path.exists(p) else ""


def check(r):
    if r.ok:
        return r
    try:
        msg = r.json().get("error", {}).get("message", "")
    except (ValueError, AttributeError):
        msg = r.text
    hint = {401: "Wrong API key.", 403: "The key has no permission, or billing is off.", 429: "Quota or rate limit reached."}.get(r.status_code, "")
    raise EngineError(f"Google {r.status_code}: {hint} {str(msg)[:280]}".strip(), retry=r.status_code in (429, 503))


def key_works(key):
    """True, False, or None when Google cannot be reached. Listing models is free."""
    try:
        r = requests.get(f"{GEMINI}/v1beta/models", params={"pageSize": 1}, headers={"x-goog-api-key": key}, timeout=20)
    except requests.RequestException:
        return None
    return True if r.ok else (False if r.status_code in (400, 401, 403) else None)


def _img(p):
    return {"type": "image", "mime_type": mimetypes.guess_type(p)[0] or "image/jpeg", "data": base64.b64encode(open(p, "rb").read()).decode()}


def _find(o, kind):
    for d in hf.walk(o):
        if (d.get("type") == kind or str(d.get("mime_type", "")).startswith(kind + "/")) and (d.get("data") or d.get("uri")):
            return d


def _post(body):
    h = {"x-goog-api-key": db.get("gemini_key")}
    try:
        return check(requests.post(f"{GEMINI}/v1beta/interactions", json=body, headers=h, timeout=900)).json()
    except requests.RequestException as e:
        raise EngineError(f"Lost connection to Google ({type(e).__name__}). Check your usage before trying again.")


def still(v, av, prompt, engine, on_paid):
    if engine == "demo":
        from PIL import Image, ImageOps
        n, p = new(v["id"], "png", "still")
        a = Image.open(path(av["images"][0])).convert("RGB")
        ImageOps.fit(a, (1280, 720) if wide(v) else (720, 1280), centering=(.5, .3)).save(p)
        on_paid(0, 0)
        return n
    n, p = new(v["id"], "png", "still")
    photos = [path(x) for x in av["images"][:5]]
    snap = (json.loads(v["look"]).get("place_photo") if v["look"] else "") if "look" in v.keys() else ""
    if snap and os.path.exists(path(snap)):  # his real photo of the place goes last, as the prompt says
        photos.append(path(snap))
    if engine == "hf":
        hf.run("image", ["--prompt", prompt, "--aspect_ratio", ratio(v), "--resolution", "2k", *[x for q in photos for x in ("--image", q)]], v, p, lambda c: on_paid(0, c))
        return n
    on_paid(USD_STILL, 0)
    r = _find(_post({"model": db.get("image_model"), "input": [{"type": "text", "text": prompt}, *map(_img, photos)],
                     "response_format": {"type": "image", "aspect_ratio": ratio(v), "image_size": "2K"}}), "image")
    if not r or not r.get("data"):
        raise EngineError("Nano Banana returned no picture. The photo or prompt may have been blocked.")
    with open(p, "wb") as f:
        f.write(base64.b64decode(r["data"]))
    return n


def talk(v, engine, seconds, on_paid):
    """First frame = the approved still."""
    n, p = new(v["id"], "mp4", "raw")
    if engine == "demo":
        on_paid(0, 0)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", path(v["still"]), "-f", "lavfi", "-i", "sine=f=330", "-t", str(seconds),
                        "-vf", "scale=1280:720,format=yuv420p" if wide(v) else "scale=720:1280,format=yuv420p", "-r", "24", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", p], check=True, timeout=180)
        return n
    if engine == "hf":  # MAGI-2: real-looking 1080p from the picture, with its own voice and sound
        hf.run("video", ["--prompt", v["prompt"], "--duration", str(max(4, min(30, int(seconds)))), "--resolution", "1080p", "--aspect_ratio", ratio(v),
                         "--generate_audio", "true", "--start-image", path(v["still"])], v, p, lambda c: on_paid(0, c), v["request_id"])
        return n
    on_paid(round(USD_SECOND * seconds, 3), 0)
    if v["interaction_id"] and v["notes"]:
        body = {"previous_interaction_id": v["interaction_id"], "input": [{"type": "text", "text": "Edit this video. Keep everything else the same. Change: " + v["notes"]}]}
    else:
        body = {"input": [_img(path(v["still"])), {"type": "text", "text": v["prompt"]}]}
    body.update(model=db.get("omni_model"), response_format={"type": "video", "delivery": "uri", "aspect_ratio": ratio(v), "resolution": "720p", "duration": f"{seconds}s"})
    j = _post(body)
    r = _find(j, "video")
    if not r:
        raise EngineError("Google returned no video. The prompt or picture may have been blocked.")
    if j.get("id"):
        db.upd(v["id"], interaction_id=j["id"])
    if r.get("data"):
        open(p, "wb").write(base64.b64decode(r["data"]))
        return n
    fid, h = "files/" + urlparse(r["uri"]).path.split("files/")[-1].split(":")[0].strip("/"), {"x-goog-api-key": db.get("gemini_key")}
    try:
        for _ in range(120):
            st = check(requests.get(f"{GEMINI}/v1beta/{fid}", headers=h, timeout=60)).json().get("state")
            if st == "ACTIVE":
                break
            if st == "FAILED":
                raise EngineError("Google could not finish the video.")
            time.sleep(POLL)
        else:
            raise EngineError("The video took too long.")
        d = check(requests.get(f"{GEMINI}/v1beta/{fid}:download?alt=media", headers=h, timeout=300, stream=True))
        with open(p, "wb") as f:
            for b in d.iter_content(1 << 16):
                f.write(b)
    except requests.RequestException as e:
        raise EngineError(f"The video was made, but the download failed ({type(e).__name__}).")
    return n


def swap(v, photos, engine, on_paid):
    n, p = new(v["id"], "mp4")
    if engine == "demo":
        on_paid(0, 0)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path(v["src"]), "-i", path(photos[0]), "-filter_complex",
                        "[1:v]scale=160:-2[a];[0:v]scale=720:-2[b];[b][a]overlay=20:20,format=yuv420p[v]", "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", p], check=True, timeout=300)
        return n
    hf.run("swap", ["--prompt", v["prompt"], "--video", path(v["src"]), *[x for q in photos for x in ("--image", path(q))]], v, p, lambda c: on_paid(0, c), v["request_id"])
    return n


def genjutsu(v, images, on_paid):
    """Genjutsu: Motion transfer (the pictures move like the video) or Objects swap (the pictures replace things in the video)."""
    n, p = new(v["id"], "mp4")
    if v["engine"] == "demo":
        return swap(v, images, "demo", on_paid)
    args = ["--prompt", v["prompt"], "--video", path(v["src"]), *[x for q in images for x in ("--image", path(q))]]
    if v["gj_res"] in ("480p", "720p", "1080p"):
        args += ["--resolution", v["gj_res"]]
    hf.run(v["gj_mode"], args, v, p, lambda c: on_paid(0, c), v["request_id"])
    return n


RATIOS = {"1:1": 1, "4:5": .8, "5:4": 1.25, "3:4": .75, "4:3": 4 / 3, "2:3": 2 / 3, "3:2": 1.5, "9:16": 9 / 16, "16:9": 16 / 9}


def photo(v, photos, prompt, on_paid):
    """Face swap on a still photo with Nano Banana Pro. The output keeps the shape of the photo."""
    from PIL import Image
    w, h = Image.open(path(v["src"])).size
    shape = min(RATIOS, key=lambda k: abs(RATIOS[k] - w / h))
    n, p = new(v["id"], "png", "photo")
    on_paid(USD_STILL, 0)
    r = _find(_post({"model": db.get("image_model"), "input": [{"type": "text", "text": prompt}, _img(path(v["src"])), *(_img(path(x)) for x in photos[:4])],
                     "response_format": {"type": "image", "aspect_ratio": shape, "image_size": "2K"}}), "image")
    if not r or not r.get("data"):
        raise EngineError("Nano Banana returned no picture. Google may have blocked this photo. Try another photo or add a note.")
    with open(p, "wb") as f:
        f.write(base64.b64decode(r["data"]))
    return n


def reel_host(url):
    u = urlparse(url)
    h = (u.hostname or "").lower()
    return u.scheme == "https" and any(h == x or h.endswith("." + x) for x in HOSTS)


def fetch_reel(v):
    if not reel_host(v["url"]):
        raise EngineError("Only Facebook Reel links are accepted.")
    n, p = new(v["id"], "mp4", "src")
    r = subprocess.run([os.environ.get("YTDLP", "yt-dlp"), "--no-playlist", "--no-warnings", "--max-filesize", "200M", "--socket-timeout", "30",
                        "-f", "b[ext=mp4]/bv*[ext=mp4]+ba[ext=m4a]/b", "--merge-output-format", "mp4", "-o", p, "--", v["url"]],
                       capture_output=True, text=True, timeout=400)
    if r.returncode or not os.path.exists(p):
        raise EngineError("The Reel could not be downloaded. It may be private, or Facebook changed the page. Upload the video instead.")
    return n
