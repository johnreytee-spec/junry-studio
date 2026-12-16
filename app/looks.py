"""Random outfit, jewelry and real Cebu place for each still. Editable in Settings, one per line."""
import json, random, re
from . import db

OUTFITS = """plain black hoodie
black silk shirt, open at the collar
cream linen set
dark tailored suit, no tie"""
BEACHWEAR = """open white linen shirt over a white tank top, beige board shorts
tropical print short-sleeve shirt, unbuttoned at the top, navy board shorts
loose light-blue linen shirt with rolled sleeves, white drawstring shorts
plain white sando, patterned board shorts, small towel over one shoulder
soft cream resort shirt, olive swim shorts, bare feet or slippers"""
STREETWEAR = """plain white t-shirt and light denim jeans
fitted black t-shirt and khaki shorts
olive polo shirt and dark jeans
light gray t-shirt under an open checkered shirt
navy t-shirt and a plain cap worn high so the whole face is clear"""
JEWELRY = """one thin gold chain
one gold watch
one simple gold ring"""
PLACES = """Radio booth, Cebu City | dark padded studio, broadcast microphone on an arm, mixer and monitors, warm lamps | wearing headphones, leaning in to the microphone
Inside his parked car, Cebu IT Park, Lahug, Cebu City | driver seat, leather interior, office towers and evening lights through the window | one hand on the steering wheel
Crimson Resort and Spa Mactan, Lapu-Lapu City, Cebu | tiered infinity pool stepping down toward the sea, palms | sitting on a poolside lounger
Hotel room balcony, Mactan, Lapu-Lapu City, Cebu | balcony rail, blue sea and outrigger boats below, morning light | leaning back against the rail
Dusit Thani Mactan Cebu Resort, Punta Engano, Cebu | very long infinity pool overlooking the ocean at sunset | standing by the pool edge
Tops Lookout, Busay, Cebu City | round stone-walled viewpoint, Cebu City lights and sea far below at dusk | standing at the stone wall
Temple of Leah, Busay, Cebu City | grand Roman-style temple, tall columns, stone stairs | sitting on the steps
Kota Beach, Santa Fe, Bantayan Island, Cebu | white sandbar, shallow clear water, coconut palms | walking slowly on the sand
Basdaku White Beach, Moalboal, Cebu | long white-sand beach, turquoise water, outrigger boats | sitting under a palm tree
Outrigger boat off Malapascua Island, Cebu | wooden bangka, bamboo outriggers, blue water, island behind | sitting at the bow
Coffee shop, Cebu IT Park, Cebu City | warm wood interior, big window, espresso bar behind | sitting at a table with a coffee
Outdoor barbecue eatery, Cebu City at night | smoky grills, strings of bulbs, wooden tables | sitting at a wooden table
Rooftop in Cebu City at night | city skyline, string lights, dark blue sky | sitting on a lounge chair
Neighborhood sari-sari store, Cebu | colorful hanging snack packs, wooden counter, bright daylight | leaning on the counter
Construction site, Cebu City | concrete beams, scaffolding, workers in the far background | standing on site, gesturing with one hand | yellow hard hat, orange reflective vest over a white t-shirt
Fish port, Pasil, Cebu City | early morning, boats, tubs of fresh fish, wet concrete | standing beside the fish tubs | plain t-shirt, rubber boots, towel on the shoulder
Public market, Carbon, Cebu City | vegetable stalls, baskets, busy aisle | standing behind a vegetable stall | t-shirt and vendor apron
Motorcycle repair shop, Mandaue City, Cebu | tools on the wall, a motorcycle on a stand | sitting on a low stool with a wrench | gray mechanic coveralls with light grease stains
Jeepney, Cebu City | driver seat, colorful dashboard, street through the windshield | parked, turned toward the passenger seat | polo shirt and a face towel around the neck
Restaurant kitchen, Cebu City | steel counters, pans, warm light and steam | standing at the counter | white chef jacket
Rice field, southern Cebu | green rice paddies, hills behind, morning sun | standing at the edge of the field | long-sleeved work shirt and a straw hat pushed back so the face is clear"""
TAGS = """Pinaskuhan
Guide ni boss
Hearing karon
Para sa mga suki"""
HOOKS = """Guide / Hearing Karon
Boss, / Naa na ang Guide
Unta / Molusot Ni
Good Luck / Mga Boss
Andam na / Mga Suki?
Hearing / Sa Adlaw
Naa na / Ang Numero
Pilia na / Imong Numero
Guide / Para Sa Tanan
Hoy Boss! / Tan-awa Ni
Oras na / Sa Hearing
Kalma lang, / Boss"""
TAGS = """Pinaskuhan
Guide ni Boss
Hearing Karon
Para sa mga Suki
Numero sa Adlaw
Good Luck, Boss
Regalo sa Pasko
Andam na, Boss?"""


def lines(k):
    return [x.strip() for x in db.get(k).splitlines() if x.strip()]


# ---------- the place decides the clothes, what his hands do and how it is filmed ----------

SCENES = {
    "beach": dict(words="beach sandbar island boat bangka outrigger sea-side shore resort pool infinity surf", wear="wear_beach", film="selfie",
                  alive="waves roll in, water glints, palm leaves and his shirt move in the sea wind, a few people walk far behind"),
    "booth": dict(words="booth studio podcast broadcast", wear="outfits", film="booth", alive="audio meters bounce, screens glow and change, small lights blink, he shifts in his chair"),
    "car": dict(words="car jeepney taxi truck van driver windshield", wear="outfits", film="car", alive="traffic, motorcycles and people pass outside the windows, light and shadow slide across his face"),
    "inside": dict(words="coffee cafe shop store restaurant kitchen mall hotel lobby office gym salon barbershop bar repair indoor inside room clinic", wear="outfits", film="inside",
                   alive="staff and customers move around behind him, steam, doors, hands and reflections in the glass keep changing"),
    "outside": dict(words="", wear="wear_out", film="selfie", alive="people and vehicles pass by, leaves and fabric move in the wind, the daylight shifts a little"),
}
OPEN_AIR = "balcony rooftop outdoor sari-sari lookout market street port field park plaza construction temple eatery".split()
FILM = {
    "selfie": dict(
        name="self-held phone, vlog style", how="He films himself with his own phone held naturally in one hand at arm's length, like a casual video call or vlog. The view is that phone's front camera, so part of his forearm or shoulder is at the edge of the frame. His other hand is free and empty. Small natural hand shake, the horizon tilts slightly now and then.",
        still="It is a frame from his own selfie video: he holds the phone at arm's length in one hand, so his forearm and shoulder reach toward a lower corner of the frame and the view is a slightly wide front camera. The phone itself is not visible. His other hand is free and empty",
        cuts=[("self-held at arm's length, he is already mid-movement as it starts and the place shifts behind him", "still self-held, held a little lower and closer, {act}", "he brings the phone close to his face, leans in and grins"),
              ("self-held at arm's length, wind and real hand shake, he settles the frame as he starts", "a friend stands right in front of him and films from chest height, he faces that camera, {act}", "back to his own phone, chest up, he relaxes and laughs"),
              ("self-held from slightly above, chin up, eyes to the lens", "self-held at chest height, closer, {act}", "self-held, stepped back so more of the place shows around him, smiling"),
              ("he lifts the phone into position and starts talking right away, self-held", "self-held, he steadies the phone, {act}", "self-held close-up, he leans in like sharing a secret, then smiles")]),
    "inside": dict(
        name="indoor, steady camera with changing angles", how="Filmed indoors like a small real production: the phone stands on a table or a friend holds it steady. He never holds a phone. Calm framing, warm indoor light, a foreground object slightly out of focus at the edge of some shots.",
        still="Filmed by someone else from across the table or counter, steady and level, warm indoor light. He is not holding a phone",
        cuts=[("steady medium shot from across the table or counter", "closer medium shot from a slightly different height with a blurred foreground object at the edge, {act}", "tight close-up, shallow depth of field, he leans in on his elbows"),
              ("wide establishing shot of the room with him settled in it, already facing the camera", "medium shot from slightly above, {act}", "steady close-up, warm smile, the room busy behind him"),
              ("slow short slide past a foreground object that reveals him", "straight-on medium shot, {act}", "close-up, he nods and laughs softly")]),
    "car": dict(
        name="inside the vehicle, phone on the dashboard", how="Filmed inside the parked vehicle with the phone fixed on the dashboard, plus one closer view. In every view he is turned to face the camera. The vehicle is parked and he never drives. He is not holding a phone.",
        still="Seen from a phone fixed on the dashboard, slightly wide, chest up, seat and side window visible. The vehicle is parked and he is not holding a phone",
        cuts=[("dashboard phone view, chest up, he settles in his seat as he starts", "camera on the passenger seat, his head and shoulders turned fully to face it, {act}", "dashboard view closer, he leans toward the lens"),
              ("dashboard phone view, slightly low, he starts talking right away", "dashboard phone view, closer, {act}", "tight close-up, he laughs and leans back, eyes still on the lens")]),
    "booth": dict(
        name="studio, several fixed cameras", how="Filmed like a real podcast: several fixed cameras on stands, no hand shake, clean cuts between them. He is not holding a phone.",
        still="Seen from a fixed podcast camera, steady and level, microphone in frame but never covering his mouth. He is not holding a phone",
        cuts=[("front camera, medium shot, microphone at the side", "second front camera a little higher and closer, {act}", "tight front close-up, he leans in to the microphone"),
              ("wide front camera with the gear behind him", "front camera, medium shot, {act}", "close front camera, he laughs toward the lens")]),
}


def scene(place):
    """Which kind of place this is. A fifth field on the line decides it outright."""
    f = [x.strip().lower() for x in place.split("|")]
    if len(f) > 4 and f[4] in SCENES:
        return f[4]
    name, see = f[0].split(",")[0], f[1] if len(f) > 1 else ""
    has = lambda text, words: any(re.search(rf"\b{re.escape(w)}s?\b", text) for w in words)
    if has(name, SCENES["booth"]["words"].split()):
        return "booth"
    if has(name, SCENES["car"]["words"].split()):
        return "car"
    if has(name, OPEN_AIR):
        return "outside"
    for k in ("beach", "inside"):
        if has(name, SCENES[k]["words"].split()):
            return k
    for k in ("beach", "car", "inside"):
        if has(see, SCENES[k]["words"].split()):
            return k
    return "outside"


def film(look):
    return FILM[SCENES[scene((look or {}).get("place", ""))]["film"]]


def pick():
    """Avoids the most recent places so the feed does not repeat."""
    places = lines("places")
    used = [json.loads(r["look"]).get("place") for r in db.rows("SELECT look FROM videos WHERE look!='' ORDER BY id DESC LIMIT ?", max(0, len(places) // 2))]
    fresh = [p for p in places if p not in used] or places
    j = lines("jewelry")
    place = random.choice(fresh)
    own = ([x.strip() for x in place.split("|")] + [""] * 3)[3]  # some places come with their own clothes
    wear = lines(SCENES[scene(place)]["wear"]) or lines("outfits") or ["plain t-shirt"]
    return {"place": place, "outfit": own or random.choice(wear), "jewelry": [] if own else random.sample(j, min(len(j), random.choice((1, 1, 2))))}


def still_prompt(look, n_photos, notes="", wide=True):
    name, see, act = ([x.strip() for x in look["place"].split("|")] + ["", ""])[:3]
    return "\n".join(x for x in [
        f"Photorealistic {'horizontal 16:9' if wide else 'vertical 9:16'} photo of the same man shown in the {n_photos} attached reference photo(s)."
        " A reference may be a character sheet with several panels and labels: use it only to learn how he looks, and output one single photo of him once, never a grid, collage or sheet."
        " Keep his face, age, skin tone, hairline, build and any tattoos exactly as in the references. Do not beautify or blend with anyone else.",
        f"Place: {name}, Philippines. What is visible: {see or 'the real, recognizable setting'}. It must look like a real place in Cebu, not a generic stock background.",
        f"He is {act}." if act else "",
        f"Outfit: {look['outfit']}. Jewelry: {' and '.join(look['jewelry']) or 'none'}. These clothes fit the place, never change them to something formal or out of place.",
        film(look)["still"] + ".",
        "Framing: " + ("medium shot from the waist up, centered, some room around him" if wide else "waist up, centered, head in the upper half, lower third kept simple") +
        ". Eyes to camera, mouth slightly open as if about to speak, friendly and excited.",
        "Candid, like a frame from a real phone video: natural light, real skin texture with pores, relaxed posture caught mid-movement, believable hands, correct fingers. The background has real depth and everyday activity, like a place in use, never a flat backdrop.",
        "No readable text, signs, numbers, captions, logos or watermark. Nothing covering the face. Other people only small and out of focus.",
        f"Correction from the owner: {notes}" if notes else ""] if x)


RULES = """Multi-shot: cut between different camera angles in every video, never one static shot.
Realistic movement: natural weight shifts, breathing, blinking, small head moves and unplanned hand gestures. Nothing stiff, looping, floating or robotic.
Realistic voice: an ordinary Filipino man talking to a friend, with quick breaths and changing tone, talking at a lively everyday pace. Never an announcer, a narrator or an AI voice.
Facing the camera: in every shot his face and eyes stay on the lens. New shots change distance, height and framing, never turn him to the side.
No dead air: he talks from the first moment to the last, with no silent gaps between sentences.
Living background: the place keeps moving the whole time, with real depth, real light and real sound. Never a frozen photo behind him.
Looks like a real phone video: real skin texture and natural light. No plastic skin, no over-smooth camera glide.
Clothes, hands and camera fit the place: beachwear at the beach, his own phone in his hand outdoors, steady changing angles indoors."""

def rules():
    return lines("rules")


def shots(seconds, point=True, look=None):
    """Time-coded shot list: always three shots, quicker ones in a shorter clip."""
    act = ("he keeps his face and eyes on the camera while his free hand points straight down with the index finger, toward something just below the frame, and taps the air twice" if point
           else "he counts the numbers off on his fingers")
    cut = tuple(c.replace("{act}", act) for c in random.choice(film(look)["cuts"]))
    n = len(cut)
    marks = [0, *[round(seconds * (k + 1) / n, 1) for k in range(n - 1)], seconds]
    return [f"Shot {k + 1} ({marks[k]:g}s to {marks[k + 1]:g}s): {c}." for k, c in enumerate(cut)]


def video_prompt(script, avatar, seconds, lang, notes="", look=None, point=True):
    tongue = "Cebuano (Bisaya), Cebu City accent" if lang == "bisaya" else "Tagalog, everyday conversational"
    name, see = ([x.strip() for x in (look or {}).get("place", "").split("|")] + ["", ""])[:2]
    cut, kind = shots(seconds, point, look), scene((look or {}).get("place", ""))
    return "\n".join(x for x in [
        f"A realistic {seconds}-second video made of {len(cut)} shots with clean hard cuts. The attached image is the exact first frame of shot 1. Same man, same face, same clothes, jewelry, place and light in every shot.",
        f"How it is filmed: {film(look)['how']}",
        *cut,
        f"He wears {look['outfit']} in every shot." if (look or {}).get("outfit") else "",
        "He faces the camera in every shot, from the first frame to the last: face, chest and eyes toward the lens, even while he points. Only the distance, height and framing change between shots. Never a side profile, never the back of his head, never looking away, down or at a phone. Keep his face inside the upper half of the frame and unobstructed.",
        f"Background: {name + ', ' if name else ''}{see or 'the same real place as in the image'}. It is alive in every shot: {SCENES[kind]['alive']}. Real depth, nothing frozen.",
        f"He speaks natural native {tongue}, relaxed and friendly like a real conversation, with accurate lip sync" + (f". Voice: {avatar['voice']}" if avatar["voice"] else "") + ". It is one unbroken recording: his voice continues smoothly across the cuts, same tone and same room.",
        f'He says exactly this and nothing else: "{script}"' if point else f'He says exactly this, every number clearly and in this order, and nothing else: "{script}"',
        "He never says any lotto number. He only points down, because the numbers are added below him later. Do not draw the numbers, balls, cards or a screen." if point else "",
        "No dead air: he is already talking in the first half second and keeps going, each sentence runs straight into the next with only a quick breath. He points while he is talking, never in silence, and is still smiling or laughing when the clip ends.",
        "Sound: his voice up front as a phone would record it in that place, with the real ambience of the place under it. No music.",
        "Always follow:\n" + "\n".join("- " + r for r in rules()) if rules() else "",
        f"Correction from the owner: {notes}" if notes else "",
        "No text, subtitles, numbers, logos or watermark on screen."] if x)


def swap_prompt(avatars, notes=""):
    if len(avatars) == 1:
        p = "Replace the main person in the video with the person in @image1."
    else:
        p = "Replace the people in the video with the people in the photos, main person first: " + ", ".join(f"@image{i + 1}" for i in range(len(avatars))) + "."
    return p + " If a photo is a character sheet with several panels, it shows one person: use it only for that person's look. Keep each face and outfit exactly as in the photo, at every angle. Keep the motion, timing, background and sound." + (f" {notes}" if notes else "")
