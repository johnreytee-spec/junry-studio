"""Draws the realistic lotto balls on the Home page into app/static/b. Needs numpy."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static")
OUT, N, SS = os.path.join(R, "b"), 140, 3
FRAMES = 20  # half a turn. The back has the same print, so it loops
BALLS = {"3D": "#d90f1c", "2D": "#0b4fd0", "6-42": "#078a3c", "6-45": "#f47a06", "6-49": "#6f22ab", "6-55": "#dd1672", "6-58": "#0a8496"}
n = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
step = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))


def print_(text, col):
    """The flat print before it goes round the ball: color, white disc, thin ring, number."""
    S = 1200
    im = Image.new("RGB", (S, S), col); d = ImageDraw.Draw(im); c = S / 2
    d.ellipse([c - 448] * 2 + [c + 448] * 2, fill="#fbfaf5")
    d.ellipse([c - 414] * 2 + [c + 414] * 2, outline=col, width=13)
    t = text.replace("-", "/"); size = 500 if len(t) < 3 else 318
    f = ImageFont.truetype(os.path.join(R, "Montserrat.ttf"), size)
    try: f.set_variation_by_axes([850])
    except OSError: pass
    d.text((c, c + 4), t, font=f, fill="#16131a", anchor="mm")
    return np.asarray(im, float) / 255


def ball(name, col, k, tex, turn=0.0):
    M = N * SS
    g = (np.arange(M) + .5) / M * 2 - 1
    x, y = np.meshgrid(g, -g); x, y = x / .985, y / .985; r2 = x * x + y * y; inside = r2 < 1
    z = np.sqrt(np.clip(1 - r2, 0, 1)); P = np.stack([x, y, z], -1)
    # turn each ball a little differently, as they come to rest
    ay, ax, az = (.09 * np.sin(k * 2.1 + .4), .07 * np.cos(k * 1.7), np.radians(-7 + (k * 37 % 15)))
    Rx = np.array([[1, 0, 0], [0, np.cos(ax), -np.sin(ax)], [0, np.sin(ax), np.cos(ax)]])
    Ry = np.array([[np.cos(ay), 0, np.sin(ay)], [0, 1, 0], [-np.sin(ay), 0, np.cos(ay)]])
    Rz = np.array([[np.cos(az), -np.sin(az), 0], [np.sin(az), np.cos(az), 0], [0, 0, 1]])
    c, s = np.cos(turn), np.sin(turn)  # roll up and over, while the light stays where it is
    Q = P @ np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    Q = np.where(Q[..., 2:] < 0, Q * np.array([1, -1, -1]), Q) @ (Ry @ Rx @ Rz)
    a = np.arccos(np.clip(Q[..., 2], -1, 1)); s = np.maximum(np.sqrt(Q[..., 0] ** 2 + Q[..., 1] ** 2), 1e-6)
    S = len(tex); q = S / 2 / 1.15
    u = np.clip(S / 2 + Q[..., 0] / s * a * q, 0, S - 1).astype(int); v = np.clip(S / 2 - Q[..., 1] / s * a * q, 0, S - 1).astype(int)
    alb = tex[v, u] ** 2.2
    L, F = n(np.array([-.45, .8, .62])), n(np.array([.8, .1, .5]))
    key, fill = np.clip((P @ L + .25) / 1.25, 0, 1) ** 1.25, np.clip(P @ F, 0, 1)
    sky, floor = np.clip(P[..., 1] * .5 + .5, 0, 1), np.clip(-P[..., 1], 0, 1) ** 2
    occ = 1 - .55 * step(-P[..., 1], .45, 1)  # darker where it meets the table
    dif = (1.05 * key + .16 * fill + .2 * sky + .05)[..., None] * occ[..., None]
    out = alb * dif + (floor * .05)[..., None] * np.array([.75, .6, 1.])
    out += alb * (step(np.sqrt(r2), .7, 1) * .1)[..., None]  # a little light through the plastic edge
    V = np.array([0, 0, 1.]); H = 2 * P[..., 2:3] * P - V  # mirror direction
    fres = .04 + .6 * (1 - z) ** 4.2
    hx, hy, hz = H[..., 0], H[..., 1], H[..., 2]
    # a studio softbox with a window bar, a strip light on the right, and the dim room
    px, py = hx / np.maximum(hy, .05), hz / np.maximum(hy, .05)
    box = step(px, -1.0, -.92) * (1 - step(px, .1, .18)) * step(py, -.42, -.34) * (1 - step(py, .3, .4)) * (hy > .05)
    box *= 1 - .75 * (np.abs(px + .42) < .03)
    ang = np.arctan2(y, x); strip = step(np.sqrt(r2), .885, .915) * (1 - step(np.sqrt(r2), .945, .965)) * step(ang, -.75, -.35) * (1 - step(ang, .15, .6))
    room = .06 + .4 * step(hy, -.15, .6) + .08 * step(-hy, .3, .9)
    out += (box * (.62 + 1.2 * fres) + strip * .42 + room * fres)[..., None]
    hv = n(L + V); out += (np.clip(P @ hv, 0, 1) ** 900 * .9)[..., None]
    grain = np.random.default_rng(k).normal(0, 1, (N, N)); grain = np.kron(grain, np.ones((SS, SS)))
    out *= (1 + grain * .006)[..., None]
    out = np.clip(out, 0, None); out = np.where(out > .8, .8 + .2 * np.tanh((out - .8) / .35), out)  # soft highlights
    rgba = np.dstack([np.clip(out, 0, 1) ** (1 / 2.2) * inside[..., None], inside.astype(float)]).reshape(N, SS, N, SS, 4).mean((1, 3))
    rgba[..., :3] /= np.maximum(rgba[..., 3:], 1e-6)
    return (np.clip(rgba, 0, 1) * 255 + .5).astype("uint8")


os.makedirs(OUT, exist_ok=True)
for k, (name, col) in enumerate(BALLS.items()):
    tex = print_(name, col)
    strip = np.concatenate([ball(name, col, k, tex, np.pi * f / FRAMES) for f in range(FRAMES)], 1)
    Image.fromarray(strip).save(os.path.join(OUT, name + ".webp"), quality=80, method=6)
