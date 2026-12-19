"""Redraws the template thumbnails in app/static/t. Run after changing app/designs.py."""
import os, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import designs
LOOK = dict(sample="red/rays", red="red/rays", luxe="red/rays", jackpot="red/rays", neon="purple/rays", ticket="green/rays", news="blue/rays", comic="red/rays", fiesta="sunset/rays", pasko="pasko/rays",
            royal="blue/rays", glass="purple/rays", ribbon="red/rays", score="green/rays", neonfull="sunset/rays", ticketfull="orange/rays", mega="blue/rays", alert="red/rays", fire="red/rays", money="green/rays", chat="blue/rays", slot="purple/rays", scratch="orange/rays", galaxy="sunset/rays", retro="purple/rays",
            board="green/rays", viral="yellow/rays", firefull="red/rays", moneyfull="red/rays", chatfull="green/rays", bold="red/rays", breaking="blue/rays", notes="yellow/rays", giant="red/rays", whiteboard="blue/rays", sticky="yellow/rays", calendar="red/rays", sms="green/rays", capcut="yellow/rays", lottoballs="blue/rays", darkbox="red/rays", colorbox="purple/rays", blackgold="gold/rays", moneybox="green/rays", whitebox="red/rays", goldballs="gold/rays", tiltbox="yellow/rays", outlinebox="navy/rays")
S = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static")
os.makedirs(os.path.join(S, "t"), exist_ok=True)
face = Image.open(os.path.join(S, "i", "face.webp")).convert("RGBA")
for k, (_, wide, y, _p) in designs.ALL.items():
    designs.render(k, "/tmp/_th.png", "3D  •  DEC 16, 2026  •  9PM DRAW", [{"game": "3D", "nums": [7, 2, 9]}, {"game": "3D", "nums": [2, 6, 0]}], "Guide / Hearing", LOOK[k])
    im = Image.new("RGBA", (1080, 1920), (206, 194, 255))
    n = 400 if wide else 560
    f = face.resize((n, n), Image.LANCZOS)
    im.alpha_composite(f, ((1080 - n) // 2, y + (608 - n) // 2 if wide else 330))
    im.alpha_composite(Image.open("/tmp/_th.png").convert("RGBA"))
    im.convert("RGB").resize((270, 480), Image.LANCZOS).save(os.path.join(S, "t", k + ".webp"), quality=86)
