"""Short Tagalog or Bisaya lines for the script box. GPT Astra writes a batch in the style of the owner's own scripts; a built-in list covers the rest, so the button always answers at once."""
import json, logging, random, re, subprocess, tempfile, threading, shutil, os
from datetime import datetime
from . import db, editor, looks, script

log = logging.getLogger("writer")
LINES = """Guide hearing karon boss! Molusotay ni, banati!
Banati boss, bagdokan ta karon!
Ayaw pa awahi boss, birada dayon!
Boss ug madam, naa na ang guide! Banati na!
Guide hearing karon madam! Ayaw pa awahi!
Unta molusot ni boss! Banati dayon!
Boss, kini na ang guide! Ayaw palabya!
Oras na sa hearing boss! Andam na ba ka?
Madam, naa na imong guide! Birada dayon!
Hoy boss, tan-awa ni! Guide hearing karon!
Kalma lang boss, naa na ang hearing!
Birada na boss ug madam! Unta molusot ta!""".splitlines()
PASKO = """Pinaskuhan na boss! Guide hearing karon, banati!
Pang-Noche Buena boss! Banati na, unta molusot!
Pinaskuhan para ni boss ug madam! Birada na!""".splitlines()
# How it really sounds, taken from the sample Reels he chose. He can add to these on the Autopilot page.
TALK = """Guide hearing, molusotay ni! Banati boss, bagdokan ta!
Pinaskuhan ni boss!
Ayaw pa awahi boss, birada dayon!
Boss, pang-Noche Buena karong Pasko para sa inyong pamilya."""
LINES_TL = """Hoy boss, saglit lang! Huwag mo munang i-scroll. Eto na ang hearing natin ngayon, kaya ilista mo na agad!
Boss at madam, kanina pa ako naghihintay sa inyo! Eto na ang guide natin ngayon. Sana lumusot, good luck!
Madam, kumusta ang araw mo? May dala akong guide para sa'yo. Kuha ka na ng papel at ballpen, bilis!
Boss, alam kong ito ang hinahanap mo! Nandito na ang hearing ngayon. I-save mo na 'to bago mo makalimutan.
Chill lang tayo boss, pampasaya lang 'to! Eto na ang guide ngayong araw. I-share mo na rin sa barkada.
Handa na ba kayo, boss at madam? Eto na ang pinakahihintay ninyong hearing. Ilista na agad bago pa makalimutan!
Hoy madam, tumigil ka muna sandali! Para sa'yo talaga ang guide na 'to. Sana lumusot tayo ngayon, good luck!
Boss, kape muna tayo habang tinitingnan ang hearing ngayon! Simple lang 'to, ilista mo lang. Good luck sa atin!
Maraming salamat sa suporta, boss at madam! May bago na naman tayong guide ngayon. Sana lumusot, good luck sa lahat!
Boss, huwag mong palampasin ang guide natin ngayon! Pampasaya lang, huwag sosobra sa taya. Good luck sa ating lahat!""".splitlines()
PASKO_TL = """Boss, pahabol sa Noche Buena! Eto na ang guide natin ngayon. Sana lumusot para may panghanda ang pamilya!
Maagang pamasko para sa inyo, boss at madam! Eto na ang hearing natin ngayon. Ilista na agad, good luck!
Merry Christmas madam! May regalo akong guide para sa'yo. Huwag mong palampasin, at sana lumusot tayo ngayong Pasko!""".splitlines()
TALK_TL = "\n".join(LINES_TL[:4] + PASKO_TL[:1])
PROMISE = re.compile(r"sigurado|segurado|garanti|guarant|sure ?(win|ball|na)|100|daog na gyud|modaog gyud|makadaog gyud|yaman|dato na|panalo (ka|na|tayo)", re.I)
busy = threading.Lock()


def good(x):
    return isinstance(x, str) and not re.search(r"\d|https?:|#", x) and not PROMISE.search(x) and not re.search(r"\bsuki", x, re.I)


def fills(x):
    """True when saying this, with the pointing line, takes the whole clip."""
    cap = int(db.get("duration"))
    return script.seconds(script.spoken(x + " 3D: 123. 2D: 4, 5.", db.get("lang"), db.get("num_style"), db.flag("point")), cap) == cap


def join(short):
    """Street Bisaya works in short shouts, so a full clip is a few of them in a row."""
    for _ in range(300):
        x, k = "", random.sample(short, len(short))
        for s in k:
            x = f"{x} {s}".strip()
            if fills(x):
                return x
    return random.choice(short)


def line():
    """One new line, at once. Asks Astra for more in the background when the batch runs low."""
    tl, box = db.get("lang") == "tagalog", looks.key("lines_new")
    used, pool = db.jget("lines_used"), [x for x in db.jget(box) if good(x) and fills(x)]
    if pool:
        x = pool.pop(0)
        db.put(box, json.dumps(pool))
    else:
        every = (LINES_TL if tl else LINES) + ((PASKO_TL if tl else PASKO) * 2 if datetime.now().month == 12 else [])
        fresh = [k for k in every if k not in used[-10:]]
        x = random.choice([k for k in fresh if fills(k)] or fresh) if tl else join(sorted(set(every)))
    db.put("lines_used", json.dumps((used + [x])[-40:]))
    if len(pool) < 4 and db.flag("gpt_on") and db.get("gpt_ok"):
        threading.Thread(target=refill, daemon=True).start()
    return x


def refill():
    if not busy.acquire(blocking=False):
        return
    d = tempfile.mkdtemp(prefix="write-", dir=db.DATA)
    tl, box = db.get("lang") == "tagalog", looks.key("lines_new")
    try:
        mine = list(dict.fromkeys(re.split(r"\s*\b(?:3D|2D|6/\d\d)\s*:", r["script"])[0].strip() for r in db.rows("SELECT script FROM videos WHERE kind='script' AND script!='' AND lang=? ORDER BY id DESC LIMIT 25", 'tagalog' if tl else 'bisaya')))
        mine = [x for x in mine if x and x not in db.jget("lines_used") and not re.search(r"\bsuki", x, re.I)][:12]
        with open(os.path.join(d, "schema.json"), "w") as f:
            json.dump({"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {"lines": {"type": "array", "items": {"type": "string"}}}}, f)
        talk = looks.lines("talk")[-60:]
        who = ("You write what a Filipino lotto-hint vlogger shouts to his viewers in a 10 second Reel. This is everyday spoken Tagalog from Manila streets and Facebook Reels, with the English words Filipinos really mix in. Not textbook Filipino and not translated English." if tl else
               "You write what a Cebuano lotto-hint vlogger shouts to his viewers in a 10 second Reel. He was born in Cebu City. This is street Bisaya, not textbook Bisaya and not translated English.")
        words = "eto na, tingnan mo, huwag mong palampasin, hearing, guide, ngayon, agad, saglit lang, good luck sa atin, sana lumusot" if tl else "banati, birada, bagdokan, molusot, ayaw pa awahi, ayaw palabya, hearing, guide, dayon, karon, naa na, tan-awa, andam na, unta"
        ask = f"""{who}

This is exactly how it must sound. Study the rhythm, the slang and the word order:
{json.dumps(talk, ensure_ascii=False)}
{"He typed these himself, so trust them most: " + json.dumps(mine, ensure_ascii=False) if mine else ""}

Write 20 new scripts, then be strict: read each one as a native speaker. Drop every one that sounds translated, formal, poetic, like a joke that needs explaining, or {"Bisaya" if tl else "Tagalog"}. Return only the best 10.
Rules:
- Exactly 17 to 20 words each, so he talks for the whole 10 seconds. Count them. Three or four short sentences: a hook that stops the scroll, then the hearing or guide is here, then a quick closing such as good luck or save this.
- Short punchy sentences, spoken, not written. No long explanations.
- Build from words that appear in the examples, or words just as common: {words}. When you are not sure a word is natural, use one from the examples instead.
- Call the viewers only Boss or Madam, or both as "{"boss at madam" if tl else "boss ug madam"}". Never suki.
- Every script starts differently.{" About a third may mention Pasko, pamasko or Noche Buena." if datetime.now().month == 12 else ""}
- No numbers, dates, draw times or hashtags. Never promise a sure win.
Do not repeat these: {json.dumps(db.jget("lines_used")[-25:], ensure_ascii=False)}"""
        out = os.path.join(d, "out.json")
        r = subprocess.run([editor.BIN, "exec", "-", "-m", db.get("gpt_model"), "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "--disable", "shell_tool", "--color", "never",
                            "-C", d, "--output-schema", os.path.join(d, "schema.json"), "-o", out], input=ask, capture_output=True, text=True, timeout=240, env=editor.env())
        if r.returncode:
            return log.warning("writer: %s", r.stderr[-300:])
        used = db.jget("lines_used")
        new = [re.sub(r"\s+", " ", x).strip() for x in json.load(open(out))["lines"] if good(x) and fills(re.sub(r"\s+", " ", x))]
        db.put(box, json.dumps(list(dict.fromkeys([*db.jget(box), *(x for x in new if x not in used)]))[:30]))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as e:
        log.warning("writer: %s", type(e).__name__)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        busy.release()
