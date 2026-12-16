"""Plans the day, makes videos, hands approved ones to Buffer."""
import json, logging, os, sqlite3, threading, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from . import buffer, db, editor, engines, hf, looks, lotto, script, telegram
from .common import EngineError

log = logging.getLogger("worker")
_lock = threading.Lock()
OPEN = ("queued", "making_still", "still_review", "generating", "waiting_flow", "review", "failed")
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
        return "Tapos na ang video na ito."
    if v["kind"] == "script":
        if db.flag("test_mode"):
            return "Naka-test mode pa, kaya hindi ito ipo-post. Pindutin ang Go live sa Setup kapag gusto mo nang mag-post."
        if not db.jget("buffer_channels"):
            return "Ikonekta muna ang Facebook page sa Setup."
        now, slot = True, time.time()
    if v["kind"] == "lotto":
        if v["draw_at"] - CUTOFF < time.time():
            db.move(i, "review", "expired")
            return "Huli na, malapit na o tapos na ang draw. Hindi na ito ipo-post."
        now = now or v["slot_at"] < time.time() + 420
        slot = v["slot_at"]
    with _lock:  # two quick approvals must not get the same time
        if v["kind"] == "swap":
            taken = {round(r["slot_at"]) for r in db.rows("SELECT slot_at FROM videos WHERE kind='swap' AND post_now=0 AND status IN ('approved','scheduled') AND slot_at>?", time.time())}
            slot = time.time() if now else next((s for s in upcoming("reel_slots", len(taken) + 1, time.time() + 600) if round(s) not in taken), time.time())
            now = now or not times("reel_slots")
        ok = db.move(i, "review", "approved", slot_at=slot, post_now=int(now), tries=0, retry_at=0, error="")
    return ("Approved. Ipo-post na ngayon." if now else f"Approved. Lalabas sa {when(slot)}.") if ok else "Tapos na ang video na ito."


def approve_still(i):
    return "Gagawin na ang video." if db.move(i, "still_review", "queued", still_ok=1, notes="", tries=0) else "Tapos na ang larawang ito."


def reject(i):
    return "Rejected. Hindi ito ipo-post." if db.move(i, OPEN + ("choosing",), "rejected") else "Tapos na ang video na ito."


def recreate(i, notes=""):
    v = db.video(i)
    if not v or v["status"] not in ("review", "still_review", "waiting_flow", "failed", "rejected"):
        return "Hindi na ito puwedeng i-recreate."
    if v["kind"] == "lotto" and v["draw_at"] - CUTOFF < time.time():
        return "Tapos na ang draw para sa hint na ito."
    if v["kind"] == "swap" and not (v["src"] or v["url"]):
        return "Wala na ang source video. Ipasok ulit ang Reel."
    notes = notes.strip()[:800]
    f = dict(notes=notes, error="", tries=0, retry_at=0, request_id="", file="", prompt="")
    if v["kind"] == "lotto" and not v["still_ok"]:
        if v["still_tries"] >= 2 and v["still"]:
            return "Dalawang larawan na ang nagawa para rito. Gamitin ang larawan o i-reject."
        f.update(still="", look=v["look"] if notes else "")
    elif v["kind"] == "script" and v["status"] != "failed" and not notes:
        f.update(raw="", interaction_id="", still="", still_ok=0, look="", hook=script.headline(v["script"]) and v["hook"] or hook(v["layout"]), theme=theme())
    elif v["status"] != "failed" or v["file"]:
        f["raw"] = ""
        if not notes:
            f["interaction_id"] = ""
    db.move(i, v["status"], "queued", **f)
    late = " Naabot na ang limit ngayong araw kaya bukas pa ito." if made_today() >= int(db.get("daily_cap")) else ""
    return "Ire-recreate" + (" gamit ang notes mo." if notes else ".") + late


def retry_post(i):
    v = db.video(i)
    if not v or v["status"] != "post_failed":
        return "Wala nang uulitin."
    if v["kind"] == "lotto" and v["draw_at"] - CUTOFF < time.time():
        db.move(i, "post_failed", "expired")
        return "Tapos na ang draw kaya hindi na ito ipo-post."
    posts = {k: p for k, p in json.loads(v["posts"]).items() if p.get("id")}
    db.move(i, "post_failed", "approved", posts=json.dumps(posts), error="", post_now=int(v["post_now"] or v["slot_at"] < time.time() + 420))
    return "Susubukan ulit i-post."


def clip_error(path):
    try:
        s = lotto.probe(path)[2]
    except Exception:
        return "Hindi mabasa ang video file."
    if not 4 <= s <= 30:
        return f"{s:.0f} segundo ang video. 4 hanggang 30 segundo lang ang kaya ng Higgsfield swap. Hindi ko ito pinuputol nang kusa."


def add_swap(avatars=(), url="", src="", caption="", title=""):
    return db.add(kind="swap", status="queued" if avatars else "choosing", avatars=json.dumps(list(avatars)), url=url, src=src, caption=caption.strip(), title=title.strip() or "Reel swap")


def choose(i, aid):
    a = db.avatar(aid)
    if not a or not a["images"]:
        return "Wala nang larawan ang avatar na ito."
    return f"Isa-swap kay {a['name']}." if db.move(i, "choosing", "queued", avatars=json.dumps([aid])) else "Nakapili ka na."


def attach_clip(i, name):
    v = db.video(i)
    if not v or v["status"] not in ("waiting_flow", "review"):
        return "Hindi naghihintay ng clip ang video na ito."
    db.upd(i, raw=name)
    finish_lotto(db.video(i))
    if db.move(i, ("waiting_flow", "review"), "review"):
        telegram.send_review(i)
    return "Natanggap ang clip at nalagyan na ng numbers."


# ---------- making ----------

def style():
    """"mix" alternates between the two sample looks."""
    if db.get("layout") != "mix":
        return db.get("layout")
    last = db.one("SELECT layout FROM videos WHERE kind!='swap' ORDER BY id DESC LIMIT 1")
    return "red" if last and last["layout"] == "sample" else "sample"


def theme():
    """A random color and pattern, skipping whatever the last few videos used."""
    last = [r["theme"] for r in db.rows("SELECT theme FROM videos WHERE kind!='swap' ORDER BY id DESC LIMIT 6")]
    pick = db.get("color")
    colors = [pick] if pick in lotto.THEMES else [c for c in lotto.THEMES if c != "pasko" or datetime.now(tz()).month == 12]
    fresh = [c for c in colors if c not in [t.partition("/")[0] for t in last]] or colors
    pats = [x for x in lotto.PATTERNS if x not in [t.partition("/")[2] for t in last[:3]]]
    return lotto.R.choice(fresh) + "/" + lotto.R.choice(pats)


def hook(layout="sample"):
    """Never the same text twice in a row when there is a choice."""
    h = looks.lines("tags" if layout == "red" else "hooks")
    if datetime.now(tz()).month != 12:
        h = [x for x in h if "pasku" not in x.lower()] or h
    last = [r["hook"] for r in db.rows("SELECT hook FROM videos WHERE kind!='swap' AND layout=? ORDER BY id DESC LIMIT ?", layout, max(1, len(h) // 2))]
    return lotto.R.choice([x for x in h if x not in last] or h or [""])


def plan():
    """One lotto video per posting time, prepared up to a day ahead."""
    if not db.flag("lotto_on"):
        return
    for t in upcoming("lotto_slots", len(times("lotto_slots")), time.time() + 1500):
        if t > time.time() + 86400 or db.one("SELECT id FROM videos WHERE kind='lotto' AND slot_at=?", t):
            continue
        draw = lotto.next_draw(t, tz())
        look = style()
        picks = lotto.pick(draw, look)
        try:
            db.add(kind="lotto", status="queued", slot_at=t, draw_at=draw.timestamp(), picks=json.dumps(picks), avatars=json.dumps([int(db.get("lotto_avatar"))]),
                   title=" at ".join(dict.fromkeys(p["game"] for p in picks)) + " hint", hook=hook(look), layout=look, theme=theme(), lang=db.get("lang"),
                   script=lotto.script(draw, picks, db.get("num_style"), db.get("lang")), caption=lotto.caption(draw, picks))
        except sqlite3.IntegrityError:
            pass


def script_engine():
    """Where a pasted script is made. Never the manual Flow route: pressing Go must finish by itself."""
    if db.get("engine") == "hf" and db.get("hf_ok"):
        return "hf"
    return "omni" if db.get("gemini_key") else ""


def add_script(text, layout="", colors="", line=""):
    """One pasted script = picture, video and overlay with no more questions. Returns (id, error)."""
    text = text.strip()
    cap = int(db.get("duration"))
    if not text:
        return 0, "I-paste muna ang script."
    if not lotto_avatar():
        return 0, "Magdagdag muna ng litrato mo sa Characters."
    if not script_engine():
        return 0, "Ilagay muna ang Gemini key."
    picks, spoken = script.read(text, db.get("num_style"))
    if not script.seconds(spoken, cap):
        return 0, f"Masyadong mahaba para sa {cap} segundo. Hanggang mga {script.words_limit(cap)} salita lang, kasama ang bawat number."
    look, now = layout if layout in ("sample", "red") else style(), datetime.now(tz())
    c, _, p = colors.partition("/")
    colors = colors if c in lotto.THEMES and p in lotto.PATTERNS else theme()
    head = script.headline(text)
    cap_text = text + (f"\n\n{lotto.DISCLAIMER}\n#LottoHint #PCSO" if picks else "")
    title = " at ".join(dict.fromkeys(p["game"] for p in picks)) + " hint" if picks else (script.sentences(text) or ["Script"])[0][:60]
    return db.add(kind="script", status="queued", picks=json.dumps(picks), avatars=json.dumps([int(db.get("lotto_avatar"))]), title=title, hook=head or line.strip()[:60] or hook(look), layout=look, theme=colors,
                  lang=script.lang(text, db.get("lang")), script=text, bar=script.strip(text, picks, now), say="" if picks else script.closing(text), caption=cap_text), ""


def expire():
    for v in db.rows("SELECT id,status FROM videos WHERE kind='lotto' AND draw_at<? AND status IN ('queued','still_review','waiting_flow','review','failed')", time.time() + CUTOFF):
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
        if full and not v["raw"] and not v["request_id"]:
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
    edit, note = editor.plan(v, db.avatar(json.loads(v["avatars"])[0]))
    name, out = engines.new(v["id"], "mp4")
    lotto.burn(engines.path(v["raw"]), out, v["bar"] if v["kind"] == "script" else local(v["draw_at"]), json.loads(v["picks"]), v["hook"], v["layout"], edit, v["theme"], v["say"])
    db.upd(v["id"], file=name, edit_note=note)


def make(v):
    i, test, seconds = v["id"], db.flag("test_mode"), int(db.get("duration"))
    if v["kind"] == "script":
        test = False  # Go makes the real thing; test mode only keeps it from being posted
        spoken = script.read(v["script"], db.get("num_style"))[1]
        seconds = script.seconds(spoken, seconds) or seconds
    need_still = v["kind"] != "swap" and not v["still_ok"]
    if not db.move(i, "queued", "making_still" if need_still else "generating"):
        return
    engine = script_engine() or "omni" if v["kind"] == "script" else "demo" if test else ("hf" if v["kind"] == "swap" else db.get("engine"))
    if v["engine"] and v["engine"] != engine:
        v["interaction_id"] = v["request_id"] = ""
        db.upd(i, interaction_id="", request_id="")
    db.upd(i, engine=engine, is_test=int(test), error="")
    try:
        av = [a for a in (db.avatar(x) for x in json.loads(v["avatars"])) if a and a["images"]]
        if not av:
            raise EngineError("Walang larawan ang avatar ng video na ito.")
        if need_still:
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
                db.upd(i, prompt=looks.video_prompt(spoken if v["kind"] == "script" else v["script"], av[0], seconds, v["lang"], v["notes"]))
                if engine == "flow":
                    payer(v, "video", test)(0, 0)
                    db.move(i, "generating", "waiting_flow")
                    telegram.send_flow(i)
                    return
                db.upd(i, raw=engines.talk(db.video(i), engine, seconds, payer(v, "video", test)))
            finish_lotto(db.video(i))
        else:
            if not v["src"]:
                db.upd(i, src=engines.fetch_reel(v))
            src = db.video(i)["src"]
            bad = clip_error(engines.path(src))
            if bad:
                raise EngineError(bad)
            db.upd(i, prompt=looks.swap_prompt(av, v["notes"]))
            db.upd(i, file=engines.swap(db.video(i), [a["images"][0] for a in av], engine, payer(v, "video", test)))
        db.move(i, "generating", "review", tries=0)
        db.put("fail_streak", 0)
        telegram.send_review(i)
    except Exception as e:
        if not isinstance(e, EngineError):
            log.exception("video %s", i)
        msg = str(e) if isinstance(e, EngineError) else f"Hindi inaasahang error ({type(e).__name__}). Nasa server log ang detalye."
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
            telegram.say("⏸ Tatlong sunod na error kaya pinahinto ko muna ang system para hindi masayang ang credits. Ayusin muna, tapos pindutin ang Start.")


# ---------- posting ----------

def publish(v):
    i = v["id"]
    if v["is_test"]:
        db.move(i, "approved", "scheduled")
        telegram.say(f"🧪 Test #{i}: kung live ito, lalabas sana {'ngayon' if v['post_now'] else 'sa ' + when(v['slot_at'])}. Walang na-post.")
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
    errs = [] if chans else ["Walang napiling page sa Buffer."]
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
            errs.append(f"{c['name']}: {e}" + (" Silipin muna ang Buffer bago ulitin, baka pumasok na." if unsure else ""))
        db.upd(i, posts=json.dumps(posts))
    if errs:
        db.move(i, "approved", "post_failed", error="\n".join(errs))
        telegram.notify_post_failed(i)
    else:
        db.move(i, "approved", "scheduled")
        telegram.say(f"📤 #{i} nasa Buffer na. " + ("Ipo-post na ngayon." if due is None else f"Lalabas sa {when(v['slot_at'])}."))


def recover():
    """After a restart: resume Higgsfield jobs already paid for; flag Google jobs that may have been charged."""
    for v in db.rows("SELECT * FROM videos WHERE status IN ('making_still','generating')"):
        if v["request_id"] or v["raw"] or v["engine"] == "demo" or (v["kind"] == "swap" and not db.one("SELECT id FROM spend WHERE video_id=? AND at>=?", v["id"], v["updated"] - 1)):
            db.upd(v["id"], status="queued", tries=1 if v["request_id"] else 0)
        else:
            db.upd(v["id"], status="failed", error="Nag-restart ang server habang ginagawa ito. Posibleng nasingil na. Pindutin ang Recreate kung gusto mong ulitin.")


def clean():
    for v in db.rows("SELECT id,file,raw,src,still FROM videos WHERE status IN ('scheduled','rejected','expired') AND updated<? AND slot_at<?", time.time() - 14 * 86400, time.time() - 14 * 86400):
        for k in ("file", "raw", "src", "still"):
            if v[k] and os.path.exists(engines.path(v[k])):
                os.remove(engines.path(v[k]))
        db.run("UPDATE videos SET file='',raw='',src='',still='' WHERE id=?", v["id"])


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


def step_publish():
    for v in db.rows("SELECT * FROM videos WHERE status='approved' ORDER BY slot_at"):
        publish(v)
    clean()
