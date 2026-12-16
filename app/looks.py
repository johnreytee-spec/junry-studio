"""Random outfit, jewelry and real Cebu place for each still. Editable in Settings, one per line."""
import json, random
from . import db

OUTFITS = """plain black hoodie
black silk shirt, open at the collar
cream linen set
dark tailored suit, no tie"""
JEWELRY = """one thin gold chain
one gold watch
one simple gold ring"""
PLACES = """Radio booth, Cebu City | dark padded studio, broadcast microphone on an arm, mixer and monitors, warm lamps | wearing headphones, leaning in to the microphone
Inside his parked car, Cebu IT Park, Lahug, Cebu City | driver seat, leather interior, office towers and evening lights through the window | one hand on the steering wheel
Crimson Resort and Spa Mactan, Lapu-Lapu City, Cebu | tiered infinity pool stepping down toward the sea, palms | sitting on a poolside lounger
Hotel room balcony, Mactan, Lapu-Lapu City, Cebu | balcony rail, blue sea and outrigger boats below, morning light | leaning on the rail with a cup of coffee
Dusit Thani Mactan Cebu Resort, Punta Engano, Cebu | very long infinity pool overlooking the ocean at sunset | standing by the pool edge
Tops Lookout, Busay, Cebu City | round stone-walled viewpoint, Cebu City lights and sea far below at dusk | standing at the stone wall
Temple of Leah, Busay, Cebu City | grand Roman-style temple, tall columns, stone stairs | sitting on the steps
Kota Beach, Santa Fe, Bantayan Island, Cebu | white sandbar, shallow clear water, coconut palms | walking slowly on the sand
Basdaku White Beach, Moalboal, Cebu | long white-sand beach, turquoise water, outrigger boats | sitting under a palm tree
Outrigger boat off Malapascua Island, Cebu | wooden bangka, bamboo outriggers, blue water, island behind | sitting at the bow
Coffee shop, Cebu IT Park, Cebu City | warm wood interior, big window, espresso bar behind | sitting at a table with a coffee
Outdoor barbecue eatery, Cebu City at night | smoky grills, strings of bulbs, wooden tables | sitting at a table with barbecue sticks
Rooftop in Cebu City at night | city skyline, string lights, dark blue sky | sitting on a lounge chair
Neighborhood sari-sari store, Cebu | colorful hanging snack packs, wooden counter, bright daylight | leaning on the counter
Construction site, Cebu City | concrete beams, scaffolding, workers in the far background | standing on site, gesturing with one hand | yellow hard hat, orange reflective vest over a white t-shirt
Fish port, Pasil, Cebu City | early morning, boats, tubs of fresh fish, wet concrete | standing beside the fish tubs | plain t-shirt, rubber boots, towel on the shoulder
Public market, Carbon, Cebu City | vegetable stalls, baskets, busy aisle | standing behind a vegetable stall | t-shirt and vendor apron
Motorcycle repair shop, Mandaue City, Cebu | tools on the wall, a motorcycle on a stand | sitting on a low stool with a wrench | gray mechanic coveralls with light grease stains
Jeepney, Cebu City | driver seat, colorful dashboard, street through the windshield | parked, one arm on the wheel | polo shirt and a face towel around the neck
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


def pick():
    """Avoids the most recent places so the feed does not repeat."""
    places = lines("places")
    used = [json.loads(r["look"]).get("place") for r in db.rows("SELECT look FROM videos WHERE look!='' ORDER BY id DESC LIMIT ?", max(0, len(places) // 2))]
    fresh = [p for p in places if p not in used] or places
    j = lines("jewelry")
    place = random.choice(fresh)
    own = ([x.strip() for x in place.split("|")] + [""] * 3)[3]  # some places come with their own clothes
    return {"place": place, "outfit": own or random.choice(lines("outfits")),
            "jewelry": [] if own else random.sample(j, min(len(j), random.choice((1, 1, 2))))}


def still_prompt(look, n_photos, notes="", wide=True):
    name, see, act = ([x.strip() for x in look["place"].split("|")] + ["", ""])[:3]
    return "\n".join(x for x in [
        f"Photorealistic {'horizontal 16:9' if wide else 'vertical 9:16'} photo of the same man shown in the {n_photos} attached reference photo(s)."
        " A reference may be a character sheet with several panels and labels: use it only to learn how he looks, and output one single photo of him once, never a grid, collage or sheet."
        " Keep his face, age, skin tone, hairline, build and any tattoos exactly as in the references. Do not beautify or blend with anyone else.",
        f"Place: {name}, Philippines. What is visible: {see or 'the real, recognizable setting'}. It must look like a real place in Cebu, not a generic stock background.",
        f"He is {act}." if act else "",
        f"Outfit: {look['outfit']}. Jewelry: {' and '.join(look['jewelry']) or 'none'}. Natural for the place, not a costume.",
        "Framing: " + ("medium shot from the waist up, centered, some room around him" if wide else "waist up, centered, head in the upper half, lower third kept simple") +
        ". Eyes to camera, mouth slightly open as if about to speak, friendly and excited.",
        "Light: cinematic but real, like a good camera photo. Believable hands, correct fingers.",
        "No readable text, signs, numbers, captions, logos or watermark. Nothing covering the face. Other people only small and out of focus.",
        f"Correction from the owner: {notes}" if notes else ""] if x)


def video_prompt(script, avatar, seconds, lang, notes=""):
    tongue = "Cebuano (Bisaya), Cebu City accent" if lang == "bisaya" else "Tagalog, everyday conversational"
    return "\n".join(x for x in [
        f"Animate the attached image as the exact first frame. One continuous {seconds}-second shot, no cuts. Keep the same man, face, clothes, jewelry and place.",
        "Camera: slow, steady push-in from a medium shot to a close-up.",
        f"He talks to the camera like an energetic radio host sharing a tip with a friend, in natural native {tongue}, with accurate lip sync" + (f". Voice: {avatar['voice']}" if avatar["voice"] else "") + ".",
        f'He says exactly this, every number clearly and in this order, and nothing else: "{script}"',
        "Acting: raises his eyebrows, points a finger to his temple midway, then gestures toward the camera, and ends with a short genuine laugh and a big smile.",
        "Sound: his voice up front, light natural ambience of the place, no music.",
        f"Correction from the owner: {notes}" if notes else "",
        "No text, subtitles, numbers, logos or watermark on screen."] if x)


def swap_prompt(avatars, notes=""):
    if len(avatars) == 1:
        p = "Replace the main person in the video with the person in @image1."
    else:
        p = "Replace the people in the video with the people in the photos, main person first: " + ", ".join(f"@image{i + 1}" for i in range(len(avatars))) + "."
    return p + " If a photo is a character sheet with several panels, it shows one person: use it only for that person's look. Keep each face and outfit exactly as in the photo, at every angle. Keep the motion, timing, background and sound." + (f" {notes}" if notes else "")
