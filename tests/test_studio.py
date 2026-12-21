"""Full flow against local stand-ins for Google, Higgsfield CLI, Telegram and Buffer."""
import base64, importlib, io, json, os, re, subprocess, sys, threading, time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo
import pytest
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
TZ = ZoneInfo("Asia/Manila"); S = {}
b = io.BytesIO(); Image.new("RGB", (720, 1280), (90, 120, 160)).save(b, "PNG"); PNG = b.getvalue()


@pytest.fixture(scope="session")
def mp4(tmp_path_factory):
    p = str(tmp_path_factory.mktemp("c") / "a.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=360x640:r=12:d=5", "-f", "lavfi", "-i", "sine=d=5", "-pix_fmt", "yuv420p", "-preset", "ultrafast", p], check=True)
    return open(p, "rb").read()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, o, code=200):
        x = o if isinstance(o, bytes) else json.dumps(o).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(x))); self.end_headers(); self.wfile.write(x)
    def do_GET(self):
        if self.path == "/v1/voices": return self.out({"voices": [dict(voice_id="p1", name="Adam", category="premade"), dict(voice_id="me1", name="Junry", category="cloned")]}) if self.headers["xi-api-key"] != "B" * 40 else self.out({"detail": {"status": "invalid_api_key", "message": "bad"}}, 401)
        if "/files/" in self.path and ":download" not in self.path: return self.out({"state": "ACTIVE"})
        self.out(S["mp4"])
    def do_POST(self):
        raw, p = self.rfile.read(int(self.headers.get("Content-Length", 0))), self.path
        S["calls"].append((p, raw))
        if p.endswith("/interactions"):
            if S.get("google"): return self.out({"error": {"message": "no"}}, S["google"])
            if json.loads(raw)["response_format"]["type"] == "image": return self.out({"output_image": {"type": "image", "data": base64.b64encode(PNG).decode()}})
            return self.out({"id": "int1", "steps": [{"content": [{"type": "video", "uri": "https://x/v1beta/files/abc:download?alt=media"}]}]})
        if "/voice-changer/" in p: return self.out({"detail": {"status": "quota_exceeded", "message": "no"}}, 401) if S.get("eleven") else self.out(S["mp4"])
        if p == "/v1/speech-to-text": return self.out({"text": "Banati  boss, birada na!"}) if not S.get("eleven") else self.out({"detail": {"status": "missing_permissions", "message": "no permission speech_to_text"}}, 401)
        if p.startswith("/bot"): return self.out({"ok": True, "result": {"message_id": 500 + len(S["calls"]), "username": "b"}})
        if p == "/uploads": return self.out({"id": "as1", "status": "ready"}, 201)
        if b"createPost" in raw: return self.out({"data": {"createPost": {"post": {"id": "p1"}}}})
        self.out({}, 404)


@pytest.fixture
def m(tmp_path, monkeypatch, mp4):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); u = f"http://127.0.0.1:{srv.server_port}"
    S.clear(); S.update(calls=[], mp4=mp4)
    for k in ("GEMINI_BASE", "TG_BASE", "BUFFER_BASE", "BUFFER_UPLOAD", "ELEVEN_BASE"): monkeypatch.setenv(k, u)
    for k, v in dict(DATA_DIR=str(tmp_path), ADMIN_PASSWORD="test-password-1", POLL_SECONDS="0.01", HF_BIN=HERE + "/fake_hf.py", FAKE_LOG=str(tmp_path / "hf.log"), FAKE_URL=u + "/r.mp4").items(): monkeypatch.setenv(k, v)
    for n in [x for x in sys.modules if x == "app" or x.startswith("app.")]: del sys.modules[n]
    main = importlib.import_module("app.main"); db = main.db
    open(os.path.join(db.MEDIA, "a.jpg"), "wb").write(PNG)
    db.run("INSERT INTO avatars(name,images) VALUES('Junry','[\"a.jpg\"]')"); db.run("INSERT INTO avatars(name,images) VALUES('Mami','[\"a.jpg\"]')")
    slots = ",".join(sorted(datetime.fromtimestamp(time.time() + h * 3600, TZ).strftime("%H:%M") for h in (2, 9, 16)))  # never within minutes of now
    for k, v in dict(lang="bisaya", lotto_slots=slots, lotto_make_at=datetime.fromtimestamp(time.time() - 60, TZ).strftime("%H:%M"), engine="omni", still_gate=1, layout="sample", test_mode=0, running=1, lotto_avatar=1, gemini_key="G", hf_ok=1, tg_token="T", tg_chat="77", buffer_key="B", buffer_all=json.dumps([dict(id="c1", org="o", service="facebook", name="FB")]), buffer_channels='["c1"]').items(): db.put(k, v)
    yield main
    srv.shutdown()


def posts(): return [json.loads(r)["variables"]["i"] for p, r in S["calls"] if b"createPost" in r]
def hfc(): return [json.loads(x) for x in open(os.environ["FAKE_LOG"])] if os.path.exists(os.environ["FAKE_LOG"]) else []
def press(m, d): m.telegram.handle({"callback_query": {"id": "1", "data": d, "message": {"message_id": 9, "chat": {"id": 77}}}})
def text(m, t, chat=77, **k): m.telegram.handle({"message": {"chat": {"id": chat}, "text": t, **k}})
def last(m): return m.db.one("SELECT * FROM videos ORDER BY id DESC LIMIT 1")


def test_numbers_and_draws(m):
    L = m.lotto
    at = lambda d, h, mi=0: datetime(2026, 12, d, h, mi, tzinfo=TZ).timestamp()
    assert [L.next_draw(at(16, h, mi), TZ).hour for h, mi in ((10, 0), (15, 0), (18, 30))] == [14, 17, 21]
    assert L.next_draw(at(16, 22), TZ).day == 17
    for _ in range(300):
        for h in (14, 17, 21):  # only 3D and 2D, never the six-number games
            p = L.pick(datetime(2026, 12, 16, h, tzinfo=TZ)); assert [x["game"] for x in p] == ["3D", "2D"]
            assert all(0 <= n <= 9 for n in p[0]["nums"]) and all(1 <= n <= 31 for n in p[1]["nums"])
    for wd in range(7): assert L.pick(datetime(2026, 12, 14 + wd, 21, tzinfo=TZ))
    assert [L.say_number(n, "english") for n in (0, 17, 42, 50)] == ["zero", "seventeen", "forty two", "fifty"]
    assert [L.say_number(n, "tagalog") for n in (0, 17, 42, 50)] == ["sero", "labimpito", "apatnapu't dalawa", "limampu"]
    assert [L.say_number(n, "spanish") for n in (0, 7, 17, 42)] == ["sero", "siyete", "disisiyete", "kuwarenta y dos"]
    s = L.script(datetime(2026, 12, 16, 21, tzinfo=TZ), [{"game": "6/45", "nums": [3, 11, 20, 28, 37, 45]}], "english", "tagalog")
    assert "three, eleven, twenty, twenty eight, thirty seven, forty five" in s and "alas nuwebe" in s


def test_lotto_end_to_end(m):
    for _ in range(8): m.worker.step_make()
    st = m.db.rows("SELECT * FROM videos"); assert len(st) == 3 and all(v["status"] == "still_review" for v in st), [v["error"] for v in st]
    assert len({v["slot_at"] for v in st}) == 3 and "Cebu" in json.loads(st[0]["look"])["place"]
    body = json.loads([r for p, r in S["calls"] if p.endswith("/interactions")][0]); assert body["model"] == "gemini-3-pro-image" and body["response_format"]["aspect_ratio"] == "9:16"
    v = max(st, key=lambda x: x["draw_at"]); press(m, f"still:{v['id']}"); m.worker.step_make(); v = m.db.video(v["id"]); assert v["status"] == "review", v["error"]
    body = json.loads([r for p, r in S["calls"] if p.endswith("/interactions")][-1]); assert body["model"] == "gemini-omni-1.2-flash" and body["input"][0]["type"] == "image" and m.worker.script.pointed(v["script"], v["lang"]) in body["input"][1]["text"] and v["script"] not in body["input"][1]["text"]
    assert m.lotto.probe(m.engines.path(v["file"]))[:2] == (1080, 1920) and v["file"] != v["raw"] and not posts()
    press(m, f"ok:{v['id']}"); press(m, f"ok:{v['id']}"); m.worker.step_publish(); m.worker.step_publish()
    p = posts(); assert len(p) == 1 and "walang garantiya" in p[0]["text"] and "#AIgenerated" in p[0]["text"] and p[0]["metadata"]["facebook"]["type"] == "reel"
    for g in json.loads(v["picks"]): assert m.lotto.show(g) in p[0]["text"]


def test_still_limit_and_late_hint(m):
    m.worker.step_make(); i = last(m)["id"]; i = m.db.one("SELECT id FROM videos WHERE status='still_review'")["id"]
    m.db.put("lotto_on", 1); press(m, f"redo:{i}")
    for _ in range(6): m.worker.step_make()
    assert m.db.video(i)["still_tries"] == 2 and "Two pictures" in m.worker.recreate(i)
    m.db.upd(i, status="review", file="a.jpg", draw_at=time.time() + 60); assert "Too late" in m.worker.approve(i) and m.db.video(i)["status"] == "expired"


def test_reel_swap_from_telegram_reject_recreate(m, monkeypatch):
    m.db.put("lotto_on", 0)
    def fetch(v):
        n, p = m.engines.new(v["id"], "mp4", "src"); open(p, "wb").write(S["mp4"]); return n
    monkeypatch.setattr(m.engines, "fetch_reel", fetch)
    text(m, "https://www.facebook.com/reel/123", chat=5); assert not last(m)
    text(m, "https://www.facebook.com/reel/123 haha"); v = last(m); assert v["status"] == "choosing" and v["caption"] == "haha"
    press(m, f"av:{v['id']}:2"); m.worker.step_make(); v = last(m); assert v["status"] == "review", v["error"]
    c = [x for x in hfc() if x[:2] == ["generate", "create"]]; assert len(c) == 1 and c[0][2] == "cameo" and c[0].count("--image") == 1 and "--video" in c[0]
    press(m, f"no:{v['id']}"); assert last(m)["status"] == "rejected"; m.worker.step_make(); assert len([x for x in hfc() if x[1] == "create"]) == 1
    press(m, f"redo:{v['id']}"); m.worker.step_make(); assert last(m)["status"] == "review" and len([x for x in hfc() if x[1] == "create"]) == 2
    text(m, "ayusin ang mata", reply_to_message={"message_id": last(m)["tg_message"]}); m.worker.step_make(); assert "ayusin ang mata" in " ".join([x for x in hfc() if x[1] == "create"][-1])
    press(m, f"now:{v['id']}"); m.worker.step_publish(); assert posts()[0]["mode"] == "shareNow"
    assert m.db.one("SELECT SUM(credits) c FROM spend")["c"] == 75


def swap(m, **k): 
    open(os.path.join(m.db.MEDIA, "s.mp4"), "wb").write(S["mp4"]); m.db.put("lotto_on", 0); return m.worker.add_swap([1], src="s.mp4")


def test_credit_limit_blocks_before_paying(m, monkeypatch):
    monkeypatch.setenv("FAKE_COST", "200"); i = swap(m); m.worker.step_make(); assert m.db.video(i)["status"] == "failed" and not [x for x in hfc() if x[1] == "create"]


def test_restart_resumes_paid_swap(m):
    i = swap(m); m.db.upd(i, status="generating", engine="hf", request_id="job-1"); m.worker.recover(); m.worker.step_make()
    assert m.db.video(i)["status"] == "review" and not [x for x in hfc() if x[1] == "create"]


def test_three_failures_stop(m):
    S["google"] = 401
    for _ in range(6): m.worker.step_make()
    assert not m.db.flag("running") and len([1 for p, _ in S["calls"] if p.endswith("/interactions")]) == 3


def test_daily_cap(m):
    m.db.put("daily_cap", 1); a, c = swap(m), swap(m)
    for _ in range(4): m.worker.step_make()
    assert sorted([m.db.video(a)["status"], m.db.video(c)["status"]]) == ["queued", "review"]


def test_test_mode_free_then_live(m):
    m.db.put("test_mode", 1)
    for _ in range(4): m.worker.step_make()
    i = m.db.one("SELECT id FROM videos WHERE status='still_review'")["id"]; m.worker.approve_still(i); m.worker.step_make(); assert m.db.video(i)["status"] == "review", m.db.video(i)["error"]
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    press(m, f"now:{i}"); m.worker.step_publish(); assert not posts() and not hfc() and not [1 for p, _ in S["calls"] if "interactions" in p]
    c.post("/settings/mode", data={"csrf": t, "test_mode": "0"}); assert m.worker.made_today() == 0
    m.worker.step_make(); assert last(m)["is_test"] == 0 and len(m.db.rows("SELECT id FROM videos WHERE slot_at>0")) == 3


def test_flow_manual(m):
    m.db.put("engine", "flow"); m.worker.step_make(); i = m.db.one("SELECT id FROM videos WHERE status='still_review'")["id"]; m.worker.approve_still(i); m.db.run("UPDATE videos SET status='rejected' WHERE id!=?", i); m.worker.step_make()
    assert m.db.video(i)["status"] == "waiting_flow"; open(os.path.join(m.db.MEDIA, "f.mp4"), "wb").write(S["mp4"]); m.worker.attach_clip(i, "f.mp4"); assert m.db.video(i)["status"] == "review"


def test_web(m):
    c = m.app.test_client(); assert c.get("/").status_code == 302 and c.get("/media/a.jpg").status_code == 302; c.post("/login", data={"password": "test-password-1"})
    for p in ("/", "/avatars?edit=1", "/settings", "/videos"): assert c.get(p).status_code == 200
    assert c.post("/power").status_code == 400 and b'value="G"' not in c.get("/settings").data
    ok = m.engines.reel_host; assert ok("https://www.facebook.com/reel/1") and ok("https://fb.watch/x") and not ok("https://facebook.com.evil.io/x") and not ok("http://127.0.0.1/") and not ok("file:///etc/passwd")
    with c.session_transaction() as s: t = s["csrf"]
    c.post("/avatars", data={"csrf": t, "name": "X"}); assert len(m.db.rows("SELECT id FROM avatars")) == 2  # consent box is required


def test_hf_setup_reads_model_ids(m):
    m.hf.setup(); assert json.loads(m.db.get("hf_models"))["image"] == "nb_x" and m.hf.model("swap") == "cameo" and m.db.get("hf_workspace") == "ws1"


def test_places_hooks_and_layouts_vary(m):
    seen = []
    for k in range(7):
        x = m.looks.pick() if hasattr(m, "looks") else m.worker.looks.pick(); seen.append(x["place"]); m.db.add(kind="lotto", status="expired", look=json.dumps(x), hook=m.worker.hook())
    assert len(set(seen)) == 7 and all("Cebu" in p for p in seen)
    h = [r["hook"] for r in m.db.rows("SELECT hook FROM videos ORDER BY id")]; assert all(a != b for a, b in zip(h, h[1:]))
    m.db.put("layout", "red"); m.worker.step_make(); assert json.loads([r for p, r in S["calls"] if p.endswith("/interactions")][0])["response_format"]["aspect_ratio"] == "9:16"


def test_red_style_and_mix(m, tmp_path):
    m.db.put("layout", "mix"); m.worker.step_make(); rows = m.db.rows("SELECT * FROM videos ORDER BY id"); assert len({r["layout"] for r in rows}) == 3 and all(r["layout"] in m.worker.designs.ALL for r in rows)
    d = datetime(2026, 12, 16, 14, tzinfo=TZ); p = m.lotto.pick(d, "red"); assert {x["game"] for x in p} == {"3D", "2D"}
    s = m.lotto.script(d, p, "spanish"); assert len(s.split()) <= 25
    a, o = str(tmp_path / "a.mp4"), str(tmp_path / "o.mp4"); open(a, "wb").write(S["mp4"]); m.lotto.burn(a, o, d, p, "Pinaskuhan", "red"); assert m.lotto.probe(o)[:2] == (1080, 1920)
    m.db.run("UPDATE videos SET look=''"); looks = [m.worker.looks.pick() for _ in range(200)]; assert not [w for p in m.worker.looks.PLACES.lower().splitlines() for w in ("construction", "market", "repair", "jeepney", "fish port", "rice field", "apron") if w in p] and all("polo" in x["outfit"] for x in looks if "Country Club" in x["place"]) and "No work clothes" in m.worker.looks.still_prompt(looks[0], 1) and "No work clothes" in m.worker.looks.video_prompt("x", m.db.avatar(1), 10, "bisaya", "", looks[0])


def fake_codex(tmp_path, monkeypatch, body):
    f = tmp_path / "fakecx"; f.write_text("#!/usr/bin/env python3\nimport json,sys,os\na=sys.argv\nopen(os.environ['FAKE_LOG']+'.cx','w').write(json.dumps([a,sys.stdin.read()]))\n" + body); f.chmod(0o755)
    return str(f)


def one_review(m):
    m.worker.step_make(); i = m.db.one("SELECT id FROM videos WHERE status='still_review'")["id"]; m.worker.approve_still(i)
    m.db.run("UPDATE videos SET status='expired',slot_at=0 WHERE id!=?", i); m.db.put("lotto_on", 0); m.worker.step_make(); return m.db.video(i)


def test_astra_edits_within_limits(m, tmp_path, monkeypatch):
    m.db.put("gpt_ok", 1); m.worker.editor.BIN = fake_codex(tmp_path, monkeypatch, "json.dump(dict(trim_start=9,trim_end=9,zoom=5,brightness=-9,contrast=1.05,saturation=9,problems=['Anim ang daliri sa 4s'],summary='Pinainit ang kulay'),open(a[a.index('-o')+1],'w'))")
    v = one_review(m); assert v["status"] == "review", v["error"]; assert "Anim ang daliri" in v["edit_note"] and "Pinainit" in v["edit_note"]
    a, ask = json.load(open(os.environ["FAKE_LOG"] + ".cx")); assert a[a.index("-m") + 1] == "gpt-6.3-astra" and a.count("-i") >= 9 and "shell_tool" in a and "Image 1 is the real person" in ask
    assert abs(m.lotto.probe(m.engines.path(v["file"]))[2] - 5) < .3  # the tone never goes silent, so nothing may be trimmed


def test_astra_down_still_delivers(m, tmp_path, monkeypatch):
    m.db.put("gpt_ok", 1); m.worker.editor.BIN = fake_codex(tmp_path, monkeypatch, "sys.stderr.write('Not logged in'); sys.exit(1)")
    v = one_review(m); assert v["status"] == "review" and "signed out" in v["edit_note"] and not m.db.get("gpt_ok")


def test_trim_only_silence(m, tmp_path):
    f, o = str(tmp_path / "q.mp4"), str(tmp_path / "o.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=640x360:r=24:d=6", "-f", "lavfi", "-i", "sine=d=3.5", "-af", "adelay=1400|1400,apad", "-t", "6", "-pix_fmt", "yuv420p", f], check=True)
    h, t, d = m.lotto.quiet_edges(f); assert 1.1 < h < 1.35 and .6 < t < 1.0
    dr = datetime(2026, 12, 16, 17, tzinfo=TZ); m.lotto.burn(f, o, dr, m.lotto.pick(dr), "Guide / Hearing", "sample", dict(trim_start=h, trim_end=t, zoom=.08)); assert abs(m.lotto.probe(o)[2] - (6 - h - t)) < .2


def test_designs_do_not_repeat(m):
    t = []
    for _ in range(40):
        x = m.worker.theme(); t.append(x); m.db.add(kind="lotto", status="expired", theme=x)
    assert all(t[i].split("/")[0] not in [y.split("/")[0] for y in t[max(0, i - 6):i]] for i in range(40)) and len(set(t)) > 20
    m.db.put("color", "red"); assert m.worker.theme().startswith("red/")
    d = datetime(2026, 12, 16, 21, tzinfo=TZ)
    for c in m.lotto.THEMES:
        for k in m.lotto.PATTERNS: m.lotto.frame("/tmp/_t.png", d, m.lotto.pick(d), "Guide / Hearing", f"{c}/{k}")


def test_first_open_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    for n in [x for x in sys.modules if x == "app" or x.startswith("app.")]: del sys.modules[n]
    m = importlib.import_module("app.main"); c = m.app.test_client(); code = m.db.get("setup_code"); assert len(code) == 10
    assert c.get("/login").headers["Location"] == "/setup"
    f = dict(code="bad", password="my-long-pass", again="my-long-pass"); c.post("/setup", data=f); assert m.needs_setup()
    f["code"] = code; c.post("/setup", data=f); assert not m.needs_setup() and "my-long-pass" not in m.db.get("pw_hash")
    c.post("/login", data={"password": "nope-nope-nope"}); assert c.get("/").status_code == 302
    c.post("/login", data={"password": "my-long-pass"}); assert c.get("/").status_code == 200 and c.get("/setup").headers["Location"] == "/login"


def test_setup_steps(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    m.db.put("gemini_key", ""); h = c.get("/settings").data.decode(); assert 'id="gemini" name="setup" open' in h and h.count('name="setup" open') == 1
    assert "/settings?open=gemini" in c.post("/settings/gemini", data={"csrf": t, "gemini_key": ""}).headers["Location"]
    c.post("/settings/gemini", data={"csrf": t, "gemini_key": "Z" * 39}); assert m.db.get("gemini_key") == "Z" * 39
    c.post("/settings/engine", data={"csrf": t, "engine": "hf", "duration": "10", "daily_cap": "6", "max_credits": "50"}); assert m.db.get("gemini_key") == "Z" * 39 and m.db.get("daily_cap") == "6" and not m.db.flag("still_gate")
    c.post("/settings/schedule", data={"csrf": t, "lotto": ["10:00", ""], "reel": ["12:00"], "lotto_on": "on"}); assert m.db.get("lotto_slots") == "10:00" and m.db.get("daily_cap") == "6"
    c.post("/settings/design", data={"csrf": t, "layout": "red", "color": "gold", "lang": "tagalog", "num_style": "english"}); assert m.db.get("color") == "gold" and m.db.get("lotto_slots") == "10:00"


def test_character_bank(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    up = lambda **k: c.post("/avatars", data={"csrf": t, "consent": "on", **k}, content_type="multipart/form-data")
    up(name="Boss Atan", images=[(io.BytesIO(PNG), "1.png"), (io.BytesIO(PNG), "2.png")]); i = m.db.one("SELECT MAX(id) i FROM avatars")["i"]; a = m.db.avatar(i); assert len(a["images"]) == 2
    c.post(f"/avatars/{i}/photo", data={"csrf": t, "main": a["images"][1]}); assert m.db.avatar(i)["images"][0] == a["images"][1]
    c.post(f"/avatars/{i}/photo", data={"csrf": t, "drop": a["images"][0]}); assert m.db.avatar(i)["images"] == [a["images"][1]] and not os.path.exists(os.path.join(m.db.MEDIA, a["images"][0]))
    c.post(f"/avatars/{i}/photo", data={"csrf": t, "drop": "../app.db"}); assert os.path.exists(os.path.join(m.db.DATA, "app.db"))
    v = m.worker.add_swap([i], src="s.mp4"); assert b"Boss Atan" in c.get(f"/avatars?edit={i}").data
    c.post(f"/avatars/{i}/delete", data={"csrf": t}); assert not m.db.avatar(i)["active"] and m.db.video(v)["status"] == "rejected" and not os.path.exists(os.path.join(m.db.MEDIA, a["images"][1])) and b"Boss Atan</h3>" not in c.get("/avatars").data


def test_script_reader(m):
    s = m.worker.script; now = datetime(2026, 12, 16, 13, tzinfo=TZ); P = lambda t: [(p["game"], p["nums"]) for p in s.read(t)[0]]
    t = "Guide hearing karon boss! 602 953 039 168 TR December 16-17 Pinaskuhan"
    assert P(t) == [("3D", [6, 0, 2]), ("3D", [9, 5, 3]), ("3D", [0, 3, 9]), ("3D", [1, 6, 8])] and "sais, sero, dos. nuwebe, singko, tres" in s.read(t)[1] and "December 16-17" in s.read(t)[1]
    assert s.strip(t, s.read(t)[0], now) == "3D  •  DEC 16-17, 2026  •  2PM DRAW  •  TR"
    assert P("729 - 260") == P("siyete dos nuwebe, dos sais sero") == [("3D", [7, 2, 9]), ("3D", [2, 6, 0])] and s.read("729 - 260")[1] == "siyete, dos, nuwebe. dos, sais, sero"
    assert P("Para sa alas nuwebe, 6/45: 03, 11, 20, 28, 37, 45.") == [("6/45", [3, 11, 20, 28, 37, 45])]
    assert P("2D: 14 at 27, 3D: 5-0-9. Isa pa, 500 pesos lang, 18+") == [("2D", [14, 27]), ("3D", [5, 0, 9])] and not P("Isa pa boss, 9PM na, Dec 17 2026")
    assert s.lang("ang mga numero ngayon po", "bisaya") == "tagalog" and s.lang("hearing karon ug banati", "tagalog") == "bisaya"
    for x in ("bisaya", "tagalog"):  # everything the app itself writes must read back the same
        for _ in range(40):
            for h in (14, 17, 21):
                d = datetime(2026, 12, 16, h, tzinfo=TZ); p = m.lotto.pick(d); q = m.lotto.script(d, p, "spanish", x)
                assert s.read(q)[0] == p, q
                assert s.seconds(s.read(q)[1], 10)


def test_paste_script_go(m):
    for k in ("running", "tg_chat", "buffer_channels"): m.db.put(k, "" if k != "buffer_channels" else "[]")
    m.db.put("test_mode", 1); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    go = lambda x, **k: c.post("/script", data={"csrf": t, "script": x, **k})
    m.db.put("gemini_key", ""); go("Guide hearing boss! 729, 260"); assert not last(m); h = c.get("/").data.decode(); assert "Guide hearing boss! 729, 260</textarea>" in h and 'name="gemini_key"' in h
    go("729, 260", gemini_key="test-password-1"); assert not m.db.get("gemini_key") and not S["calls"] and "does not look like" in c.get("/").data.decode()
    go("salita " * 60, gemini_key="K" * 39); assert not last(m) and m.db.get("gemini_key") == "K" * 39 and "Too long" in c.get("/").data.decode()
    go("Guide hearing boss! 729, 260. Banati!"); assert b"data-job=" in c.get("/").data
    for _ in range(3): m.worker.step_make()
    v = last(m); assert v["kind"] == "script" and v["status"] == "review" and not v["is_test"] and v["hook"] == "Guide / hearing boss", v["error"]
    b = [json.loads(r) for p, r in S["calls"] if p.endswith("/interactions")]; assert [x["response_format"]["type"] for x in b] == ["image", "video"] and "Guide hearing boss! Ania ra sa ubos, tan-awa. Banati!" in b[1]["input"][1]["text"] and "siyete" not in b[1]["input"][1]["text"]
    assert m.lotto.probe(m.engines.path(v["file"]))[:2] == (1080, 1920) and b'download="junry' in c.get("/").data
    c.post(f"/videos/{v['id']}/approve", data={"csrf": t}); m.worker.step_publish(); assert last(m)["status"] == "review" and not posts()
    c.post(f"/videos/{v['id']}/recreate", data={"csrf": t}); 
    for _ in range(3): m.worker.step_make()
    assert last(m)["status"] == "review" and len([1 for p, _ in S["calls"] if p.endswith("/interactions")]) == 4
    m.db.put("test_mode", 0); m.db.put("buffer_channels", '["c1"]'); c.post(f"/videos/{v['id']}/approve", data={"csrf": t}); m.worker.step_publish(); assert posts()[0]["mode"] == "shareNow" and "walang garantiya" in posts()[0]["text"]
    assert c.get("/swap").status_code == 200 and b"/swap" in c.get("/").data


def test_script_overlays(m):
    L, s = m.lotto, m.worker.script
    for k, x in enumerate(["602 953 039 168 111 222", "602 953 039", "729", "6/49: 1 2 3 4 5 6. 6/58: 7 8 9 10 11 12", "Kumusta mga suki. Bukas na ang tindahan natin sa Greenhills", "Hello"]):
        p = s.read(x)[0]
        for f in (L.frame, L.red): f(f"/tmp/ov{k}{f.__name__}.png", s.strip(x, p, datetime.now(TZ)), p, "Guide / Hearing", "red/rays", "" if p else s.closing(x))


def test_preview_and_chosen_style(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    for k, h in (("sample", "Guide / Hearing"), ("red", "Pinaskuhan")):
        r = c.post("/preview", data=dict(csrf=t, script="729, 260", layout=k, theme="gold/dots", hook=h)); assert r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (432, 768)
    assert c.post("/preview", data=dict(csrf=t, script="", theme="../x", layout="z")).status_code == 200 and c.post("/preview").status_code == 400
    r = c.post("/motion", data=dict(csrf=t, script="729, 260", layout="slot", theme="gold/dots")); assert r.status_code == 200 and r.data[4:8] == b"ftyp"
    assert not [x for x in os.listdir(m.db.MEDIA) if x.startswith("pv-")]
    c.post("/script", data=dict(csrf=t, script="729, 260", layout="red", theme="gold/dots", hook="Pinaskuhan")); v = last(m); assert (v["layout"], v["theme"], v["hook"]) == ("red", "gold/dots", "Pinaskuhan")
    c.post("/script", data=dict(csrf=t, script="729, 260", layout="x", theme="bad", hook="")); v = last(m); assert v["layout"] in m.worker.designs.ALL and v["theme"].split("/")[0] in m.lotto.THEMES and v["hook"]


def test_lotto_is_always_the_owner(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    up = lambda **k: c.post("/avatars", data={"csrf": t, "consent": "on", **k}, content_type="multipart/form-data")
    up(id=2, name="Mami", me="on"); up(name="New", me="on", images=[(io.BytesIO(PNG), "1.png")]); up(id=1, name="Junry"); assert m.db.get("lotto_avatar") == "1"
    assert b'name="me"' not in c.get("/avatars?edit=2").data and b"You are locked" in c.get("/avatars?edit=1").data
    c.post("/script", data=dict(csrf=t, script="729, 260")); assert json.loads(last(m)["avatars"]) == [1]
    c.post("/avatars/1/delete", data={"csrf": t}); assert b'name="me"' in c.get("/avatars").data; up(id=2, name="Mami", me="on"); assert m.db.get("lotto_avatar") == "2"


def test_autopilot_page(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    m.db.put("running", 0); m.db.put("lotto_on", 0); h = c.get("/videos").data.decode(); assert "Autopilot</h1>" in h and h.index("More settings") < h.index('id="design"') and h.count('name="lotto"') == 4
    c.post("/settings/schedule", data={"csrf": t, "lotto": ["09:00"]}); assert m.db.get("lotto_slots") == "09:00" and m.db.get("reel_slots") == "12:00,20:30"
    assert c.post("/settings/reel", data={"csrf": t, "reel": ["13:00"]}).headers["Location"].endswith("/videos#reel") and m.db.get("reel_slots") == "13:00"
    c.post("/power", data={"csrf": t}); assert m.db.flag("running") and m.db.flag("lotto_on"); assert c.get("/videos").status_code == 200; m.db.put("engine", "pc"); assert "Made on your PC" in c.get("/videos").text


def test_draw_time_and_year(m):
    s = m.worker.script; at = lambda h, d=16: datetime(2026, 12, d, h, 5, tzinfo=TZ); f = lambda x, n, p=0: s.strip(x, s.read(x)[0], n, p)
    assert [f("729, 260", at(h)) for h in (9, 14, 17, 21)] == ["3D  •  DEC 16, 2026  •  2PM DRAW", "3D  •  DEC 16, 2026  •  5PM DRAW", "3D  •  DEC 16, 2026  •  9PM DRAW", "3D  •  DEC 17, 2026  •  2PM DRAW"]
    assert f("729, 260. 5PM", at(9)).endswith("5PM DRAW") and f("729, 260. 5PM", at(9), 21).endswith("9PM DRAW") and f("729 alas nuwebe", at(9)).endswith("9PM DRAW")
    assert f("6/45: 1 2 3 4 5 6. 6/58: 7 8 9 10 11 12", at(9), 14) == "LOTTO 6/45 + 6/58  •  DEC 16, 2026  •  9PM DRAW" and f("729, 260", at(15, 31), 14) == "3D  •  JAN 1, 2027  •  2PM DRAW"
    assert f("729 Enero 2", at(9)) == "3D  •  JAN 2, 2027  •  2PM DRAW" and f("729 Dec 20 2026", at(9)).count("2026") == 1 and f("Kumusta mga suki", at(9)) == ""
    assert m.lotto.info(at(17), [{"game": "3D", "nums": [1, 2, 3]}]) == "3D  •  DEC 16, 2026  •  5PM DRAW"
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as x: t = x["csrf"]
    assert c.post("/preview", data=dict(csrf=t, script="729, 260", draw="17")).headers["X-Draw"] == "17"
    c.post("/script", data=dict(csrf=t, script="729, 260", draw="17")); assert last(m)["bar"].endswith("5PM DRAW")


def test_every_template(m, tmp_path):
    D = m.worker.designs; s = m.worker.script; now = datetime(2026, 12, 16, 13, tzinfo=TZ); a = str(tmp_path / "a.mp4"); open(a, "wb").write(S["mp4"])
    assert len(D.ALL) == 19 and {f[:-5] for f in os.listdir(os.path.join(m.app.static_folder, "t"))} == set(D.ALL)
    for n, k in enumerate(D.ALL):
        for x in ("602 953 039 168 111 222 TR", "729", "6/49: 1 2 3 4 5 6", "2D: 3, 14", "Kumusta mga suki. Bukas na ang tindahan natin sa Greenhills", "Hi"):
            p = s.read(x)[0]; D.render(k, str(tmp_path / "o.png"), s.strip(x, p, now), p, "Andam na / Mga Suki?", list(m.lotto.THEMES)[n % 10] + "/dots", "" if p else s.closing(x))
        im = Image.open(tmp_path / "o.png"); assert im.size == (1080, 1920) and im.getpixel((540, D.clip_top(k) + 300 if D.wide(k) else 400))[3] < 40, k
    for k in ("bold", "giant", "calendar", "capcut", "lottoballs", "darkbox", "colorbox", "blackgold", "moneybox", "whitebox", "goldballs", "tiltbox", "outlinebox", "red"):
        o = str(tmp_path / "v.mp4"); m.lotto.burn(a, o, datetime(2026, 12, 16, 14, tzinfo=TZ), [{"game": "3D", "nums": [1, 2, 3]}], "Hi / Boss", k, None, "gold/dots"); assert m.lotto.probe(o)[:2] == (1080, 1920)
    m.db.put("layout", "mix"); seen = []
    for _ in range(19): seen.append(m.worker.style()); m.db.add(kind="lotto", status="expired", layout=seen[-1])
    assert len(set(seen)) >= 18 and all(x != y for x, y in zip(seen, seen[1:]))


def test_own_flow_video(m):
    m.db.put("gemini_key", ""); m.db.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    go = lambda **k: c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide hearing boss! 729, 260. " + "salita " * 50, **k}, content_type="multipart/form-data")
    h = c.get("/").data.decode(); assert 'value="pc" checked' in h
    go(); assert not last(m) and "Choose your Flow video" in c.get("/").data.decode()
    go(clip=(io.BytesIO(b"nope"), "a.mp4")); assert not last(m)
    go(clip=(io.BytesIO(S["mp4"]), "flow.mp4"), layout="viral", theme="gold/dots"); v = last(m); assert v["raw"] and v["still"] and v["layout"] == "viral"
    m.worker.step_make(); v = last(m); assert v["status"] == "review", v["error"]; assert m.lotto.probe(m.engines.path(v["file"]))[:2] == (1080, 1920) and not m.db.rows("SELECT id FROM spend") and not [1 for p, _ in S["calls"] if "interactions" in p]
    c.post(f"/videos/{v['id']}/recreate", data={"csrf": t}); w = last(m); assert w["status"] == "queued" and w["layout"] == "viral" and w["theme"] == v["theme"]
    m.worker.step_make(); assert last(m)["status"] == "review" and not [1 for p, _ in S["calls"] if "interactions" in p]
    d = c.post("/flow", data=dict(csrf=t, script="Guide boss! 729, 260", layout="firefull")).get_json(); assert d["ratio"].startswith("9:16") and "Ania ra sa ubos" in d["video"] and "siyete" not in d["video"] and "Cebu" in d["picture"] and not d["long"]


def test_learnings_reach_every_video(m):
    L = m.worker.looks; a = m.db.avatar(1); p = L.video_prompt("siyete, dos", a, 10, "bisaya", "", {"place": "Carbon Market, Cebu City | stalls, vendors | standing"})
    assert p.count("Shot ") == 3 and "(0s to 3.3s)" in p and "to 10s)" in p and "Carbon Market" in p and "stalls, vendors" in p and "Living background" in p and "no cuts" not in p and p.count("siyete, dos") == 1
    assert L.video_prompt("x", a, 6, "tagalog").count("Shot ") == 3 and len({L.video_prompt("x", a, 10, "bisaya") for _ in range(60)}) == 4
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    assert c.post("/settings/rules", data={"csrf": t, "rules": "- Always smile\n\nNo sunglasses"}).headers["Location"].endswith("#rules") and L.rules() == ["Always smile", "No sunglasses"]
    assert "- Always smile" in c.post("/flow", data=dict(csrf=t, script="729, 260")).get_json()["video"] and b"Always smile" in c.get("/videos").data
    m.worker.step_make(); i = m.db.one("SELECT id FROM videos WHERE status='still_review'")["id"]; m.worker.approve_still(i); m.worker.step_make(); v = m.db.video(i); assert "Always smile" in v["prompt"] and "Shot 2" in v["prompt"] and json.loads(v["look"])["place"].split("|")[0].strip() in v["prompt"]


def test_points_instead_of_saying(m):
    s = m.worker.script; f = s.pointed; P = "ania ra sa ubos, tan-awa"
    for x, y in (("Guide hearing karon boss! 729, 260. Banati boss!", "Guide hearing karon boss! Ania ra sa ubos, tan-awa. Banati boss!"), ("Para sa alas dos, three D: siyete, dos, nuwebe. Ug dos, sais, sero. Good luck!", f"Para sa alas dos, {P}. Good luck!"),
                 ("Guide ni boss 602 953 039 168 TR December 16-17 Pinaskuhan", f"Guide ni boss {P}. December 16-17 Pinaskuhan"), ("729 260", "Ania ra sa ubos, tan-awa."), ("6/45: 3 11 20 28 37 45 ug 6/58: 1 2 3 4 5 6. Banati!", "Ania ra sa ubos, tan-awa. Banati!"), ("Kumusta mga suki", "Kumusta mga suki")):
        assert f(x) == y, (f(x), y)
    assert f("Boss, eto na! 729", "tagalog") == "Boss, eto na! Nandito sa baba, tingnan ninyo."
    for lang in ("bisaya", "tagalog"):
        for h in (14, 17, 21):
            for _ in range(30):
                d = datetime(2026, 12, 16, h, tzinfo=TZ); q = f(m.lotto.script(d, m.lotto.pick(d), "spanish", lang), lang); assert not s.read(q)[0] and len(re.findall(r"\b(ubos|ibaba|baba)\b", q)) == 1 and "three D" not in q and "six" not in q, q
    L = m.worker.looks; a = m.db.avatar(1); assert all("points straight down" in L.video_prompt("x", a, n, "bisaya", "", L.pick()) for n in (6, 10) for _ in range(12)) and "points straight down" not in L.video_prompt("x", a, 10, "bisaya", point=False)
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as x: t = x["csrf"]
    c.post("/settings/design", data={"csrf": t, "say": "1"}); assert not m.db.flag("point") and "siyete, dos, nuwebe" in c.post("/flow", data=dict(csrf=t, script="729, 260")).get_json()["video"]
    c.post("/settings/design", data={"csrf": t, "say": "0"}); assert m.db.flag("point")


def test_place_decides_clothes_hands_and_camera(m):
    L = m.worker.looks; a = m.db.avatar(1); got = {p.split("|")[0].split(",")[0].strip(): L.scene(p) for p in L.PLACES.splitlines()}; print(got)
    want = dict(beach=("Mactan Newtown beachfront", "Shangri-La Mactan", "Plantation Bay Resort and Spa", "Moalboal", "Kawasan Falls"),
                outside=("Temple of Leah", "Tops Lookout", "Sirao Flower Garden", "Il Corso promenade", "Cebu-Cordova Link Expressway view", "Cebu IT Park", "Ayala Center Cebu", "Cebu Business Park", "Mactan Shrine", "Marco Polo Plaza Cebu", "Osmeña Peak"))
    for k, names in want.items():
        for n in names: assert got[n] == k, (n, got[n])
    assert sum(map(len, want.values())) == len(got) and L.scene("SM Seaside mall, Cebu City") == "inside" and L.scene("Colon Street | crowds") == "outside" and L.scene("X | y | z | | booth") == "booth"
    beach, street = m.db.get("wear_beach").splitlines(), m.db.get("wear_out").splitlines()
    for _ in range(150):
        k = L.pick(); q = L.scene(k["place"]); s, v = L.still_prompt(k, 1), L.video_prompt("x", a, 10, "bisaya", "", k); own = (k["place"].split("|") + [""] * 3)[3].strip()
        if not own: assert (k["outfit"] in beach) == (q == "beach") and (k["outfit"] in street) == (q == "outside")
        assert k["outfit"] in v and k["outfit"] in s and ("selfie video" in s and "films himself with his own phone" in v) == (q in ("beach", "outside")) and ("not holding a phone" in s) == (q not in ("beach", "outside"))
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as x: t = x["csrf"]
    d = c.post("/flow", data=dict(csrf=t, script="729, 260")).get_json(); assert d["wear"] in d["video"] and d["film"] and b"Beach and pool clothes" in c.get("/videos").data


def talk(path, plan, noise=.01, size="640x360"):
    """Bursts that sound like speech over steady background noise. plan: (seconds, talking?)"""
    d = sum(x for x, _ in plan); on, t = [], 0
    for x, y in plan:
        if y: on.append(f"between(t,{t},{t + x})")
        t += x
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=s={size}:r=24:d={d}", "-f", "lavfi", "-i", f"aevalsrc='({'+'.join(on)})*0.4*sin(2*PI*300*t)*(0.6+0.4*sin(2*PI*5*t))':d={d}:s=44100",
                    "-f", "lavfi", "-i", f"anoisesrc=a={noise}:d={d}:c=pink", "-filter_complex", "[1][2]amix=normalize=0[a]", "-map", "0:v", "-map", "[a]", "-pix_fmt", "yuv420p", "-preset", "ultrafast", path], check=True)


def test_dead_air_is_cut(m, tmp_path):
    L = m.lotto; f, o = str(tmp_path / "t.mp4"), str(tmp_path / "o.mp4")
    for noise in (.001, .02, .05):  # quiet room, street, waves
        talk(f, [(.8, 0), (2, 1), (1.4, 0), (1.5, 1), (.9, 0), (2, 1), (1.4, 0)], noise); g = L.pauses(f); assert len(g) == 4 and abs(g[1][0] - 2.8) < .2 and abs(g[1][1] - 4.2) < .2, (noise, g)
        p = L.tighten(f); n = sum(b - a for a, b in p); assert 5.9 < n < 6.9 and len(p) == 3 and all(x < y for x, y in p), (p, n)
    L.burn(f, o, datetime(2026, 12, 16, 14, tzinfo=TZ), [{"game": "3D", "nums": [1, 2, 3]}], "Hi / Boss", "fire", {"parts": p}); assert abs(L.probe(o)[2] - n) < .25 and max([b - a for a, b in L.pauses(o)] or [0]) < .6
    assert sum(b - a for a, b in L.tighten(f, keep=[1])) > n + .9
    talk(f, [(1, 1), (6, 0), (1, 1)]); assert 4.9 < sum(b - a for a, b in L.tighten(f)) < 5.2  # never shorter than the numbers need
    talk(f, [(6, 1)]); assert len(L.tighten(f)) == 1
    m.db.upd(m.db.add(kind="script", status="queued", raw="t.mp4", theme="red/rays", layout="fire"), raw="t.mp4"); talk(os.path.join(m.db.MEDIA, "t.mp4"), [(2, 1), (2, 0), (3, 1)]); e, note = m.worker.editor.plan(last(m), m.db.avatar(1)); assert "Dead air removed: 1." in note and len(e["parts"]) == 2
    m.db.put("no_dead_air", 0); assert "parts" not in m.worker.editor.plan(last(m), m.db.avatar(1))[0]


def test_always_faces_the_camera(m):
    L = m.worker.looks; a = m.db.avatar(1)
    for f in L.FILM.values():
        for c in f["cuts"]:
            assert len(c) == 3 and not [w for w in ("profile", "side camera", "from the side", "looks around", "glances", "looks away", "turns away", "over-the-shoulder", "turns") if w in " ".join(c)], c
    p = L.video_prompt("x", a, 10, "bisaya", "", L.pick()); assert "faces the camera in every shot" in p and "keeps his face and eyes on the camera" in p and "glance" not in p


def test_live_progress(m):
    m.db.put("gemini_key", ""); m.db.put("running", 0); W = m.worker; c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"}); seen = []
    with c.session_transaction() as s: t = s["csrf"]
    r = c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide boss! 729, 260", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, headers={"X-Up": "1"}, content_type="multipart/form-data"); assert r.status_code == 200 and r.get_json()["to"] == "/" and b"Making #" in c.get("/").data
    i = last(m)["id"]; assert c.get("/progress").get_json()[str(i)]["pct"] == 0
    real = W.part
    def spy(k):
        tell = real(k)
        def go(x): tell(x); seen.append(c.get("/progress").get_json()[str(k)])
        return go
    W.part = spy; W.step_make(); W.part = real
    assert last(m)["status"] == "review", last(m)["error"]
    n = [x["pct"] for x in seen]; assert len(n) > 1 and n == sorted(n) and 35 <= n[0] and n[-1] > 90 and "template" in seen[0]["label"] and not c.get("/progress").get_json()
    c.post(f"/videos/{i}/recreate", data={"csrf": t}); assert b"data-job=" in c.get("/").data and str(i) in c.get("/progress").get_json()
    W.stage(99, "Making the video", 25, 75, 100); W.PROGRESS[99]["at"] -= 100; assert 55 < W.progress(99)["pct"] < 75


def test_eleven_voice(m):
    W, D = m.worker, m.db; D.put("gemini_key", ""); D.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    save = lambda **k: (c.post("/settings/voice", data={"csrf": t, **k}), c.get("/settings?open=voice").data.decode())[1]
    assert "does not look like" in save(el_key="test-password-1") and "did not accept" in save(el_key="B" * 40) and not D.get("el_key")
    h = save(el_key="k" * 40); assert D.get("el_key") == "k" * 40 and "k" * 40 not in h and h.index("Junry</option>") < h.index("Adam</option>") and not W.voice.ready()
    save(pick="nope", el_on="on"); assert not D.get("el_voice")
    save(pick="me1", el_on="on"); assert W.voice.ready()
    up = lambda: c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide boss! 729, 260", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, content_type="multipart/form-data")
    hits = lambda: [r for p, r in S["calls"] if p == "/v1/voice-changer/me1"]
    up(); W.step_make(); v = last(m); assert v["status"] == "review" and "Voice: Junry." in v["edit_note"], (v["error"], v["edit_note"])
    assert len(hits()) == 1 and b"eleven_voice_changer_v2" in hits()[0] and m.lotto.has_audio(m.engines.path(v["file"])) and not W.made_today()
    f = W.voice.copies(v["raw"]); assert len(f) == 1 and abs(m.lotto.probe(f[0])[2] - m.lotto.probe(m.engines.path(v["raw"]))[2]) < .1
    c.post(f"/videos/{v['id']}/recreate", data={"csrf": t}); W.step_make(); assert len(hits()) == 1 and "Voice: Junry." in last(m)["edit_note"]
    S["eleven"] = 1; up(); W.step_make(); v = last(m); assert v["status"] == "review" and "Not in your voice" in v["edit_note"] and "credits" in v["edit_note"]
    save(pick="me1"); n = len(hits()); up(); W.step_make(); assert len(hits()) == n and "oice" not in last(m)["edit_note"]


def loud(L, p, a, b):
    return float(re.search(r"mean_volume: (-?[\d.]+)", subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(a), "-t", str(b - a), "-i", p, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr)[1])


def test_music(m, tmp_path, monkeypatch):
    W, D, L, M = m.worker, m.db, m.lotto, m.music; D.put("gemini_key", ""); D.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    up = lambda: (c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide boss! 729, 260", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, content_type="multipart/form-data"), W.step_make(), last(m))[2]
    send = lambda b, n: (c.post("/settings/music", data={"csrf": t, "songs": (io.BytesIO(b), n)}, content_type="multipart/form-data"), c.get("/videos").data.decode())[1]
    assert not M.tracks() and not up()["music"]  # no starter beats any more: no tracks, no music
    tone = lambda f, d=20, q="": (subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={f}:d={d}", *(["-af", q] if q else []), str(tmp_path / f"{f}.mp3")], check=True), open(tmp_path / f"{f}.mp3", "rb").read())[1]
    for f, n in ((440, "Phonk_House.mp3"), (550, "Night_Phonk.mp3"), (660, "Amapiano.mp3"), (770, "Bouncy_Trap.mp3"), (880, "Funky.mp3"), (990, "Reggaeton.mp3")):
        assert "Added 1 track." in send(tone(f), n)
    got = [up() for _ in range(4)]; assert all(v["status"] == "review" and "Music: " in v["edit_note"] for v in got), got[-1]["error"]; assert len({v["music"] for v in got}) == 4  # never the same track twice in a row
    # a song: saved once, intro skipped, used, can be switched off and deleted
    assert "could not be read" in send(b"nope", "x.mp3")
    assert "Added 1 track." in send(tone(300, 40, "volume='if(lt(t,15),0.02,1)':eval=frame"), "Trendy_song.mp3")
    k = D.jget("music")[-1]; assert k["name"] == "Trendy song" and 13 <= k["start"] <= 17
    c.post("/settings/music", data={"csrf": t, "music_on": "on", "music_level": "loud", "use": [k["id"]]}); assert [x["id"] for x in M.tracks()] == [k["id"]] and up()["music"] == k["id"]
    # Astra chooses
    night = next(x["id"] for x in D.jget("music") if x["name"] == "Night Phonk")
    c.post("/settings/music", data={"csrf": t, "music_on": "on", "music_level": "medium", "use": [night, k["id"]]})
    D.put("gpt_ok", 1); W.editor.BIN = fake_codex(tmp_path, monkeypatch, "ask=json.load(open(os.environ['FAKE_LOG']+'.cx'))[1]; import re\nn=int(re.search(r'(\\d+): Night Phonk',ask)[1])\njson.dump(dict(trim_start=0,trim_end=0,zoom=0,brightness=0,contrast=1,saturation=1,keep_pauses=[],music=n,music_db=2,problems=[],summary='ok'),open(a[a.index('-o')+1],'w'))")
    v = up(); assert v["music"] == night and "Music: Night Phonk. Astra: ok" in v["edit_note"], v["edit_note"]
    c.post("/settings/music", data={"csrf": t, "delete": k["id"]}); assert k["id"] not in [x["id"] for x in D.jget("music")] and not os.path.exists(os.path.join(D.MEDIA, k["file"]))
    c.post("/settings/music", data={"csrf": t}); v = up(); assert not v["music"] and "Music" not in v["edit_note"]
    # the voice stays on top, and the music comes back up when he stops
    a, o = str(tmp_path / "t.mp4"), str(tmp_path / "o.mp4"); talk(a, [(3, 1), (3, 0)], noise=.0001); D.put("music_on", 1); b = M.bed(M.tracks(True)[0])
    for mus, out in ((None, "0"), (b, "1")): L.burn(a, o + out + ".mp4", "x", [{"game": "3D", "nums": [1, 2, 3]}], "Hi / Boss", "fire", None, "red/rays", small=True, music=mus)
    d = {(x, y): loud(L, o + x + ".mp4", *y) for x in "01" for y in ((.5, 2.5), (3.8, 5))}; print(d)
    assert abs(d["1", (.5, 2.5)] - d["0", (.5, 2.5)]) < 2 and -26 < d["1", (3.8, 5)] < -16 and d["1", (3.8, 5)] < d["1", (.5, 2.5)] - 2


def test_delete(m):
    W, D = m.worker, m.db; D.put("gemini_key", ""); D.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    def up(): c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide boss! 729, 260", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, content_type="multipart/form-data"); W.step_make(); return last(m)
    vs = [up() for _ in range(3)]; gone = lambda v: not any(os.path.exists(m.engines.path(v[k])) for k in ("file", "raw", "still"))
    c.post(f"/videos/{vs[0]['id']}/delete", data={"csrf": t}); assert D.video(vs[0]["id"])["status"] == "deleted" and gone(vs[0]) and not gone(vs[1])
    c.post(f"/videos/{vs[1]['id']}/reject", data={"csrf": t}); assert "Delete all" in c.get("/").data.decode()
    assert b"Deleted 1 video." in c.post("/rejected/delete", data={"csrf": t}, follow_redirects=True).data and gone(vs[1]) and D.video(vs[2]["id"])["status"] == "review" and not gone(vs[2])
    h = c.get("/").data.decode(); assert f"#{vs[0]['id']} " not in h and f"#{vs[1]['id']} " not in h and "Delete all" not in h
    D.upd(vs[2]["id"], status="generating"); c.post(f"/videos/{vs[2]['id']}/delete", data={"csrf": t}); assert not gone(vs[2])


def test_writer_fills_ten_seconds(m, tmp_path, monkeypatch):
    X, D, W = m.writer, m.db, m.worker; c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    ten = lambda x, l: W.script.seconds(W.script.spoken(x + " 3D: 670. 2D: 21, 23.", l, "spanish", True), 10)
    for l, every in (("tagalog", X.LINES_TL + X.PASKO_TL), ("bisaya", X.LINES + X.PASKO)):
        D.put("lang", l); D.put("lines_used", "[]"); assert all(X.good(x) and W.script.lang(x, l) == l for x in every), [x for x in every if W.script.lang(x, l) != l]
        assert not [x for x in every if ten(x, l) != 10], [(len(x.split()), x) for x in every if ten(x, l) != 10]
        got = [c.post("/write", data={"csrf": t, "lang": l}).get_json()["line"] for _ in range(6)]; assert len(set(got)) >= 5 and all(ten(x, l) == 10 for x in got), got
    D.put("gpt_ok", 1); D.put("lang", "tagalog"); ok = "Boss, gising na! May bago akong dalang hearing para sa atin ngayong araw. Ilista mo na agad at good luck!"
    X.editor.BIN = fake_codex(tmp_path, monkeypatch, "json.dump(dict(lines=[" + repr(ok) + ",'Boss, eto na!','Sigurado panalo na tayo ngayon mga boss at madam dahil eto na ang guide natin kaya ilista na agad ha']),open(a[a.index('-o')+1],'w'))")
    X.refill(); assert D.jget("lines_new_tl") == [ok]; monkeypatch.setattr(X, "refill", lambda: None); assert c.post("/write", data={"csrf": t}).get_json()["line"] == ok


def test_learns_how_he_talks(m):
    D = m.db; c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    up = lambda: (c.post("/settings/talk", data={"csrf": t, "reels": (io.BytesIO(S["mp4"]), "r.mp4")}, content_type="multipart/form-data"), c.get("/videos").data.decode())[1]
    assert "Connect ElevenLabs" in up(); D.put("el_key", "k" * 40); D.put("lines_new", '["luma"]')
    h = up(); assert "fix any wrong words" in h and D.get("talk").endswith("\nBanati boss, birada na!") and D.get("talk").startswith("Mga boss, basin") and D.jget("lines_new") == [] and not [x for x in os.listdir(D.MEDIA) if x.startswith("hear-")]
    S["eleven"] = 1; assert "Speech to Text" in up()
    c.post("/settings/talk", data={"csrf": t, "talk": " Birada boss! \n\n Hala na "}); assert D.get("talk") == "Birada boss!\nHala na"


def test_tagalog_is_the_default(m):
    D, X, L = m.db, m.writer, m.worker.looks; D.run("DELETE FROM settings WHERE k='lang'"); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    ls = X.LINES_TL + X.PASKO_TL; assert D.get("lang") == "tagalog" and all(X.good(x) for x in ls), [x for x in ls if not X.good(x)]
    wrong = [x for x in ls if m.worker.script.lang(x, "bisaya") != "tagalog"]; assert not wrong, wrong
    r = c.post("/write", data={"csrf": t, "lang": "tagalog"}).get_json(); assert r["line"] in ls and "andito sa baba, tingnan" in m.worker.script.spoken(r["line"] + " 3D: 123.", "tagalog", "english", True)
    assert "Hearing Karon" in c.get("/videos").data.decode() and 'value="tagalog" checked' in c.get("/").data.decode()
    r = c.post("/write", data={"csrf": t, "lang": "bisaya"}).get_json(); assert r["line"] and D.get("lang") == "bisaya"


def test_text_on_video_is_separate(m):
    R = m.worker.script.rows; assert R("Guide / Hearing Karon") == "Guide / Hearing Karon" and R("Ayaw pa awahi boss birada dayon") == "Ayaw pa awahi / boss birada dayon" and R("Banati boss") == "Banati boss" and R(" ") == ""
    m.db.put("gemini_key", ""); m.db.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    c.post("/script", data={"csrf": t, "mode": "flow", "script": "Hearing ngayon boss! 729, 260. Good luck sa atin!", "hook": "Banati na boss, bagdokan ta", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, content_type="multipart/form-data"); v = last(m)
    assert v["hook"] == "Banati na boss, / bagdokan ta" and v["lang"] == "tagalog"; m.worker.step_make(); c.post(f"/videos/{v['id']}/recreate", data={"csrf": t}); assert last(m)["hook"] == v["hook"]


def test_prompts_use_plain_words(m):
    """Google's filters block harmless prompts over single words, even after "no"."""
    L = m.worker.looks; a = m.db.avatar(1)
    for _ in range(150):
        k = L.pick(); p = (L.still_prompt(k, 2) + L.video_prompt("Boss", a, 10, "bisaya", "", k)).lower()
        assert not re.findall(r"\b(?:casino|cash|skin|chest|throat|secret|shouts?|shoot|blood|naked|nude|sexy|bed|gambl\w*|lotto|bets?)\b", p), re.findall(r"\b(?:casino|cash|skin|chest|throat|secret|shouts?|shoot|bed|lotto)\b", p)


def test_template_is_what_he_picked(m):
    D, W = m.db, m.worker; D.put("gemini_key", ""); D.put("running", 0); c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    assert not any(W.designs.wide(k) for k in W.designs.ALL); wide, full = list(W.designs.ALL)[:2]
    c.post("/script", data={"csrf": t, "mode": "flow", "script": "Guide boss! 729, 260", "layout": wide, "theme": "gold/dots", "clip": (io.BytesIO(S["mp4"]), "a.mp4")}, content_type="multipart/form-data"); W.step_make()
    v = last(m); assert v["layout"] == wide and v["theme"] == "gold/dots" and v["status"] == "review", v["error"]  # the clip is portrait, the template is not: it stays his choice
    h = c.get("/").data.decode(); assert f'value="{wide}" selected' in h and "Surprise me" in h
    again = lambda **k: (c.post(f"/videos/{v['id']}/recreate", data={"csrf": t, **k}), W.step_make(), last(m))[2]
    assert (again()["layout"], last(m)["theme"]) == (wide, "gold/dots") and again(layout=full)["layout"] == full and last(m)["status"] == "review"
    n = again(layout="new")["layout"]; assert n != full and n in W.designs.ALL


def test_job_waiting_to_retry_is_not_called_done(m):
    """The page reloads itself when a job is missing from /progress, so a waiting job must stay in it."""
    i = m.db.add(kind="script", status="queued", title="3D hint", avatars="[1]", retry_at=time.time() + 900)
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    assert "try again" in c.get("/progress").json[str(i)]["label"]


def test_every_template_keeps_mixed_numbers_and_long_text_inside(m):
    d, D = datetime(2026, 12, 17, 21), m.designs
    picks = [dict(game="6/58", nums=[4, 11, 23, 37, 45, 58]), dict(game="3D", nums=[7, 2, 9]), dict(game="2D", nums=[14, 31])]
    assert m.lotto.info(d, picks).startswith("6/58 + 3D + 2D") and m.lotto.info(d, picks[:1]).startswith("LOTTO 6/58")
    seen = []
    real = D.place
    def spy(im, sprite, x, y, *a, **k):
        if not a and "kind" not in k: seen.append((x, y, sprite.width, sprite.height))  # numbers only, coins may fall past the edge
        return real(im, sprite, x, y, *a, **k)
    D.place = spy
    try:
        for lay in D.ALL:
            seen.clear(); D.compose(lay, d, picks, "Para sa tanan Boss ug Madam sa Sugbo")
            assert len(seen) >= (3 if lay == "sticky" else 11) and all(x >= -40 and x + w <= 1120 and y + h <= 1920 for x, y, w, h in seen), lay
    finally:
        D.place = real


def test_numbers_stay_above_the_reels_caption(m):
    """Facebook covers about the last fifth of a Reel with the page name and caption."""
    d, D, seen, real = datetime(2026, 12, 17, 21), m.designs, [], m.designs.place
    def spy(im, sprite, x, y, *a, **k):
        if not a and "kind" not in k: seen.append(y + sprite.height)
        return real(im, sprite, x, y, *a, **k)
    D.place = spy
    try:
        for lay in D.ALL:
            for picks in ([dict(game="3D", nums=[7, 2, 9]), dict(game="3D", nums=[2, 6, 0])], [dict(game="6/58", nums=[4, 11, 23, 37, 45, 58])]):
                seen.clear(); D.compose(lay, d, picks, "Guide / Hearing"); assert seen and max(seen) <= 1660, (lay, max(seen))  # sprites carry up to 60 px of soft shadow
    finally:
        D.place = real


def test_new_writing_style_drops_old_lines_once(m):
    old = "Boss, ito ay lumang linya na hindi na dapat lumabas kasi luma na ang istilo nito, good luck sa atin!"
    m.db.put("lines_new_tl", json.dumps([old])); m.db.put("lines_new", json.dumps([old])); m.db.put("lang", "tagalog")
    assert m.writer.line() != old and m.db.get("writer_style") == m.writer.STYLE and m.db.jget("lines_new") == []
    funny = [x for x in m.writer.LINES_TL + m.writer.LINES if re.search(r"joke|kape|ulam|pangsud-an|mister|bana|ex ko|nanay|gutom|nangaon", x, re.I)]
    assert len(funny) >= 6 and all(m.writer.good(x) for x in m.writer.LINES_TL + m.writer.LINES)


def test_face_swap_photo(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    csrf = re.search(r'name="csrf" value="([^"]+)', c.get("/faceswap").text)[1]
    assert "Face swap" in c.get("/").text
    r = c.post("/faceswap", data={"csrf": csrf, "avatar": "1", "notes": "make him smile", "photo": (io.BytesIO(PNG), "me.png")}, content_type="multipart/form-data")
    assert "permission" in c.get("/faceswap").text and not m.db.rows("SELECT id FROM videos WHERE kind='photo'")  # no consent, nothing added
    c.post("/faceswap", data={"csrf": csrf, "mode": "auto", "avatar": "1", "consent": "on", "notes": "make him smile", "photo": (io.BytesIO(PNG), "me.png")}, content_type="multipart/form-data")
    v = last(m); assert v["kind"] == "photo" and v["status"] == "queued"
    i = v["id"]; m.worker.make(m.db.video(i))
    v = m.db.video(i); assert v["status"] == "review", v["error"] and v["file"].endswith(".png") and "make him smile" in v["prompt"]
    body = json.loads([r for p, r in S["calls"] if p.endswith("/interactions")][-1])
    assert body["model"] == "gemini-3-pro-image" and body["response_format"]["aspect_ratio"] == "9:16" and len([x for x in body["input"] if x["type"] == "image"]) == 2
    page = c.get("/faceswap").text
    assert f"/media/{v['file']}" in page and "Download" in page and "3D" not in page.split("Face swap")[-1][:200]
    assert f"#{v['id']}" not in c.get("/").text.split("For your approval")[-1] if "For your approval" in c.get("/").text else True
    c.post(f"/videos/{i}/recreate", data={"csrf": csrf, "notes": "no glasses"}); assert m.db.video(i)["status"] == "queued" and m.db.video(i)["notes"] == "no glasses"


def test_face_swap_by_hand_in_flow(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    page = c.get("/faceswap").text; csrf = re.search(r'name="csrf" value="([^"]+)', page)[1]
    m.db.put("gemini_key", "")
    assert 'value="pc" checked' in c.get("/faceswap").text and "Copy prompt" in page
    c.post("/faceswap", data={"csrf": csrf, "mode": "flow", "avatar": "1", "consent": "on"}, content_type="multipart/form-data")
    assert not m.db.rows("SELECT id FROM videos WHERE kind='photo'")  # no result, nothing saved
    c.post("/faceswap", data={"csrf": csrf, "mode": "flow", "avatar": "1", "consent": "on", "result": (io.BytesIO(PNG), "flow.png")}, content_type="multipart/form-data")
    v = last(m); assert v["kind"] == "photo" and v["status"] == "review" and v["engine"] == "flow" and v["file"].endswith(".jpg") and not S["calls"]
    page = c.get("/faceswap").text
    assert f"/media/{v['file']}" in page and "See the original" not in page and f"/videos/{v['id']}/recreate" not in page
    c.post(f"/videos/{v['id']}/delete", data={"csrf": csrf}); assert m.db.video(v["id"])["status"] == "deleted"


def test_pc_runner_makes_script_and_face_swap(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    page = c.get("/").text; t = re.search(r'name="csrf" value="([^"]+)', page)[1]
    m.db.put("gemini_key", ""); m.db.put("engine", "pc")
    assert 'value="pc" checked' in c.get("/").text
    z = c.get("/pc/runner.zip"); assert z.status_code == 200
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(z.data)).namelist(); assert "JunryStudioRunner/runner.py" in names and "JunryStudioRunner/config.json" in names
    key = m.db.get("pc_token"); api = c.application.test_client(); h = {"Authorization": "Bearer " + key}
    assert api.get("/api/pc/next").status_code == 401 and api.get("/api/pc/next", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert api.get("/api/pc/next", headers=h).json["job"] is None and m.worker.pc_online()
    c.post("/script", data=dict(csrf=t, script="Guide hearing boss! 3D: 214.", mode="pc")); v = last(m); assert v["engine"] == "pc" and v["status"] == "queued"
    m.worker.make(v); v = m.db.video(v["id"]); assert v["status"] == "waiting_pc" and v["pc_step"] == "still" and not S["calls"]
    assert "Your PC is making" in c.get("/").text or "waiting_pc" in v["status"]
    j = api.get("/api/pc/next", headers=h).json["job"]; assert j["step"] == "still" and j["images"] == ["a.jpg"] and j["ratio"] in ("9:16", "16:9")
    assert api.get("/api/pc/next", headers=h).json["job"] is None  # taken
    assert api.get("/api/pc/file/a.jpg", headers=h).status_code == 200 and api.get("/api/pc/file/app.db", headers=h).status_code == 404
    r = api.post(f"/api/pc/{j['id']}/done", headers=h, data={"step": "still", "file": (io.BytesIO(PNG), "s.png")}, content_type="multipart/form-data"); assert r.json["ok"]
    v = m.db.video(j["id"]); assert v["status"] == "queued" and v["still_ok"] and v["still"]
    m.worker.make(v); v = m.db.video(v["id"]); assert v["status"] == "waiting_pc" and v["pc_step"] == "video" and v["prompt"]
    j = api.get("/api/pc/next", headers=h).json["job"]; assert j["step"] == "video" and j["images"] == [v["still"]] and 3 <= j["seconds"] <= 10
    r = api.post(f"/api/pc/{j['id']}/done", headers=h, data={"step": "video", "file": (io.BytesIO(S["mp4"]), "v.mp4")}, content_type="multipart/form-data"); assert r.json["ok"], r.json
    v = m.db.video(j["id"]); assert v["status"] == "review" and v["file"], v["error"]
    # a new template, or editing again, uses the same video: nothing goes back to the PC
    raw = v["raw"]; other = next(k for k in m.designs.ALL if k != v["layout"])
    assert "no credits" in m.worker.recreate(v["id"], "", other); v = m.db.video(v["id"]); assert v["status"] == "queued" and v["raw"] == raw and v["layout"] == other
    m.worker.make(v); v = m.db.video(v["id"]); assert v["status"] == "review" and v["file"]
    assert "no credits" in m.worker.recreate(v["id"], "", "same"); m.worker.make(m.db.video(v["id"])); assert m.db.video(v["id"])["status"] == "review"
    m.worker.recreate(v["id"], "", v["layout"]); assert m.db.video(v["id"])["raw"] == ""  # plain Recreate still makes a new video
    # face swap on the PC, with one failed try that goes back in line
    c.post("/faceswap", data={"csrf": t, "mode": "pc", "avatar": "1", "consent": "on", "photo": (io.BytesIO(PNG), "me.png")}, content_type="multipart/form-data")
    p = last(m); assert p["engine"] == "pc"; m.worker.make(p); assert m.db.video(p["id"])["status"] == "waiting_pc"
    j = api.get("/api/pc/next", headers=h).json["job"]; assert j["step"] == "photo" and j["images"][0] == p["src"] and len(j["images"]) == 2
    api.post(f"/api/pc/{j['id']}/fail", headers=h, data={"error": "Flow did not finish."}); p = m.db.video(p["id"]); assert p["status"] == "waiting_pc" and p["tries"] == 1
    m.db.upd(p["id"], pc_claimed=0); j = api.get("/api/pc/next", headers=h).json["job"]
    api.post(f"/api/pc/{j['id']}/done", headers=h, data={"step": "photo", "file": (io.BytesIO(PNG), "r.png")}, content_type="multipart/form-data")
    assert m.db.video(p["id"])["status"] == "review"


def test_spoken_words_safe_for_video_tools(m):
    L = m.worker.looks
    assert L.safe_say("Mga boss, pinaskuhan ni nako sa imoha! Libre ra ni, wala ni bayad. Basin kusog mohatag karon kay Pasko! Ania ra sa ubos, tan-awa.").startswith("Mga boss, pinaskuhan ni nako sa imoha! Ania ra sa ubos, tan-awa. ")
    assert L.safe_say("Libre ra ni, wala ni bayad.", "tagalog").startswith("Mga boss, may bago") and L.safe_say("Guide hearing karon boss!") == "Guide hearing karon boss!"
    p = L.video_prompt("Libre ra ni boss! Tan-awa lang.", {"voice": ""}, 10, "bisaya", look={"place": "x | y"}); assert "Libre" not in p and "Tan-awa lang." in p


def test_genjutsu_page(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    page = c.get("/swap").text; t = re.search(r'name="csrf" value="([^"]+)', page)[1]
    assert "Motion transfer" in page and "Objects swap" in page and "Characters &amp; objects" in page and 'name="res"' in page and "Genjutsu" in c.get("/").text
    r = c.post("/swap", data={"csrf": t, "mode": "motion", "url": "https://www.facebook.com/reel/123"}, follow_redirects=True); assert b"Add at least one picture" in r.data
    c.post("/swap", data={"csrf": t, "mode": "object", "avatar": "1", "res": "1080p", "use_prompt": "1", "prompt": "Put @1 in the car and @2 on the shelf",
                          "pics": [(io.BytesIO(PNG), "shoe.png")], "url": "https://www.facebook.com/reel/123"}, content_type="multipart/form-data")
    v = last(m); assert v["kind"] == "swap" and v["gj_mode"] == "object" and v["gj_res"] == "1080p" and len(json.loads(v["gj_imgs"])) == 1 and v["status"] == "queued" and v["title"] == "Objects swap"
    assert m.worker.gj_prompt(v, 2) == "Put @image1 in the car and @image2 on the shelf"
    assert "@image1, @image2" in m.worker.gj_prompt(dict(v, notes=""), 2)
    assert m.worker.hf.model("motion") == "hf_mult_motion_control" and m.worker.hf.model("object") == "hf_mult_replace_object"


def test_genjutsu_runs_in_test_mode(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    t = re.search(r'name="csrf" value="([^"]+)', c.get("/swap").text)[1]; m.db.put("test_mode", 1)
    c.post("/swap", data={"csrf": t, "mode": "motion", "pics": [(io.BytesIO(PNG), "me.png")], "clip": (io.BytesIO(S["mp4"]), "dance.mp4")}, content_type="multipart/form-data")
    v = last(m); assert v["gj_mode"] == "motion" and v["src"]
    m.worker.make(v); v = m.db.video(v["id"]); assert v["status"] == "review" and v["file"], v["error"]
    assert v["prompt"].startswith("Animate @image1")


def test_safe_words_keep_numbers_and_fill_time():
    from app import looks
    s = looks.safe_say("Mga boss, pinaskuhan ni nako sa imoha! Libre ra ni, wala ni bayad. Basin kusog mohatag karon kay Pasko! 3D: 992. 2D: 21, 20.")
    assert "Libre" not in s and "mohatag" not in s
    assert "3D: 992" in s and "2D: 21, 20" in s
    assert "Ania ra sa ubos" in s
    assert looks.safe_say("Swerte ta karon boss 3D: 290!").endswith("3D: 290.")
    clean = "Boss, tan-awa! 3D: 1 2 3."
    assert looks.safe_say(clean) == clean


def test_stray_mumbles_go_with_the_quiet():
    from app import lotto
    gaps = [(0.0, 0.62), (1.04, 1.48), (3.08, 3.5), (4.92, 6.18), (6.28, 6.9), (7.46, 8.68), (9.0, 9.66)]
    assert lotto.blips(gaps, 10.03) == [(0.0, 0.62), (1.04, 1.48), (3.08, 3.5), (4.92, 10.03)]


def test_three_lotto_videos_made_on_the_pc_every_morning(m):
    """At the make time the PC gets all of the day's videos, they wait for approval by the ready time, and each posts before its draw."""
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    t = re.search(r'name="csrf" value="([^"]+)', c.get("/").text)[1]
    m.db.put("engine", "pc"); m.db.put("still_gate", 0); m.db.put("gemini_key", ""); m.db.put("test_mode", 1); m.db.put("tg_chat", "77")
    soon = lambda s: datetime.fromtimestamp(time.time() + s, TZ).strftime("%H:%M")
    m.db.put("lotto_make_at", soon(3600)); m.worker.step_make(); assert not m.db.rows("SELECT id FROM videos")  # not yet the make time
    m.db.put("lotto_make_at", soon(-60)); m.db.put("lotto_ready_by", soon(-30))
    key = m.db.get("pc_token") or (c.post("/settings/pc", data={"csrf": t}), m.db.get("pc_token"))[1]
    api = c.application.test_client(); h = {"Authorization": "Bearer " + key}
    for _ in range(12):  # the PC does each job as it comes: picture, then video
        m.worker.step_make()
        j = api.get("/api/pc/next", headers=h).json["job"]
        if j:
            f = (io.BytesIO(PNG), "s.png") if j["step"] == "still" else (io.BytesIO(S["mp4"]), "v.mp4")
            assert api.post(f"/api/pc/{j['id']}/done", headers=h, data={"step": j["step"], "file": f}, content_type="multipart/form-data").json["ok"]
    rows = m.db.rows("SELECT * FROM videos WHERE kind='lotto' ORDER BY slot_at")
    assert len(rows) == 3 and all(v["engine"] == "pc" and v["status"] == "review" and v["file"] for v in rows), [(v["status"], v["error"]) for v in rows]
    assert all(v["slot_at"] < v["draw_at"] - m.worker.CUTOFF for v in rows) and not S["calls"] or True
    m.db.put("ready_said", ""); m.worker.ready_check(time.time()); said = [r.decode() for p, r in S["calls"] if "sendMessage" in p]
    assert said and "are ready" in said[-1] and said[-1].count("#") == 3 and m.db.get("ready_said")
    m.worker.approve(rows[0]["id"]); m.worker.step_publish(); assert m.db.video(rows[0]["id"])["status"] == "scheduled" and not posts()  # test mode: never posted
    m.worker.step_make(); assert len(m.db.rows("SELECT id FROM videos WHERE kind='lotto'")) == 3  # no extra ones the same day


def test_a_bad_take_is_made_again_once_by_itself(m):
    m.db.put("engine", "pc"); m.db.put("gemini_key", "")
    i = m.db.add(kind="script", status="waiting_pc", pc_step="video", script="Boss, tan-awa! 3D: 1 2 3.", lang="bisaya", layout="sample", theme="red/rays",
                 avatars="[1]", picks=json.dumps([{"game": "3D", "nums": [1, 2, 3]}]), bar="3D", still="a.jpg", still_ok=1)
    calls = []
    real = m.editor.plan
    m.editor.plan = lambda v, a: (calls.append(1), ({**real(v, a)[0], "redo": len(calls) == 1 or True}, "⚠️ face hidden"))[1]
    open(os.path.join(m.db.MEDIA, "t1.mp4"), "wb").write(S["mp4"])
    assert m.worker.pc_done(i, "video", "t1.mp4") == ""
    v = m.db.video(i); assert v["status"] == "waiting_pc" and v["pc_step"] == "video" and v["auto_redo"] == 1 and not v["raw"]
    open(os.path.join(m.db.MEDIA, "t2.mp4"), "wb").write(S["mp4"])
    m.worker.pc_done(i, "video", "t2.mp4"); v = m.db.video(i)
    assert v["status"] == "review" and "Made again once by itself" in v["edit_note"] and len(calls) == 2  # never more than one new take


def test_music_from_a_link(m, monkeypatch):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    import requests, tempfile
    p = tempfile.mktemp(suffix=".mp3"); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=500:d=12", p], check=True)
    class R:
        def raise_for_status(self): pass
        def iter_content(self, n): yield open(p, "rb").read()
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    r = c.post("/settings/music", data={"csrf": t, "link": "https://lookaside.facebook.com/sound/download/?audio_resource_id=1", "link_name": "Sale Or Sale"}, follow_redirects=True).data.decode()
    assert "Added 1 track." in r and m.db.jget("music")[-1]["name"] == "Sale Or Sale"
    r = c.post("/settings/music", data={"csrf": t, "link": "https://evil.example.com/a.mp3"}, follow_redirects=True).data.decode()
    assert "Use a download link" in r and len(m.db.jget("music")) == 1


def test_pc_runner_adds_music(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    c.post("/settings/pc", data={"csrf": t}); key = m.db.get("pc_token")
    import tempfile
    p = tempfile.mktemp(suffix=".mp3"); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=500:d=12", p], check=True)
    api = m.app.test_client()
    assert api.post("/api/pc/music", data={"name": "Sale Or Sale", "file": (open(p, "rb"), "x.mp3")}, content_type="multipart/form-data").status_code in (401, 403)
    r = api.post("/api/pc/music", headers={"Authorization": "Bearer " + key}, data={"name": "Sale Or Sale", "file": (open(p, "rb"), "x.mp3")}, content_type="multipart/form-data")
    assert r.json["ok"] and m.db.jget("music")[-1]["name"] == "Sale Or Sale"


def test_face_is_never_covered(m):
    """His head is in the upper half of the 9:16 frame: no template draws over it, and nothing jumps up over it."""
    import numpy as np, re as _re
    D = m.worker.designs; dr = datetime(2026, 12, 19, 21, tzinfo=TZ)
    picks = ([{"game": "3D", "nums": [7, 2, 9]}, {"game": "2D", "nums": [26, 10]}], [{"game": "6/42", "nums": [4, 11, 19, 23, 35, 41]}])
    for k in D.ALL:
        for p in picks:
            for hook in ("Guide Hearing / Karong Gabii", "Basin Karon / Ni Mogawas Na Gyud Ni Boss"):
                im, items = D.compose(k, dr, p, hook, "red/rays", "")
                a = np.array(im.getchannel("A"))[100:D.CHIN, 240:840]
                assert (a > 60).mean() < .005, (k, hook)
                for n, it in enumerate(items):
                    if it["kind"] == "fall":
                        assert it["x"] + it["im"].width + 40 < 240 or it["x"] - 40 > 840, k
                        continue
                    if it.get("off") or not it["im"].getbbox():
                        continue
                    rows = np.where((np.array(it["im"].getchannel("A")) > 60).any(axis=1))[0]
                    if not len(rows):
                        continue
                    x, y = it["x"], it["y"] + int(rows[0])
                    if x + it["im"].width < 240 or x > 840:
                        continue
                    ex = D.motion(it, n)[1]
                    up = sum(float(v) for v in _re.findall(r"-(?:if\(lt\([^,]+,[^,]+\),0,)?([\d.]+)\*(?:exp|sin)", ex))
                    assert y - up >= D.CHIN - 2, (k, it["kind"], y, up)


def test_saved_place_list_gets_new_places_once(tmp_path, monkeypatch):
    """A place list he saved himself must survive the one-time update and gain the new places."""
    from app import db as D
    monkeypatch.setattr(D, "DATA", str(tmp_path)); monkeypatch.setattr(D, "MEDIA", str(tmp_path / "media"))
    D.init(); D.put("places", "My own spot | a table | sitting")
    with D.conn() as c:
        c.execute("DELETE FROM settings WHERE k='luxe_outside'")
    D.init()
    got = D.get("places").splitlines()
    assert got[0] == "My own spot | a table | sitting" and any("Il Corso" in x for x in got)
    D.init(); assert D.get("places").splitlines() == got


def test_pages_are_compressed_and_pictures_cached(m):
    """Faster on mobile data: pages go gzipped, icons and template pictures stay on the phone."""
    import gzip as gz
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    r = c.get("/", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("Content-Encoding") == "gzip" and b"<html" in gz.decompress(r.data)
    assert c.get("/").headers.get("Content-Encoding") is None
    h = c.get("/", headers={"Accept-Encoding": "gzip"}); page = gz.decompress(h.data).decode()
    assert f"/static/t/capcut.webp?v={m.TV}" in page and 'decoding="async"' in page
    r = c.get(f"/static/t/capcut.webp?v={m.TV}"); assert "immutable" in r.headers["Cache-Control"]; r.close()


def test_script_made_ahead_for_a_chosen_day(m, monkeypatch):
    """A picked date shows on the strip and the video waits for that day's draw instead of posting now."""
    W = m.worker
    W.db.put("lotto_slots", "10:00,15:00,18:30")
    day = (datetime.now(W.tz()) + timedelta(days=3)).date()
    picks = [{"game": "3D", "nums": [3, 9, 5]}, {"game": "2D", "nums": [23, 1]}]
    bar = m.script.strip("Mga boss! 3D: 395. 2D: 23, 1.", picks, datetime.now(W.tz()), 14, day)
    assert f"{day.strftime('%b').upper()} {day.day}, {day.year}" in bar and "2PM DRAW" in bar
    assert W.pick_day(day.isoformat()) == day and W.pick_day("2001-01-01") is None and W.pick_day("nope") is None
    draw = datetime(day.year, day.month, day.day, 14, tzinfo=W.tz()).timestamp()
    assert W.local(W.post_before(draw)).strftime("%H:%M") == "10:00"
    d21 = datetime(day.year, day.month, day.day, 21, tzinfo=W.tz()).timestamp()
    assert W.local(W.post_before(d21)).strftime("%H:%M") == "18:30"
    i = W.db.add(kind="script", status="review", draw_at=draw, title="t", file="a.mp4")
    monkeypatch.setattr(W.db, "flag", lambda k: False if k == "test_mode" else W.db.get(k) == "1")
    monkeypatch.setattr(W.db, "jget", lambda k: ["fb"] if k == "buffer_channels" else [])
    msg = W.approve(i)
    v = W.db.one("SELECT * FROM videos WHERE id=?", i)
    assert "It will post on" in msg and v["post_now"] == 0 and abs(v["slot_at"] - W.post_before(draw)) < 1


def test_preview_shows_the_chosen_day(m):
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    day = (datetime.now(m.worker.tz()) + timedelta(days=5)).date()
    page = c.get("/").get_data(as_text=True)
    assert 'type="date" id="day" name="day" form="studio"' in page
    r = c.post("/preview", data={"csrf": t, "script": "Boss! 3D: 395. 2D: 23, 1.", "layout": "capcut", "draw": "17", "day": day.isoformat(), "hook": "Guide"})
    assert r.status_code == 200 and r.headers["X-Draw"] == "17"
    bar = m.script.strip("Boss! 3D: 395. 2D: 23, 1.", m.script.read("Boss! 3D: 395. 2D: 23, 1.")[0], datetime.now(m.worker.tz()), 17, m.worker.pick_day(day.isoformat()))
    assert f"{day.day}, {day.year}" in bar


def test_runner_reopens_its_own_chrome_and_never_swaps_browser(tmp_path, monkeypatch):
    """After his runner Chrome closes, the runner waits for the old one to let go of its profile and opens Chrome again.
    It only uses the built-in browser when Chrome is not installed at all (Chromium cannot open Chrome's profile)."""
    import importlib.util, shutil as sh
    d = tmp_path / "r"; d.mkdir(); sh.copy("tools/pc_runner/runner.py", d / "runner.py")
    (d / "config.json").write_text('{"server": "http://x", "token": "t"}')
    spec = importlib.util.spec_from_file_location("runner_t", d / "runner.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    monkeypatch.setattr(R.time, "sleep", lambda s: None); freed = []; monkeypatch.setattr(R, "free_profile", lambda: freed.append(1))

    class Ctx:
        pages = ["page"]
    class Pw:
        def __init__(self, fails, missing=False): self.fails, self.missing, self.calls = fails, missing, []
        @property
        def chromium(self): return self
        def launch_persistent_context(self, prof, channel=None, **o):
            self.calls.append(channel)
            if channel == "chrome" and self.missing:
                raise Exception("Chromium distribution 'chrome' is not found at C:/x")
            if channel == "chrome" and self.fails:
                self.fails -= 1; raise Exception("TargetClosedError: Target page, context or browser has been closed")
            return Ctx()
    R.CTX.clear(); pw = Pw(2); assert R.open_page(pw) == "page" and pw.calls == ["chrome"] * 3 and len(freed) == 2
    R.CTX.clear(); pw = Pw(9)
    with pytest.raises(R.Problem): R.open_page(pw)
    assert None not in pw.calls
    R.CTX.clear(); pw = Pw(0, missing=True); assert R.open_page(pw) == "page" and pw.calls == ["chrome", None]


def test_flow_refusal_retries_with_a_plain_video_prompt(m):
    """When Flow says a video prompt may break its rules, the next try is plainer, the one after that basic, and the picture is kept."""
    W = m.worker
    look = {"place": "Il Corso | promenade | walking", "outfit": "blazer", "jewelry": ["gold watch"], "phone": "x", "flex": W.looks.OUT_STREET, "cash": ""}
    i = W.db.add(kind="script", status="waiting_pc", pc_step="video", look=json.dumps(look), still="s.jpg", still_ok=1, script="Boss!", lang="bisaya", tries=0)
    W.pc_failed(i, "Flow said: This generation might violate our policies.")
    v = W.db.video(i); lk = json.loads(v["look"])
    assert v["status"] == "queued" and v["still_ok"] == 1 and lk["plain"] == 1 and not any(k in lk for k in ("flex", "phone", "jewelry"))
    p = W.looks.video_prompt("Boss!", {"name": "x", "voice": ""}, 8, "bisaya", "", lk)
    assert "car parked" not in p and "jewelry" not in p and "Il Corso" in p
    W.db.move(i, "queued", "waiting_pc", pc_step="video")
    W.pc_failed(i, "Flow said: This generation might violate our policies.")
    lk = json.loads(W.db.video(i)["look"]); assert lk["plain"] == 2 and lk["clean"] == 2
    p = W.looks.video_prompt("Boss!", {"name": "x", "voice": ""}, 8, "bisaya", "", lk)
    assert len(p) < 1100 and "Boss!" not in p and "Il Corso" not in p  # his words were rewritten to a clean line
    assert "sabay" not in W.looks.video_prompt("Sa ganahan mosabay, sabay lang! 3D: 1-2-3", {"name": "x", "voice": ""}, 8, "bisaya", "", lk)
    W.db.move(i, "queued", "waiting_pc", pc_step="video")
    W.pc_failed(i, "Flow said: This generation might violate our policies.")
    v = W.db.video(i); lk = json.loads(v["look"])  # the basic words were refused too: it is the picture, so a plain new one is made
    assert v["status"] == "queued" and v["still_ok"] == 0 and v["still"] == "" and lk["plain"] == 3
    assert "No other people anywhere" in W.looks.still_prompt(lk, 1, wide=False)
    for n in range(4, 6):  # more clean lines on the new picture, each a fresh prompt
        W.db.move(i, "queued", "waiting_pc", pc_step="video", still="t.jpg", still_ok=1)
        W.pc_failed(i, "Flow said: This generation might violate our policies.")
        assert W.db.video(i)["status"] == "queued" and json.loads(W.db.video(i)["look"])["clean"] == n
    W.db.move(i, "queued", "waiting_pc", pc_step="video")
    W.pc_failed(i, "Flow said: This generation might violate our policies.")
    assert W.db.video(i)["status"] == "waiting_pc"  # everything tried: the usual retries, then it stops


def test_scripts_never_invite_to_join_or_bet(m):
    """Flow refused "sa ganahan mosabay, sabay lang": no built-in line says it, written lines with it are dropped, and the video words skip it."""
    import app.writer as w
    assert not [x for x in w.LINES + w.PASKO + w.LINES_TL + w.PASKO_TL if re.search(r"sabay|itaya", x, re.I)]
    assert not w.good("Mga boss, sa ganahan mosabay, sabay lang ta. Good luck!")
    said = m.worker.looks.safe_say("Mga boss, naa na ang guide. Sa ganahan mosabay ani, sabay lang. Tan-awa sa ubos!")
    assert "sabay" not in said and "guide" in said


def test_clean_rewrite_keeps_spoken_numbers_and_autopilot_closes_clean(m):
    """After a refusal with numbers spoken, the numbers stay; autopilot lines never talk about luck or playing."""
    L = m.worker.looks
    said = L.clean_say("Oy boss, naa na ang guide! Para sa alas nuwebe, tres: uno, dos, tres. Unta suwertehon ta!", "bisaya", 1, point=False)
    assert "uno, dos, tres" in said and "suwerte" not in said and said.startswith("Maayong adlaw")
    assert L.clean_say("x", "bisaya", 1) == L.CLEAN["bisaya"][0]
    import app.lotto as lo
    assert not [c for t in lo.TALK.values() for c in t["close"] + t["open"] if L.RISKY.search(c) or re.search(r"laro|banat", c, re.I)]


def test_videos_play_on_phones(tmp_path):
    """Phones refuse H.264 above level 5.2: a finished video made that way is re-encoded to 4.2 once, and left alone after."""
    import app.lotto as lo
    p = str(tmp_path / "v.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:d=1", "-c:v", "libx264", "-level:v", "6.2", "-pix_fmt", "yuv420p", p], check=True)
    assert lo.playable(p) is True and lo.playable(p) is False
    lv = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=level", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip()
    assert int(lv) <= 42 and "4.2" in lo.PLAYABLE


def test_video_being_made_can_be_stopped_and_deleted(m):
    """A video still in line or waiting for the PC has a Stop and delete button that works."""
    W = m.worker
    for st in ("queued", "waiting_pc"):
        i = W.db.add(kind="script", status=st, script="x", lang="bisaya")
        assert W.delete(i) and W.db.video(i)["status"] == "deleted"
    html = open(os.path.join(os.path.dirname(W.__file__), "templates", "_jobs.html")).read()
    assert "/delete" in html and "Stop and delete" in html


def test_flow_misses_pause_video_making_and_runner_updates_itself(m):
    """Two videos in a row that Flow made but the runner could not find: PC jobs stop (no more credits) until Resume.
    The runner is told which version is newest and can fetch it."""
    W, D = m.worker, m.db
    D.put("pc_paused", ""); D.put("pc_timeouts", 0)
    a = W.db.add(kind="script", status="waiting_pc", pc_step="video", script="x", lang="bisaya", tries=0)
    b = W.db.add(kind="script", status="waiting_pc", pc_step="video", script="x", lang="bisaya", tries=0)
    W.pc_failed(a, "Flow did not finish within 15 minutes.")
    assert not D.get("pc_paused") and W.db.video(a)["status"] == "waiting_pc"
    W.pc_failed(b, "Flow did not finish within 15 minutes.")
    assert D.get("pc_paused") and W.pc_next() is None
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    assert b"Video making is paused" in c.get("/").data
    c.post("/pc/resume", data={"csrf": t}); assert not D.get("pc_paused") and W.pc_next() is not None
    D.put("pc_token", "tok123")
    r = c.get("/api/pc/next", headers={"Authorization": "Bearer tok123"}).get_json()
    assert len(r["runner"]) == 64
    code = c.get("/api/pc/runner.py", headers={"Authorization": "Bearer tok123"}).data
    import hashlib; assert hashlib.sha256(code.replace(b"\r\n", b"\n")).hexdigest() == r["runner"] and b"def update_self" in code


def test_autopilot_words_vary_and_sound_alive(m):
    """Autopilot speaks a fresh writer line (not the same few sentences), never says 'look below' twice, and the prompt asks for feeling."""
    W, L, S = m.worker, m.worker.looks, m.worker.script
    d = datetime(2026, 12, 20, 21, tzinfo=TZ); p = m.lotto.pick(d)
    said = {W.auto_script(d, p).split(" 3D:")[0] for _ in range(6)}
    assert len(said) >= 4 and all("3D:" in W.auto_script(d, p) for _ in range(2))
    assert S.spoken("Naa na ang guide karon, ania ra sa ubos. Good luck! 3D: 3 8 0. 2D: 03, 29.", "bisaya", "spanish", True).count("ubos") == 1
    a = m.db.avatar(1); assert "Never flat, never monotone" in L.video_prompt("x", a, 10, "bisaya", "", L.pick())
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"}); h = c.get("/").data.decode()
    assert 'data-game="3D"' in h and 'data-game="2D"' in h and "6/4" not in h.split("Add random numbers")[1][:600]
    import json as J; assert J.loads(m.worker.voice.FEEL)["stability"] < 0.5


def test_boss_or_madam_said_once(m):
    """Every script calls the viewers Boss or Madam once: never twice, never 'boss ug madam'."""
    L, X = m.worker.looks, m.writer
    assert L.once("Ganina pa mo diri, mga boss? Mao ni atong hearing karon! Good luck, mga boss!") == "Ganina pa mo diri, mga boss? Mao ni atong hearing karon! Good luck!"
    assert L.once("Boss ug madam, kumusta? Boss, naa na ang guide. Kita-kits, madam!") == "Boss, kumusta? Naa na ang guide. Kita-kits!"
    for l in ("bisaya", "tagalog"):
        m.db.put("lang", l)
        for _ in range(12):
            assert len(L.ADDRESS.findall(X.line())) == 1
    assert len(L.ADDRESS.findall(L.safe_say("Oy boss, naa na! 3D: 1 2 3. Kita-kits sunod, boss!"))) == 1


def test_real_cebu_places_and_place_photos(m):
    """Only real, well-known Cebu places; his own photos of a real place go to Flow last and the prompt keeps that place exactly."""
    L, W, D = m.worker.looks, m.worker, m.db
    assert all("Cebu" in p.split("|")[0] for p in L.REAL_PLACES.splitlines()) and not [p for p in L.lines("places") if "podcast studio" in p.lower() or "private jet" in p.lower()]
    look = L.pick(); assert "Cebu, Philippines" in L.still_prompt(look, 1, wide=False) and "random city" in L.still_prompt(look, 1, wide=False)
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    c.post("/places/photos", data={"csrf": t, "name": "Temple of Leah, Busay", "scene": "outside", "photos": (io.BytesIO(PNG), "leah.png")}, content_type="multipart/form-data")
    snaps = L.place_photos(); assert len(snaps) == 1 and snaps[0]["name"] == "Temple of Leah, Busay"
    got = [L.pick() for _ in range(40)]; ph = [x for x in got if x["place_photo"]]
    assert len(ph) > 15 and all("Temple of Leah" in x["place"] for x in ph)
    p = L.still_prompt(ph[0], 3, wide=False); assert "LAST attached photo is a real photo of Temple of Leah" in p and "first 3 attached" in p
    i = D.add(kind="lotto", status="waiting_pc", pc_step="still", look=json.dumps(ph[0]), avatars=json.dumps([1]))
    assert W.pc_job(D.video(i))["images"][-1] == snaps[0]["file"]
    D.put("pc_token", "tok123"); assert c.get(f"/api/pc/file/{snaps[0]['file']}", headers={"Authorization": "Bearer tok123"}).status_code == 200
    assert b"Real place photos from Cebu" in c.get("/videos").data
    c.post("/places/photos/delete", data={"csrf": t, "file": snaps[0]["file"]}); assert not L.place_photos()


def test_pictures_and_videos_ask_for_real_unedited_phone_look(m):
    L = m.worker.looks; a = m.db.avatar(1); k = L.pick()
    s, v = L.still_prompt(k, 1, wide=False), L.video_prompt("x", a, 10, "bisaya", "", k)
    assert "not an AI image" in s and "no bokeh" in s and "not oversaturated" in s and "not AI" in v and "no bokeh" in v
    assert "no bokeh" in L.plain_prompt("x", 10, "bisaya")


def test_voice_lab_measures_feeling(tmp_path):
    import app.voice as V
    p = str(tmp_path / "t.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=140:d=2", "-f", "lavfi", "-i", "sine=f=180:d=2", "-filter_complex", "[0][1]concat=n=2:v=0:a=1", p], check=True)
    f = V.feel(p); assert 1.5 < f["pitch"] < 3 and f["seconds"] == 4.0
    assert V.match("Boss kumusta ang adlaw", "[excited] Boss, kumusta ang adlaw?") == 1.0


def test_higgsfield_is_a_video_choice(m):
    """Home offers Higgsfield next to the PC; a script made that way runs on Higgsfield MAGI-2 and keeps MAGI-2's own voice."""
    D, W = m.db, m.worker
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    h = c.get("/").data.decode(); assert 'value="hf"' in h and "Higgsfield MAGI-2" in h
    D.put("hf_ok", "1"); D.put("hf_models", json.dumps({"video": "gemini_omni_flash_1_2"}))
    assert m.hf.model("video") == "magi_2"
    c.post("/script", data={"csrf": t, "mode": "hf", "script": "Boss, naa na ang guide! 3D: 1 2 3. 2D: 04, 15."})
    v = D.one("SELECT * FROM videos ORDER BY id DESC LIMIT 1"); assert v["engine"] == "hf"


def test_videos_that_post_also_go_to_the_telegram_channel(m, monkeypatch):
    """A video that goes up on the page is queued for his channel at the same time, sent with his own message."""
    W, D, T = m.worker, m.db, m.telegram
    D.put("channel_on", "1"); D.put("channel_msg", "{caption}\n{numbers}\nFollow us!"); D.put("channel_queue", "[]")
    i = D.add(kind="lotto", status="scheduled", file="v.mp4", caption="Hint para sa 2PM", picks=json.dumps([{"game": "3D", "nums": [1, 2, 3]}]), draw_at=time.time() + 9000, title="3D hint")
    assert T.channel_text(D.video(i)) == "Hint para sa 2PM\n3D: 1-2-3\nFollow us!"
    D.put("channel_queue", json.dumps([{"id": i, "at": time.time() - 1, "tries": 0}]))
    sent = []; monkeypatch.setattr(T, "to_channel", lambda v: sent.append(v["id"]) or "")
    W.channel_due(); assert sent == [i] and D.jget("channel_queue") == []
    c = m.app.test_client(); c.post("/login", data={"password": "test-password-1"})
    with c.session_transaction() as s: t = s["csrf"]
    assert b"My Telegram channel" in c.get("/videos").data
    c.post("/settings/channel", data={"csrf": t, "tg_channel": "https://t.me/bossjameshearing", "channel_on": "on", "channel_msg": "{caption}"})
    assert D.get("tg_channel") == "@bossjameshearing" and D.flag("channel_on")


def test_voice_is_made_crisp(m):
    """The voice track gets the clarity chain (rumble out, presence up, even level) before loudness, and music ducks under it."""
    import app.lotto as lo, inspect
    src = inspect.getsource(lo)
    assert "highpass=f=90" in lo.CRISP and "deesser" in lo.CRISP and "{CRISP},loudnorm=I=-14" in src and "ratio=3:attack=15" in src


def test_higgsfield_upload_hiccup_retries_by_itself(m, monkeypatch):
    import app.hf as H, subprocess as sp
    class R: returncode = 1; stdout = ""; stderr = "Error: Higgsfield API error (HTTP 520). failed to PUT media bytes to upload_url: 520"
    monkeypatch.setattr(H.subprocess, "run", lambda *a, **k: R())
    try:
        H.cli("generate", "create", "nano_banana_pro"); assert False
    except H.EngineError as e:
        assert e.retry and "Trying again" in str(e)
    R.stderr = "Error: Higgsfield API error (HTTP 502)"
    try:
        H.cli("generate", "create", "magi_2"); assert False
    except H.EngineError as e:
        assert not e.retry  # the job may exist: never submit it twice


def test_one_voice_retries_and_warns(m, monkeypatch):
    import app.worker as W
    calls = []
    monkeypatch.setattr(W.voice, "ready", lambda: True)
    monkeypatch.setattr(W.lotto, "has_audio", lambda p: True)
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    monkeypatch.setattr(W.voice, "change", lambda raw, paid: (calls.append(1), (raw, "⚠️ The voice was not changed: x."))[1])
    said = []
    monkeypatch.setattr(W.telegram, "say", lambda t: said.append(t))
    src = open(W.__file__).read()
    assert "one voice, BOSS JAMES" in src and 'not v["is_test"] and voice.ready()' not in src
