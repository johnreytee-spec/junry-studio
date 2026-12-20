import json, logging, os, re, time
import requests
from . import db, engines, worker

log = logging.getLogger("telegram")
BASE = os.environ.get("TG_BASE", "https://api.telegram.org")


def call(method, files=None, http_timeout=60, **p):
    tok = db.get("tg_token")
    if not tok:
        return None
    try:
        j = requests.post(f"{BASE}/bot{tok}/{method}", **({"data": p, "files": files} if files else {"json": p}), timeout=http_timeout).json()
    except (requests.RequestException, ValueError) as e:
        log.warning("%s: %s", method, type(e).__name__)  # the URL holds the token, so it is never logged
        return None
    if not j.get("ok"):
        log.warning("%s: %s", method, j.get("description"))
        return {"_error": j.get("description", "error")}
    return j["result"]


def say(text, **p):
    if db.get("tg_chat"):
        return call("sendMessage", chat_id=db.get("tg_chat"), text=text[:4000], **p)


def kb(*rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in r] for r in rows]}


def remember(i, m):
    if m and m.get("message_id"):
        db.upd(i, tg_message=m["message_id"])


def send_file(i, method, field, name, cap, keys):
    if not db.get("tg_chat"):
        return
    with open(engines.path(name), "rb") as f:
        m = call(method, files={field: (name, f)}, http_timeout=300, chat_id=db.get("tg_chat"), caption=cap[:1000], reply_markup=json.dumps(keys),
                 **({"supports_streaming": "true"} if field == "video" else {}))
    if not m or "_error" in m:
        m = say(f"#{i} is ready, but I could not send the file here. Open the dashboard.")
    remember(i, m)


def send_still(i):
    v = db.video(i)
    look = json.loads(v["look"])
    # Photos over Telegram's size limit go as a document.
    big = os.path.getsize(engines.path(v["still"])) > 9_000_000
    send_file(i, "sendDocument" if big else "sendPhoto", "document" if big else "photo", v["still"],
              f"🖼 #{i} {v['title']}\n📍 {look['place'].split('|')[0].strip()}\n\nDoes this look like you? If yes, I will make the video.",
              kb([("✅ Make video", f"still:{i}"), ("🔁 New image", f"redo:{i}")], [("❌ Reject", f"no:{i}")]))


def send_review(i):
    v = db.video(i)
    t = "🧪 TEST " if v["is_test"] else "🎬 "
    if v["kind"] == "script":
        cap = f"{t}#{i} {v['title']}\n\n🗣 {v['script'][:500]}\n\nCheck the numbers before you approve." + (f"\n\n🤖 {v['edit_note']}" if v["edit_note"] else "")
    elif v["kind"] == "lotto":
        cap = f"{t}#{i} {v['title']}\nPosts: {worker.when(v['slot_at'])}\n\n🗣 {v['script']}\n\nCheck the numbers before you approve." + (f"\n\n🤖 {v['edit_note']}" if v["edit_note"] else "")
    else:
        names = ", ".join(a["name"] for a in (db.avatar(x) for x in json.loads(v["avatars"])) if a)
        cap = f"{t}#{i} {v['title']}\nCharacter: {names}\n\n📝 {v['caption'] or '(no caption)'}"
    send_file(i, "sendVideo", "video", v["file"], cap + "\n\nWant changes? Reply to this video.",
              kb([("✅ Approve", f"ok:{i}"), ("⚡ Post now", f"now:{i}")], [("❌ Reject", f"no:{i}")]))


def send_flow(i):
    v = db.video(i)
    send_file(i, "sendDocument", "document", v["still"], f"✋ #{i} Make this in Google Flow. This is the first frame. Paste the prompt from the next message, then reply to it with the MP4.", kb([("❌ Reject", f"no:{i}")]))
    remember(i, say(v["prompt"]))


def notify_failed(i):
    v = db.video(i)
    say(f"⚠️ #{i} {v['title']}: {v['error']}", reply_markup=kb([("🔁 Recreate", f"redo:{i}"), ("❌ Cancel", f"no:{i}")]))


def notify_post_failed(i):
    v = db.video(i)
    say(f"⚠️ #{i} was not posted:\n{v['error']}", reply_markup=kb([("🔁 Try again", f"post:{i}")]))


def ask_avatar(i):
    av = [a for a in (db.avatar(r["id"]) for r in db.rows("SELECT id FROM avatars WHERE active=1 ORDER BY name")) if a["images"]]
    if not av:
        say("You have no characters yet. Add one in the Character Bank.")
        return
    b = [(a["name"][:30], f"av:{i}:{a['id']}") for a in av]
    remember(i, say(f"Reel received (#{i}). Who should replace the person in it?", reply_markup=kb(*[b[k:k + 2] for k in range(0, len(b), 2)], [("❌ Cancel", f"no:{i}")])))


HELP = "Paste a Facebook Reel link to swap it.\n/status  see what is happening\n/pause  stop Autopilot\n/resume  start Autopilot"


def command(text):
    cmd = text.split()[0].split("@")[0].lower()
    if cmd == "/pause":
        db.put("running", 0)
        return "Autopilot stopped. Videos already in Buffer will still post."
    if cmd == "/resume":
        if worker.missing():
            return "Setup is not finished yet. Check the dashboard."
        db.put("running", 1)
        return "Autopilot is running."
    if cmd == "/status":
        n = {r["status"]: r["n"] for r in db.rows("SELECT status,COUNT(*) n FROM videos GROUP BY status")}
        return (f"{'▶️ Running' if db.flag('running') else '⏸ Stopped'}{' (test mode)' if db.flag('test_mode') else ''}\nVideos today: {worker.made_today()} of {db.get('daily_cap')}\n"
                f"For approval: {n.get('review', 0) + n.get('still_review', 0)}\nIn queue: {n.get('queued', 0)}")
    return HELP


def download(fid):
    f = call("getFile", file_id=fid)
    if not f or "_error" in f:
        return None
    n, p = engines.new(0, "mp4", "tg")
    try:
        r = requests.get(f"{BASE}/file/bot{db.get('tg_token')}/{f['file_path']}", timeout=300)
    except requests.RequestException:
        return None
    if not r.ok:
        return None
    with open(p, "wb") as o:
        o.write(r.content)
    return n


def on_button(q, chat):
    m = q.get("message") or {}
    if not chat or str(m.get("chat", {}).get("id")) != chat:
        return
    act, _, rest = q.get("data", "").partition(":")
    ids = [int(x) for x in rest.split(":") if x.isdigit()]
    fn = {"ok": worker.approve, "now": lambda i: worker.approve(i, True), "still": worker.approve_still, "redo": worker.recreate,
          "no": worker.reject, "post": worker.retry_post, "av": worker.choose}.get(act)
    if not fn or len(ids) != (2 if act == "av" else 1):
        return
    msg = fn(*ids)
    call("answerCallbackQuery", callback_query_id=q["id"], text=msg[:190])
    again = act == "no" and db.video(ids[0])["status"] == "rejected" and (db.video(ids[0])["kind"] != "swap" or db.video(ids[0])["avatars"] != "[]")
    call("editMessageReplyMarkup", chat_id=chat, message_id=m["message_id"], reply_markup=kb([("🔁 Recreate", f"redo:{ids[0]}")]) if again else kb())
    say(f"#{ids[0]}: {msg}" + (" Press Recreate, or reply to the video with what to change." if again else ""))


def handle(u):
    chat = db.get("tg_chat")
    if u.get("callback_query"):
        return on_button(u["callback_query"], chat)
    m = u.get("message")
    if not m:
        return
    text, cid, code = (m.get("text") or m.get("caption") or "").strip(), str(m["chat"]["id"]), db.get("tg_code")
    if code and re.fullmatch(r"/start(@\w+)? " + re.escape(code), text):
        db.put("tg_chat", cid)
        db.put("tg_code", "")
        say("✅ Connected. I will send videos here for your approval.\n\n" + HELP)
        return
    if not chat or cid != chat:
        return
    rep = m.get("reply_to_message")
    v = rep and db.one("SELECT * FROM videos WHERE tg_message=?", rep["message_id"])
    vid = m.get("video") or m.get("document")
    if vid:
        if vid.get("file_size", 0) > 20_000_000:
            say("This file is over 20 MB, so I cannot get it here. Upload it on the dashboard.")
            return
        n = download(vid["file_id"])
        bad = "I could not download the file. Send it again." if not n else worker.clip_error(engines.path(n)) if not (v and v["status"] == "waiting_flow") else None
        if bad:
            say(bad)
        elif v and v["status"] == "waiting_flow":
            say(worker.attach_clip(v["id"], n))
        else:
            ask_avatar(worker.add_swap(src=n, caption=text))
        return
    link = re.search(r"https://\S+", text)
    if link and engines.reel_host(link.group()):
        ask_avatar(worker.add_swap(url=link.group(), caption=text.replace(link.group(), "")))
    elif text.startswith("/"):
        say(command(text))
    elif v and text:
        say(f"#{v['id']}: {worker.recreate(v['id'], text)}")


def loop():
    while True:
        if not db.get("tg_token"):
            time.sleep(3)
            continue
        r = call("getUpdates", http_timeout=40, timeout=25, offset=int(db.get("tg_offset")), allowed_updates=["message", "callback_query"])
        if not isinstance(r, list):
            time.sleep(5)
            continue
        for u in r:
            db.put("tg_offset", u["update_id"] + 1)
            try:
                handle(u)
            except Exception:
                log.exception("update failed")
        time.sleep(0.3)


# ---------- his public channel (t.me/bossjameshearing): every video that posts on his page goes here too ----------

def channel_text(v):
    """His own message for the channel. {caption}, {title}, {numbers} and {date} are filled in."""
    nums = "\n".join(f"{p['game']}: " + "-".join(str(n) for n in p["nums"]) for p in json.loads(v["picks"] or "[]"))
    from datetime import datetime
    day = datetime.fromtimestamp(v["draw_at"] or time.time(), worker.tz()).strftime("%b %d, %Y") if v["draw_at"] else ""
    t = db.get("channel_msg") or "{caption}"
    for k, x in (("{caption}", v["caption"] or ""), ("{title}", v["title"] or ""), ("{numbers}", nums), ("{date}", day)):
        t = t.replace(k, x)
    return t.strip()[:1024]


def to_channel(v):
    """Sends the finished video with his message to the channel. Returns an error text, or empty."""
    ch = db.get("tg_channel").strip()
    if not db.get("tg_token") or not ch:
        return "Telegram is not connected, or no channel is set."
    with open(engines.path(v["file"]), "rb") as f:
        m = call("sendVideo", files={"video": (v["file"], f)}, http_timeout=300, chat_id=ch, caption=channel_text(v), supports_streaming="true")
    if not m:
        return "No answer from Telegram."
    if "_error" in m:
        return m["_error"]
    return ""


def channel_say(text):
    ch = db.get("tg_channel").strip()
    if not db.get("tg_token") or not ch:
        return "Connect Telegram in Setup first."
    m = call("sendMessage", chat_id=ch, text=text[:4000])
    return "" if m and "_error" not in m else (m or {}).get("_error", "No answer from Telegram.")
