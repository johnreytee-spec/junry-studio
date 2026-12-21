"""Plans the day, makes videos, hands approved ones to Buffer."""
import json, logging, os, re, sqlite3, threading, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from . import buffer, db, designs, editor, engines, hf, looks, lotto, script, telegram, voice
from PIL import Image
from .common import EngineError

log = logging.getLogger("worker")
_lock = threading.Lock()
PROGRESS = {}  # video id -> what is happening right now, for the live bar


def stage(i, label, lo, hi, eta=0):
    """From lo to hi percent. eta: usual seconds, for work that reports nothing while it runs."""
    PROGRESS[i] = dict(label=label, lo=lo, hi=hi, eta=eta, at=time.time(), part=0.0)


def part(i):
    def tell(x):
        if i in PROGRESS:
            PROGRESS[i]["part"] = max(PROGRESS[i]["part"], min(1, x))
    return tell


def progress(i):
    p = PROGRESS.get(i)
    if not p:
        return None
    x = p["part"] or (1 - 2.2 ** (-(time.time() - p["at"]) / p["eta"] * 2) if p["eta"] else 0)
    return dict(pct=round(p["lo"] + (p["hi"] - p["lo"]) * min(x, .98 if not p["part"] else 1), 1), label=p["label"])


OPEN = ("queued", "making_still", "still_review", "generating", "waiting_flow", "waiting_pc", "review", "failed")
CUTOFF = 600  # a hint is useless this close to its draw


def tz():
    return ZoneInfo(db.get("timezone"))


def local(t):
    return datetime.fromtimestamp(t, tz())


def times(k):
    return sorted({tuple(map(int, s.split(":"))) for s in db.get(k).split(",") if s.strip()})


def upcoming(k, n, after):
    ts = times(k)
    if not ts:
        return []
    day, out = local(after).date(), []
    while len(out) < n:
        for h, m in ts:
            t = datetime(day.year, day.month, day.day, h, m, tzinfo=tz()).timestamp()
            if t > after and len(out) < n:
                out.append(t)
        day += timedelta(days=1)
    return out


def when(t):
    return local(t).strftime("%b %d, %I:%M %p").replace(" 0", " ")


def day_start():
    return datetime.now(tz()).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def made_today():
    return db.one("SELECT COUNT(*) n FROM spend WHERE at>=? AND what='video'", day_start())["n"]


def lotto_avatar():
    a = db.avatar(int(db.get("lotto_avatar") or 0))
    return a if a and a["active"] and a["images"] else None


def missing():
    m = []
    test = db.flag("test_mode")
    if db.flag("lotto_on"):
        if not lotto_avatar():
            m.append("me")
        if not test and db.get("engine") in ("omni", "flow") and not db.get("gemini_key"):
            m.append("gemini")
        if not test and db.get("engine") == "hf" and not db.get("hf_ok"):
            m.append("hf")
    if not test:
        if not db.get("tg_chat"):
            m.append("telegram")
        if not db.jget("buffer_channels"):
            m.append("buffer")
    return m


# ---------- actions shared by dashboard and Telegram ----------

def approve(i, now=False):
    v = db.video(i)
    if not v or v["status"] != "review":
        return "This video is already done."
    if v["kind"] == "script":
        if db.flag("test_mode"):
            return "You are in test mode, so this will not be posted. Press Go live in Setup when you are ready to post."
        if not db.jget("buffer_channels"):
            return "Connect your Facebook page in Setup first."
        now, slot = True, time.time()
        if v["draw_at"] and post_before(v["draw_at"]) > time.time() + 420:  # made ahead for a later day: wait for that day
            now, slot = False, post_before(v["draw_at"])
        elif v["draw_at"] and v["draw_at"] - CUTOFF < time.time():
            db.move(i, "review", "expired")
            return "Too late: the draw on its date is about to start or already over. This will not be posted."
    if v["kind"] == "lotto":
        if v["draw_at"] - CUTOFF < time.time():
            db.move(i, "review", "expired")
            return "Too late: the draw is about to start or already over. This will not be posted."
        now = now or v["slot_at"] < time.time() + 420
        slot = v["slot_at"]
    with _lock:  # two quick approvals must not get the same time
        if v["kind"] == "swap":
            taken = {round(r["slot_at"]) for r in db.rows("SELECT slot_at FROM videos WHERE kind='swap' AND post_now=0 AND status IN ('approved','scheduled') AND slot_at>?", time.time())}
            slot = time.time() if now else next((s for s in upcoming("reel_slots", len(taken) + 1, time.time() + 600) if round(s) not in taken), time.time())
            now = now or not times("reel_slots")
        ok = db.move(i, "review", "approved", slot_at=slot, post_now=int(now), tries=0, retry_at=0, error="")
    return ("Approved. Posting now." if now else f"Approved. It will post on {when(slot)}.") if ok else "This video is already done."


def approve_still(i):
    return "Making the video now." if db.move(i, "still_review", "queued", still_ok=1, notes="", tries=0) else "This picture is already done."


def reject(i):
    return "Rejected. It will not be posted." if db.move(i, OPEN + ("choosing",), "rejected") else "This video is already done."


def delete(i):
    """Removes the files for good. The empty row stays hidden, so Autopilot does not fill the same time slot again."""
    v = db.video(i)
    if not v or not db.move(i, ("review", "still_review", "waiting_flow", "waiting_pc", "failed", "rejected", "expired", "queued"), "deleted"):
        return False
    drop_files(v)
    return True


def recreate(i, notes="", layout=""):
    v = db.video(i)
    if not v or v["status"] not in ("review", "still_review", "waiting_flow", "waiting_pc", "failed", "rejected"):
        return "This can no longer be recreated."
    if v["kind"] == "lotto" and v["draw_at"] - CUTOFF < time.time():
        return "The draw for this hint is over."
    if v["kind"] == "swap" and not (v["src"] or v["url"]):
        return "The source video is gone. Add the Reel again."
    if v["kind"] == "photo":
        if not v["src"]:
            return "The photo is gone. Upload it again."
        if v["file"] and os.path.exists(engines.path(v["file"])):
            os.remove(engines.path(v["file"]))
        return "Swapping again" + (" with your notes." if notes.strip() else ".") if db.move(i, v["status"], "queued", notes=notes.strip()[:300], error="", tries=0, retry_at=0, file="") else "This can no longer be recreated."
    notes, change = notes.strip()[:800], {}
    if layout == "new":  # only when he asks for a surprise
        change = dict(theme=theme(), layout=lotto.R.choice([k for k in designs.ALL if designs.wide(k) == designs.wide(v["layout"]) and k != v["layout"] and designs.SEASONAL.get(k, 0) in (0, datetime.now(tz()).month)]))
    elif layout in designs.ALL:
        change = dict(layout=layout)
    again = layout == "same" or (change and change["layout"] != v["layout"])
    f = dict(notes=notes, error="", tries=0, retry_at=0, request_id="", file="", prompt="")
    if v["kind"] == "lotto" and not v["still_ok"]:
        if v["still_tries"] >= 2 and v["still"]:
            return "Two pictures were already made for this. Use this one or reject it."
        f.update(still="", look=v["look"] if notes else "")
    elif v["kind"] == "script" and v["src"]:
        f.update(raw=v["src"], **change)
        return f"Making it again with the {designs.ALL[change.get('layout', v['layout'])][0]} template." if db.move(i, v["status"], "queued", **f) else "This can no longer be recreated."
    elif v["kind"] == "script" and again and not notes and v["raw"] and v["still_ok"] and os.path.exists(engines.path(v["raw"])):
        change = change or dict(layout=v["layout"])
        f.update(raw=v["raw"], **change)  # a new template only: the same video is edited again, no new picture or video, no credits
        return ("Editing it again" if layout == "same" else f"Changing to the {designs.ALL[change['layout']][0]} template") + ". Same video, no credits used." if db.move(i, v["status"], "queued", **f) else "This can no longer be recreated."
    elif v["kind"] == "script" and v["status"] != "failed" and not notes:
        f.update(raw="", interaction_id="", still="", still_ok=0, look="", hook=v["hook"] or hook(v["layout"]), **change)
    elif v["status"] != "failed" or v["file"]:
        f["raw"] = ""
        if not notes:
            f["interaction_id"] = ""
    db.move(i, v["status"], "queued", **f)
    late = " You reached today's limit, so it will be made tomorrow." if made_today() >= int(db.get("daily_cap")) else ""
    return "Recreating" + (" with your notes." if notes else ".") + late


def retry_post(i):
    v = db.video(i)
    if not v or v["status"] != "post_failed":
        return "Nothing to retry."
    if v["kind"] == "lotto" and v["draw_at"] - CUTOFF < time.time():
        db.move(i, "post_failed", "expired")
        return "The draw is over, so this will not be posted."
    posts = {k: p for k, p in json.loads(v["posts"]).items() if p.get("id")}
    db.move(i, "post_failed", "approved", posts=json.dumps(posts), error="", post_now=int(v["post_now"] or v["slot_at"] < time.time() + 420))
    return "Trying to post again."


def clip_error(path, lo=4, hi=30, why="Higgsfield can only swap 4 to 30 seconds."):
    try:
        s = lotto.probe(path)[2]
    except Exception:
        return "The video file could not be read."
    if not lo <= s <= hi:
        return f"This video is {s:.0f} seconds long. {why} Trim it and upload it again."


def add_swap(avatars=(), url="", src="", caption="", title="", mode="", res="", imgs=(), prompt=""):
    """mode: '' for the classic Reel swap, 'motion' or 'object' for Genjutsu."""
    return db.add(kind="swap", status="queued" if avatars or imgs else "choosing", avatars=json.dumps(list(avatars)), url=url, src=src, caption=caption.strip(),
                  title=title.strip() or {"motion": "Motion transfer", "object": "Objects swap"}.get(mode, "Reel swap"),
                  gj_mode=mode, gj_res=res, gj_imgs=json.dumps(list(imgs)), notes=prompt.strip()[:1500])


def gj_prompt(v, n):
    """His prompt, with @1, @2 ... turned into the names Higgsfield uses; a plain default when he wrote none."""
    p = re.sub(r"@(?:image)?(\d{1,2})\b", lambda m: f"@image{m.group(1)}" if 1 <= int(m.group(1)) <= n else m.group(0), v["notes"] or "")
    if p.strip():
        return p
    refs = ", ".join(f"@image{k + 1}" for k in range(n))
    if v["gj_mode"] == "motion":
        return f"Animate {refs} with the exact motion, timing and camera of the reference video. Keep each face, body and outfit exactly as in the pictures."
    return f"Replace the matching people and objects in the video with {refs}. Keep the motion, timing, background and sound of the video."


def choose(i, aid):
    a = db.avatar(aid)
    if not a or not a["images"]:
        return "This character has no photo."
    return f"Swapping to {a['name']}." if db.move(i, "choosing", "queued", avatars=json.dumps([aid])) else "You already chose a character."


def attach_clip(i, name):
    v = db.video(i)
    if not v or v["status"] not in ("waiting_flow", "review"):
        return "This video is not waiting for a clip."
    db.upd(i, raw=name)
    finish_lotto(db.video(i))
    if db.move(i, ("waiting_flow", "review"), "review"):
        telegram.send_review(i)
    return "Clip received and numbers added."


# ---------- making ----------

def style():
    """"mix" goes through every template before one comes back, so the page never looks the same twice."""
    if db.get("layout") in designs.ALL:
        return db.get("layout")
    month = datetime.now(tz()).month
    ok = [k for k in designs.ALL if designs.SEASONAL.get(k, month) == month]
    last = [r["layout"] for r in db.rows("SELECT layout FROM videos WHERE kind!='swap' ORDER BY id DESC LIMIT ?", len(ok) - 2)]
    return lotto.R.choice([k for k in ok if k not in last])


def theme():
    """A random color and pattern, skipping whatever the last few videos used."""
    last = [r["theme"] for r in db.rows("SELECT theme FROM videos WHERE kind!='swap' ORDER BY id DESC LIMIT 6")]
    pick = db.get("color")
    colors = [pick] if pick in lotto.THEMES else [c for c in lotto.THEMES if c != "pasko" or datetime.now(tz()).month == 12]
    fresh = [c for c in colors if c not in [t.partition("/")[0] for t in last]] or colors
    pats = [x for x in lotto.PATTERNS if x not in [t.partition("/")[2] for t in last[:3]]]
    return lotto.R.choice(fresh) + "/" + lotto.R.choice(pats)


def hook(layout="red"):
    """Never the same text twice in a row when there is a choice."""
    h = looks.lines("hooks" if designs.wide(layout) else "tags")
    if datetime.now(tz()).month != 12:
        h = [x for x in h if not re.search("pasko|pasku", x, re.I)] or h
    last = [r["hook"] for r in db.rows("SELECT hook FROM videos WHERE kind!='swap' AND layout=? ORDER BY id DESC LIMIT ?", layout, max(1, len(h) // 2))]
    return lotto.R.choice([x for x in h if x not in last] or h or [""])


def clock(k, default):
    try:
        h, m = map(int, (db.get(k) or default).split(":"))
    except ValueError:
        h, m = map(int, default.split(":"))
    return datetime.now(tz()).replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def plan():
    """Every morning at the make time, one lotto video for each of the day's posting times (before the 2 PM, 5 PM and 9 PM draws),
    so all of them wait for his approval by the ready time."""
    if not db.flag("lotto_on"):
        return
    now, start = time.time(), clock("lotto_make_at", "05:00")
    if now < start:
        start -= 86400  # the lotto day began at yesterday's make time
    for t in upcoming("lotto_slots", len(times("lotto_slots")), now + 1500):
        if t >= start + 86400 or db.one("SELECT id FROM videos WHERE kind='lotto' AND slot_at=?", t):
            continue
        draw = lotto.next_draw(t, tz())
        look = style()
        picks = lotto.pick(draw, look)
        try:
            db.add(kind="lotto", status="queued", slot_at=t, engine=db.get("engine") if db.get("engine") in ("pc", "hf") else "", draw_at=draw.timestamp(), picks=json.dumps(picks), avatars=json.dumps([int(db.get("lotto_avatar"))]),
                   title=" and ".join(dict.fromkeys(p["game"] for p in picks)) + " hint", hook=hook(look), layout=look, theme=theme(), lang=db.get("lang"),
                   script=auto_script(draw, picks), caption=lotto.caption(draw, picks))
        except sqlite3.IntegrityError:
            pass
    ready_check(now)


def auto_script(draw, picks):
    """Autopilot's words: a fresh line from the script writer (never the same few sentences every day), then the numbers."""
    nums = ". ".join(f"{p['game']}: " + (" ".join(map(str, p["nums"])) if p["game"] == "3D" else ", ".join(f"{n:02d}" for n in p["nums"])) for p in picks) + "."
    try:
        from . import writer
        line = writer.line()
    except Exception:
        log.exception("writer")
        line = ""
    if not line:
        return lotto.script(draw, picks, db.get("num_style"), db.get("lang"))
    return f"{line} {nums}"


def ready_check(now):
    """At the ready time, once a day: tell him on Telegram what is waiting for him, or what is late."""
    day = datetime.now(tz()).strftime("%Y-%m-%d")
    if now < clock("lotto_ready_by", "09:00") or db.get("ready_said") == day:
        return
    db.put("ready_said", day)
    start = clock("lotto_make_at", "05:00")
    start -= 86400 if now < start else 0
    rows = db.rows("SELECT id,status FROM videos WHERE kind='lotto' AND slot_at>=? AND slot_at<?", start, start + 86400)
    wait = [r["id"] for r in rows if r["status"] == "review"]
    late = [r["id"] for r in rows if r["status"] not in ("review", "approved", "scheduled", "expired")]
    if late:
        telegram.say(f"⚠️ {len(late)} of today's lotto videos are not ready yet ({', '.join('#' + str(i) for i in late)}). Check that your PC and the runner are on.")
    elif wait:
        telegram.say(f"✅ Today's lotto videos are ready: {', '.join('#' + str(i) for i in wait)}. Approve them and they post before the 2 PM, 5 PM and 9 PM draws.")


def script_engine():
    """Where a pasted script is made. Never the manual Flow route: pressing Go must finish by itself."""
    if db.get("engine") == "pc":
        return "pc"
    if db.get("engine") == "hf" and db.get("hf_ok"):
        return "hf"
    return "omni" if db.get("gemini_key") else ""


def add_script(text, layout="", colors="", line="", draw=0, clip="", engine="", day=""):
    """One pasted script = picture, video and overlay with no more questions. Returns (id, error)."""
    text = text.strip()
    cap = int(db.get("duration"))
    if not text:
        return 0, "Paste a script first."
    if not lotto_avatar():
        return 0, "Add your photo in Characters first."
    if not clip and not engine and not script_engine():
        return 0, "Add your Gemini key first."
    picks, tongue = script.read(text)[0], script.lang(text, db.get("lang"))
    if not clip:  # words Google Flow refuses, or that promise a win, never reach the video or the caption
        text = looks.safe_say(text, tongue)
    spoken = script.spoken(text, tongue, db.get("num_style"), db.flag("point"))
    if not clip and not script.seconds(spoken, cap):
        return 0, f"Too long for {cap} seconds. Keep it to about {script.words_limit(cap)} words."
    look, now = layout if layout in designs.ALL else style(), datetime.now(tz())
    c, _, p = colors.partition("/")
    colors = colors if c in lotto.THEMES and p in lotto.PATTERNS else theme()
    head = script.headline(text)
    on, draw_at = pick_day(day), 0
    if on:  # made ahead for a chosen day: the strip shows that day, and it posts before that day's draw
        h = script.draw_hour(text, picks, now, draw) or 21
        draw_at = datetime(on.year, on.month, on.day, h, tzinfo=tz()).timestamp()
    cap_text = text + (f"\n\n{lotto.DISCLAIMER}\n#LottoHint #PCSO" if picks else "")
    title = " and ".join(dict.fromkeys(p["game"] for p in picks)) + " hint" if picks else (script.sentences(text) or ["Script"])[0][:60]
    mine = {}
    if clip:  # his own video, for example from Google Flow: nothing to generate, only the overlay
        mine = dict(src=clip, raw=clip, still_ok=1, still=engines.first_look(clip))
    if engine and not clip:
        mine["engine"] = engine
    return db.add(**mine, kind="script", status="queued", picks=json.dumps(picks), avatars=json.dumps([int(db.get("lotto_avatar"))]), title=title, hook=script.rows(line) or head or hook(look), layout=look, theme=colors, draw_at=draw_at,
                  lang=tongue, script=text, bar=script.strip(text, picks, now, draw, on), say="" if picks else script.closing(text), caption=cap_text), ""


def pick_day(day):
    """The date he chose on Home (YYYY-MM-DD), only today or later; None for automatic."""
    try:
        d = datetime.strptime(day or "", "%Y-%m-%d").date()
    except ValueError:
        return None
    today = datetime.now(tz()).date()
    return d if today <= d <= today + timedelta(days=60) else None


def post_before(draw_at):
    """For a video made ahead: the day's posting time that comes before its draw, or two hours before it."""
    d = local(draw_at)
    best = 0
    for h, m in times("lotto_slots"):
        t = d.replace(hour=h, minute=m, second=0, microsecond=0).timestamp()
        if t <= draw_at - CUTOFF and lotto.next_draw(t, tz()).timestamp() == draw_at:
            best = max(best, t)
    return best or draw_at - 7200


def expire():
    for v in db.rows("SELECT id,status FROM videos WHERE kind='lotto' AND draw_at<? AND status IN ('queued','still_review','waiting_flow','waiting_pc','review','failed')", time.time() + CUTOFF):
        db.move(v["id"], v["status"], "expired")


def pick_job():
    expire()
    auto = db.flag("running") and not missing()  # the daily hints; scripts and swaps start when the owner sends them
    if auto:
        plan()
    full = made_today() >= int(db.get("daily_cap"))
    for v in db.rows("SELECT * FROM videos WHERE status='queued' AND retry_at<=? ORDER BY (kind='script') DESC, (kind='lotto') DESC, slot_at, id", time.time()):
        if v["kind"] == "lotto" and not auto:
            continue
        if v["kind"] == "lotto" and not v["still_ok"] and not v["still"]:
            return v  # stills have their own limit of two per script
        if full and not v["raw"] and not v["request_id"] and v["kind"] != "photo":
            continue
        if v["kind"] == "swap" and not db.flag("test_mode") and not db.get("hf_ok"):
            continue
        return v


def payer(v, what, test):
    def paid(usd, credits):
        if not v["tries"]:
            db.run("INSERT INTO spend(video_id,at,what,usd,credits,is_test) VALUES(?,?,?,?,?,?)", v["id"], time.time(), what, usd, credits, int(test))
    return paid


def finish_lotto(v):
    i, lo = v["id"], 0 if v["src"] else 75
    said = ""
    if voice.ready() and lotto.has_audio(engines.path(v["raw"])):  # one voice, BOSS JAMES, on every video he speaks in (Dec 21)
        stage(i, "Changing the voice with ElevenLabs", lo + 1, lo + (100 - lo) * .15, 15)
        for wait in (0, 15, 45):  # a hiccup at ElevenLabs must not leave one video in another voice
            time.sleep(wait)
            raw, said = voice.change(v["raw"], lambda usd: payer({**v, "tries": 0}, "voice", False)(usd, 0))
            if raw != v["raw"]:
                break
        else:
            said = "⚠️ Not in your voice yet: ElevenLabs did not answer. Press Recreate with the same template to add it (no video credits)."
            telegram.say(f"#{i}: the voice could not be changed. Open it and press Recreate (same template) before you approve.")
        v, lo = {**v, "raw": raw}, lo + (100 - lo) * .15
    stage(i, "Finding dead air" + (" and planning the edit with GPT Astra" if db.flag("gpt_on") and db.get("gpt_ok") else ""), lo + 2, lo + (100 - lo) * .35, 45 if db.get("gpt_ok") else 4)
    edit, note = editor.plan(v, db.avatar(json.loads(v["avatars"])[0]))
    name, out = engines.new(v["id"], "mp4")
    stage(i, "Adding the template, numbers, motion" + (" and music" if edit.get("music") else ""), lo + (100 - lo) * .35, 99)
    lotto.burn(engines.path(v["raw"]), out, v["bar"] if v["kind"] == "script" else local(v["draw_at"]), json.loads(v["picks"]), v["hook"], v["layout"], edit, v["theme"], v["say"], on=part(i), music=edit.get("music"))
    if v["auto_redo"]:
        note = "Made again once by itself: Astra found a problem in the first take. " + note
    db.upd(v["id"], file=name, edit_note=f"{said} {note}".strip(), music=(edit.get("music") or {}).get("id", ""))
    return edit.get("redo")


def make_photo(v):
    i = v["id"]
    if not db.move(i, "queued", "generating"):
        return
    db.upd(i, engine="omni", is_test=0, error="")
    try:
        av = [a for a in (db.avatar(x) for x in json.loads(v["avatars"])) if a and a["images"]]
        if not av:
            raise EngineError("The character for this photo has no photo.")
        if v["engine"] == "pc":
            db.move(i, "generating", "waiting_pc", prompt=looks.photo_prompt(v["notes"]), pc_step="photo", pc_claimed=0)
            return
        if not db.get("gemini_key"):
            raise EngineError("Add your Google Gemini key in Setup first, then press Recreate.")
        db.upd(i, prompt=looks.photo_prompt(v["notes"]))
        stage(i, "Swapping the face with Nano Banana Pro", 3, 97, 40)
        name = engines.photo(db.video(i), av[0]["images"], db.video(i)["prompt"], payer(v, "photo", False))
        PROGRESS.pop(i, None)
        db.move(i, "generating", "review", file=name, tries=0)
    except Exception as e:
        PROGRESS.pop(i, None)
        if not isinstance(e, EngineError):
            log.exception("photo %s", i)
        msg = str(e) if isinstance(e, EngineError) else f"Unexpected error ({type(e).__name__}). Details are in the server log."
        tries = v["tries"] + 1
        if getattr(e, "retry", False) and tries <= 3:
            db.move(i, "generating", "queued", tries=tries, retry_at=time.time() + 120 * 2 ** tries, error=msg)
        else:
            db.move(i, "generating", "failed", error=msg)


def add_photo(aid, src, notes="", engine=""):
    return db.add(kind="photo", status="queued", engine=engine, avatars=json.dumps([aid]), src=src, notes=notes.strip()[:300], title="Face swap")


# ---------- the runner on his PC (Google Flow in his own Chrome) ----------

PC_STALE = 900  # a job the PC took but never finished goes back in line after this


def pc_busy():
    """The job the PC is working on right now, if any."""
    return db.one("SELECT id FROM videos WHERE status='waiting_pc' AND pc_claimed>? ORDER BY pc_claimed DESC LIMIT 1", time.time() - PC_STALE)


def pc_online():
    return time.time() - float(db.get("pc_seen") or 0) < 180 or bool(pc_busy())


def pc_next():
    """The oldest job for the PC, marked as taken. None when there is nothing to do."""
    db.put("pc_seen", time.time())
    expire()
    if db.get("pc_paused"):  # Flow kept making videos the runner could not find: no more credits spent until he resumes
        return None
    for v in db.rows("SELECT * FROM videos WHERE status='waiting_pc' AND pc_claimed<? ORDER BY (kind='script') DESC, id", time.time() - PC_STALE):
        if db.run("UPDATE videos SET pc_claimed=? WHERE id=? AND status='waiting_pc' AND pc_claimed=?", time.time(), v["id"], v["pc_claimed"])[1]:
            return db.video(v["id"])
    return None


def pc_job(v):
    """What the runner needs: the prompt, the pictures in order, the shape and the length."""
    av = [a for a in (db.avatar(x) for x in json.loads(v["avatars"])) if a and a["images"]]
    pics = av[0]["images"][:3] if av else []
    step = v["pc_step"]
    if step == "video":
        return dict(id=v["id"], step=step, prompt=v["prompt"], ratio=engines.ratio(v), seconds=int(v["pc_sec"] or db.get("duration")), images=[v["still"]])
    if step == "photo":
        with Image.open(engines.path(v["src"])) as im:
            r = im.width / im.height
        ratio = min(engines.RATIOS, key=lambda k: abs(engines.RATIOS[k] - r))
        return dict(id=v["id"], step=step, prompt=v["prompt"], ratio=ratio, images=[v["src"]] + pics)
    snap = json.loads(v["look"] or "{}").get("place_photo") if v["look"] else ""
    return dict(id=v["id"], step=step, prompt=v["prompt"], ratio=engines.ratio(v), images=pics + ([snap] if snap and os.path.exists(engines.path(snap)) else []))


def pc_done(i, step, name):
    """The runner finished a step. Returns an error text, or empty."""
    v = db.video(i)
    if not v or v["status"] != "waiting_pc" or v["pc_step"] != step:
        return "This job is no longer waiting for the PC."
    if step == "still":
        if v["kind"] == "lotto" and db.flag("still_gate"):
            db.move(i, "waiting_pc", "still_review", still=name, tries=0, pc_step="")
            telegram.send_still(i)
        else:
            db.move(i, "waiting_pc", "queued", still=name, still_ok=1, notes="", tries=0, pc_step="")
    elif step == "photo":
        db.move(i, "waiting_pc", "review", file=name, tries=0, pc_step="")
    else:
        db.upd(i, raw=name)
        try:
            redo = finish_lotto(db.video(i))
            if redo and not v["auto_redo"]:  # Astra saw a real defect: one new take on the PC before he ever sees it
                db.move(i, "waiting_pc", "waiting_pc", pc_step="video", pc_claimed=0, auto_redo=1, raw="", file="")
                log.info("auto redo %s", i)
                return ""
        except Exception as e:
            log.exception("pc finish %s", i)
            db.move(i, "waiting_pc", "failed", error=str(e) if isinstance(e, EngineError) else f"Unexpected error ({type(e).__name__}).", pc_step="")
            telegram.notify_failed(i)
            return ""
        if db.move(i, "waiting_pc", "review", tries=0, pc_step=""):
            telegram.send_review(i)
    db.put("fail_streak", 0)
    db.put("pc_timeouts", 0)
    return ""


def pc_resume():
    db.put("pc_paused", ""), db.put("pc_timeouts", 0)


def pc_failed(i, msg):
    v = db.video(i)
    if not v or v["status"] != "waiting_pc":
        return
    msg = ("Google Flow on your PC: " + (msg or "it did not finish.").strip())[:400]
    if v["pc_step"] == "video" and re.search(r"did not finish", msg):
        # Flow may well have made (and charged for) the video; the runner just did not see it. Never keep paying for that:
        # one more try for this video, and after two such misses in a row every PC job waits until he presses Resume.
        n = int(db.get("pc_timeouts") or 0) + 1
        db.put("pc_timeouts", n)
        if n >= 2:
            db.put("pc_paused", "Flow made videos but the runner could not pick them up twice in a row, so video making is paused to save your Flow credits. "
                   "Google probably changed Flow. Check your Flow library; the fix comes with a runner update. Press Resume to try again.")
            telegram.say("⏸️ Video making is paused: Google Flow finished videos the runner could not pick up, twice in a row. No more Flow credits are used until you press Resume in Junry Studio.")
            db.upd(i, pc_claimed=0, error=msg + " Paused to save your Flow credits.")
            return
        if v["tries"] >= 1:
            db.move(i, "waiting_pc", "failed", error=msg, pc_step="")
            telegram.notify_failed(i)
            return
    if v["pc_step"] == "video" and re.search(r"violate|policy|policies", msg, re.I):
        look = json.loads(v["look"] or "{}")  # Flow refused the words: step down to a plainer prompt, then to a basic one
        level = int(look.get("plain", 0))
        look["clean"] = int(look.get("clean", 0)) + 1  # every refusal: rewrite what he says with plain, clean words
        if level == 2:  # even the basic words were refused: it is the picture, so make a plain new one (pictures cost nothing)
            look["plain"] = 3
            db.move(i, "waiting_pc", "queued", look=json.dumps(look), tries=0, pc_step="", pc_claimed=0, still="", still_ok=0, raw="",
                    error="Flow refused it again. Rewrote his words and making a plain new picture, then the video.")
            return
        if level < 2:
            for k in looks.EXTRAS + ("jewelry",):
                look.pop(k, None)
            look["plain"] = level + 1
            db.move(i, "waiting_pc", "queued", look=json.dumps(look), tries=0, pc_step="", pc_claimed=0,
                    error="Flow refused the video. Rewrote his words to plain, clean lines and trying again with a " + ("plainer" if level == 0 else "basic") + " prompt.")
            return
        if look["clean"] <= 5:  # a different clean line on the new picture (each refusal costs no credits)
            db.move(i, "waiting_pc", "queued", look=json.dumps(look), tries=0, pc_step="", pc_claimed=0,
                    error="Flow refused the video. Trying another plain, clean line.")
            return
    if v["tries"] < 2:  # Flow's filter often lets the same job through on another try
        db.upd(i, tries=v["tries"] + 1, pc_claimed=time.time() - PC_STALE + 120, error=msg)  # one more try in two minutes
        return
    db.move(i, "waiting_pc", "failed", error=msg, pc_step="")
    if v["kind"] != "photo":
        telegram.notify_failed(i)


def make(v):
    if v["kind"] == "photo":
        return make_photo(v)
    i, test, seconds = v["id"], db.flag("test_mode"), int(db.get("duration"))
    if v["kind"] == "script" or v["engine"] in ("pc", "hf"):
        test = False  # the real thing is made; test mode only keeps it from being posted
    if v["kind"] != "swap" and not v["src"]:  # the clip is timed to the words that are really said
        safe = looks.safe_say(v["script"], v["lang"])
        if safe != v["script"]:
            db.upd(i, script=safe, caption=v["caption"].replace(v["script"], safe))
            v = db.video(i)
    if v["kind"] != "swap":  # a clip no longer than the words need, so there is nothing to wait through
        seconds = script.seconds(script.spoken(v["script"], v["lang"], db.get("num_style"), db.flag("point")), seconds) or seconds
    need_still = v["kind"] != "swap" and not v["still_ok"]
    if not db.move(i, "queued", "making_still" if need_still else "generating"):
        return
    engine = "pc" if v["engine"] == "pc" and v["kind"] != "swap" else "hf" if v["engine"] == "hf" and v["kind"] != "swap" else "flow" if v["src"] and v["kind"] == "script" else script_engine() or "omni" if v["kind"] == "script" else "demo" if test else ("hf" if v["kind"] == "swap" else db.get("engine"))
    if v["engine"] and v["engine"] != engine:
        v["interaction_id"] = v["request_id"] = ""
        db.upd(i, interaction_id="", request_id="")
    db.upd(i, engine=engine, is_test=int(test), error="")
    try:
        av = [a for a in (db.avatar(x) for x in json.loads(v["avatars"])) if a and a["images"]]
        if not av and not (v["kind"] == "swap" and json.loads(v["gj_imgs"] or "[]")):
            raise EngineError("The character for this video has no photo.")
        if need_still and engine == "pc":
            look = json.loads(v["look"]) if v["look"] else looks.pick()
            db.move(i, "making_still", "waiting_pc", look=json.dumps(look), pc_step="still", pc_claimed=0, still_tries=v["still_tries"] + (0 if v["tries"] else 1),
                    prompt=looks.still_prompt(look, min(5, len(av[0]["images"])), v["notes"], engines.wide(v)))
            return
        if need_still:
            stage(i, "Making your picture", 2, 25 if v["kind"] == "script" else 99, 45)
            look = json.loads(v["look"]) if v["look"] else looks.pick()
            db.upd(i, look=json.dumps(look), still_tries=v["still_tries"] + (0 if v["tries"] else 1))
            name = engines.still(v, av[0], looks.still_prompt(look, min(5, len(av[0]["images"])), v["notes"], engines.wide(v)), "demo" if test else ("hf" if engine == "hf" else "omni"), payer(v, "still", test))
            if v["kind"] == "lotto" and db.flag("still_gate"):
                db.move(i, "making_still", "still_review", still=name, tries=0)
                telegram.send_still(i)
            else:
                db.move(i, "making_still", "queued", still=name, still_ok=1, notes="", tries=0)
            db.put("fail_streak", 0)
            return
        if v["kind"] != "swap":
            if not v["raw"]:
                db.upd(i, prompt=looks.video_prompt(script.spoken(v["script"], v["lang"], db.get("num_style"), db.flag("point")), av[0], seconds, v["lang"], v["notes"],
                                                       json.loads(db.video(i)["look"] or "{}"), db.flag("point")))
                if engine == "pc":
                    db.move(i, "generating", "waiting_pc", pc_step="video", pc_claimed=0, pc_sec=seconds)
                    return
                if engine == "flow":
                    payer(v, "video", test)(0, 0)
                    db.move(i, "generating", "waiting_flow")
                    telegram.send_flow(i)
                    return
                stage(i, "Making the video", 25, 75, 110)
                db.upd(i, raw=engines.talk(db.video(i), engine, seconds, payer(v, "video", test)))
            finish_lotto(db.video(i))
        else:
            stage(i, "Getting the Reel", 2, 10, 15)
            if not v["src"]:
                db.upd(i, src=engines.fetch_reel(v))
            src = db.video(i)["src"]
            bad = clip_error(engines.path(src))
            if bad:
                raise EngineError(bad)
            if v["gj_mode"]:
                pics = [a["images"][0] for a in av] + json.loads(v["gj_imgs"] or "[]")
                db.upd(i, prompt=gj_prompt(v, len(pics)))
                stage(i, "Motion transfer" if v["gj_mode"] == "motion" else "Swapping the objects", 10, 98, 240)
                db.upd(i, file=engines.genjutsu(db.video(i), pics[:49 if v["gj_mode"] == "motion" else 30], payer(v, "video", test)))
            else:
                db.upd(i, prompt=looks.swap_prompt(av, v["notes"]))
                stage(i, "Swapping the character", 10, 98, 180)
                db.upd(i, file=engines.swap(db.video(i), [a["images"][0] for a in av], engine, payer(v, "video", test)))
        PROGRESS.pop(i, None)
        db.move(i, "generating", "review", tries=0)
        db.put("fail_streak", 0)
        telegram.send_review(i)
    except Exception as e:
        PROGRESS.pop(i, None)
        if not isinstance(e, EngineError):
            log.exception("video %s", i)
        msg = str(e) if isinstance(e, EngineError) else f"Unexpected error ({type(e).__name__}). Details are in the server log."
        tries = v["tries"] + 1
        if getattr(e, "retry", False) and tries <= 3:
            db.move(i, ("making_still", "generating"), "queued", tries=tries, retry_at=time.time() + 120 * 2 ** tries, error=msg)
            return
        db.move(i, ("making_still", "generating"), "failed", error=msg)
        telegram.notify_failed(i)
        streak = int(db.get("fail_streak")) + 1
        db.put("fail_streak", streak % 3)
        if streak >= 3:
            db.put("running", 0)
            telegram.say("⏸ Three errors in a row, so I stopped Autopilot to save your credits. Fix the problem, then press Start.")


# ---------- posting ----------

def publish(v):
    i = v["id"]
    if v["is_test"] or db.flag("test_mode"):
        db.move(i, "approved", "scheduled")
        telegram.say(f"🧪 Test #{i}: in live mode this would post {'now' if v['post_now'] else 'on ' + when(v['slot_at'])}. Nothing was posted.")
        return
    if v["kind"] == "lotto" and v["draw_at"] - CUTOFF < time.time():
        db.move(i, "approved", "expired")
        return
    if v["slot_at"] < time.time() + 180:
        v["post_now"] = 1
    due = None if v["post_now"] else datetime.fromtimestamp(v["slot_at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    text = v["caption"]
    if db.flag("ai_tag") and "#aigenerated" not in text.lower():
        text = (text + "\n#AIgenerated").strip()
    chans = [c for c in db.jget("buffer_all") if c["id"] in db.jget("buffer_channels")]
    posts, assets = json.loads(v["posts"]), json.loads(v["asset_id"])
    errs = [] if chans else ["No page is selected in Buffer."]
    for c in chans:
        if posts.get(c["id"]):
            continue
        try:
            key = c["org"] + "|" + v["file"]
            if key not in assets:
                assets[key] = buffer.upload(engines.path(v["file"]), c["org"])
                db.upd(i, asset_id=json.dumps(assets))
            posts[c["id"]] = {"id": buffer.post(c, assets[key], text, v["title"], due)}
        except (buffer.BufferError, KeyError, TypeError, OSError) as e:
            unsure = getattr(e, "unsure", False)
            if unsure:
                posts[c["id"]] = {"unsure": True}
            errs.append(f"{c['name']}: {e}" + (" Check Buffer before retrying, it may have gone through." if unsure else ""))
        db.upd(i, posts=json.dumps(posts))
    if errs:
        db.move(i, "approved", "post_failed", error="\n".join(errs))
        telegram.notify_post_failed(i)
    else:
        db.move(i, "approved", "scheduled")
        telegram.say(f"📤 #{i} is in Buffer. " + ("Posting now." if due is None else f"It will post on {when(v['slot_at'])}."))
        if db.flag("channel_on"):  # the same video goes to his Telegram channel when it goes up on the page
            db.put("channel_queue", json.dumps(db.jget("channel_queue") + [{"id": i, "at": time.time() if due is None else v["slot_at"], "tries": 0}]))


def recover():
    """After a restart: resume Higgsfield jobs already paid for; flag Google jobs that may have been charged."""
    for v in db.rows("SELECT * FROM videos WHERE status IN ('making_still','generating')"):
        if v["request_id"] or v["raw"] or v["engine"] == "demo" or (v["kind"] == "swap" and not db.one("SELECT id FROM spend WHERE video_id=? AND at>=?", v["id"], v["updated"] - 1)):
            db.upd(v["id"], status="queued", tries=1 if v["request_id"] else 0)
        else:
            db.upd(v["id"], status="failed", error="The server restarted while this was being made. You may already have been charged. Press Recreate to try again.")


def clean():
    for v in db.rows("SELECT id,file,raw,src,still FROM videos WHERE status IN ('scheduled','rejected','expired') AND updated<? AND slot_at<?", time.time() - 14 * 86400, time.time() - 14 * 86400):
        drop_files(v)


def drop_files(v):
    for k in ("raw", "src"):
        for f in voice.copies(v[k]) if v[k] else []:
            os.remove(f)
    for k in ("file", "raw", "src", "still"):
        if v[k] and os.path.exists(engines.path(v[k])):
            os.remove(engines.path(v[k]))
    db.run("UPDATE videos SET file='',raw='',src='',still='' WHERE id=?", v["id"])


def fix_playback():
    """Once at start: finished videos made before the fix get re-encoded so phones can play them."""
    for v in db.rows("SELECT id,file FROM videos WHERE file!='' AND status IN ('review','approved','scheduled','posted') ORDER BY id DESC LIMIT 60"):
        p = engines.path(v["file"])
        if os.path.exists(p) and lotto.playable(p):
            log.info("re-encoded #%s so phones can play it", v["id"])


def loop(step, every):
    while True:
        try:
            step()
        except Exception:
            log.exception("loop error")
        time.sleep(every)


def step_make():
    v = pick_job()
    if v:
        make(v)


SAFE_DONE = []


def safe_words():
    """Once per start: words a video tool refuses, or that promise a win, come out of scripts and captions not posted yet."""
    if SAFE_DONE:
        return
    SAFE_DONE.append(1)
    for v in db.rows("SELECT * FROM videos WHERE kind='script' AND src='' AND status IN ('queued','making_still','still_review','generating','waiting_pc','review','approved')"):
        safe = looks.safe_say(v["script"], v["lang"])
        if safe != v["script"]:
            db.upd(v["id"], script=safe, caption=v["caption"].replace(v["script"], safe))


def channel_due():
    """Posts to his Telegram channel at the same time the page post goes up."""
    q, keep = db.jget("channel_queue"), []
    for x in q:
        if x["at"] > time.time():
            keep.append(x)
            continue
        v = db.video(x["id"])
        if not v or not v["file"] or v["status"] in ("deleted", "rejected"):
            continue
        err = telegram.to_channel(v)
        if err and x["tries"] < 2:
            keep.append({**x, "tries": x["tries"] + 1, "at": time.time() + 300})
        elif err:
            telegram.say(f"⚠️ #{x['id']} did not reach your Telegram channel: {err}. Make the bot an admin of the channel.")
    if q != keep:
        db.put("channel_queue", json.dumps(keep))


def step_publish():
    safe_words()
    channel_due()
    for v in db.rows("SELECT * FROM videos WHERE status='approved' ORDER BY slot_at"):
        publish(v)
    clean()
