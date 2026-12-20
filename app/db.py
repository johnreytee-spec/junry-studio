import json, os, sqlite3, time
from contextlib import contextmanager

DATA = os.environ.get("DATA_DIR", "/data")
MEDIA = os.path.join(DATA, "media")


def defaults():
    from . import looks, writer
    return {"running": "0", "test_mode": "1", "lotto_on": "1", "lotto_avatar": "", "engine": "pc", "still_gate": "0", "lotto_make_at": "05:00", "lotto_ready_by": "09:00",
            "duration": "10", "lotto_slots": "10:00,15:00,18:30", "reel_slots": "12:00,20:30", "daily_cap": "8", "max_credits": "80",
            "num_style": "spanish", "point": "1", "no_dead_air": "1", "lang": "tagalog", "layout": "mix", "color": "mix", "hooks": looks.HOOKS, "talk_tl": writer.TALK_TL, "lines_new_tl": "[]", "tags": looks.TAGS, "ai_tag": "1", "timezone": "Asia/Manila", "gemini_key": "",
            "omni_model": "gemini-omni-1.2-flash", "image_model": "gemini-3-pro-image",
            "talk": writer.TALK, "lines_new": "[]", "lines_used": "[]", "writer_style": "", "music_on": "1", "music_level": "medium", "music": "[]", "music_off": "[]", "el_key": "", "el_voice": "", "el_voices": "[]", "el_on": "1",
            "gpt_on": "1", "gpt_ok": "", "gpt_model": "gpt-6.3-astra", "hf_ok": "", "hf_models": "{}", "hf_workspace": "", "tg_token": "", "tg_bot": "", "tg_chat": "", "tg_code": "", "tg_offset": "0",
            "tg_channel": "@bossjameshearing", "channel_on": "1", "channel_queue": "[]",
            "channel_msg": "{caption}\n\n👉 I-follow ang Facebook page: BOSS james manila source hearing",
            "buffer_key": "", "buffer_all": "[]", "buffer_channels": "[]", "fail_streak": "0",
            "places": looks.PLACES, "outfits": looks.OUTFITS, "wear_beach": looks.BEACHWEAR, "wear_out": looks.STREETWEAR, "jewelry": looks.JEWELRY, "rules": looks.RULES}


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS avatars(id INTEGER PRIMARY KEY, name TEXT, voice TEXT DEFAULT '', language TEXT DEFAULT '',
  images TEXT DEFAULT '[]', active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS videos(
  id INTEGER PRIMARY KEY, kind TEXT, title TEXT DEFAULT '', status TEXT, is_test INTEGER DEFAULT 0, engine TEXT DEFAULT '',
  avatars TEXT DEFAULT '[]', url TEXT DEFAULT '', src TEXT DEFAULT '', draw_at REAL DEFAULT 0, picks TEXT DEFAULT '[]',
  look TEXT DEFAULT '', hook TEXT DEFAULT '', layout TEXT DEFAULT 'red', theme TEXT DEFAULT 'red', lang TEXT DEFAULT 'bisaya', still TEXT DEFAULT '', still_ok INTEGER DEFAULT 0, still_tries INTEGER DEFAULT 0,
  script TEXT DEFAULT '', caption TEXT DEFAULT '', notes TEXT DEFAULT '', prompt TEXT DEFAULT '',
  request_id TEXT DEFAULT '', interaction_id TEXT DEFAULT '', raw TEXT DEFAULT '', edit_note TEXT DEFAULT '', file TEXT DEFAULT '',
  tg_message INTEGER DEFAULT 0, slot_at REAL DEFAULT 0, post_now INTEGER DEFAULT 0, asset_id TEXT DEFAULT '{}', posts TEXT DEFAULT '{}',
  bar TEXT DEFAULT '', say TEXT DEFAULT '', error TEXT DEFAULT '', retry_at REAL DEFAULT 0, tries INTEGER DEFAULT 0, created REAL, updated REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_per_slot ON videos(slot_at) WHERE kind='lotto' AND slot_at>0;
CREATE TABLE IF NOT EXISTS spend(id INTEGER PRIMARY KEY, video_id INTEGER, at REAL, what TEXT, usd REAL DEFAULT 0, credits REAL DEFAULT 0, is_test INTEGER);
"""


@contextmanager
def conn():
    c = sqlite3.connect(os.path.join(DATA, "app.db"), timeout=30)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    os.makedirs(MEDIA, exist_ok=True)
    with conn() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        have = {r["name"] for r in c.execute("PRAGMA table_info(videos)")}
        for k in ("bar", "say", "music", "pc_step", "gj_mode", "gj_res", "gj_imgs"):  # added after the first release
            if k not in have:
                c.execute(f"ALTER TABLE videos ADD COLUMN {k} TEXT DEFAULT ''")
        for k in ("pc_claimed", "pc_sec", "auto_redo"):
            if k not in have:
                c.execute(f"ALTER TABLE videos ADD COLUMN {k} REAL DEFAULT 0")
        if not c.execute("SELECT 1 FROM settings WHERE k='auto_morning'").fetchone():  # once: the day's three are made on his PC each morning, no picture check in between
            for k, v in (("engine", "pc"), ("still_gate", "0"), ("auto_morning", "1")):
                c.execute("INSERT OR REPLACE INTO settings(k,v) VALUES(?,?)", (k, v))
        if not c.execute("SELECT 1 FROM settings WHERE k='luxe_outside'").fetchone():  # once: his saved place list gets the new luxury outdoor places
            r = c.execute("SELECT v FROM settings WHERE k='places'").fetchone()
            if r:
                from . import looks
                have = r[0].splitlines()
                more = [x for x in looks.NEW_PLACES.splitlines() if x not in have]
                c.execute("UPDATE settings SET v=? WHERE k='places'", ("\n".join(have + more),))
            c.execute("INSERT OR REPLACE INTO settings(k,v) VALUES('luxe_outside','1')")
        if not c.execute("SELECT 1 FROM settings WHERE k='real_cebu'").fetchone():  # once: only real, well-known Cebu places; lines he wrote himself stay
            r = c.execute("SELECT v FROM settings WHERE k='places'").fetchone()
            if r:
                from . import looks
                old = set(looks.OLD_PLACES.splitlines() + looks.NEW_PLACES.splitlines())
                mine = [x for x in r[0].splitlines() if x.strip() and x not in old and x not in looks.REAL_PLACES.splitlines()]
                c.execute("UPDATE settings SET v=? WHERE k='places'", ("\n".join(looks.REAL_PLACES.splitlines() + mine),))
            c.execute("INSERT OR REPLACE INTO settings(k,v) VALUES('real_cebu','1')")


def get(k):
    with conn() as c:
        r = c.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return r["v"] if r else defaults().get(k, "")


def put(k, v):
    with conn() as c:
        c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def flag(k):
    return get(k) == "1"


def jget(k):
    return json.loads(get(k) or "[]")


def rows(sql, *a):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, a).fetchall()]


def one(sql, *a):
    r = rows(sql, *a)
    return r[0] if r else None


def run(sql, *a):
    with conn() as c:
        cur = c.execute(sql, a)
        return cur.lastrowid, cur.rowcount


def video(i):
    return one("SELECT * FROM videos WHERE id=?", i)


def avatar(i):
    a = one("SELECT * FROM avatars WHERE id=?", i)
    if a:
        a["images"] = json.loads(a["images"])
    return a


def add(**f):
    now = time.time()
    f.update(created=now, updated=now)
    return run(f"INSERT INTO videos({','.join(f)}) VALUES({','.join('?' * len(f))})", *f.values())[0]


def upd(i, **f):
    f["updated"] = time.time()
    return run("UPDATE videos SET " + ",".join(k + "=?" for k in f) + " WHERE id=?", *f.values(), i)[1]


def move(i, frm, to, **f):
    """Atomic status change: False if someone else already moved it."""
    f.update(status=to, updated=time.time())
    frm = (frm,) if isinstance(frm, str) else tuple(frm)
    return run("UPDATE videos SET " + ",".join(k + "=?" for k in f) + " WHERE id=? AND status IN (" + ",".join("?" * len(frm)) + ")",
               *f.values(), i, *frm)[1] == 1
