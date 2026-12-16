"""Writes the starter music in app/static/m. Every note is made here, so nobody else owns any of it. Needs numpy."""
import os, subprocess, wave
import numpy as np
SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static", "m")
rng = np.random.default_rng(7)
hz = lambda n: 440 * 2 ** ((n - 69) / 12)
T = lambda s: np.arange(int(s * SR)) / SR


def lp(x, f, order=2):  # smooth low-pass in the frequency domain
    F = np.fft.rfft(x); k = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(F / np.sqrt(1 + (k / f) ** (2 * order)), len(x))


def hp(x, f): return x - lp(x, f)
def env(t, a, d): return np.minimum(t / a, 1) * np.exp(-np.maximum(t - a, 0) / d)
def saw(f, t, n=14): return sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, n) if f * k < 15000) * .6


def kick(d=.35, f0=150, f1=48, punch=.035):
    t = T(d); ph = 2 * np.pi * (f1 * t + (f0 - f1) * punch * (1 - np.exp(-t / punch)))
    x = np.sin(ph) * env(t, .001, d / 3.2); x[:200] += rng.normal(0, .25, 200) * np.linspace(1, 0, 200)
    return np.tanh(x * 1.7)


def clap():
    t = T(.28); n = hp(lp(rng.normal(0, 1, len(t)), 6500), 900)
    e = sum(np.where(t >= o, np.exp(-(t - o) / .008), 0) for o in (0, .011, .022)) + np.where(t >= .03, np.exp(-(t - .03) / .075), 0)
    return n * e * .75


def snare():
    t = T(.22); return hp(rng.normal(0, 1, len(t)), 1500) * np.exp(-t / .06) * .5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t / .05) * .6


def hat(o=False):
    t = T(.22 if o else .06); return hp(rng.normal(0, 1, len(t)), 7500) * np.exp(-t / (.07 if o else .014)) * .5


def shaker():
    t = T(.09); return hp(rng.normal(0, 1, len(t)), 5200) * np.sin(np.pi * t / .09) ** 2 * .3


def rim():
    t = T(.06); return (np.sin(2 * np.pi * 1720 * t) + .6 * np.sin(2 * np.pi * 820 * t)) * np.exp(-t / .011) * .6


def sub(n, d, drive=1.0, drop=0):
    t = T(d); f = hz(n) * (1 + drop * np.exp(-t / .03)); x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(t / .004, 1) * np.exp(-t / (d * .9)) * np.minimum((d - t) / .02, 1)
    return np.tanh(x * drive) / np.tanh(drive)


def logdrum(n, d=.4):
    t = T(d); f = hz(n) * (1 + .5 * np.exp(-t / .018)); p = 2 * np.pi * np.cumsum(f) / SR
    return np.tanh((np.sin(p) + .35 * np.sin(2 * p) * np.exp(-t / .05)) * 1.6) * env(t, .003, .16)


def bass(n, d): t = T(d); return lp(saw(hz(n), t) + .5 * np.sin(2 * np.pi * hz(n) * t), 420) * np.minimum(t / .004, 1) * np.minimum((d - t) / .02, 1) * np.exp(-t / (d * 1.6))
def pluck(n, d=.35, f=3200): t = T(d); return lp(saw(hz(n), t) + saw(hz(n) * 1.006, t), f) * env(t, .003, d / 3.5) * .6


def cowbell(n, d=.3):
    t = T(d); f = hz(n); x = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 3, 5, 7)) + sum(np.sin(2 * np.pi * f * 1.483 * k * t) / k for k in (1, 3, 5))
    return np.tanh(x * 1.3) * (np.exp(-t / .03) * .5 + np.exp(-t / .11) * .5) * .55


def bell(n, d=1.4): t = T(d); f = hz(n); return np.sin(2 * np.pi * f * t + 1.8 * np.exp(-t / .25) * np.sin(2 * np.pi * f * 3.5 * t)) * env(t, .002, d / 4) * .6
def keys(n, d):
    t = T(d); f = hz(n); trem = 1 + .12 * np.sin(2 * np.pi * 4.6 * t)
    return (np.sin(2 * np.pi * f * t + .9 * np.exp(-t / .35) * np.sin(2 * np.pi * f * t)) + .12 * np.sin(2 * np.pi * f * 7 * t) * np.exp(-t / .04)) * trem * env(t, .006, d / 1.6) * np.minimum((d - t) / .05, 1) * .5
def piano(n, d):
    t = T(d); f = hz(n); return sum(np.sin(2 * np.pi * f * k * (1 + .0004 * k * k) * t) * np.exp(-t * (1.8 + k * .9)) / k ** 1.1 for k in range(1, 9)) * np.minimum(t / .002, 1) * np.minimum((d - t) / .03, 1) * .6
def pad(n, d): t = T(d); return lp(sum(saw(hz(n) * k, t) for k in (.994, 1, 1.006)), 900) * np.minimum(t / .35, 1) * np.minimum((d - t) / .35, 1) * .3


class Song:
    def __init__(self, bpm, bars, swing=0):
        self.st = 60 / bpm / 4; self.n = int(bars * 16 * self.st * SR); self.sw = swing; self.b = {k: np.zeros((self.n, 2)) for k in ("drum", "low", "mel")}
        self.kicks = []

    def at(self, step): return int((step + (self.sw if int(step) % 2 else 0)) * self.st * SR)

    def put(self, bus, step, x, g=1.0, pan=0.0):
        if bus == "drum" and g < 0: self.kicks.append(step); g = -g
        i = np.arange(len(x)) + self.at(step); i %= self.n  # tails wrap round, so the loop has no seam
        np.add.at(self.b[bus], (i, 0), x * g * min(1, 1 - pan)); np.add.at(self.b[bus], (i, 1), x * g * min(1, 1 + pan))

    def save(self, name, duck=.0, room=.18, echo=0, warm=0):
        d = np.ones(self.n)
        for s in self.kicks:
            i = self.at(s); L = int(.2 * SR); e = 1 - duck * (1 - np.linspace(0, 1, L) ** 1.5); ix = (np.arange(L) + i) % self.n; d[ix] = np.minimum(d[ix], e)
        mel = self.b["mel"].copy()
        if echo:
            k = int(echo * self.st * SR); w = mel.copy()
            for r in range(1, 4): mel += np.roll(w, k * r, 0)[:, ::-1 if r % 2 else 1] * .34 ** r
        L = int(.9 * SR); ir = rng.normal(0, 1, (L, 2)) * np.exp(-np.arange(L) / (.22 * SR))[:, None]; ir /= np.sqrt((ir ** 2).sum(0))
        F = lambda x, c: np.fft.irfft(np.fft.rfft(x) * np.fft.rfft(np.pad(ir[:, c], (0, self.n - L))), self.n)
        mel = np.stack([mel[:, c] + room * hp(F(mel[:, c], c), 250) for c in (0, 1)], 1); dr = self.b["drum"]
        dr = np.stack([dr[:, c] + room * .12 * hp(F(dr[:, c], c), 600) for c in (0, 1)], 1)
        low = self.b["low"]; low = low + .5 * np.tanh(hp(low[:, 0], 150) * 3)[:, None]  # overtones, so a phone speaker can play the bass line
        x = dr + (low * .7 + mel * 2.6) * d[:, None]
        x = np.stack([x[:, c] - .68 * lp(x[:, c], 170) for c in (0, 1)], 1)  # mixed for phone speakers: the tune leads, not the sub
        if warm: x = np.stack([lp(x[:, c], warm) for c in (0, 1)], 1)
        x = np.tanh(x / np.percentile(np.abs(x), 99.5) * .95) * .84
        os.makedirs(OUT, exist_ok=True); w = wave.open("/tmp/_b.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes()); w.close()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/_b.wav", "-c:a", "aac", "-b:a", "128k", f"{OUT}/{name}.m4a"], check=True)


def budots():
    s = Song(140, 8); K, C, H = kick(.3, 170, 52), clap(), hat(True); root = [45, 45, 41, 43]
    lead = [69, 0, 69, 72, 0, 69, 0, 67, 69, 0, 72, 74, 0, 72, 69, 0]
    for b in range(8):
        o = b * 16; r = root[b // 2 % 4]
        for q in range(4): s.put("drum", o + q * 4, K, -1.0); s.put("drum", o + q * 4 + 2, H, .5, .2)
        for q in (4, 12): s.put("drum", o + q, C, .6)
        for q in (2, 6, 10, 14): s.put("low", o + q, bass(r - 12 + 12, s.st * 1.8), .85)
        for k, n in enumerate(lead):
            if n: s.put("mel", o + k, pluck(n + (r - 45 if r != 45 else 0) % 12 * 0 + (12 if b % 4 == 3 and k > 7 else 0), .25, 4500), .42, .25 * (-1) ** k)
        for k in range(16): s.put("drum", o + k, hat(), .22 if k % 2 else .12, -.2)
        if b % 4 == 3:
            for k in (13, 14, 15): s.put("drum", o + k, snare(), .45)
    s.save("budots-party", duck=.6, echo=3)


def phonk():
    s = Song(130, 8); K, C = kick(.4, 160, 44), clap(); mel = [(0, 73), (3, 73), (6, 76), (8, 73), (11, 71), (14, 69)], [(0, 73), (3, 73), (6, 78), (8, 76), (11, 73), (14, 71)]
    for b in range(8):
        o = b * 16; r = [37, 37, 33, 35][b // 2 % 4]
        for q in (0, 6, 10): s.put("drum", o + q, K, -1.0); s.put("low", o + q, sub(r, s.st * (5 if q == 0 else 3.6), 4, .6), .75)
        for q in (4, 12): s.put("drum", o + q, C, .75)
        for k in range(0, 16, 2): s.put("drum", o + k, hat(), .4, .15)
        for k in ((13, 13.5, 14, 14.5, 15, 15.5) if b % 2 else (7, 7.5)): s.put("drum", o + k, hat(), .28, -.2)
        for k, n in mel[b % 2]: s.put("mel", o + k, cowbell(n, .32), .5, .12 * (-1) ** k)
        for n in (r + 24, r + 31): s.put("mel", o, pad(n, 16 * s.st), .16)
    s.save("night-phonk", duck=.5, echo=3, room=.22)


def afro():
    s = Song(112, 8, .08); K, R, Sh = kick(.3, 130, 50), rim(), shaker(); ch = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 66 - 2)]
    for b in range(8):
        o = b * 16; c = ch[b % 4]; r = c[0] - 12 if c[0] > 50 else c[0] - 0
        for q in (0, 4, 8, 12): s.put("drum", o + q, K, -.8)
        for q in (3, 6, 11, 14): s.put("drum", o + q, R, .4, .3)
        for k in range(16): s.put("drum", o + k, Sh, .8 if k % 4 == 2 else .45, -.25)
        for k, n in ((0, 0), (3, 0), (6, 7), (8, 0), (11, 12), (14, 7)): s.put("low", o + k, logdrum(r - 12 + n if r > 45 else r + n - 0, .42), .7)
        for n in c: s.put("mel", o, keys(n, 7 * s.st), .34, (n % 3 - 1) * .3); s.put("mel", o + 10, keys(n, 5 * s.st), .24, (n % 3 - 1) * -.3)
        for k, n in (((2, 76), (5, 74), (8, 72), (12, 69)), ((4, 72), (7, 74), (10, 76)))[b % 2]: s.put("mel", o + k, bell(n, .9), .2, .2)
    s.save("sunset-afro", duck=.35, echo=3)


def lofi():
    s = Song(84, 8, .16); K, S, H = kick(.32, 110, 50), lp(snare(), 3800), lp(hat(), 9000); ch = [(53, 57, 60, 64), (52, 55, 59, 62), (50, 53, 57, 60), (48, 52, 55, 59)]
    for b in range(8):
        o = b * 16; c = ch[b % 4]
        for q in (0, 7, 10): s.put("drum", o + q, K, -.85)
        for q in (4, 12): s.put("drum", o + q, S, .7)
        for k in range(0, 16, 2): s.put("drum", o + k, H, .3, .15)
        for k, n in enumerate(c): s.put("mel", o + k * .12, keys(n + 12, 9 * s.st), .42, (k - 1.5) * .22); s.put("mel", o + 10 + k * .1, keys(n + 12, 5 * s.st), .26, (1.5 - k) * .22)
        for k, d in ((0, 5), (7, 3), (10, 5)): s.put("low", o + k, sub(c[0] - 12, d * s.st, 1.3), .62)
        for k, n in (((6, 84), (9, 81), (13, 79)), ((2, 76), (5, 79), (14, 81)))[b % 2]: s.put("mel", o + k, bell(n, .8), .15, -.25)
    s.save("gold-lofi", duck=.3, warm=8500, room=.14)


def trap():
    s = Song(140, 8); K, C = kick(.36, 150, 46), clap(); ml = [(0, 76), (3, 79), (6, 83), (8, 81), (12, 79), (14, 78)], [(0, 76), (3, 79), (6, 83), (10, 84), (12, 83), (14, 79)]
    for b in range(8):
        o = b * 16; r = [40, 36, 45 - 12, 35][b // 2 % 4]
        for k, d in ((0, 6), (7, 3), (10, 5)): s.put("drum", o + k, K, -.95); s.put("low", o + k, sub(r, d * s.st, 2.4, .4), .8)
        s.put("drum", o + 8, C, .85)
        for k in range(0, 16, 2): s.put("drum", o + k, hat(), .42, .1)
        for k in ((5, 5.33, 5.66) if b % 2 == 0 else (12, 12.5, 13, 13.5, 14, 14.33, 14.66, 15, 15.33, 15.66)): s.put("drum", o + k, hat(), .3, -.25)
        for k, n in ml[b % 2]: s.put("mel", o + k, bell(n, 1.1), .42, .2 * (-1) ** (k // 2)); s.put("mel", o + k, bell(n - 12, .8), .16)
        for n in (r + 24, r + 27 + (1 if r in (36, 35) else 0), r + 31): s.put("mel", o, pad(n, 16 * s.st), .18)
    s.save("luxury-trap", duck=.4, echo=3, room=.26)


def house():
    s = Song(124, 8); K, C, H = kick(.32, 160, 50), clap(), hat(True); ch = [(57, 60, 64, 67), (53, 57, 60, 64), (60, 64, 67, 71), (55, 59, 62, 67)]
    for b in range(8):
        o = b * 16; c = ch[b % 4]; r = c[0] - 24 if c[0] > 52 else c[0] - 12
        for q in range(4): s.put("drum", o + q * 4, K, -1.0); s.put("drum", o + q * 4 + 2, H, .55, .15)
        for q in (4, 12): s.put("drum", o + q, C, .6)
        for k in range(16): s.put("drum", o + k, shaker(), .4, -.2)
        for k in (0, 3, 6, 10, 13):
            for n in c: s.put("mel", o + k, piano(n + 12 if n < 62 else n, 2.6 * s.st), .36, (n % 4 - 1.5) * .18)
        for k in (2, 6, 10, 11, 14): s.put("low", o + k, bass(r + 12 - (12 if r > 40 else 0), s.st * 1.6), .9)
        for n in c[:3]: s.put("mel", o, pad(n, 16 * s.st), .12)
    s.save("good-vibes-house", duck=.55, room=.16)


for f in (budots, phonk, afro, lofi, trap, house): f()
