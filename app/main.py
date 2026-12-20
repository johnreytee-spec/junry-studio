import gzip, hmac, io, json, logging, os, re, secrets, subprocess, threading, time, uuid
from datetime import datetime, timedelta
from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, session, url_for
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from werkzeug.security import check_password_hash, generate_password_hash
from . import buffer, db, designs, editor, engines, hf, lotto, music, script, telegram, voice, worker, writer
from .common import EngineError

register_heif_opener()  # iPhone photos
db.init()
app = Flask(__name__)
if not db.get("secret"):
    db.put("secret", secrets.token_hex(32))
app.secret_key = db.get("secret")
app.config.update(MAX_CONTENT_LENGTH=250 << 20, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1", PERMANENT_SESSION_LIFETIME=30 * 86400)
PASSWORD = os.environ.get("ADMIN_PASSWORD", "")  # optional; normally set by the owner on first open
if PASSWORD and len(PASSWORD) < 10:
    raise SystemExit("ADMIN_PASSWORD must be at least 10 characters")
if not PASSWORD and not db.get("pw_hash") and not db.get("setup_code"):
    db.put("setup_code", secrets.token_hex(5))


def needs_setup():
    return not PASSWORD and not db.get("pw_hash")


def password_ok(x):
    if PASSWORD:
        return hmac.compare_digest(x.encode(), PASSWORD.encode())
    return bool(db.get("pw_hash")) and check_password_hash(db.get("pw_hash"), x)


_fails = []
LABEL = {"choosing": "Choose a character", "queued": "In queue", "making_still": "Making image", "still_review": "Check the image", "generating": "Making video",
         "waiting_flow": "Waiting for Flow clip", "waiting_pc": "Your PC is making it", "review": "For approval", "approved": "Sending to Buffer", "scheduled": "Scheduled", "rejected": "Rejected",
         "failed": "Failed", "post_failed": "Not posted", "expired": "Draw has passed"}


@app.before_request
def guard():
    if request.endpoint in ("login", "setup", "static", "health"):
        return
    if request.path.startswith("/api/pc/"):  # the runner on his PC: its own key, no browser session
        k = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not db.get("pc_token") or not hmac.compare_digest(k.encode(), db.get("pc_token").encode()):
            abort(401)
        return
    if not session.get("ok"):
        return redirect(url_for("login"))
    if request.method == "POST" and not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
        abort(400, "This page is out of date. Refresh and try again.")


@app.after_request
def headers(r):
    if request.headers.get("X-Up") and r.status_code == 302:  # an upload sent by script: it opens the page itself, message included
        r = app.response_class(json.dumps({"to": r.headers["Location"]}), mimetype="application/json")
    r.headers.update({"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
    p = request.path
    if r.status_code in (200, 206, 304) and p.startswith("/static/"):  # icons, fonts and thumbnails: kept on the phone, the ?v= in each link changes when they do
        r.headers["Cache-Control"] = "public, max-age=31536000, immutable" if request.args.get("v") else "public, max-age=86400"
    elif r.status_code in (200, 206, 304) and p.startswith("/media/"):  # every made file gets a new name
        r.headers["Cache-Control"] = "private, no-cache"
    elif (r.status_code == 200 and not r.direct_passthrough and "gzip" in request.headers.get("Accept-Encoding", "")
          and r.mimetype in ("text/html", "text/css", "application/json", "application/javascript", "text/javascript")
          and "Content-Encoding" not in r.headers):
        body = r.get_data()
        if len(body) > 1400:  # pages load faster on mobile data
            r.set_data(gzip.compress(body, 5))
            r.headers["Content-Encoding"] = "gzip"
            r.headers["Vary"] = "Accept-Encoding"
    return r


def thumbs_v():
    """Changes whenever the template pictures are made again, so phones fetch the new ones."""
    d = os.path.join(app.static_folder, "t")
    try:
        return str(int(max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d))))
    except (OSError, ValueError):
        return "1"


TV = thumbs_v()


@app.context_processor
def common():
    n = {r["s"]: r["n"] for r in db.rows("SELECT CASE kind WHEN 'swap' THEN 1 WHEN 'photo' THEN 2 ELSE 0 END s, COUNT(*) n FROM videos WHERE status IN ('still_review','waiting_flow','review','choosing') GROUP BY s")}
    st = setup_steps()
    left = sum(not x["ok"] and not x.get("optional") for x in st)
    return dict(wide=designs.wide, nav=dict(home=n.get(0, 0), swap=n.get(1, 0), faceswap=n.get(2, 0), settings=left), setup_done=sum(x["ok"] for x in st), setup_all=len(st), csrf=session.get("csrf"), LABEL=LABEL, when=worker.when, running=db.flag("running"), test_mode=db.flag("test_mode"), tg_bot=db.get("tg_bot"), loads=json.loads, stamp=stamp(), tv=TV)


def stamp():
    editor.login_check()
    r = db.one("SELECT COUNT(*) n, MAX(updated) u FROM videos")
    return f"{r['n']}-{r['u']}-{db.get('running')}-{db.get('tg_chat')}-{db.get('hf_ok')}-{db.get('gpt_ok')}"


app.get("/stamp", endpoint="stamp_route")(stamp)
app.get("/health", endpoint="health")(lambda: "ok")


@app.route("/login", methods=["GET", "POST"])
def login():
    if needs_setup():
        return redirect(url_for("setup"))
    if request.method == "POST":
        _fails[:] = [t for t in _fails if t > time.time() - 900]
        if len(_fails) >= 10:
            flash("Too many wrong attempts. Wait 15 minutes.", "bad")
        elif password_ok(request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(ok=True, csrf=secrets.token_hex(16))
            return redirect("/")
        else:
            _fails.append(time.time())
            flash("Wrong password.", "bad")
    return render_template("login.html")


@app.route("/setup", methods=["GET", "POST"])
def setup():
    """First open only. The one-time code is in the container log, so a stranger who finds the address cannot claim the app."""
    if not needs_setup():
        return redirect(url_for("login"))
    if request.method == "POST":
        _fails[:] = [t for t in _fails if t > time.time() - 900]
        pw = request.form.get("password", "")
        if len(_fails) >= 10:
            flash("Too many wrong attempts. Wait 15 minutes.", "bad")
        elif not hmac.compare_digest(request.form.get("code", "").strip().encode(), db.get("setup_code").encode()):
            _fails.append(time.time())
            flash("Wrong setup code.", "bad")
        elif len(pw) < 10:
            flash("The password must be at least 10 characters.", "bad")
        elif pw != request.form.get("again"):
            flash("The passwords do not match.", "bad")
        else:
            db.put("pw_hash", generate_password_hash(pw))
            db.put("setup_code", "")
            flash("All set. Log in with your password.")
            return redirect(url_for("login"))
    return render_template("setup.html")


def back(msg, cat="ok", to="/"):
    flash(msg, cat)
    return redirect(to)


def avatars():
    return [db.avatar(r["id"]) for r in db.rows("SELECT id FROM avatars WHERE active=1 ORDER BY name")]


def lists(where):
    q = lambda s, o="id", n=40: db.rows(f"SELECT * FROM videos WHERE {where} AND status IN ({s}) ORDER BY {o} LIMIT {n}")
    waiting = q("'queued','making_still','generating','waiting_pc','approved'")
    busy = lambda v: v["status"] in ("making_still", "generating", "waiting_pc") or v["status"] == "queued" and (v["kind"] != "lotto" or v["still_ok"])
    pc = live_progress()
    return dict(progress=lambda i: pc.get(i) or worker.progress(i), active=[v for v in waiting if busy(v)], review=q("'still_review','waiting_flow','review','choosing'", "id DESC"), trouble=q("'failed','post_failed'", "id DESC"), queue=[v for v in waiting if not busy(v)],
                later=[v for v in q("'scheduled'", "slot_at DESC") if v["slot_at"] > time.time()], rejected=q("'rejected'", "updated DESC", 5),
                avatars=[a for a in avatars() if a["images"]], names={a["id"]: a["name"] for a in avatars()})


@app.get("/")
def home():
    d = lists("kind NOT IN ('swap','photo')")
    engine, sec = worker.script_engine(), int(db.get("duration"))
    cost = "Uses your Higgsfield credits" if engine == "hf" else f"About ${engines.USD_STILL + engines.USD_SECOND * sec:.2f} per video, charged by Google"
    mode = session.pop("mode", "") or ("hf" if engine == "hf" else "pc" if engine in ("pc", "") else "auto")
    day0 = datetime.now(worker.tz()).date()
    return render_template("home.html", page="home", mode=mode, today=day0.isoformat(), today_max=(day0 + timedelta(days=60)).isoformat(), cost=cost, draft=session.pop("draft", ""), point=db.flag("point"), max_words=script.words_limit(sec),
                           layout=worker.style(), designs=designs.ALL, theme=worker.theme(), hooks=worker.looks.lines("hooks"), tags=worker.looks.lines("tags"), lang=db.get("lang"), patterns=lotto.PATTERNS,
                           swatches=[(k, l, *("#%02x%02x%02x" % lotto.THEMES[k][x] for x in ("top", "low", "line"))) for k, l in COLORS if k in lotto.THEMES],
                           need="me" if not worker.lotto_avatar() else "" if engine and engine != "pc" or db.get("gemini_key") else "key", pc_on=worker.pc_online(), pc_ready=bool(db.get("pc_token")), hf_ok=bool(db.get("hf_ok")), pc_paused=db.get("pc_paused"), **d)


def save_key(k):
    """Error text, or empty when saved."""
    if not k:
        return "Paste the key first."
    if len(k) < 30 or not k.isascii() or any(c.isspace() for c in k) or password_ok(k):  # never send a stray password to Google
        return "That does not look like a Gemini API key. A key is about 39 characters or longer. Copy it from Google AI Studio."
    if engines.key_works(k) is False:
        return "Google did not accept this key. Copy the whole key again."
    db.put("gemini_key", k)
    return ""


@app.post("/script")
def go():
    text, k = request.form.get("script", ""), request.form.get("gemini_key", "").strip()
    clip, bad = "", ""
    if request.form.get("mode") == "flow":
        up = request.files.get("clip")
        if not up or not up.filename:
            bad = "Choose your Flow video first."
        elif not text.strip():
            bad = "Paste a script first."
        else:
            clip, bad = save_clip(up, lo=3, hi=60, why="Use a video of 3 to 60 seconds.")
    elif request.form.get("mode") != "pc" and k:
        bad = save_key(k)
    i, err = (0, bad) if bad else worker.add_script(text, request.form.get("layout", ""), request.form.get("theme", ""), request.form.get("hook", ""), request.form.get("draw", 0, int), clip or "",
                                                     "pc" if request.form.get("mode") == "pc" else "hf" if request.form.get("mode") == "hf" else "omni" if request.form.get("mode") == "auto" and db.get("gemini_key") else "",
                                                     request.form.get("day", ""))
    if not i:
        session["mode"] = request.form.get("mode", "")
        if clip:
            os.remove(engines.path(clip))
        session["draft"] = text[:1500]  # never make him paste it again
        return back(err, "bad")
    if request.form.get("mode") == "pc" and not worker.pc_online():
        return back(f"#{i} is waiting for your PC. Turn on your PC and start the runner (Setup, step 4).")
    return back(f"Making #{i} now." + (" I will send it to Telegram when it is done." if db.get("tg_chat") else " It will show up here when it is done."))


def choice():
    """What the Home form has selected right now."""
    f = request.form
    lay = f.get("layout") if f.get("layout") in designs.ALL else "red"
    boxed, y = designs.wide(lay), designs.clip_top(lay)
    text, theme = f.get("script", "").strip()[:1500], f.get("theme", "")
    picks, now, pick = script.read(text)[0], datetime.now(worker.tz()), f.get("draw", 0, int)
    on = worker.pick_day(f.get("day", ""))
    hook = script.rows(f.get("hook", "")) or script.headline(text) or "Guide / Hearing"
    return lay, boxed, y, text, theme, picks, now, pick, hook, on


def stand_in(boxed, size):
    """His latest picture of the right shape, or a friendly placeholder."""
    last = next((v["still"] for v in db.rows("SELECT still,layout FROM videos WHERE kind!='swap' AND still!='' AND is_test=0 ORDER BY id DESC LIMIT 20")
                 if designs.wide(v["layout"]) == boxed and os.path.exists(engines.path(v["still"]))), None)
    if last:
        pic = ImageOps.fit(Image.open(engines.path(last)).convert("RGB"), size, centering=(.5, .3))
    else:
        pic = Image.new("RGB", size, (206, 194, 255))
        k = int(size[1] * (.62 if boxed else .25))
        face = Image.open(os.path.join(app.static_folder, "i", "face.webp")).convert("RGBA").resize((k, k))
        pic.paste(face, ((size[0] - k) // 2, (size[1] - k) // 2 if boxed else int(size[1] * .16)), face)
    return pic


@app.post("/flow")
def flow_prompts():
    """What to paste in Google Flow so the clip matches the script and the chosen template."""
    lay, boxed, y, text, *_ = choice()
    a = worker.lotto_avatar()
    if not a:
        return {"error": "Add your photo in Characters first."}, 400
    look = worker.looks.pick()
    cap = min(10, int(db.get("duration")))
    tongue = script.lang(text, db.get("lang"))
    spoken = script.spoken(text, tongue, db.get("num_style"), db.flag("point"))
    sec = script.seconds(spoken, cap) or cap
    return dict(seconds=sec, ratio="16:9 landscape" if boxed else "9:16 portrait", place=look["place"].split("|")[0].strip(), wear=look["outfit"], film=worker.looks.film(look)["name"], long=not script.seconds(spoken, cap), photo=f"/media/{a['images'][0]}",
                picture=worker.looks.still_prompt(look, min(5, len(a["images"])), "", boxed),
                video=worker.looks.video_prompt(spoken, a, sec, tongue, "", look, db.flag("point")), says=spoken)


@app.post("/write")
def write_line():
    if request.form.get("lang") in ("tagalog", "bisaya"):
        db.put("lang", request.form["lang"])
    return {"line": writer.line()}


@app.post("/preview")
def preview():
    """The overlay exactly as it will be burned in."""
    lay, boxed, y, text, theme, picks, now, pick, hook, on = choice()
    p = engines.path(f"pv-{uuid.uuid4().hex}.png")
    try:
        designs.render(lay, p, script.strip(text, picks, now, pick, on), picks, hook, theme, "" if picks else script.closing(text))
        top = Image.open(p).convert("RGBA").resize((432, 768))
    finally:
        if os.path.exists(p):
            os.remove(p)
    box = (0, round(y * .4), 432, round((y + 608) * .4)) if boxed else (0, 0, 432, 768)
    pic = stand_in(boxed, (box[2] - box[0], box[3] - box[1]))
    out = Image.new("RGB", (432, 768))
    out.paste(pic, box[:2])
    out.paste(top, (0, 0), top)
    b = io.BytesIO()
    out.save(b, "JPEG", quality=88)
    return b.getvalue(), 200, {"Content-Type": "image/jpeg", "Cache-Control": "no-store", "X-Draw": str(script.draw_hour(text, picks, now, pick))}


_playing = threading.Semaphore(1)


@app.post("/motion")
def moving():
    """A short clip of the same overlay, made by the same code as the real video."""
    lay, boxed, y, text, theme, picks, now, pick, hook, on = choice()
    if not _playing.acquire(timeout=20):
        return "busy", 429
    n = engines.path(f"pv-{uuid.uuid4().hex}")
    try:
        stand_in(boxed, (720, 406) if boxed else (720, 1280)).save(n + ".jpg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", n + ".jpg", "-t", "5", "-r", "24", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", n + ".mp4"], check=True, timeout=60)
        lotto.burn(n + ".mp4", n + "o.mp4", script.strip(text, picks, now, pick, on), picks, hook, lay, None, theme, "" if picks else script.closing(text), small=True)
        with open(n + "o.mp4", "rb") as f:
            return f.read(), 200, {"Content-Type": "video/mp4", "Cache-Control": "no-store"}
    finally:
        _playing.release()
        for e in (".jpg", ".mp4", "o.mp4"):
            if os.path.exists(n + e):
                os.remove(n + e)


@app.get("/progress")
def live_progress():
    out = {}
    for v in db.rows("SELECT id,status,still_ok,raw,retry_at,pc_step,pc_claimed FROM videos WHERE status IN ('queued','making_still','generating','waiting_pc')"):
        if v["status"] == "waiting_pc":
            what = {"still": "your picture", "video": "the video", "photo": "the face swap"}.get(v["pc_step"], "it")
            busy = v["pc_claimed"] > time.time() - worker.PC_STALE
            other = worker.pc_busy()
            took = max(0, time.time() - v["pc_claimed"])
            lo, hi, need = {"still": (8, 40, 70), "video": (45, 88, 170), "photo": (10, 85, 90)}.get(v["pc_step"], (10, 80, 120))
            left = max(0, need - took)
            out[v["id"]] = dict(pct=round(lo + (hi - lo) * min(1, took / need)) if busy else 5,
                                label=(f"Your PC is making {what} in Google Flow" + (f", about {max(1, round(left / 60))} min left" if left > 20 else ", almost done")) if busy else f"In line. Your PC is busy with #{other['id']}." if other
                                else "Waiting for your PC" if worker.pc_online() else "Waiting for your PC. Turn it on and start the runner.")
            continue
        p = worker.progress(v["id"])
        if v["status"] == "queued":
            p = dict(pct=25, label="Starting the video") if v["still_ok"] and not v["raw"] and p else dict(pct=0, label="Waiting to try again. It starts by itself." if (v["retry_at"] or 0) > time.time() else "In line. It starts by itself.")
        out[v["id"]] = p or dict(pct=1, label="Starting")
    return out


@app.get("/swap")
def swap_page():
    return render_template("swap.html", page="swap", hf_ok=db.get("hf_ok"), gj=session.pop("gj", "motion"), **lists("kind='swap'"))


def save_clip(f, **limits):
    if not f or not f.filename.lower().endswith((".mp4", ".mov", ".m4v")):
        return None, "Only MP4 or MOV videos are accepted."
    n, p = engines.new(0, "mp4", "up")
    f.save(p)
    bad = worker.clip_error(p, **limits)
    if bad:
        os.remove(p)
        return None, bad
    return n, None


@app.post("/swap")
def swap():
    ids = [a["id"] for a in avatars() if str(a["id"]) in request.form.getlist("avatar") and a["images"]]
    url, f, cap = request.form.get("url", "").strip(), request.files.get("clip"), request.form.get("caption", "")
    mode = request.form.get("mode", "") if request.form.get("mode") in ("motion", "object") else ""
    if mode:
        session["gj"] = mode
        top = 49 if mode == "motion" else 30
        pics = [n for n in (save_photo(x) for x in request.files.getlist("pics")[:top]) if n]
        if not ids and not pics:
            return back("Add at least one picture of a character or object.", "bad", to="/swap")
        if len(ids) + len(pics) > top:
            return back(f"Use up to {top} pictures in total.", "bad", to="/swap")
        res = request.form.get("res", "720p") if request.form.get("res") in ("480p", "720p", "1080p") else "720p"
        prompt = request.form.get("prompt", "") if request.form.get("use_prompt") else ""
        kw = dict(caption=cap, mode=mode, res=res, imgs=pics, prompt=prompt)
        if f and f.filename:
            n, bad = save_clip(f)
            if bad:
                return back(bad, "bad", to="/swap")
            i = worker.add_swap(ids, src=n, **kw)
        elif engines.reel_host(url):
            i = worker.add_swap(ids, url=url, **kw)
        else:
            return back("Add the reference video: upload one or paste a Reel link.", "bad", to="/swap")
        return back(f"Added to the queue as #{i}." + ("" if db.get("hf_ok") or db.flag("test_mode") else " It waits until Higgsfield is connected in Setup."), to="/swap")
    if not ids:
        return back("Choose at least one character.", "bad", to="/swap")
    if f and f.filename:
        n, bad = save_clip(f)
        if bad:
            return back(bad, "bad", to="/swap")
        i = worker.add_swap(ids[:10], src=n, caption=cap)
    elif engines.reel_host(url):
        i = worker.add_swap(ids[:10], url=url, caption=cap)
    else:
        return back("Paste a Facebook Reel link or upload a video.", "bad", to="/swap")
    return back(f"Added to the queue as #{i}.", to="/swap")


@app.get("/faceswap")
def faceswap_page():
    key = bool(db.get("gemini_key"))
    fm = db.get("fs_mode") or "pc"
    return render_template("faceswap.html", page="faceswap", key=key, mode=fm if fm in ("pc", "flow") or key else "pc", pc_on=worker.pc_online(), prompt=worker.looks.photo_prompt(),
                           me=db.get("lotto_avatar"), usd=engines.USD_STILL, **lists("kind='photo'"))


def save_photo(f):
    """Any phone photo, saved upright as JPEG. None when it is not a picture."""
    if not f or not f.filename:
        return None
    try:
        im = ImageOps.exif_transpose(Image.open(f.stream)).convert("RGB")
    except Exception:
        return None
    im.thumbnail((2048, 2048))
    n, p = engines.new(0, "jpg", "up")
    im.save(p, quality=92)
    return n


@app.post("/faceswap")
def faceswap():
    a = next((x for x in avatars() if str(x["id"]) == request.form.get("avatar") and x["images"]), None)
    mode = request.form.get("mode", "pc")
    flow = mode == "flow"
    if not a:
        return back("Choose a character.", "bad", to="/faceswap")
    if not request.form.get("consent"):
        return back("Tick the box to confirm you may use this photo.", "bad", to="/faceswap")
    db.put("fs_mode", mode if mode in ("pc", "flow", "auto") else "pc")
    src = save_photo(request.files.get("photo"))
    if flow:
        res = save_photo(request.files.get("result"))
        if not res:
            return back("Choose the finished photo from Flow. Use JPG, PNG, WEBP or HEIC.", "bad", to="/faceswap")
        i = db.add(kind="photo", status="review", engine="flow", avatars=json.dumps([a["id"]]), src=src or "", file=res, notes=request.form.get("notes", "").strip()[:300], title="Face swap")
        return back(f"Saved as #{i}.", to="/faceswap")
    if not src:
        return back("That file is not a photo. Use JPG, PNG, WEBP or HEIC.", "bad", to="/faceswap")
    n = src
    i = worker.add_photo(a["id"], n, request.form.get("notes", ""), "pc" if mode == "pc" else "")
    if mode == "pc":
        return back(f"Added as #{i}. " + ("Your PC is making it in Google Flow." if worker.pc_online() else "It starts when your PC and the runner are on."), to="/faceswap")
    return back(f"Added as #{i}. It takes about a minute.", to="/faceswap")


# ---------- the runner on his PC ----------

def runner_sha():
    import hashlib
    with open(os.path.join(RUNNER, "runner.py"), "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


@app.get("/api/pc/next")
def pc_next():
    v = worker.pc_next()
    return {"job": worker.pc_job(v) if v else None, "wait": 20, "runner": runner_sha()}


@app.get("/api/pc/runner.py")
def pc_runner_py():
    """The newest runner: the PC updates itself when Flow changes and the fix is here."""
    return send_from_directory(RUNNER, "runner.py", mimetype="text/plain", max_age=0)


@app.post("/pc/resume")
def pc_resume():
    worker.pc_resume()
    return back("Video making is on again.", to="/")


@app.get("/api/pc/file/<name>")
def pc_file(name):
    if name != os.path.basename(name) or not db.one("SELECT id FROM videos WHERE status='waiting_pc' AND (still=? OR src=?)", name, name) and not any(name in a["images"] for a in avatars()) \
            and not any(x["file"] == name for x in worker.looks.place_photos()):
        abort(404)
    return send_from_directory(db.MEDIA, name)


@app.post("/api/pc/music")
def pc_music():
    f = request.files.get("file")
    if not f or not f.filename:
        abort(400)
    name = (request.form.get("name") or "").strip()[:50]
    if name:
        f.filename = name + os.path.splitext(f.filename)[1]
    try:
        return {"ok": True, "name": music.add(f)}
    except EngineError as e:
        return {"error": str(e)}, 400


@app.post("/api/pc/<int:i>/done")
def pc_done(i):
    v, f = db.video(i), request.files.get("file")
    if not v or not f:
        abort(400)
    step = request.form.get("step", "")
    if step == "video":
        n, bad = save_clip(f, lo=2, hi=60, why="Flow sent a clip of the wrong length.")
        if bad:
            worker.pc_failed(i, bad)
            return {"error": bad}, 400
    else:
        n = save_photo(f)
        if not n:
            worker.pc_failed(i, "Flow sent something that is not a picture.")
            return {"error": "not a picture"}, 400
    err = worker.pc_done(i, step, n)
    if err:
        os.remove(engines.path(n))
        return {"error": err}, 409
    return {"ok": True}


@app.post("/api/pc/<int:i>/fail")
def pc_fail(i):
    worker.pc_failed(i, request.form.get("error", ""))
    return {"ok": True}


RUNNER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "pc_runner")


@app.get("/pc/runner.zip")
def pc_runner():
    """The runner for his PC, with this site's address and key already filled in."""
    import zipfile
    if not db.get("pc_token"):
        db.put("pc_token", secrets.token_urlsafe(32))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(RUNNER)):
            z.write(os.path.join(RUNNER, f), "JunryStudioRunner/" + f)
        z.writestr("JunryStudioRunner/config.json", json.dumps({"server": request.host_url.rstrip("/").replace("http://", "https://"), "token": db.get("pc_token"), "project": ""}, indent=2))
    return b.getvalue(), 200, {"Content-Type": "application/zip", "Content-Disposition": "attachment; filename=JunryStudioRunner.zip", "Cache-Control": "no-store"}


@app.post("/rejected/delete")
def delete_rejected():
    swaps = request.form.get("swap") == "1"
    n = sum(worker.delete(v["id"]) for v in db.rows("SELECT id FROM videos WHERE status='rejected' AND (kind='swap')=?", int(swaps)))
    return back(f"Deleted {n} {'video' if n == 1 else 'videos'}.", to="/swap" if swaps else "/")


@app.post("/videos/<int:i>/<act>")
def act(i, act):
    v = db.video(i) or abort(404)
    to = {"swap": "/swap", "photo": "/faceswap"}.get(v["kind"], "/")
    if act in ("approve", "now"):
        if v["status"] == "review" and "caption" in request.form:
            db.upd(i, caption=request.form["caption"].strip())
        return back(worker.approve(i, act == "now"), to=to)
    if act == "still":
        return back(worker.approve_still(i), to=to)
    if act == "delete":
        return back(*(("Deleted.", "ok") if worker.delete(i) else ("This video cannot be deleted now.", "bad")), to=to)
    if act == "reject":
        return back(worker.reject(i), to=to)
    if act == "recreate":
        return back(worker.recreate(i, request.form.get("notes", ""), request.form.get("layout", "")), to=to)
    if act == "repost":
        return back(worker.retry_post(i), to=to)
    if act == "choose":
        return back(worker.choose(i, request.form.get("avatar", 0, int)), to=to)
    if act == "clip":
        n, bad = save_clip(request.files.get("clip"))
        if bad:
            return back(bad, "bad", to=to)
        if v["kind"] == "swap" and v["status"] == "failed":
            db.upd(i, src=n)
            return back(worker.recreate(i), to=to)
        return back(worker.attach_clip(i, n), to=to)
    abort(404)


@app.get("/media/<path:name>")
def media(name):
    return send_from_directory(db.MEDIA, name, conditional=True)


@app.post("/power")
def power():
    if db.flag("running"):
        db.put("running", 0)
        return back("Stopped. Videos already in Buffer will still post on time.", to="/videos")
    db.put("lotto_on", 1)  # Start is the only switch
    if worker.missing():
        return back("Setup is not finished yet.", "bad", to="/videos")
    db.put("running", 1)
    db.put("fail_streak", 0)
    return back("Autopilot is running.", to="/videos")


@app.get("/avatars")
def avatar_page():
    return render_template("avatars.html", page="avatars", items=avatars(), e=db.avatar(request.args.get("edit", 0, int)), me=db.get("lotto_avatar"))


@app.post("/avatars")
def save_avatar():
    f, i = request.form, request.form.get("id", 0, int)
    old, name = db.avatar(i), f.get("name", "").strip()
    if not name:
        return back("Enter a name.", "bad", "/avatars")
    if "consent" not in f:
        return back("Confirm that this is your face, an AI character, or someone who gave you permission.", "bad", "/avatars")
    imgs = list(old["images"]) if old else []
    for u in request.files.getlist("images"):
        if not u.filename or len(imgs) >= 10:
            continue
        try:
            im = ImageOps.exif_transpose(Image.open(u.stream)).convert("RGB")
        except Exception:
            return back("One photo could not be read. Try a different one.", "bad", "/avatars")
        im.thumbnail((2048, 2048))
        n = f"avatar-{uuid.uuid4().hex[:10]}.jpg"
        im.save(os.path.join(db.MEDIA, n), quality=94)
        imgs.append(n)
    vals = (name, f.get("voice", "").strip(), f.get("language", "").strip(), json.dumps(imgs))
    if old:
        db.run("UPDATE avatars SET name=?,voice=?,language=?,images=? WHERE id=?", *vals, i)
    else:
        i = db.run("INSERT INTO avatars(name,voice,language,images) VALUES(?,?,?,?)", *vals)[0]
    mine = db.avatar(int(db.get("lotto_avatar") or 0))
    if "me" in f and not (mine and mine["active"]):  # the lotto face is the owner's; another character can never take it over
        db.put("lotto_avatar", i)
    return back(f"{name} is saved." + ("" if imgs else " Add a photo before using this character."), to="/avatars")


def forget_photos(names):
    for n in names:
        try:
            os.remove(os.path.join(db.MEDIA, n))
        except FileNotFoundError:
            pass


@app.post("/avatars/<int:i>/photo")
def photo(i):
    a = db.avatar(i) or abort(404)
    main, drop = request.form.get("main"), request.form.get("drop")
    if main in a["images"]:
        a["images"].sort(key=lambda x: x != main)
    elif drop in a["images"]:
        a["images"].remove(drop)
        forget_photos([drop])
    db.run("UPDATE avatars SET images=? WHERE id=?", json.dumps(a["images"]), i)
    return back("Photos updated.", to=f"/avatars?edit={i}")


@app.post("/avatars/<int:i>/delete")
def del_avatar(i):
    a = db.avatar(i) or abort(404)
    busy = [v for v in db.rows("SELECT id,avatars FROM videos WHERE status IN ('making_still','generating')") if i in json.loads(v["avatars"])]
    if busy:
        return back(f"A video with {a['name']} is still being made. Try again when it is done.", "bad", "/avatars")
    for v in db.rows("SELECT id,avatars FROM videos WHERE status='queued'"):
        if i in json.loads(v["avatars"]):
            db.move(v["id"], "queued", "rejected", error="Its character was deleted.")
    db.run("UPDATE avatars SET active=0, images='[]' WHERE id=?", i)
    forget_photos(a["images"])
    if db.get("lotto_avatar") == str(i):
        db.put("lotto_avatar", "")
    return back(f"{a['name']} and their photos were deleted.", to="/avatars")


COLORS = (("mix", "Random"), ("blue", "Blue and red"), ("red", "Red and blue"), ("yellow", "Yellow and green"), ("green", "Green and yellow"), ("purple", "Purple and orange"),
          ("orange", "Orange and blue"), ("gold", "Yellow and red"), ("navy", "Navy and green"), ("pasko", "Red and green (Christmas)"), ("sunset", "Blue and purple"))


def setting_values():
    s = {k: db.get(worker.looks.key(k)) for k in db.defaults()}
    return s, {k: bool(s.pop(k)) for k in ("gemini_key", "tg_token", "buffer_key", "el_key")}


def setup_steps():
    steps = [dict(title="Your photos", icon="face", why="The face used in every lotto video", ok=bool(worker.lotto_avatar())),
             dict(title="Telegram", icon="phone", why="Where you approve videos", ok=bool(db.get("tg_chat"))),
             dict(title="Facebook page", icon="horn", why="Where videos are posted, through Buffer", ok=bool(db.jget("buffer_channels"))),
             dict(title="Make the videos", icon="banana", why="Google Flow on your PC, or a Gemini key", ok=bool(db.get("gemini_key") or db.get("pc_seen"))),
             dict(title="Higgsfield", icon="swap", why="Swaps faces in Reels", ok=bool(db.get("hf_ok")), optional=db.get("engine") != "hf"),
             dict(title="ChatGPT (GPT Astra)", icon="robot", why="Edits videos and checks for mistakes", ok=bool(db.get("gpt_ok")), optional=True),
             dict(title="ElevenLabs voice", icon="horn", why="Gives your videos your real voice", ok=bool(db.get("el_key") and db.get("el_voice")), optional=True)]
    return steps


@app.get("/settings")
def settings():
    editor.login_check()
    s, has = setting_values()
    n, sec = len(worker.times("lotto_slots")), int(s["duration"])
    usd = engines.USD_STILL + engines.USD_SECOND * sec
    steps, ids = setup_steps(), ("me", "telegram", "buffer", "gemini", "higgsfield", "astra", "voice")
    left = [i for i, x in zip(ids, steps) if not x["ok"] and not x.get("optional")]
    want = request.args.get("open")
    return render_template("settings.html", page="settings", s=s, has=has, pc_on=worker.pc_online(), pc_seen=worker.when(float(db.get("pc_seen") or 0)) if db.get("pc_seen") else "", steps=steps, left=left, done_n=sum(x["ok"] for x in steps), open=want if want in ids else (left or [""])[0],
                           channels=db.jget("buffer_all"), chosen=db.jget("buffer_channels"), usd=usd, month=usd * n * 30, n=n, voices=db.jget("el_voices"), login_url=hf._login.get("url"), gpt=editor._login)


@app.get("/videos")
def video_settings():
    slots = [dict(t=t, v=db.one("SELECT * FROM videos WHERE kind='lotto' AND slot_at=?", t), draw=lotto.short(lotto.next_draw(t, worker.tz()))) for t in worker.upcoming("lotto_slots", len(worker.times("lotto_slots")), worker.day_start() - 1)]
    return render_template("videos.html", page="videos", snaps=worker.looks.place_photos(), tg_ready=bool(db.get("tg_token")), tg_bot=db.get("tg_bot"), s=setting_values()[0], colors=COLORS, designs=designs.ALL, slots=slots, tracks=music.tracks(True), lotto_on=db.flag("lotto_on"), missing=worker.missing(),
                           n=len(worker.times("lotto_slots")), day=len(worker.times("lotto_slots")) * (engines.USD_STILL + engines.USD_SECOND * int(db.get("duration"))))


def parse_times(xs):
    out = []
    for x in xs:
        if x:
            h, m = map(int, x.split(":")[:2])
            if not (0 <= h < 24 and 0 <= m < 60):
                raise ValueError
            out.append(f"{h:02d}:{m:02d}")
    return ",".join(sorted(set(out)))


@app.post("/places/photos")
def place_photos_add():
    """His own photos of real places in Cebu. Each new picture is made in front of one of them."""
    name = re.sub(r"\s+", " ", request.form.get("name", "")).strip(" |")[:80]
    if not name:
        return back("Write the name of the place first, for example Temple of Leah, Busay.", "bad", to="/videos#looks")
    got = [n for n in (save_photo(f) for f in request.files.getlist("photos")[:10]) if n]
    if not got:
        return back("Choose one or more photos of the place.", "bad", to="/videos#looks")
    scene = request.form.get("scene", "outside") if request.form.get("scene") in ("outside", "beach", "inside") else "outside"
    db.put("place_photos", json.dumps(db.jget("place_photos") + [{"file": n, "name": name, "scene": scene} for n in got]))
    return back(f"Added {len(got)} photo{'s' if len(got) > 1 else ''} of {name}.", to="/videos#looks")


@app.post("/places/photos/delete")
def place_photos_delete():
    f = request.form.get("file", "")
    keep = [x for x in db.jget("place_photos") if x["file"] != f]
    if len(keep) != len(db.jget("place_photos")) and f == os.path.basename(f) and os.path.exists(engines.path(f)):
        os.remove(engines.path(f))
    db.put("place_photos", json.dumps(keep))
    return back("Removed.", to="/videos#looks")


@app.post("/lab/voices")
def lab_voices():
    """Voice lab: the same Bisaya line in each Filipino voice, measured for feeling and clarity."""
    from . import voice
    if voice.LAB["running"]:
        return {"running": True}
    ids = [x for x in request.form.getlist("ids") if x] or [v["id"] for v in db.jget("el_voices") if v.get("mine")]
    voice.lab_run(ids[:12], request.form.get("line") or voice.LAB_LINE)
    return {"started": len(ids[:12])}


@app.get("/lab/voices")
def lab_voices_get():
    from . import voice
    return {"running": voice.LAB["running"], "rows": voice.LAB["rows"]}


@app.post("/settings/<part>")
def save_settings(part):
    f = request.form
    def ok(m="Saved.", c="ok"):
        if part in ("schedule", "design", "looks", "engine", "reel", "rules", "channel"):
            return back(m, c, "/videos#" + part)
        here = {"channels": "buffer"}.get(part, part)
        # After a finished step, open the next one; after an error or a half-done step, stay.
        return back(m, c, "/settings" if m == "Saved." else f"/settings?open={here}#{here}")
    if part == "mode":
        was = db.flag("test_mode")
        db.put("test_mode", int(f.get("test_mode") == "1"))
        if was and not db.flag("test_mode"):
            # Test clips must not hold real posting times or use up today's limit.
            db.run("UPDATE videos SET status=CASE kind WHEN 'swap' THEN 'rejected' ELSE 'expired' END, slot_at=0 WHERE (is_test=1 OR status='queued' AND kind='lotto') AND status NOT IN ('expired')")
            db.run("DELETE FROM spend WHERE is_test=1")
            if worker.missing():
                db.put("running", 0)
    elif part == "engine":
        if f.get("engine") not in engines.ENGINES:
            abort(400)
        db.put("engine", f["engine"])
        for k in ("still_gate", "gpt_on", "no_dead_air"):
            db.put(k, int(k in f))
        db.put("max_credits", min(1000, max(1, f.get("max_credits", 80, int))))
        db.put("daily_cap", min(50, max(1, f.get("daily_cap", 8, int))))
        db.put("duration", min(15, max(6, f.get("duration", 10, int))))
    elif part == "pc":
        db.put("pc_token", secrets.token_urlsafe(32))
        db.put("engine", "pc")
        return back("New runner key made. Download the runner again; the old one stops working.", "ok", "/settings?open=gemini#gemini")
    elif part == "pc-use":
        db.put("engine", "pc" if f.get("on") == "1" else "omni")
        return back("Autopilot videos are made on your PC." if db.get("engine") == "pc" else "Autopilot videos use the Gemini key.", "ok", "/settings?open=gemini#gemini")
    elif part == "gemini":
        bad = save_key(f.get("gemini_key", "").strip())
        if bad:
            return ok(bad, "bad")
    elif part == "schedule":
        try:
            a = parse_times(f.getlist("lotto"))
        except ValueError:
            return ok("That time is not valid.", "bad")
        if not a:
            return ok("Set at least one time for lotto videos.", "bad")
        db.put("lotto_slots", a)
        for k in ("lotto_make_at", "lotto_ready_by"):
            t = f.get(k, "").strip()
            if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
                db.put(k, t)
    elif part == "reel":
        try:
            db.put("reel_slots", parse_times(f.getlist("reel")))
        except ValueError:
            return ok("That time is not valid.", "bad")
    elif part == "design":
        db.put("ai_tag", int("ai_tag" in f))
        db.put("point", int(f.get("say") != "1"))
        for k, opts in (("num_style", ("spanish", "english", "tagalog")), ("lang", ("bisaya", "tagalog")), ("color", ("mix", *lotto.THEMES)), ("layout", ("mix", *designs.ALL))):
            if f.get(k) in opts:
                db.put(k, f[k])
    elif part == "looks":
        for k in ("places", "outfits", "wear_beach", "wear_out", "jewelry", "hooks", "tags"):
            v = "\n".join(x.strip() for x in f.get(k, "").splitlines() if x.strip())
            if v or k == "jewelry":
                db.put(k, v)
    elif part == "rules":
        db.put("rules", "\n".join(x.strip(" -\t") for x in f.get("rules", "")[:4000].splitlines() if x.strip(" -\t")))
    elif part in ("higgsfield", "higgsfield-finish"):
        part, step = "higgsfield", part
        try:
            if step == "higgsfield":
                hf.login_start()
                return ok("Follow the three steps below.")
            hf.login_finish(f.get("callback", ""))
            b = hf.balance()
            return ok("Higgsfield is connected." + (f" Balance: {b:g} credits." if b is not None else ""))
        except EngineError as e:
            return ok(str(e), "bad")
    elif part == "talk":
        talk = worker.looks.key("talk")
        ups, said = [x for x in request.files.getlist("reels") if x.filename][:10], []
        if not ups:
            db.put(talk, "\n".join(x.strip() for x in f.get("talk", "")[:6000].splitlines() if x.strip()))
            db.put(worker.looks.key("lines_new"), "[]")
            return back("Saved. New scripts will follow this.", to="/videos#talk")
        if not db.get("el_key"):
            return back("Connect ElevenLabs in Setup first. It listens to the Reels.", "bad", to="/videos#talk")
        for x in ups:
            p = os.path.join(db.MEDIA, f"hear-{uuid.uuid4().hex}")
            x.save(p)
            try:
                said.append(voice.hear(p))
            except (EngineError, ValueError) as e:
                return back(f"Could not listen to {x.filename[:40]}: {e}.", "bad", to="/videos#talk")
            finally:
                os.remove(p)
            if said[-1]:
                db.put(talk, (db.get(talk).rstrip() + "\n" + said[-1]).strip())
        db.put(worker.looks.key("lines_new"), "[]")
        return back("Added what was said. Read it below and fix any wrong words, then press Save." if any(said) else "No talking was heard in that video.", "ok" if any(said) else "bad", to="/videos#talk")
    elif part == "music":
        if f.get("delete"):
            music.remove(f["delete"])
            return back("Track deleted.", to="/videos#music")
        links = [x for x in f.getlist("link") if x.strip()][:20]
        if links:
            names, good, bad = f.getlist("link_name"), [], []
            for k, x in enumerate(links):
                try:
                    good.append(music.add_link(x, names[k] if k < len(names) else ""))
                except EngineError as e:
                    bad.append(str(e))
            return back(" ".join(([f"Added {len(good)} {'track' if len(good) == 1 else 'tracks'}."] if good else []) + bad[:3]), "bad" if bad else "ok", to="/videos#music")
        up = [x for x in request.files.getlist("songs") if x.filename][:20]
        if up:
            good, bad = [], []
            for x in up:
                try:
                    good.append(music.add(x))
                except EngineError as e:
                    bad.append(str(e))
            return back(" ".join(([f"Added {len(good)} {'track' if len(good) == 1 else 'tracks'}."] if good else []) + bad[:3]), "bad" if bad else "ok", to="/videos#music")
        db.put("music_on", int("music_on" in f))
        if f.get("music_level") in music.LEVEL:
            db.put("music_level", f["music_level"])
        db.put("music_off", json.dumps([t["id"] for t in music.tracks(True) if t["id"] not in f.getlist("use")]))
        return back("Music saved.", to="/videos#music")
    elif part == "voice":
        k = f.get("el_key", "").strip()
        if k:
            if len(k) < 25 or not k.isascii() or any(c.isspace() for c in k) or password_ok(k):
                return ok("That does not look like an ElevenLabs API key. Copy the whole key again.", "bad")
        elif not db.get("el_key"):
            return ok("Paste the key first.", "bad")
        if "pick" in f:
            if f["pick"] in {v["id"] for v in db.jget("el_voices")}:
                db.put("el_voice", f["pick"])
            db.put("el_on", int("el_on" in f))
            return ok("Voice saved. New videos will use it." if db.flag("el_on") else "Voice changing is off.")
        try:
            got = voice.voices(k)
        except (EngineError, ValueError, KeyError, TypeError) as e:
            return ok(f"Could not connect: {e}." if isinstance(e, EngineError) else "ElevenLabs gave an unexpected answer. Try again.", "bad")
        if k:
            db.put("el_key", k)
        db.put("el_voices", json.dumps(got))
        if db.get("el_voice") not in {v["id"] for v in got}:
            db.put("el_voice", "")
        return ok("Now choose your voice." if got else "Connected, but there are no voices yet. Add yours in ElevenLabs, then press Refresh voices.")
    elif part == "astra":
        try:
            editor.login_start()
        except EngineError as e:
            return ok(str(e), "bad")
        return ok("Open the link and enter the code.")
    elif part == "channel":
        name = re.sub(r"^(https?://)?t\.me/", "@", f.get("tg_channel", "").strip())
        if name and not name.startswith(("@", "-100")):
            name = "@" + name
        db.put("tg_channel", name)
        db.put("channel_on", "1" if f.get("channel_on") else "0")
        db.put("channel_msg", f.get("channel_msg", "").strip()[:900] or "{caption}")
        if f.get("say", "").strip():
            err = telegram.channel_say(f["say"].strip())
            return ok("Posted to your channel." if not err else f"Not posted: {err}. Make your bot an admin of the channel.", "bad" if err else "ok")
        return ok("Saved. " + ("Every video that posts on your page also goes to your channel." if f.get("channel_on") else "Channel posting is off."))
    elif part == "telegram":
        if f.get("tg_token", "").strip():
            db.put("tg_token", f["tg_token"].strip())
            db.put("tg_offset", 0)
            me = telegram.call("getMe")
            if not me or "_error" in me:
                db.put("tg_token", "")
                return ok("That bot token did not work. Copy it again from BotFather.", "bad")
            db.put("tg_bot", me["username"])
        if not db.get("tg_token"):
            return ok("Enter the bot token.", "bad")
        db.put("tg_chat", "")
        db.put("tg_code", secrets.token_hex(4))
        return ok("One step left: send the code to your bot.")
    elif part == "buffer":
        if f.get("buffer_key", "").strip():
            db.put("buffer_key", f["buffer_key"].strip())
        try:
            n = buffer.connect()
        except (buffer.BufferError, KeyError, TypeError) as e:
            return ok(str(e), "bad")
        return ok("Choose your page." if n else "No page found in Buffer. Connect your Facebook page there first.")
    elif part == "channels":
        known = {c["id"] for c in db.jget("buffer_all")}
        db.put("buffer_channels", json.dumps([c for c in f.getlist("ch") if c in known]))
    else:
        abort(404)
    return ok()


def start():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if needs_setup():
        logging.info("SETUP CODE: %s", db.get("setup_code"))
    worker.recover()
    for t in (lambda: worker.loop(worker.step_make, 2), lambda: worker.loop(worker.step_publish, 5), telegram.loop, worker.fix_playback):
        threading.Thread(target=t, daemon=True).start()
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8091")), threads=8)


if __name__ == "__main__":
    start()
