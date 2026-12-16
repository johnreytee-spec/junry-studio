import hmac, io, json, logging, os, secrets, threading, time, uuid
from datetime import datetime
from flask import Flask, abort, flash, redirect, render_template, request, send_from_directory, session, url_for
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from werkzeug.security import check_password_hash, generate_password_hash
from . import buffer, db, editor, engines, hf, lotto, script, telegram, worker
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
    raise SystemExit("Dapat 10 characters pataas ang ADMIN_PASSWORD")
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
         "waiting_flow": "Waiting for Flow clip", "review": "For approval", "approved": "Sending to Buffer", "scheduled": "Scheduled", "rejected": "Rejected",
         "failed": "Failed", "post_failed": "Not posted", "expired": "Draw has passed"}


@app.before_request
def guard():
    if request.endpoint in ("login", "setup", "static", "health"):
        return
    if not session.get("ok"):
        return redirect(url_for("login"))
    if request.method == "POST" and not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
        abort(400, "Luma na ang page. I-refresh at subukan ulit.")


@app.after_request
def headers(r):
    r.headers.update({"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
    return r


@app.context_processor
def common():
    n = {r["s"]: r["n"] for r in db.rows("SELECT kind='swap' s, COUNT(*) n FROM videos WHERE status IN ('still_review','waiting_flow','review','choosing') GROUP BY s")}
    st = setup_steps()
    left = sum(not x["ok"] and not x.get("optional") for x in st)
    return dict(nav=dict(home=n.get(0, 0), swap=n.get(1, 0), settings=left), setup_done=sum(x["ok"] for x in st), setup_all=len(st), csrf=session.get("csrf"), LABEL=LABEL, when=worker.when, running=db.flag("running"), test_mode=db.flag("test_mode"), tg_bot=db.get("tg_bot"), loads=json.loads, stamp=stamp())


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
            flash("Masyadong maraming maling subok. Maghintay ng 15 minuto.", "bad")
        elif password_ok(request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(ok=True, csrf=secrets.token_hex(16))
            return redirect("/")
        else:
            _fails.append(time.time())
            flash("Mali ang password.", "bad")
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
            flash("Masyadong maraming maling subok. Maghintay ng 15 minuto.", "bad")
        elif not hmac.compare_digest(request.form.get("code", "").strip().encode(), db.get("setup_code").encode()):
            _fails.append(time.time())
            flash("Mali ang setup code.", "bad")
        elif len(pw) < 10:
            flash("Dapat 10 characters pataas ang password.", "bad")
        elif pw != request.form.get("again"):
            flash("Hindi magkapareho ang password.", "bad")
        else:
            db.put("pw_hash", generate_password_hash(pw))
            db.put("setup_code", "")
            flash("Handa na. Mag-login gamit ang password mo.")
            return redirect(url_for("login"))
    return render_template("setup.html")


def back(msg, cat="ok", to="/"):
    flash(msg, cat)
    return redirect(to)


def avatars():
    return [db.avatar(r["id"]) for r in db.rows("SELECT id FROM avatars WHERE active=1 ORDER BY name")]


def lists(where):
    q = lambda s, o="id", n=40: db.rows(f"SELECT * FROM videos WHERE {where} AND status IN ({s}) ORDER BY {o} LIMIT {n}")
    return dict(review=q("'still_review','waiting_flow','review','choosing'", "id DESC"), trouble=q("'failed','post_failed'", "id DESC"), queue=q("'queued','making_still','generating','approved'"),
                later=[v for v in q("'scheduled'", "slot_at DESC") if v["slot_at"] > time.time()], rejected=q("'rejected'", "updated DESC", 5),
                avatars=[a for a in avatars() if a["images"]], names={a["id"]: a["name"] for a in avatars()})


@app.get("/")
def home():
    d = lists("kind!='swap'")
    busy = lambda v: v["kind"] == "script" and v["status"] != "approved"
    active, d["queue"] = [v for v in d["queue"] if busy(v)], [v for v in d["queue"] if not busy(v)]
    engine, sec = worker.script_engine(), int(db.get("duration"))
    cost = "Higgsfield credits ang gagamitin" if engine == "hf" else f"Mga ${engines.USD_STILL + engines.USD_SECOND * sec:.2f} ang singil ng Google bawat video"
    return render_template("home.html", page="home", active=active, cost=cost, draft=session.pop("draft", ""), max_words=script.words_limit(sec),
                           layout=worker.style(), theme=worker.theme(), hooks=worker.looks.lines("hooks"), tags=worker.looks.lines("tags"), patterns=lotto.PATTERNS,
                           swatches=[(k, l, *("#%02x%02x%02x" % lotto.THEMES[k][x] for x in ("top", "low", "line"))) for k, l in COLORS if k in lotto.THEMES],
                           need="me" if not worker.lotto_avatar() else "" if engine else "key", **d)


def save_key(k):
    """Error text, or empty when saved."""
    if not k:
        return "I-paste muna ang key."
    if engines.key_works(k) is False:
        return "Hindi tinanggap ng Google ang key. Kopyahin ulit nang buo."
    db.put("gemini_key", k)
    return ""


@app.post("/script")
def go():
    text, k = request.form.get("script", ""), request.form.get("gemini_key", "").strip()
    bad = save_key(k) if k else ""
    i, err = (0, bad) if bad else worker.add_script(text, request.form.get("layout", ""), request.form.get("theme", ""), request.form.get("hook", ""))
    if not i:
        session["draft"] = text[:1500]  # never make him paste it again
        return back(err, "bad")
    return back(f"Ginagawa na ang #{i}." + (" Ipapadala ko sa Telegram kapag tapos." if db.get("tg_chat") else " Lalabas ito rito kapag tapos."))


@app.post("/preview")
def preview():
    """The overlay exactly as it will be burned in, around a stand-in (or his latest) picture."""
    f, red = request.form, request.form.get("layout") == "red"
    text, theme = f.get("script", "").strip()[:1500], f.get("theme", "")
    picks = script.read(text)[0]
    hook = script.headline(text) or f.get("hook", "")[:60] or "Guide / Hearing"
    n = f"pv-{uuid.uuid4().hex}.png"
    p = engines.path(n)
    try:
        (lotto.red if red else lotto.frame)(p, script.strip(text, picks, datetime.now(worker.tz())), picks, hook, theme, "" if picks else script.closing(text))
        top = Image.open(p).convert("RGBA").resize((432, 768))
    finally:
        if os.path.exists(p):
            os.remove(p)
    box = (0, 0, 432, 768) if red else (0, 228, 432, 471)
    size = (box[2] - box[0], box[3] - box[1])
    last = db.one("SELECT still FROM videos WHERE kind!='swap' AND still!='' AND is_test=0 ORDER BY (layout=?) DESC, id DESC LIMIT 1", "red" if red else "sample")
    if last and os.path.exists(engines.path(last["still"])):
        pic = ImageOps.fit(Image.open(engines.path(last["still"])).convert("RGB"), size, centering=(.5, .3))
    else:
        pic = Image.new("RGB", size, (206, 194, 255))
        k = 190 if red else 150
        face = Image.open(os.path.join(app.static_folder, "i", "face.webp")).convert("RGBA").resize((k, k))
        pic.paste(face, ((size[0] - k) // 2, 120 if red else (size[1] - k) // 2), face)
    out = Image.new("RGB", (432, 768))
    out.paste(pic, box[:2])
    out.paste(top, (0, 0), top)
    b = io.BytesIO()
    out.save(b, "JPEG", quality=88)
    return b.getvalue(), 200, {"Content-Type": "image/jpeg", "Cache-Control": "no-store"}


@app.get("/swap")
def swap_page():
    return render_template("swap.html", page="swap", hf_ok=db.get("hf_ok"), **lists("kind='swap'"))


def save_clip(f):
    if not f or not f.filename.lower().endswith((".mp4", ".mov", ".m4v")):
        return None, "MP4 o MOV lang ang video."
    n, p = engines.new(0, "mp4", "up")
    f.save(p)
    bad = worker.clip_error(p)
    if bad:
        os.remove(p)
        return None, bad
    return n, None


@app.post("/swap")
def swap():
    ids = [a["id"] for a in avatars() if str(a["id"]) in request.form.getlist("avatar") and a["images"]]
    url, f, cap = request.form.get("url", "").strip(), request.files.get("clip"), request.form.get("caption", "")
    if not ids:
        return back("Pumili ng kahit isang character.", "bad", to="/swap")
    if f and f.filename:
        n, bad = save_clip(f)
        if bad:
            return back(bad, "bad", to="/swap")
        i = worker.add_swap(ids[:10], src=n, caption=cap)
    elif engines.reel_host(url):
        i = worker.add_swap(ids[:10], url=url, caption=cap)
    else:
        return back("Mag-paste ng Facebook Reel link, o mag-upload ng video.", "bad", to="/swap")
    return back(f"Nasa pila na bilang #{i}.", to="/swap")


@app.post("/videos/<int:i>/<act>")
def act(i, act):
    v = db.video(i) or abort(404)
    to = "/swap" if v["kind"] == "swap" else "/"
    if act in ("approve", "now"):
        if v["status"] == "review" and "caption" in request.form:
            db.upd(i, caption=request.form["caption"].strip())
        return back(worker.approve(i, act == "now"), to=to)
    if act == "still":
        return back(worker.approve_still(i), to=to)
    if act == "reject":
        return back(worker.reject(i), to=to)
    if act == "recreate":
        return back(worker.recreate(i, request.form.get("notes", "")), to=to)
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
        return back("Nakahinto na. Ang mga nasa Buffer na ay lalabas pa rin sa oras nila.", to="/videos")
    if worker.missing():
        return back("May kulang pa sa setup.", "bad", to="/videos")
    db.put("running", 1)
    db.put("fail_streak", 0)
    return back("Tumatakbo na.", to="/videos")


@app.get("/avatars")
def avatar_page():
    return render_template("avatars.html", page="avatars", items=avatars(), e=db.avatar(request.args.get("edit", 0, int)), me=db.get("lotto_avatar"))


@app.post("/avatars")
def save_avatar():
    f, i = request.form, request.form.get("id", 0, int)
    old, name = db.avatar(i), f.get("name", "").strip()
    if not name:
        return back("Ilagay ang pangalan.", "bad", "/avatars")
    if "consent" not in f:
        return back("Kailangang markahan na sa iyo ang mukha, AI character ito, o may pahintulot ang tao.", "bad", "/avatars")
    imgs = list(old["images"]) if old else []
    for u in request.files.getlist("images"):
        if not u.filename or len(imgs) >= 10:
            continue
        try:
            im = ImageOps.exif_transpose(Image.open(u.stream)).convert("RGB")
        except Exception:
            return back("Hindi mabasa ang isang larawan. Subukan ang ibang litrato.", "bad", "/avatars")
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
    return back(f"Na-save si {name}." + ("" if imgs else " Lagyan ng litrato bago ito magamit."), to="/avatars")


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
    return back("Na-update ang mga litrato.", to=f"/avatars?edit={i}")


@app.post("/avatars/<int:i>/delete")
def del_avatar(i):
    a = db.avatar(i) or abort(404)
    busy = [v for v in db.rows("SELECT id,avatars FROM videos WHERE status IN ('making_still','generating')") if i in json.loads(v["avatars"])]
    if busy:
        return back(f"May ginagawa pang video gamit si {a['name']}. Subukan ulit kapag tapos na.", "bad", "/avatars")
    for v in db.rows("SELECT id,avatars FROM videos WHERE status='queued'"):
        if i in json.loads(v["avatars"]):
            db.move(v["id"], "queued", "rejected", error="Binura ang character nito.")
    db.run("UPDATE avatars SET active=0, images='[]' WHERE id=?", i)
    forget_photos(a["images"])
    if db.get("lotto_avatar") == str(i):
        db.put("lotto_avatar", "")
    return back(f"Nabura si {a['name']} at ang mga litrato niya.", to="/avatars")


COLORS = (("mix", "Random lahat"), ("blue", "Asul at pula"), ("red", "Pula at asul"), ("yellow", "Dilaw at berde"), ("green", "Berde at dilaw"), ("purple", "Lila at orange"),
          ("orange", "Orange at asul"), ("gold", "Dilaw at pula"), ("navy", "Navy at berde"), ("pasko", "Pula at berde (Pasko)"), ("sunset", "Asul at lila"))


def setting_values():
    s = {k: db.get(k) for k in db.defaults()}
    return s, {k: bool(s.pop(k)) for k in ("gemini_key", "tg_token", "buffer_key")}


def setup_steps():
    steps = [dict(title="Mga litrato mo", icon="face", why="Ito ang mukhang gagamitin sa lotto hints", ok=bool(worker.lotto_avatar())),
             dict(title="Telegram", icon="phone", why="Dito mo ia-approve ang mga video", ok=bool(db.get("tg_chat"))),
             dict(title="Facebook page", icon="horn", why="Dito ipo-post, sa pamamagitan ng Buffer", ok=bool(db.jget("buffer_channels"))),
             dict(title="Google Gemini", icon="banana", why="Gumagawa ng larawan at video mo", ok=bool(db.get("gemini_key"))),
             dict(title="Higgsfield", icon="swap", why="Para sa pag-swap ng mukha sa Reels", ok=bool(db.get("hf_ok")), optional=db.get("engine") != "hf"),
             dict(title="ChatGPT (GPT Astra)", icon="robot", why="Nag-e-edit at sumisilip kung may mali", ok=bool(db.get("gpt_ok")), optional=True)]
    return steps


@app.get("/settings")
def settings():
    editor.login_check()
    s, has = setting_values()
    n, sec = len(worker.times("lotto_slots")), int(s["duration"])
    usd = engines.USD_STILL + engines.USD_SECOND * sec
    steps, ids = setup_steps(), ("me", "telegram", "buffer", "gemini", "higgsfield", "astra")
    left = [i for i, x in zip(ids, steps) if not x["ok"] and not x.get("optional")]
    want = request.args.get("open")
    return render_template("settings.html", page="settings", s=s, has=has, steps=steps, left=left, done_n=sum(x["ok"] for x in steps), open=want if want in ids else (left or [""])[0],
                           channels=db.jget("buffer_all"), chosen=db.jget("buffer_channels"), usd=usd, month=usd * n * 30, n=n, login_url=hf._login.get("url"), gpt=editor._login)


@app.get("/videos")
def video_settings():
    slots = [dict(t=t, v=db.one("SELECT * FROM videos WHERE kind='lotto' AND slot_at=?", t), draw=lotto.label(lotto.next_draw(t, worker.tz()))) for t in worker.upcoming("lotto_slots", len(worker.times("lotto_slots")), worker.day_start() - 1)]
    return render_template("videos.html", page="videos", s=setting_values()[0], colors=COLORS, slots=slots, lotto_on=db.flag("lotto_on"), missing=worker.missing())


def parse_times(xs):
    out = []
    for x in xs:
        if x:
            h, m = map(int, x.split(":")[:2])
            if not (0 <= h < 24 and 0 <= m < 60):
                raise ValueError
            out.append(f"{h:02d}:{m:02d}")
    return ",".join(sorted(set(out)))


@app.post("/settings/<part>")
def save_settings(part):
    f = request.form
    def ok(m="Na-save.", c="ok"):
        if part in ("schedule", "design", "looks", "engine"):
            return back(m, c, "/videos#" + part)
        here = {"channels": "buffer"}.get(part, part)
        # After a finished step, open the next one; after an error or a half-done step, stay.
        return back(m, c, "/settings" if m == "Na-save." else f"/settings?open={here}#{here}")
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
        for k in ("still_gate", "gpt_on"):
            db.put(k, int(k in f))
        db.put("max_credits", min(1000, max(1, f.get("max_credits", 80, int))))
        db.put("daily_cap", min(50, max(1, f.get("daily_cap", 8, int))))
        db.put("duration", min(15, max(6, f.get("duration", 10, int))))
    elif part == "gemini":
        bad = save_key(f.get("gemini_key", "").strip())
        if bad:
            return ok(bad, "bad")
    elif part == "schedule":
        try:
            a, b = parse_times(f.getlist("lotto")), parse_times(f.getlist("reel"))
        except ValueError:
            return ok("Mali ang oras.", "bad")
        if not a:
            return ok("Maglagay ng kahit isang oras para sa lotto.", "bad")
        db.put("lotto_slots", a)
        db.put("reel_slots", b)
        db.put("lotto_on", int("lotto_on" in f))
    elif part == "design":
        db.put("ai_tag", int("ai_tag" in f))
        for k, opts in (("num_style", ("spanish", "english", "tagalog")), ("lang", ("bisaya", "tagalog")), ("color", ("mix", *lotto.THEMES)), ("layout", ("mix", "sample", "red"))):
            if f.get(k) in opts:
                db.put(k, f[k])
    elif part == "looks":
        for k in ("places", "outfits", "jewelry", "hooks", "tags"):
            v = "\n".join(x.strip() for x in f.get(k, "").splitlines() if x.strip())
            if v or k == "jewelry":
                db.put(k, v)
    elif part in ("higgsfield", "higgsfield-finish"):
        part, step = "higgsfield", part
        try:
            if step == "higgsfield":
                hf.login_start()
                return ok("Sundan ang tatlong hakbang sa ibaba.")
            hf.login_finish(f.get("callback", ""))
            b = hf.balance()
            return ok("Konektado na ang Higgsfield." + (f" Balance: {b:g} credits." if b is not None else ""))
        except EngineError as e:
            return ok(str(e), "bad")
    elif part == "astra":
        try:
            editor.login_start()
        except EngineError as e:
            return ok(str(e), "bad")
        return ok("Buksan ang link at ilagay ang code.")
    elif part == "telegram":
        if f.get("tg_token", "").strip():
            db.put("tg_token", f["tg_token"].strip())
            db.put("tg_offset", 0)
            me = telegram.call("getMe")
            if not me or "_error" in me:
                db.put("tg_token", "")
                return ok("Hindi gumana ang bot token. Kopyahin ulit mula sa BotFather.", "bad")
            db.put("tg_bot", me["username"])
        if not db.get("tg_token"):
            return ok("Ilagay ang bot token.", "bad")
        db.put("tg_chat", "")
        db.put("tg_code", secrets.token_hex(4))
        return ok("Isang hakbang na lang: i-send ang code sa bot mo.")
    elif part == "buffer":
        if f.get("buffer_key", "").strip():
            db.put("buffer_key", f["buffer_key"].strip())
        try:
            n = buffer.connect()
        except (buffer.BufferError, KeyError, TypeError) as e:
            return ok(str(e), "bad")
        return ok("Piliin ang page." if n else "Walang page sa Buffer mo. Ikonekta muna doon ang Facebook page.")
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
    for t in (lambda: worker.loop(worker.step_make, 5), lambda: worker.loop(worker.step_publish, 5), telegram.loop):
        threading.Thread(target=t, daemon=True).start()
    from waitress import serve
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8091")), threads=8)


if __name__ == "__main__":
    start()
