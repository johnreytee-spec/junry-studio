"""Short Tagalog or Bisaya lines for the script box. GPT Astra writes a batch in the style of the owner's own scripts; a built-in list covers the rest, so the button always answers at once."""
import json, logging, random, re, subprocess, tempfile, threading, shutil, os
from datetime import datetime
from . import db, editor, looks, script

log = logging.getLogger("writer")
LINES = """Mga boss, nangaon na mo? Ako wala pa, pero naa na ang guide hearing karong adlawa. Good luck!
Madam, ayaw sa pakit-a sa imong bana ha? Naa na ang guide karon. Basin mao na ni, no? Good luck!
Boss, kung molusot ni, ilibre ko og kape ha? Joke ra! Naa na ang guide karon. Good luck!
Mga boss, kumusta mo? Ako napud ni, inyong amigo sa hearing. Naa na ang guide karon. Good luck!
Boss, ayaw sa i-scroll! Naa na ang guide hearing karong adlawa. Basin mao na ni, no? Good luck!
Boss, kalingawan ra ni ha? Pampalingaw lang ni, ayaw seryosoha kaayo! Naa na ang guide karon. Good luck!
Mga boss, basin mao na gyud ni, no? Ganina pa ko naghulat ani! Naa na ang guide karon. Good luck!
Boss, kumusta ang adlaw? Basin karon na gyud ni! Naa na ang guide karon, sige na. Good luck!
Boss, molusotay ni, ha? Basin karon na gyud ni. Tan-awa lang una, ayaw sa i-scroll. Good luck nato!""".splitlines()
PASKO = """Mga boss, pinaskuhan ni nako sa imoha! Naa na ang guide karong Pasko. Maayong Pasko ninyong tanan!
Mga boss, wala koy regalo, pero naa koy guide karong Pasko! Ayaw kalimti i-save, ha? Good luck!
Mga boss, Pasko na baya! Nakapalit na mo og regalo? Naa na ang guide karon. Good luck!""".splitlines()
# How it really sounds: what is said in the sample Reels he chose. He can add to these on the Autopilot page.
TALK = """Mga boss, basin mao na ni, mga boss, no? Naa na ang guide karon, mga boss. Ania ra sa ubos, tan-awa lang.
Libre ra ni mga boss, wala ni bayad mga boss. Ayaw mo og pailad anang nangayo og VIP kay dili na kami, no?
Naa tay bag-o karon lang gyud nga gi-release, mga boss. Naa diha, ato nang gibutang diha.
Basin kusog kaayo mohatag kay Pasko baya ron. Good luck, mga boss!
Boss, guide hearing karong adlawa! Molusotay ni, ha?
Mga boss, pinaskuhan ni nako sa imoha! Kana boss, boom!
Ayaw pa awahi boss, birada dayon!"""
LINES_TL = """Boss, gising ka pa? Ako rin, kaya eto na ang hearing natin. Ilista mo na bago ka antukin ulit!
Madam, pakitago muna kay mister 'to ha? Eto na ang guide natin ngayon. Sana lumusot, good luck sa atin!
Boss, alam kong gutom ka na, pero silipin mo muna 'to. Eto na ang hearing ngayon. Tapos kain na tayo!
Kumusta boss? Ako ulit 'to, ang kakwentuhan ninyo sa hearing. Eto na ang guide natin ngayon, ilista na!
Boss, huwag mo nang tanungin kung saan galing 'to. Basta eto na ang hearing ngayon. Pampasaya lang, good luck!
Madam, sabi ng nanay ko mag-ipon daw ako. Kaya eto, nag-ipon ako ng guide para sa inyo. Good luck!
Boss, may kape ka na ba? Upo ka muna, kwentuhan tayo. Eto na ang hearing natin ngayon. Good luck sa atin!
Hoy boss, saglit lang! Huwag mo munang i-scroll. Eto na ang guide ngayon, ilista mo na bago ka makalimot!
Boss, kapag lumusot 'to, ikaw na sa kape ha? Joke lang! Eto na ang hearing natin ngayon. Good luck!
Madam, pasensya na at late ako, ang traffic kanina. Pero eto na ang guide natin ngayon. Good luck sa atin!
Boss, pampasaya lang 'to ha? Kape muna tayo bago ang lahat! Eto na ang hearing natin ngayon. Good luck!
Boss, salamat sa pagbalik! Para kayong ex ko, laging bumabalik. Eto na ang hearing ngayon, good luck!""".splitlines()
PASKO_TL = """Boss, habang hinihintay ang Noche Buena, eto muna ang guide natin. Sana lumusot para may hamon sa mesa!
Madam, ninang ka ba? Ihanda na ang pamasko! Pero eto muna ang hearing natin ngayon. Good luck sa atin!
Merry Christmas boss! Wala akong regalo, pero eto ang guide natin ngayon. Ilista na agad, good luck sa atin!""".splitlines()
TALK_TL = "\n".join(LINES_TL[:4] + PASKO_TL[:1])
STYLE = "chat-3"  # when the built-in style changes, lines Astra wrote in the old style are dropped once
PROMISE = re.compile(r"sigurado|segurado|garanti|guarant|sure ?(win|ball|na)|100|daog na gyud|modaog gyud|makadaog gyud|yaman|dato na|panalo (ka|na|tayo)", re.I)
busy = threading.Lock()


def good(x):
    return isinstance(x, str) and not re.search(r"\d|https?:|#", x) and not PROMISE.search(x) and not looks.RISKY.search(x) and not re.search(r"\bsuki", x, re.I)


def fills(x):
    """True when saying this, with the pointing line, takes the whole clip."""
    cap = int(db.get("duration"))
    return script.seconds(script.spoken(x + " 3D: 123. 2D: 4, 5.", db.get("lang"), db.get("num_style"), db.flag("point")), cap) == cap


def line():
    """One new line, at once. Asks Astra for more in the background when the batch runs low."""
    tl, box = db.get("lang") == "tagalog", looks.key("lines_new")
    if db.get("writer_style") != STYLE:
        db.put("lines_new", "[]"), db.put("lines_new_tl", "[]"), db.put("writer_style", STYLE)
    used, pool = db.jget("lines_used"), [looks.once(x) for x in db.jget(box)]
    pool = [x for x in pool if good(x) and fills(x)]
    if pool:
        x = pool.pop(0)
        db.put(box, json.dumps(pool))
    else:
        every = [looks.once(k) for k in (LINES_TL if tl else LINES) + ((PASKO_TL if tl else PASKO) * 2 if datetime.now().month == 12 else [])]
        fresh = [k for k in every if k not in used[-6:]] or every
        x = random.choice([k for k in fresh if fills(k)] or fresh)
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
        words = "eto na, tingnan mo, huwag mong palampasin, hearing, guide, ngayon, agad, saglit lang, good luck sa atin, sana lumusot" if tl else "mga boss, basin mao na ni, ania ra sa ubos, tan-awa lang, molusot, guide hearing karong adlawa, naa tay bag-o, no?, ha?, good luck mga boss"
        ask = f"""{who}

This is exactly how it must sound. Study the rhythm, the slang and the word order:
{json.dumps(talk, ensure_ascii=False)}
{"He typed these himself, so trust them most: " + json.dumps(mine, ensure_ascii=False) if mine else ""}

Write 20 new scripts, then be strict: read each one as a native speaker. Drop every one that sounds translated, formal, poetic, like an ad, like a joke that needs explaining, or {"Bisaya" if tl else "Tagalog"}. Return only the best 10.
Rules:
- Exactly 17 to 20 words each, so he talks for the whole 10 seconds. Count them. Three or four short sentences: a hook that stops the scroll, then the hearing or guide is here, then a quick closing such as good luck or save this.
- Conversational: he is chatting with a friend, not announcing. Ask them something, react, share a small everyday moment, then give the guide.
- About one in three is lightly funny: an everyday joke Filipinos laugh at in Reels (kape, ulam, sweldo, traffic, antok, nanay, mister or misis, ex, "joke lang"). Warm and quick, never mean, never about losing money, never a promise to win. The rest are friendly and warm.
- Short punchy sentences, spoken, not written. No long explanations.
- Build from words that appear in the examples, or words just as common: {words}. When you are not sure a word is natural, use one from the examples instead.
- Say "boss" or "madam" exactly once in the whole script, one word, never both and never twice (no "mga boss" again at the end). Never suki.
- Every script starts differently.{" About a third may mention Pasko, pamasko or Noche Buena." if datetime.now().month == 12 else ""}
- No numbers, dates, draw times or hashtags. Never promise a sure win.
- Never say it is free or costs nothing, and never say it will come out, hit or give big ("libre", "wala bayad", "mogawas", "mohatag", "swerte", "panalo"). Never invite them to join in, bet or play ("sabay", "mosabay", "taya", "itaya", "pusta", "sugal"). Keep it family-safe: no flirting, no double meanings, nothing about bodies or drinking. Google's video tool refuses those lines.
Do not repeat these: {json.dumps(db.jget("lines_used")[-25:], ensure_ascii=False)}"""
        out = os.path.join(d, "out.json")
        r = subprocess.run([editor.BIN, "exec", "-", "-m", db.get("gpt_model"), "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "--disable", "shell_tool", "--color", "never",
                            "-C", d, "--output-schema", os.path.join(d, "schema.json"), "-o", out], input=ask, capture_output=True, text=True, timeout=240, env=editor.env())
        if r.returncode:
            return log.warning("writer: %s", r.stderr[-300:])
        used = db.jget("lines_used")
        new = [looks.once(re.sub(r"\s+", " ", x).strip()) for x in json.load(open(out))["lines"]]
        new = [x for x in new if good(x) and fills(x)]
        db.put(box, json.dumps(list(dict.fromkeys([*db.jget(box), *(x for x in new if x not in used)]))[:30]))
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as e:
        log.warning("writer: %s", type(e).__name__)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        busy.release()
