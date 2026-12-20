"""ElevenLabs Voice Changer: the clip keeps its own words, timing and emotion, and gets a real person's voice.

The timing does not move, so the lips still match. The sound of the place is kept under the new voice."""
import glob, hashlib, logging, os, subprocess, tempfile
import requests
from . import db, lotto
from .common import EngineError

log = logging.getLogger("voice")
BASE = os.environ.get("ELEVEN_BASE", "https://api.elevenlabs.io")
MODEL = "eleven_voice_changer_v2"
# Low stability and some style keep the ups and downs of how he said it, so the new voice never goes flat.
FEEL = '{"stability": 0.3, "similarity_boost": 0.8, "style": 0.45, "use_speaker_boost": true}'
USD_MINUTE = 0.12  # listed price, December 2026; for the spending record only


def call(method, path, key="", **k):
    try:
        r = requests.request(method, BASE + path, headers={"xi-api-key": key or db.get("el_key")}, timeout=180, **k)
    except requests.RequestException:
        raise EngineError("no answer from ElevenLabs")
    if r.ok:
        return r
    try:
        d = r.json().get("detail") or {}
        code, msg = (str(d.get("status") or d.get("code") or ""), str(d.get("message") or "")) if isinstance(d, dict) else ("", str(d))
    except (ValueError, AttributeError):
        code = msg = ""
    low = (code + " " + msg).lower()
    if "quota" in low or "credit" in low or r.status_code == 402:
        raise EngineError("your ElevenLabs plan or credits do not cover this" + (f" ({msg[:160].rstrip('.')})" if msg else ""))
    if "permission" in low:
        raise EngineError("the ElevenLabs key is missing a permission. Edit the key in ElevenLabs and turn on Voices (read), Voice Changer and Speech to Text")
    if r.status_code == 401:
        raise EngineError("ElevenLabs did not accept the key")
    raise EngineError(f"ElevenLabs said: {msg[:140] or r.status_code}")


def voices(key=""):
    """His own voices first. Listing is free."""
    got = [dict(id=v["voice_id"], name=v["name"], mine=v.get("category") in ("cloned", "professional", "generated")) for v in call("GET", "/v1/voices", key).json()["voices"]]
    return sorted(got, key=lambda v: (not v["mine"], v["name"].lower()))


def ready():
    return bool(db.get("el_key") and db.get("el_voice")) and db.flag("el_on")


def hear(path):
    """The words spoken in a Reel, as text."""
    with tempfile.TemporaryDirectory(dir=db.DATA) as d:
        a = os.path.join(d, "a.mp3")
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-t", "90", "-ac", "1", "-b:a", "128k", a], check=True, timeout=120, capture_output=True)
        except subprocess.SubprocessError:
            raise EngineError("that video has no sound, or it could not be read")
        with open(a, "rb") as f:
            t = call("POST", "/v1/speech-to-text", files={"file": ("a.mp3", f, "audio/mpeg")}, data={"model_id": "scribe_v2", "language_code": "fil" if db.get("lang") == "tagalog" else "ceb", "tag_audio_events": "false"}).json()
    return " ".join(str(t.get("text", "")).split())


def copies(raw):
    return glob.glob(glob.escape(os.path.join(db.MEDIA, raw.rsplit(".", 1)[0])) + "-vc*")


def change(raw, paid=lambda usd: None):
    """Returns (clip to use, note). Never raises: if it fails, the clip keeps its first voice and the note says why."""
    src = os.path.join(db.MEDIA, raw)
    if not ready() or not lotto.has_audio(src):
        return raw, ""
    name = next((v["name"] for v in db.jget("el_voices") if v["id"] == db.get("el_voice")), "your voice")
    tag = hashlib.sha1((db.get("el_voice") + MODEL + FEEL).encode()).hexdigest()[:8]
    out = f"{raw.rsplit('.', 1)[0]}-vc{tag}.mp4"  # kept, so making the same clip again costs nothing
    dst = os.path.join(db.MEDIA, out)
    if os.path.exists(dst):
        return out, f"Voice: {name}."
    try:
        dur = lotto.probe(src)[2]
        with tempfile.TemporaryDirectory(dir=db.DATA) as d:
            a, b, tmp = (os.path.join(d, x) for x in ("in.mp3", "out.mp3", "o.mp4"))
            ff = lambda *x: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *x], check=True, timeout=180, capture_output=True)
            ff("-i", src, "-vn", "-ac", "1", "-ar", "44100", "-b:a", "192k", a)
            with open(a, "rb") as f:
                r = call("POST", f"/v1/voice-changer/{db.get('el_voice')}", files={"audio": ("in.mp3", f, "audio/mpeg")}, data={"model_id": MODEL, "remove_background_noise": "true", "voice_settings": FEEL})
            paid(USD_MINUTE * dur / 60)
            with open(b, "wb") as f:
                f.write(r.content)
            # om=n hands back only what is not speech: waves, traffic, the room
            ff("-i", src, "-i", b, "-filter_complex",
               "[0:a]aresample=48000,afftdn=nr=24:nf=-30:tn=1:om=n,volume=7dB[place];[1:a]aresample=48000,apad[voice];[voice][place]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.95[a]",
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.3f}", tmp)
            os.replace(tmp, dst)
        return out, f"Voice: {name}."
    except EngineError as e:
        return raw, f"⚠️ The voice was not changed: {e}."
    except (subprocess.SubprocessError, OSError) as e:
        log.warning("voice: %s %s", type(e).__name__, getattr(e, "stderr", b"")[-300:] if getattr(e, "stderr", None) else e)
        return raw, "⚠️ The voice was not changed: the new sound could not be added."
