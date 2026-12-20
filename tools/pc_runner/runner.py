"""Junry Studio runner.

Takes jobs from Junry Studio, makes them in Google Flow in a real Chrome window on this PC,
and sends the result back. One job at a time, at a human pace.
"""
import hashlib, shutil, base64, json, os, random, re, sys, time, traceback

import requests
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config.json")
with open(CFG_PATH, encoding="utf-8") as _f:
    CFG = json.load(_f)
WORK = os.path.join(HERE, "work")
MUSIC = os.path.join(HERE, "music")  # songs put here are added to Junry Studio's music, then moved to music/sent
SEND = os.path.join(HERE, "send")  # a finished file named like 13-video.mp4 is sent to Junry Studio as that job's result
for _d in (WORK, SEND, os.path.join(SEND, "sent")):
    os.makedirs(_d, exist_ok=True)
PROFILE = os.path.join(HERE, "chrome-profile")
LOG = open(os.path.join(WORK, "runner.log"), "a", encoding="utf-8")

FLOW = "https://flow.google.com/"
BOX = '[aria-label="What do you want to create?"]'
TRIGGER = '[aria-label="Settings trigger"]'
ADD = '[aria-label="Add ingredients to the prompt box"]'
GO = '[aria-label="Start generation"]'
CLEAR = '[aria-label="Clear prompt"]'
BAD_WORDS = re.compile(r"fail|couldn.t|could not|unable|violat|policy|not allowed|try again|went wrong|error", re.I)


class Problem(Exception):
    """Something Flow said or did that the owner should see."""


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S  ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.write(line + "\n")
    LOG.flush()


def nap(a=0.8, b=2.0):
    time.sleep(random.uniform(a, b))


def save_cfg():
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(CFG, f, indent=2)


class Server:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["Authorization"] = "Bearer " + CFG["token"]
        self.url = CFG["server"].rstrip("/")

    def next(self):
        r = self.s.get(self.url + "/api/pc/next", timeout=60)
        if r.status_code == 401:
            raise SystemExit("Junry Studio did not accept this runner's key. Download the runner again from Setup, step 4.")
        r.raise_for_status()
        return r.json()

    def get(self, name, dest):
        r = self.s.get(f"{self.url}/api/pc/file/{name}", timeout=180)
        r.raise_for_status()
        with open(dest, "wb") as f:
            f.write(r.content)

    def done(self, job, path):
        with open(path, "rb") as f:
            r = self.s.post(f"{self.url}/api/pc/{job['id']}/done", data={"step": job["step"]}, files={"file": (os.path.basename(path), f)}, timeout=900)
        if r.status_code >= 500:  # restarting or down: the caller keeps the file and tries again
            raise requests.RequestException(f"Junry Studio answered {r.status_code}")
        return r.ok, r.text[:300]

    def music(self, path):
        with open(path, "rb") as f:
            r = self.s.post(f"{self.url}/api/pc/music", data={"name": os.path.splitext(os.path.basename(path))[0]}, files={"file": (os.path.basename(path), f)}, timeout=300)
        if r.status_code >= 500:
            raise requests.RequestException(f"Junry Studio answered {r.status_code}")
        return r.ok, r.text[:300]

    def fail(self, job, msg):
        try:
            self.s.post(f"{self.url}/api/pc/{job['id']}/fail", data={"error": msg[:380]}, timeout=60)
        except requests.RequestException:
            pass


class Flow:
    def __init__(self, page, opener=None):
        self.p, self.opener = page, opener

    def alive(self):
        """Makes sure the Chrome window is open; reopens it if he closed it."""
        try:
            if self.p and not self.p.is_closed():
                self.p.title()
                return
        except Exception:
            pass
        if self.opener:
            self.p = self.opener()

    # ---------- getting to the project ----------

    def ready(self):
        """Opens the runner's own Flow project. Waits while he signs in."""
        p, warned, t = self.p, False, time.time()
        p.goto(CFG.get("project") or FLOW, wait_until="domcontentloaded")
        while True:
            if p.locator(BOX).count():
                break
            for name in ("Skip", "Got it", "Dismiss"):  # welcome tours
                tour = p.get_by_role("button", name=name, exact=True)
                if tour.count() and tour.first.is_visible():
                    tour.first.click()
                    nap(0.6, 1)
            new = p.get_by_role("button", name=re.compile("New project", re.I))
            if not new.count() and "flow.google.com" in p.url:
                tab = p.locator('[role=tab], button').filter(has_text=re.compile(r"Projects\s*$"))
                if tab.count() and tab.first.is_visible():
                    tab.first.click()
                    nap(1.5, 2.5)
                    new = p.get_by_role("button", name=re.compile("New project", re.I))
            if new.count() and new.first.is_visible():
                nap()
                new.first.click()
                p.wait_for_url(re.compile(r"/project/"), timeout=90000)
                CFG["project"] = p.url.split("?")[0]
                save_cfg()
                log("Made a Flow project for the runner:", CFG["project"])
                p.locator(BOX).wait_for(timeout=90000)
                break
            if not warned and time.time() - t > 25:
                log("Please sign in to your Google account in the Chrome window and open Google Flow. I will wait.")
                warned = True
            time.sleep(3)
            if "flow.google.com" in p.url and not p.locator(BOX).count() and time.time() - t > 40 and int(time.time() - t) % 60 < 3:
                p.goto(CFG.get("project") or FLOW, wait_until="domcontentloaded")
        nap(1.5, 3)
        for _ in range(3):  # "what's new" banners
            p.keyboard.press("Escape")
            nap(0.2, 0.4)

    def clear(self):
        b = self.p.locator(CLEAR)
        if b.count():
            b.first.click()
            nap(0.5, 1)

    # ---------- settings menu ----------

    def menu_open(self):
        return self.p.locator('[role=radio]').filter(has_text=re.compile(r"Frames$|Image$")).first.is_visible() if self.p.locator('[role=radio]').count() else False

    def menu(self, want):
        if self.menu_open() != want:
            self.p.locator(TRIGGER).click()
            nap(0.6, 1.1)

    def radio(self, label):
        r = self.p.locator('[role=radio]').filter(has_text=re.compile(re.escape(label) + "$"))
        if not r.count():
            raise Problem(f'Flow has no "{label}" option in its settings any more.')
        if r.first.get_attribute("aria-checked") != "true":
            r.first.click()
            nap(0.4, 0.8)

    def model(self, name):
        b = self.p.locator('button[aria-label^="Select model"]')
        if b.count() and name.lower() not in b.first.inner_text().lower():
            b.first.click()
            nap(0.6, 1)
            o = self.p.locator('[role=menuitem]:visible,[role=option]:visible,[role=menuitemradio]:visible').filter(has_text=re.compile(re.escape(name), re.I))
            if not o.count():
                raise Problem(f"Flow does not offer {name} right now.")
            o.first.click()
            nap(0.6, 1)

    def image_settings(self, ratio):
        self.menu(True)
        self.radio("Image")
        b = self.p.locator('button[aria-label^="Aspect ratio"]')
        if b.count() and not b.first.get_attribute("aria-label").endswith(" " + ratio):
            b.first.click()
            nap(0.6, 1)
            self.p.locator('[role=menuitemradio]:visible').filter(has_text=re.compile("^" + re.escape(ratio) + r"(?!\d)")).first.click()
            nap(0.6, 1)
        self.model("Nano Banana")
        self.radio("2k")
        self.radio("x1")
        self.menu(False)

    def video_settings(self, ratio, seconds):
        self.menu(True)
        self.radio("Video")
        self.radio("Frames")
        self.radio(ratio)
        self.model("Omni")
        self.radio("720p")
        s = self.p.locator('input[type=range]')
        if s.count():
            s.first.focus()
            for _ in range(20):
                m = re.search(r"Length\s*(\d+)\s*Sec", self.p.evaluate("() => document.body.innerText"))
                have = int(m.group(1)) if m else seconds
                if have == seconds:
                    break
                self.p.keyboard.press("ArrowRight" if have < seconds else "ArrowLeft")
                nap(0.2, 0.4)
        self.radio("x1")
        self.menu(False)

    # ---------- pictures ----------

    def upload(self, path, name):
        mime = {".png": "image/png", ".webp": "image/webp"}.get(os.path.splitext(path)[1].lower(), "image/jpeg")
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        self.p.evaluate("""([d, n, m, sel]) => {
            const b = Uint8Array.from(atob(d), c => c.charCodeAt(0));
            const dt = new DataTransfer(); dt.items.add(new File([b], n, {type: m}));
            const box = document.querySelector(sel);
            for (const t of ['dragenter', 'dragover', 'drop']) box.dispatchEvent(new DragEvent(t, {bubbles: true, cancelable: true, dataTransfer: dt}));
        }""", [data, name, mime, BOX])
        nap(1.5, 2.5)

    def wait_uploads(self):
        for _ in range(60):
            if not self.p.evaluate(r"() => /(^|\s)\d{1,2}%(\s|$)/.test(document.querySelector('main')?.innerText || '')"):
                return
            time.sleep(2)

    def pick(self, name, opener):
        """Adds one uploaded picture to the prompt (or to the Start frame)."""
        p = self.p
        for _ in range(30):
            p.locator(opener).first.click()
            nap(0.9, 1.4)
            q = p.get_by_placeholder("Search assets")
            if q.count():
                q.first.fill(name)
                nap(1.2, 1.8)
            o = p.locator('[role=option]:visible').filter(has_text=name)
            if o.count():
                o.first.click()
                nap(1, 1.6)
                return
            p.keyboard.press("Escape")
            nap(2, 3)
        raise Problem(f"Flow did not show the uploaded picture {name}.")

    def write(self, text):
        box = self.p.locator(BOX)
        box.click()
        self.p.keyboard.press("Control+A")
        self.p.keyboard.press("Delete")
        self.p.keyboard.insert_text(text)
        nap(1, 2)

    # ---------- making and saving ----------

    def generate(self, video):
        p = self.p
        p.evaluate("""() => { document.querySelectorAll('button[aria-label="Trash batch"]').forEach(b => b.dataset.jrOld = '1');
            document.querySelectorAll('flow-grid-tile-container').forEach(c => c.dataset.jrOld = '1'); }""")
        # Flow's library view (Dec 2026): every picture or video has its own id. A new id after Generate is this job's result.
        before = p.evaluate("""() => [...document.querySelectorAll('[data-media-id]')].map(e => e.dataset.mediaId)
            .concat([...document.querySelectorAll('flow-grid-tile-container img')].map(i => 'src:' + (i.currentSrc || i.src).split('=')[0]))""")
        fails = lambda: p.evaluate(r"""() => (document.querySelector('main')?.innerText.match(/(^|\n)Failed\n[^\n]*/g) || [])""")
        failed_before = len(fails())
        p.locator(GO).click()
        log("Generating in Flow...")
        t, limit = time.time(), 600 if video else 300
        while time.time() - t < limit:
            time.sleep(5)
            st = p.evaluate("""([video, before]) => {
                const old = new Set(before);
                // Dec 20: generated videos have no media id; a tile whose preview was not on the page before is this job's result
                const fresh = [...document.querySelectorAll('flow-grid-tile-container')].filter(c => {
                    if (/^jr\\d+/.test(c.getAttribute('aria-label') || '') || /Uploaded/i.test(c.innerText || '')) return false;
                    if (video !== !!c.querySelector('flow-video-tile, video')) return false;
                    const im = c.querySelector('img');
                    return !(im && old.has('src:' + (im.currentSrc || im.src).split('=')[0])) && !(c.querySelector('[data-media-id]') && old.has(c.querySelector('[data-media-id]').dataset.mediaId));
                }).sort((a, b) => a.getBoundingClientRect().y - b.getBoundingClientRect().y);
                // newest first: the result sits above every tile that was already there (a late-loading old tile never counts)
                const all = [...document.querySelectorAll('flow-grid-tile-container')], firstOld = all.findIndex(c => c.dataset.jrOld && !/^jr\\d+/.test(c.getAttribute('aria-label') || ''));
                if (fresh.length && !fresh[0].dataset.jrOld && (firstOld < 0 || all.indexOf(fresh[0]) < firstOld)) {
                    const c = fresh[0], im = c.querySelector('img'), text = c.innerText || '';
                    document.querySelectorAll('[data-jr-row]').forEach(e => delete e.dataset.jrRow);
                    c.dataset.jrRow = '1';
                    const done = !!(im && im.naturalWidth > 0 && /\\/asb\\//.test(im.currentSrc || im.src)) || !!c.querySelector('video[src], video source');
                    return {state: /(^|\\s)\\d{1,2}%(\\s|$)/.test(text) ? 'busy' : done ? 'ready' : 'wait', text: text.slice(0, 300)};
                }
                const tiles = [...document.querySelectorAll('[data-media-id]')].filter(e => !old.has(e.dataset.mediaId))
                    .map(e => ({e, box: e.closest('flow-grid-tile-container') || e.closest('[role=group]') || e.parentElement}))
                    .filter(t => !/^jr\\d+/.test(t.box.getAttribute('aria-label') || '') && !/Uploaded/i.test(t.box.innerText || ''));
                if (tiles.length) {
                    const t = tiles.sort((a, b) => a.e.getBoundingClientRect().y - b.e.getBoundingClientRect().y)[0];
                    document.querySelectorAll('[data-jr-row]').forEach(e => delete e.dataset.jrRow);
                    t.box.dataset.jrRow = '1';
                    const m = t.e;
                    const done = m.tagName === 'IMG' ? (m.naturalWidth > 0 && /\\/asb\\//.test(m.currentSrc || m.src)) : m.tagName === 'VIDEO' ? !!(m.currentSrc || m.src || m.querySelector('source')) : !!m.querySelector('img,video');
                    const text = t.box.innerText || '';
                    return {state: /(^|\\s)\\d{1,2}%(\\s|$)/.test(text) ? 'busy' : done ? 'ready' : 'wait', text: text.slice(0, 300)};
                }
                const h = [...document.querySelectorAll('button[aria-label="Trash batch"]')].filter(b => !b.dataset.jrOld)
                    .sort((a, b) => a.getBoundingClientRect().y - b.getBoundingClientRect().y)[0];
                if (!h) return {state: 'none', text: [...document.querySelectorAll('[role=alert],[role=status]')].map(e => e.innerText).join(' ').slice(0, 300)};
                // widen from this job's buttons to its whole row (its preview included), never into another job
                const big = e => [...e.querySelectorAll('img')].some(i => i.getBoundingClientRect().width > 120);
                let row = h;
                for (let k = 0; k < 12; k++) {
                    const p = row.parentElement;
                    if (!p || p.querySelectorAll('button[aria-label="Trash batch"]').length > 1) break;
                    row = p;
                    if (big(row)) break;
                }
                document.querySelectorAll('[data-jr-row]').forEach(e => delete e.dataset.jrRow);
                row.dataset.jrRow = '1';
                const text = row.innerText || '';
                // a full-size preview (not the small thumbnail of the starting picture) means it is finished
                const pic = [...row.querySelectorAll('img')].some(i => /\\/asb\\//.test(i.currentSrc || i.src) && i.naturalWidth > 0 && i.getBoundingClientRect().width > 120);
                const ready = pic || [...row.querySelectorAll('video')].some(v => v.currentSrc || v.src || v.querySelector('source'));
                return {state: /(^|\\s)\\d{1,2}%(\\s|$)/.test(text) ? 'busy' : ready ? 'ready' : 'wait', text: text.slice(0, 300)};
            }""", [video, before])
            if st["state"] == "ready":
                return
            f = fails()
            if len(f) > failed_before:
                raise Problem("Flow said: " + " ".join(f[0].split()[1:])[:250])
            if st["state"] in ("wait", "none") and BAD_WORDS.search(st["text"] or "") and time.time() - t > 15:
                raise Problem("Flow said: " + " ".join(st["text"].split())[:250])
        self.dump("timeout")
        raise Problem(f"Flow did not finish within {limit // 60} minutes.")

    def dump(self, why):
        """Keeps a copy of the Flow page when something unexpected happens, so the cause can be found."""
        try:
            stem = os.path.join(WORK, f"flow-{why}-{time.strftime('%Y%m%d-%H%M%S')}")
            with open(stem + ".html", "w", encoding="utf-8") as f:
                f.write(self.p.content())
            self.p.screenshot(path=stem + ".png", full_page=False)
            info = self.p.evaluate("""() => ({
                buttons: [...new Set([...document.querySelectorAll('button[aria-label]')].map(b => b.getAttribute('aria-label')))].slice(0, 80),
                imgs: [...document.querySelectorAll('img')].map(i => ({src: (i.currentSrc || i.src).slice(0, 120), w: Math.round(i.getBoundingClientRect().width)})).filter(i => i.w > 60).slice(0, 20),
                videos: document.querySelectorAll('video').length})""")
            with open(stem + ".json", "w", encoding="utf-8") as f:
                json.dump(info, f, indent=1)
            log("Saved a copy of the Flow page:", os.path.basename(stem))
        except Exception as e:
            log("Could not save the Flow page:", e)

    def save(self, dest_stem, video):
        p = self.p
        m = p.locator('[data-jr-row] video, [data-jr-row] img').first
        try:
            m.hover(timeout=5000)
        except PWTimeout:
            pass
        nap(0.6, 1)
        btn = p.locator('[data-jr-row] button[aria-label="Download"]').filter(has_text=re.compile(r"^\s*$"))
        if not btn.count():
            btn = p.locator('[data-jr-row] button[aria-label^="Download"]')
        with p.expect_download(timeout=240000) as d:
            btn.first.click()
            nap(1.2, 1.8)
            items = p.locator('[role=menuitem]:visible,[role=menuitemradio]:visible')
            if items.count():  # a size menu: the original size, never an upscale that costs credits
                texts = [items.nth(k).inner_text() for k in range(items.count())]
                ok = [k for k, x in enumerate(texts) if re.search(r"original|720|2k|full", x, re.I) and not re.search(r"upscal|credit|4k|1080", x, re.I)]
                ok = ok or [k for k, x in enumerate(texts) if not re.search(r"upscal|credit", x, re.I)]
                if ok:
                    items.nth(ok[0]).click()
        dl = d.value
        ext = os.path.splitext(dl.suggested_filename)[1] or (".mp4" if video else ".png")
        out = dest_stem + ext
        dl.save_as(out)
        return out

    def make(self, job, files):
        self.alive()
        self.ready()
        self.clear()
        video = job["step"] == "video"
        if video:
            self.video_settings(job["ratio"], int(job.get("seconds") or 8))
        else:
            self.image_settings(job["ratio"])
        tag = f"jr{job['id']}{job['step'][0]}{int(time.time()) % 100000}"
        names = []
        for k, f in enumerate(files):
            n = f"{tag}-{k}{os.path.splitext(f)[1].lower() or '.jpg'}"
            self.upload(f, n)
            names.append(n)
        self.wait_uploads()
        if video:
            self.pick(names[0], 'button:text-is("Start")')
        else:
            for n in names:
                self.pick(n, ADD)
        self.write(job["prompt"])
        nap(1, 2)
        self.generate(video)
        nap(2, 4)
        return self.save(os.path.join(WORK, f"{job['id']}-{job['step']}-result"), video)


def run(job, srv, flow):
    log(f"Job #{job['id']}: {job['step']} ({job.get('ratio')})")
    with open(os.path.join(WORK, f"{job['id']}-{job['step']}-job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=2, ensure_ascii=False)
    files = []
    for k, name in enumerate(job["images"]):
        dest = os.path.join(WORK, f"{job['id']}-{k}-{name}")
        srv.get(name, dest)
        files.append(dest)
    try:
        out = flow.make(job, files)
        try:
            ok, txt = srv.done(job, out)
        except requests.RequestException as e:
            ok, txt = None, str(e)
        if ok:
            log("Sent back to Junry Studio.")
        elif ok is None:  # the server is restarting: keep the file and send it again, never make it twice
            shutil.copy(out, os.path.join(SEND, f"{job['id']}-{job['step']}{os.path.splitext(out)[1] or '.mp4'}"))
            log("Junry Studio is not answering. The file is kept and will be sent again in a minute.")
        else:
            log(f"Junry Studio said: {txt}")
    except Problem as e:
        log("Problem:", e)
        srv.fail(job, str(e))
    except Exception as e:
        log("Error:", traceback.format_exc())
        srv.fail(job, f"The runner hit an error ({type(e).__name__}). Details are in work/runner.log on your PC.")
        try:
            flow.p.screenshot(path=os.path.join(WORK, f"{job['id']}-error.png"))
        except Exception:
            pass


CTX = []
LOCK = []


BORN = os.path.getmtime(__file__)
TRIED = [0.0]


def own_sha():
    with open(__file__, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def update_self(srv):
    """Puts the newest runner from Junry Studio in place. A broken download is never used."""
    try:
        r = srv.s.get(srv.url + "/api/pc/runner.py", timeout=60)
        r.raise_for_status()
        code = r.content.replace(b"\r\n", b"\n")
        compile(code, "runner.py", "exec")
        if hashlib.sha256(code).hexdigest() == own_sha():
            return
        tmp = __file__ + ".new"
        with open(tmp, "wb") as f:
            f.write(code)
        os.replace(tmp, __file__)
        log("Updated the runner from Junry Studio.")
    except Exception as e:  # keep working with this one
        log("Could not update the runner:", e)


def one_runner():
    """Only one runner at a time: a second click on the desktop icon just says it is already on."""
    f = open(os.path.join(WORK, "runner.lock"), "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("The Junry Studio runner is already on. You can close this window.", flush=True)
        time.sleep(4)
        sys.exit(3)
    LOCK.append(f)


def stay_awake():
    """While the runner is on, Windows does not put the PC to sleep (the screen can still turn off), so the 5 AM videos get made."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception as e:
            log("Could not keep the PC awake:", e)


def icons():
    """Once: a desktop icon to turn the runner on, and the same in Startup so it turns on by itself when Windows starts."""
    if os.name != "nt" or CFG.get("icons"):
        return
    import subprocess
    bat = os.path.join(HERE, "2 Start runner.bat")
    ps = ("$s=New-Object -ComObject WScript.Shell;"
          "foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Startup'))){"
          "$l=$s.CreateShortcut((Join-Path $d 'Junry Studio Runner.lnk'));"
          f"$l.TargetPath='{bat}';$l.WorkingDirectory='{HERE}';$l.WindowStyle=7;"
          "$l.IconLocation=\"$env:SystemRoot\\System32\\shell32.dll,137\";"
          "$l.Description='Turns on the Junry Studio runner (Google Flow on this PC)';$l.Save()}")
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True, timeout=60,
                       capture_output=True)
        CFG["icons"] = 1
        save_cfg()
        log("Added the 'Junry Studio Runner' icon to your desktop. It also turns on by itself when Windows starts.")
    except Exception as e:
        log("Could not add the desktop icon:", e)


def free_profile():
    """Ends a Chrome that still holds the runner's own profile after its window closed. Never touches his other Chrome windows."""
    if os.name != "nt":
        return
    import subprocess
    prof = os.path.abspath(PROFILE).replace("'", "''")
    cmd = ("Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | "
           f"Where-Object {{ $_.CommandLine -like '*{prof}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], timeout=30, capture_output=True, creationflags=0x08000000)
    except Exception:
        pass


def open_page(pw):
    """The runner's own Chrome window. If it was closed, a new one opens with the same sign-in."""
    ctx = CTX[0] if CTX else None
    try:
        if ctx:
            return ctx.pages[0] if ctx.pages else ctx.new_page()
    except Exception:
        pass
    if ctx:
        try:
            ctx.close()
        except Exception:
            pass
        CTX.clear()
        log("The runner's Chrome window was closed. Opening it again.")
    opts = dict(headless=False, accept_downloads=True, no_viewport=True,
                args=["--start-maximized", "--disable-blink-features=AutomationControlled"], ignore_default_args=["--enable-automation"])
    ctx, err = None, None
    for k in range(5):  # a closed or crashed Chrome can hold its profile for a few seconds
        try:
            ctx = pw.chromium.launch_persistent_context(PROFILE, channel="chrome", **opts)
            break
        except Exception as e:
            err = e
            if "is not found" in str(e) or "not found at" in str(e):
                break  # Chrome is not installed: use the built-in browser below
            log("Chrome did not open yet, trying again." if k == 0 else "Still waiting for the old Chrome window to close.")
            free_profile()
            time.sleep(6 + 4 * k)
    if ctx is None:
        if not ("is not found" in str(err) or "not found at" in str(err)):
            raise Problem("Chrome would not open again. Close every Chrome window the runner opened, then press Go again.")
        log("Google Chrome was not found, using the built-in browser instead.")
        ctx = pw.chromium.launch_persistent_context(PROFILE, **opts)
    CTX.append(ctx)
    return ctx.pages[0] if ctx.pages else ctx.new_page()


def main():
    one_runner()
    srv = Server()
    log("Junry Studio runner starting. Server:", srv.url)
    stay_awake()
    icons()
    with sync_playwright() as pw:
        flow = Flow(None, lambda: open_page(pw))
        flow.alive()
        flow.ready()
        log("Ready. Waiting for jobs from Junry Studio. Leave this window and Chrome open.")
        quiet = 0
        while True:
            os.makedirs(os.path.join(MUSIC, "sent"), exist_ok=True)
            for name in sorted(os.listdir(MUSIC)):
                if re.search(r"\.(mp3|m4a|wav|aac|ogg)$", name, re.I):
                    try:
                        ok, txt = srv.music(os.path.join(MUSIC, name))
                        log(f"Added music {name}:" if ok else f"Music {name} not added:", txt)
                        os.replace(os.path.join(MUSIC, name), os.path.join(MUSIC, "sent", name))
                    except (requests.RequestException, OSError) as e:
                        log(f"Could not send music {name}:", e)
            for name in sorted(os.listdir(SEND)):
                m = re.match(r"(\d+)-(still|video|photo)\.\w+$", name)
                if m:
                    try:
                        ok, txt = srv.done({"id": int(m.group(1)), "step": m.group(2)}, os.path.join(SEND, name))
                        log(f"Sent {name}:", "done" if ok else txt)
                        os.replace(os.path.join(SEND, name), os.path.join(SEND, "sent", name))
                    except (requests.RequestException, OSError) as e:
                        log(f"Could not send {name}:", e)
            try:
                r = srv.next()
            except requests.RequestException as e:
                log("Cannot reach Junry Studio, trying again in a minute:", e)
                time.sleep(60)
                continue
            job = r.get("job")
            if not job and r.get("runner") and r["runner"] != own_sha() and time.time() - TRIED[0] > 600:
                TRIED[0] = time.time()
                update_self(srv)  # Junry Studio has a newer runner (for example after Google changed Flow): take it and restart
            if not job and os.path.getmtime(__file__) != BORN:  # a newer runner was put in place: restart into it (the start file reopens it)
                log("A newer runner is in place. Restarting into it.")
                sys.exit(5)
            if not job:
                quiet += 1
                if quiet % 90 == 0:
                    log("Still waiting for jobs.")
                time.sleep(r.get("wait", 20) + random.uniform(0, 6))
                continue
            quiet = 0
            run(job, srv, flow)
            nap(8, 15)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped.")
    except SystemExit as e:
        if e.code == 3:  # another runner is already on: stop for good, never loop and try again every few seconds
            sys.exit(3)
        log(str(e))
        sys.exit(1)
