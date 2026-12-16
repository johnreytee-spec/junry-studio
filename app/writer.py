"""Short Bisaya lines for the script box. GPT Astra writes a batch in the style of the owner's own scripts; a built-in list covers the rest, so the button always answers at once."""
import json, logging, random, re, subprocess, tempfile, threading, shutil, os
from datetime import datetime
from . import db, editor

log = logging.getLogger("writer")
LINES = """Maayong adlaw mga boss ug madam! Naa na ang atong guide karon. Good luck nato tanan!
Boss, hunong sa kadiyot! Naa koy hint para nimo karong adlawa.
Ayaw palabya ni boss! Tan-awa ang atong hearing karon.
Mga boss ug madam, andam na ba mo? Kini ang atong guide karon.
Boss, kape sa ta samtang magtan-aw sa atong numero karon.
Naa na gyud ang guide mga boss! Salamat kaayo sa paghulat.
Hoy madam! Ikaw gyud akong gipangita. Naa na ang hint karon.
Relax lang ta boss, lingaw-lingaw lang ni. Naa na ang atong guide.
Kumusta mo diha, boss ug madam? Ania na ang hint nga inyong gihulat.
Boss, i-save na ni nga video para dili nimo malimtan.
Andama na ang ballpen ug papel boss, kay naa na ang guide.
I-share ni sa imong barkada boss, aron kahibalo sab sila.
Basin karon na ang imong adlaw madam. Good luck kanimo!
Gamay ra nga pusta boss, para lingaw lang. Naa na ang guide.
Salamat kaayo sa suporta, boss ug madam! Naa na pud ang bag-ong guide.""".splitlines()
PASKO = """Malipayong Pasko, boss ug madam! Naa na ang atong guide karon.
Boss, basin pang-Noche Buena na ni sa pamilya. Good luck!
Hapit na ang Pasko boss! Kini ang atong hint karon.""".splitlines()
PROMISE = re.compile(r"sigurado|segurado|garanti|guarant|sure ?(win|ball|na)|100|daog na gyud|modaog gyud|makadaog gyud|yaman|dato na", re.I)
busy = threading.Lock()


def good(x):
    return isinstance(x, str) and 6 <= len(x.split()) <= 18 and not re.search(r"\d|https?:|#", x) and not PROMISE.search(x) and not re.search(r"\bsuki", x, re.I)


def line():
    """One new line, at once. Asks Astra for more in the background when the batch runs low."""
    used, pool = db.jget("lines_used"), [x for x in db.jget("lines_new") if good(x)]
    if pool:
        x = pool.pop(0)
        db.put("lines_new", json.dumps(pool))
    else:
        every = LINES + (PASKO * 2 if datetime.now().month == 12 else [])
        x = random.choice([k for k in every if k not in used[-12:]])
    db.put("lines_used", json.dumps((used + [x])[-40:]))
    if len(pool) < 4 and db.flag("gpt_on") and db.get("gpt_ok"):
        threading.Thread(target=refill, daemon=True).start()
    return x


def refill():
    if not busy.acquire(blocking=False):
        return
    d = tempfile.mkdtemp(prefix="write-", dir=db.DATA)
    try:
        mine = list(dict.fromkeys(re.split(r"\s*\b(?:3D|2D|6/\d\d)\s*:", r["script"])[0].strip() for r in db.rows("SELECT script FROM videos WHERE kind='script' AND script!='' ORDER BY id DESC LIMIT 25")))
        mine = [x for x in mine if x and x not in db.jget("lines_used") and not re.search(r"\bsuki", x, re.I)][:12]
        with open(os.path.join(d, "schema.json"), "w") as f:
            json.dump({"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {"type": "string"}}}}, f)
        ask = f"""Write 12 short lines that a friendly man from Cebu says to camera in a lotto hint Reel. He calls the viewers only "Boss" or "Madam": about a third of the lines say Boss, a third say Madam, and a third say both, like "boss ug madam". Never call them suki.
Language: natural everyday Cebuano Bisaya as spoken in Cebu City, never Tagalog. Common English words that Cebuanos really use are fine (boss, guide, hint, good luck, share).
Each line: 8 to 14 words, one or two short sentences, a strong hook in the first three words, warm and funny, easy to say in one breath. Every line must start differently.
{"It is December: about half may mention Pasko, Noche Buena or aginaldo." if datetime.now().month == 12 else ""}
Never include numbers, dates, draw times or hashtags. Never promise or imply a sure win, easy money or getting rich. It is only a hint, for fun.
{"These are lines he wrote himself. Match their energy and slang, but do not copy them: " + json.dumps(mine, ensure_ascii=False) if mine else ""}
Do not repeat these: {json.dumps(db.jget("lines_used")[-25:], ensure_ascii=False)}"""
        out = os.path.join(d, "out.json")
        r = subprocess.run([editor.BIN, "exec", "-", "-m", db.get("gpt_model"), "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "--disable", "shell_tool", "--color", "never",
                            "-C", d, "--output-schema", os.path.join(d, "schema.json"), "-o", out], input=ask, capture_output=True, text=True, timeout=240, env=editor.env())
        if r.returncode:
            return log.warning("writer: %s", r.stderr[-300:])
        used = db.jget("lines_used")
        new = [re.sub(r"\s+", " ", x).strip() for x in json.load(open(out))["lines"] if good(x)]
        db.put("lines_new", json.dumps(list(dict.fromkeys([*db.jget("lines_new"), *(x for x in new if x not in used)]))[:30]))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as e:
        log.warning("writer: %s", type(e).__name__)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        busy.release()
