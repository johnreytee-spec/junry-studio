"""Random outfit, jewelry and real Cebu place for each still. Editable in Settings, one per line."""
import json, random, re
from . import db

OUTFITS = """black silk shirt, open at the collar, tailored black trousers
cream linen set, perfectly pressed
dark tailored suit, crisp white shirt, no tie
fine-knit navy polo, beige tailored trousers
white dress shirt with rolled sleeves, charcoal tailored vest
camel lightweight blazer over a plain black t-shirt"""
BEACHWEAR = """open white linen shirt over a plain white t-shirt, beige tailored swim shorts
silk resort shirt with a subtle pattern, open at the collar, navy swim shorts
loose light-blue linen shirt with rolled sleeves, white linen shorts
soft cream resort shirt, olive tailored swim shorts
black linen resort shirt, open at the collar, cream linen trousers rolled at the ankle"""
STREETWEAR = """white linen shirt with rolled sleeves, beige tailored trousers
fitted black premium t-shirt, cream tailored trousers
fine-knit olive polo, white tailored trousers
navy silk-blend shirt, open at the collar, gray tailored trousers
light beige blazer over a white t-shirt, dark tailored trousers"""
JEWELRY = """one elegant gold watch
one gold chain
one gold ring
one gold bracelet"""
OLD_PLACES = """Private podcast studio, Cebu City | dark wood panels, leather armchair, broadcast microphone, warm designer lamps | relaxed in the armchair, leaning in to the microphone
Inside his parked luxury car, Cebu IT Park, Lahug, Cebu City | cream leather seats, glowing dashboard, office towers and evening lights through the window | one hand on the steering wheel
Crimson Resort and Spa Mactan, Lapu-Lapu City, Cebu | tiered infinity pool stepping down toward the sea, palms | relaxed on a poolside lounger
Dusit Thani Mactan Cebu Resort, Punta Engano, Cebu | very long infinity pool overlooking the ocean at sunset | standing by the pool edge
Shangri-La Mactan, Lapu-Lapu City, Cebu | private white-sand cove, cabanas, palms, clear blue water | sitting in a private cabana | | beach
Private yacht off Mactan Island, Cebu | white deck, polished rails, cream sofa, blue sea and the island behind | relaxed on the deck sofa | | beach
Cebu Yacht Club, Lapu-Lapu City, Cebu | marina with rows of white yachts, calm water, late sun | standing on the dock beside a white yacht | | outside
Five-star hotel lobby, NUSTAR Resort, South Road Properties, Cebu City | tall ceiling, marble floor, grand chandelier, fresh flowers | sitting in a designer armchair | | inside
Hotel suite, South Road Properties, Cebu City | floor-to-ceiling windows, sea view, velvet sofa, soft gold light | sitting on the sofa | | inside
Hotel suite balcony, Mactan, Lapu-Lapu City, Cebu | glass rail, wide blue sea below, morning light, breakfast table | leaning back against the rail | | outside
Fine dining restaurant, Nivel Hills, Cebu City | white tablecloth, candles, big windows with the city lights below | sitting at the best table | | inside
Hotel executive lounge, Cebu Business Park, Cebu City | dark wood, leather chairs, city view, coffee in fine porcelain | sitting back in a leather chair | | inside
Penthouse living room, Cebu IT Park, Cebu City | marble, modern art, floor-to-ceiling city view at night | sitting on a long designer sofa | | inside
Penthouse rooftop with a pool, Cebu City at night | lit plunge pool, city skyline, lounge seats, warm lamps | sitting on a lounge chair | | outside
Modern hillside mansion, Busay, Cebu City | glass walls, infinity pool, wide view of the city and the sea | standing on the pool terrace | | outside
Mansion driveway, Banilad, Cebu City | shiny black luxury car, tall gate, clean garden, big modern house | standing beside the car | | outside
Cebu Country Club, Banilad, Cebu City | bright green fairway, tall trees, white golf cart | standing beside the golf cart | fine-knit white polo, beige tailored golf trousers | outside
Private jet, Mactan, Lapu-Lapu City, Cebu | parked on the ground, cream leather seats, polished wood, round windows | sitting in a wide leather seat | | inside
Tailor and menswear boutique, Cebu City | suits on wooden racks, tall mirror, warm light | standing beside the suit racks | | inside
Temple of Leah, Busay, Cebu City | grand Roman-style temple, tall columns, stone stairs | standing on the steps
Il Corso seaside promenade, South Road Properties, Cebu City | wide palm-lined walkway by the sea, upscale shops, the Cebu skyline across the water | walking along the promenade | | outside
NUSTAR Resort grand entrance, South Road Properties, Cebu City | glowing modern tower, big fountain, valet driveway with luxury cars | standing by the fountain | | outside
Plantation Bay Resort and Spa, Mactan, Lapu-Lapu City, Cebu | huge saltwater lagoon, white sand, palms, colonial-style villas | standing at the lagoon edge | | beach
Abaca Resort, Punta Engano, Mactan, Cebu | small boutique resort, infinity pool right over the sea, white cabanas | standing on the pool deck | | beach
Mövenpick Hotel Mactan Island Cebu | private beach club, cabanas, turquoise water, palms | standing by a cabana | | beach
Marco Polo Plaza Cebu pool deck, Nivel Hills, Cebu City | hilltop pool, the whole city and sea far below, palms | standing at the pool edge | | outside
Cebu Business Park, Cebu City | tall glass office towers, clean wide sidewalks, landscaped trees, shiny cars at the curb | standing on the sidewalk | | outside
Cebu IT Park central plaza, Lahug, Cebu City | modern towers, open plaza, lit restaurants, people after work | standing in the plaza | | outside
Maria Luisa Estate Park, Banilad, Cebu City | gated hillside village, big modern mansions, clean empty road, tall trees | standing on the road in front of a mansion | | outside
Amara waterfront village, Liloan, Cebu | seaside promenade, modern villas, palms, calm sea | walking along the waterfront | | outside
Mactan Newtown beachfront, Lapu-Lapu City, Cebu | white-sand beach below modern condo towers, palms | standing on the sand | | beach
Tops Lookout, Busay, Cebu City | mountain-top viewpoint over the whole city and Mactan, late afternoon | standing at the stone rail | | outside"""
# Added on Dec 19, 2026: more real luxury outdoor places in Cebu. Copied into saved settings once (db.py).
NEW_PLACES = """Il Corso seaside promenade, South Road Properties, Cebu City | wide palm-lined walkway by the sea, upscale shops, the Cebu skyline across the water | walking along the promenade | | outside
NUSTAR Resort grand entrance, South Road Properties, Cebu City | glowing modern tower, big fountain, valet driveway with luxury cars | standing by the fountain | | outside
Plantation Bay Resort and Spa, Mactan, Lapu-Lapu City, Cebu | huge saltwater lagoon, white sand, palms, colonial-style villas | standing at the lagoon edge | | beach
Abaca Resort, Punta Engano, Mactan, Cebu | small boutique resort, infinity pool right over the sea, white cabanas | standing on the pool deck | | beach
Mövenpick Hotel Mactan Island Cebu | private beach club, cabanas, turquoise water, palms | standing by a cabana | | beach
Marco Polo Plaza Cebu pool deck, Nivel Hills, Cebu City | hilltop pool, the whole city and sea far below, palms | standing at the pool edge | | outside
Cebu Business Park, Cebu City | tall glass office towers, clean wide sidewalks, landscaped trees, shiny cars at the curb | standing on the sidewalk | | outside
Cebu IT Park central plaza, Lahug, Cebu City | modern towers, open plaza, lit restaurants, people after work | standing in the plaza | | outside
Maria Luisa Estate Park, Banilad, Cebu City | gated hillside village, big modern mansions, clean empty road, tall trees | standing on the road in front of a mansion | | outside
Amara waterfront village, Liloan, Cebu | seaside promenade, modern villas, palms, calm sea | walking along the waterfront | | outside
Mactan Newtown beachfront, Lapu-Lapu City, Cebu | white-sand beach below modern condo towers, palms | standing on the sand | | beach
Tops Lookout, Busay, Cebu City | mountain-top viewpoint over the whole city and Mactan, late afternoon | standing at the stone rail | | outside"""
TAGS = """Pinaskuhan
Guide ni boss
Hearing karon
Para sa mga Boss ug Madam"""
HOOKS = """Basin Karon / Ni Mogawas
Guide / Hearing Karon
Boss, / Naa na ang Guide
Unta / Molusot Ni
Good Luck / Mga Boss
Andam na / Boss ug Madam?
Hearing / Sa Adlaw
Naa na / Ang Numero
Pilia na / Imong Numero
Guide / Para Sa Tanan
Hoy Boss! / Tan-awa Ni
Oras na / Sa Hearing
Kalma lang, / Boss"""
TAGS = """Basin Karon Ni Mogawas
Pinaskuhan
Guide ni Boss
Hearing Karon
Para sa mga Boss ug Madam
Numero sa Adlaw
Good Luck, Boss
Regalo sa Pasko
Andam na, Boss?"""


def key(k):
    """Speech samples are kept apart for Tagalog and Bisaya. The text on the video is always Bisaya."""
    return k + "_tl" if k in ("talk", "lines_new") and db.get("lang") == "tagalog" else k


def lines(k):
    return [x.strip() for x in db.get(key(k)).splitlines() if x.strip()]


# ---------- the place decides the clothes, what his hands do and how it is filmed ----------

SCENES = {
    "beach": dict(words="beach sandbar island boat bangka outrigger sea-side shore resort pool infinity surf", wear="wear_beach", film="selfie",
                  alive="waves roll in, water glints, palm leaves and his shirt move in the sea wind, a few people walk far behind"),
    "booth": dict(words="booth studio podcast broadcast", wear="outfits", film="booth", alive="audio meters bounce, screens glow and change, small lights blink, he shifts in his chair"),
    "car": dict(words="car jeepney taxi truck van driver windshield", wear="outfits", film="car", alive="traffic, motorcycles and people pass outside the windows, light and shadow slide across his face"),
    "inside": dict(words="coffee cafe shop store restaurant kitchen mall hotel lobby office gym salon barbershop bar repair indoor inside room clinic", wear="outfits", film="inside",
                   alive="a few people or staff move softly far behind him where it fits the place, curtains, lamps, steam and reflections in the glass keep changing"),
    "outside": dict(words="", wear="wear_out", film="selfie", alive="people and vehicles pass by, leaves and fabric move in the wind, the daylight shifts a little"),
}
OPEN_AIR = "balcony rooftop outdoor sari-sari lookout market street port field park plaza construction temple eatery".split()
FILM = {
    "selfie": dict(
        name="self-held phone, vlog style", how="He films himself with his own phone held naturally in one hand at arm's length, like a casual video call or vlog. The view is that phone's front camera, so part of his forearm or shoulder is at the edge of the frame. His other hand is free and empty. Small natural hand shake, the horizon tilts slightly now and then.",
        still="It is a frame from his own selfie video: he holds the phone at arm's length in one hand, so his forearm and shoulder reach toward a lower corner of the frame and the view is a slightly wide front camera. The phone itself is not visible. His other hand is free and empty",
        cuts=[("self-held at arm's length, he is already mid-movement as it starts and the place shifts behind him", "still self-held, held a little lower and closer, {act}", "he brings the phone a little closer and grins"),
              ("self-held at arm's length, wind and real hand shake, he settles the frame as he starts", "a friend stands right in front of him and films from eye level, he faces that camera, {act}", "back to his own phone, head and shoulders, he relaxes and laughs"),
              ("self-held from slightly above, chin up, eyes to the lens", "self-held at shoulder height, closer, {act}", "self-held, stepped back so more of the place shows around him, smiling"),
              ("he lifts the phone into position and starts talking right away, self-held", "self-held, he steadies the phone, {act}", "self-held close-up, he leans a little closer, then smiles")]),
    "inside": dict(
        name="indoor, steady camera with changing angles", how="Filmed indoors like a small real production: the phone stands on a table or a friend holds it steady. He never holds a phone. Calm framing, warm indoor light, a foreground object at the edge of some shots, everything in focus, never in front of his face.",
        still="Filmed by someone else from across the table or counter, steady and level, warm indoor light. He is not holding a phone",
        cuts=[("steady medium shot from across the table or counter", "closer medium shot from a slightly different height with a sharp foreground object at the edge, {act}", "tight close-up, background still sharp and detailed, he leans in on his elbows"),
              ("wide establishing shot of the room with him settled in it, already facing the camera", "medium shot from slightly above, {act}", "steady close-up, warm smile, the room busy behind him"),
              ("slow short slide sideways with a foreground object only at the frame edge, his face always fully clear", "straight-on medium shot, {act}", "close-up, he nods and laughs softly")]),
    "car": dict(
        name="inside the vehicle, phone on the dashboard", how="Filmed inside the parked vehicle with the phone fixed on the dashboard, plus one closer view. In every view he is turned to face the camera. The vehicle is parked and he never drives. He is not holding a phone.",
        still="Seen from a phone fixed on the dashboard, slightly wide, head and shoulders, seat and side window visible. The vehicle is parked and he is not holding a phone",
        cuts=[("dashboard phone view, head and shoulders, he settles in his seat as he starts", "camera on the passenger seat, his head and shoulders turned fully to face it, {act}", "dashboard view closer, he leans toward the lens"),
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



# Only real, well-known Cebu places, each with what makes it recognisable, so the picture looks like the actual spot and never a random resort.
REAL_PLACES = """Temple of Leah, Busay, Cebu City | the real Temple of Leah: white Roman-style columns, wide stone staircase, bronze statue of Leah under the dome, Cebu City and the sea far below | standing on the grand stairs | | outside
Tops Lookout, Busay, Cebu City | the stone viewing deck on the mountain top, the whole of Cebu City, the port and Mactan Island spread out below, late afternoon | standing at the stone rail | | outside
Sirao Flower Garden, Busay, Cebu City | long rows of red and yellow celosia flowers, small Dutch-style windmill and huts, green mountains behind | standing on the path between the flower rows | | outside
Il Corso promenade, South Road Properties, Cebu City | wide seaside walkway lined with tall palms, the sea on one side, the Cebu City skyline across the water | walking along the promenade | | outside
Cebu-Cordova Link Expressway view, Cordova, Cebu | the long white cable-stayed CCLEX bridge with its two tall towers over the sea, Cebu City skyline behind it, golden hour | standing at the seaside rail with the bridge behind him | | outside
Cebu IT Park, Lahug, Cebu City | modern glass office towers, the open plaza with trees and lit restaurants, young office workers after work | standing in the plaza | | outside
Ayala Center Cebu, The Terraces, Cebu Business Park | open-air terraces with a big lawn, water features, restaurants with outdoor seating, tall towers around | standing on the terrace lawn | | outside
Cebu Business Park, Cebu City | Ayala business district: tall glass towers, wide clean avenues, landscaped center islands, shiny cars at the curb | standing on the wide sidewalk | | outside
Mactan Shrine, Lapu-Lapu City, Cebu | the big bronze Lapu-Lapu statue on its pedestal, the plaza around it, the sea and palm trees | standing in the plaza with the statue behind him | | outside
Mactan Newtown beachfront, Lapu-Lapu City, Cebu | white-sand beach with modern condo towers right behind it, palms, calm blue water | standing on the sand | | beach
Shangri-La Mactan, Lapu-Lapu City, Cebu | the resort's own white-sand cove, rows of white cabanas, tall palms, clear turquoise water | standing on the sand near the cabanas | | beach
Plantation Bay Resort and Spa, Mactan, Cebu | the huge saltwater lagoon with white sand edges, colonial-style villas with sloped roofs, palms | standing at the edge of the lagoon | | beach
Marco Polo Plaza Cebu, Nivel Hills, Cebu City | the hilltop pool deck, the whole of Cebu City and the sea far below, palms | standing at the pool edge | | outside
Moalboal, Panagsama Beach, Cebu | the rocky shoreline with turquoise water, small boats, Pescador Island far out at sea | standing at the water's edge | | beach
Kawasan Falls, Badian, Cebu | the bright turquoise pool under the tall white waterfall, green jungle all around, bamboo rafts | standing on the rocks by the pool | | beach
Osmeña Peak, Dalaguete, Cebu | the jagged green hills of the highest peak in Cebu, rolling ridges to the horizon, blue sky | standing on the summit | | outside"""


PLACES = REAL_PLACES


def place_photos():
    """His own photos of real Cebu places. The picture is made in front of the real place."""
    return [x for x in db.jget("place_photos") if x.get("file")]


def pick():
    """Avoids the most recent places so the feed does not repeat."""
    places = lines("places")
    used = [json.loads(r["look"]).get("place") for r in db.rows("SELECT look FROM videos WHERE look!='' ORDER BY id DESC LIMIT ?", max(0, len(places) // 2))]
    fresh = [p for p in places if p not in used] or places
    j = lines("jewelry")
    place, photo = random.choice(fresh), ""
    snaps = place_photos()
    if snaps and random.random() < .75:  # mostly in front of a real place from his own photos
        seen = [json.loads(r["look"]).get("place_photo") for r in db.rows("SELECT look FROM videos WHERE look!='' ORDER BY id DESC LIMIT ?", len(snaps) // 2)]
        snap = random.choice([x for x in snaps if x["file"] not in seen] or snaps)
        photo = snap["file"]
        place = f"{snap['name']} | exactly the real place in his place photo | standing there talking to his phone camera | | {snap.get('scene') or 'outside'}"
    own = ([x.strip() for x in place.split("|")] + [""] * 3)[3]  # some places come with their own clothes
    wear = lines(SCENES[scene(place)]["wear"]) or lines("outfits") or ["plain t-shirt"]
    kind = SCENES[scene(place)]["film"]
    out = SCENES[scene(place)]["film"] == "selfie"
    gems = random.sample(j, min(len(j), random.choice((1, 2, 2)))) if j and (out or random.random() < .85) else []  # he shows off: jewelry in most videos, always outside
    return {"place": place, "outfit": own or random.choice(wear), "jewelry": gems, "cash": CASH if kind == "inside" else "",
            "phone": PHONE.get(kind, "") if random.random() < .8 else "",  # and his new iPhone in most videos
            "flex": (OUT_BEACH if scene(place) == "beach" else OUT_STREET) if out else "", "place_photo": photo}


# Outside he shows off too, but it must look like a normal day.
OUT_STREET = "a shiny new car parked behind him and other passersby walking by in the background, everyday and believable"
OUT_BEACH = "other beachgoers and resort guests in the background at natural distances, everyday and believable"
EXTRAS = ("flex", "cash", "phone")  # left out again when Flow refuses a video, so the second try is plain

# Seated at a table, he always has cash in front of him.
CASH = "thick neat stacks of Philippine 1000-peso bills piled on the table in front of him, clearly real money"

# Where his iPhone 18 Pro Max shows, by how the video is filmed. In a selfie video the phone is the camera, so it cannot be seen.
IPHONE = "his new iPhone 18 Pro Max (large, flat titanium frame, big triple-camera bump on the back)"
PHONE = {"inside": f"{IPHONE} lies face down on the table in front of him, its camera bump clearly visible",
         "car": f"{IPHONE} rests on the center console beside him, back up, camera bump visible",
         "booth": f"{IPHONE} lies face down on the desk beside the microphone, camera bump visible"}


def still_prompt(look, n_photos, notes="", wide=True):
    name, see, act = ([x.strip() for x in look["place"].split("|")] + ["", ""])[:3]
    return "\n".join(x for x in [
        f"Photorealistic {'horizontal 16:9' if wide else 'vertical 9:16'} photo of the same man shown in the first {n_photos} attached reference photo(s)."
        " A reference may be a character sheet with several panels and labels: use it only to learn how he looks, and output one single photo of him once, never a grid, collage or sheet."
        " Keep his face, age, complexion, hairline, build and any tattoos exactly as in the references. Do not beautify or blend with anyone else.",
        (f"The LAST attached photo is a real photo of {name}, Cebu, Philippines, taken there. That photo is the background: keep the real place exactly as it is, the same buildings, landmarks, trees, ground and light. "
         "Put him into that real place at the right size and perspective, standing on its ground, so it looks like he really was there. Do not invent or replace anything in the place."
         if look.get("place_photo") else
         f"Place: {name}, Cebu, Philippines, the real place as it actually looks, recognisable to anyone from Cebu. What is visible: {see or 'its real, well-known features'}. Never a generic resort, a random city or a stock background."),
        f"He is {act}." if act else "",
        f"Outfit: {look['outfit']}. Jewelry: {' and '.join(look.get('jewelry') or []) or 'none'}. These clothes fit the place, never change them to something formal or out of place.",
        film(look)["still"] + ".",
        f"Show-off detail: {look['phone']}." if look.get("phone") else "",
        f"Around him: {look['flex']}. His jewelry catches the sunlight." if look.get("flex") else "",
        f"On the table: {look['cash']}. The table, the money and the phone are seen beside him at mid-height of the frame (the bottom third gets covered by text), never covering his face." if look.get("cash") else "",
        LIFE,
        "Framing: " + ("medium shot from the waist up, centered, some room around him" if wide else "waist up, centered, his whole head and chin in the top 40% of the frame, the bottom half kept simple because text goes there") +
        ". Eyes to camera, mouth slightly open as if about to speak, friendly and excited.",
        "Candid, like a frame from a real phone video: natural light, natural texture, relaxed posture caught mid-movement, believable hands, correct fingers. The background has real depth and everyday activity, like a place in use, never a flat backdrop.",
        SHARP,
        REAL,
        "No readable text, signs, numbers, captions, logos or watermark. Nothing covering the face. " + ("No other people anywhere in the picture, only him." if look.get("plain", 0) >= 3 else "Other people stay behind him, never in front of his face." if look.get("flex") else "Other people only small, in the background."),
        f"Correction from the owner: {notes}" if notes else ""] if x)


# Google's video tools refuse lines that sound like a gambling promise ("it's free", "it will give big").
RISKY = re.compile(r"\blibre\b|\bfree\b|wala\s*(ni|y|ng)?\s*bayad|walang bayad|mohatag|magbibigay|mogawas|lalabas|swerte|suwerte|panalo|manalo|\bdaog|modaog|jackpot|\btaya\b|premyo|\bprize|kwarta|yaman|dato na|sabay|itaya|pusta|sugal", re.I)


def safe_say(text, lang="bisaya"):
    """The spoken words without sentences a video tool would refuse."""
    keep, cut = [], False
    for p in re.split(r"(?<=[.!?])\s+", (text or "").strip()):
        if p and not RISKY.search(p):
            keep.append(p)
        elif p:  # the numbers in a dropped sentence still have to be said
            cut = True
            keep += [n.strip(" ,") + "." for n in re.findall(r"\b\d\s*D\s*:?\s*\d[\d ,\-]*", p, re.I)]
    if not [p for p in keep if not re.fullmatch(r"[\d\sD:,.\-]+", p, re.I)]:
        keep = ["Mga boss, naa tay bag-o karon! Ania ra sa ubos, tan-awa ninyo. Kita-kits sunod!" if lang == "bisaya"
                else "Mga boss, may bago tayo ngayon! Nandito sa ibaba, tingnan niyo. Kita-kits ulit!"] + keep
    words = lambda: len(re.findall(r"[^\W\d_]+", " ".join(p for p in keep if not re.fullmatch(r"[\d\sD:,.\-]+", p, re.I))))
    fill = FILL["bisaya" if lang == "bisaya" else "tagalog"]
    for f in fill:  # a cut line leaves him with too little to say: top it up so he never stands there silent
        if not cut or words() >= 14 or " ".join(f.split()[:3]).lower() in " ".join(keep).lower():
            continue
        at = next((k for k, p in enumerate(keep) if re.fullmatch(r"[\d\sD:,.\-]+", p, re.I)), len(keep))
        keep.insert(at, f)
    return once(" ".join(keep))


ADDRESS = re.compile(r"\b(?:mga\s+)?(?:boss|madam)(?:\s+(?:ug|at|and|&)\s+(?:mga\s+)?(?:boss|madam))?\b", re.I)


def once(text):
    """He calls the viewers Boss or Madam once per script: every later 'boss' or 'madam' is left out, the sentence kept whole."""
    text = re.sub(r"[\u00ad\u200b-\u200d\u2060\ufeff]", "", text or "")  # invisible marks a writer sometimes leaves inside words
    text = re.sub(r"\b((?:mga\s+)?(?:boss|madam))\s+(?:ug|at|and|&)\s+(?:mga\s+)?(?:boss|madam)\b", r"\1", text or "", flags=re.I)  # one word, not "boss ug madam"
    hits = list(ADDRESS.finditer(text))
    if len(hits) < 2:
        return text
    out = text
    for h in reversed(hits[1:]):
        a, b = h.start(), h.end()
        before, after = out[:a], out[b:]
        if re.search(r",\s*$", before):  # "Good luck, mga boss!" -> "Good luck!"
            before = re.sub(r",\s*$", "", before)
        elif re.match(r"\s*,", after):  # "Boss, ayaw..." -> "Ayaw..."
            after = re.sub(r"^\s*,\s*", " ", after)
        out = before + after
    out = re.sub(r"\s+([!?.,])", r"\1", re.sub(r"\s{2,}", " ", out)).strip()
    out = re.sub(r"([!?.]\s+|^)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)  # a sentence that now starts with a small letter
    return re.sub(r"\b(Oy|Hoy|Uy)\s*([!?.,])", r"\1\2", out)


FILL = {"bisaya": ["Ania ra sa ubos, tan-awa ninyo.", "Ayaw kalimti i-share sa barkada, boss!"],
        "tagalog": ["Nandito sa ibaba, tingnan niyo.", "Huwag kalimutang i-share sa barkada, boss!"]}


# Plain, family-safe words used when Flow refused a video: no betting, joining-in, money, luck or double meanings.
CLEAN = {"bisaya": ["Maayong adlaw, mga boss! Naa tay bag-ong guide karon. Ania ra sa ubos, tan-awa ninyo. Kita-kits sunod!",
                    "Kumusta, mga boss! Bag-o na pud atong guide karong adlawa. Tan-awa sa ubos, ha. Salamat sa pag-tan-aw!",
                    "Mga boss, ania na atong guide karon. Basaha lang sa ubos. Ayaw kalimti i-share sa barkada!"],
         "tagalog": ["Magandang araw, mga boss! May bago tayong guide ngayon. Nandito sa ibaba, tingnan niyo. Kita-kits ulit!",
                     "Kumusta, mga boss! Bago na naman ang guide natin ngayon. Tingnan sa ibaba, ha. Salamat sa panonood!",
                     "Mga boss, eto na ang guide natin ngayon. Basahin lang sa ibaba. Huwag kalimutang i-share sa barkada!"]}


def clean_say(script, lang, n, point=True):
    """Rewritten words after a refusal: a clean line, plus the numbers when he has to say them."""
    tongue = "bisaya" if lang == "bisaya" else "tagalog"
    line = CLEAN[tongue][(n - 1) % len(CLEAN[tongue])]
    if point:
        return line
    parts = re.split(r"(?<=[.!?])\s+", (script or "").strip())  # opening line, the numbers, closing line: keep only the numbers
    nums = [p for p in parts[1:-1] if not RISKY.search(p)] or parts[1:-1]
    return " ".join([line.split("!")[0] + "!"] + nums + [line.rsplit(".", 1)[-1].strip() or "Good luck, mga boss!"])


FEEL = ("He talks with real feeling, like a lively Filipino vlogger talking to his friends: a smile you can hear, excitement that rises on the good part, "
        "a short natural laugh or \"ay!\" where it fits, and his pitch, speed and loudness change from sentence to sentence. Never flat, never monotone, never reading.")


SHARP = ("Deep focus like a normal phone camera at arm's length: the background is as sharp and detailed as he is, all the way to the far buildings and horizon. "
         "No blur, no bokeh, no depth of field, no portrait mode, no soft dreamy haze.")

# What makes a picture look AI-made, spelled out so the picture avoids it.
REAL = ("It must look like an ordinary, unedited photo a friend took on an iPhone, not an AI image: true-to-life colors (not oversaturated, no orange-and-teal grade, no HDR glow), "
        "real daylight with real shadows, a real face with natural pores and small imperfections (not smooth or plastic), clothes with natural creases, "
        "everyday details of the real place (uneven tiles, wires, signs too far to read, plants, parked motorbikes or cars where they belong), slightly imperfect framing. "
        "Nothing glossy, cinematic, painted or too perfect.")


RULES = """Multi-shot: cut between different camera angles in every video, never one static shot.
Realistic movement: natural weight shifts, breathing, blinking, small head moves and unplanned hand gestures. Nothing stiff, looping, floating or robotic.
Realistic voice: an ordinary Filipino man talking to a friend, with quick breaths and changing tone, talking at a lively everyday pace. Never an announcer, a narrator or an AI voice.
Facing the camera: in every shot his face and eyes stay on the lens. New shots change distance, height and framing, never turn him to the side.
No dead air: he talks from the first moment to the last, with no silent gaps between sentences.
Living background: the place keeps moving the whole time, with real depth, real light and real sound. Never a frozen photo behind him.
Looks like a real phone video: natural detail and natural light, with small real camera movement.
Clothes, hands and camera fit the place: beachwear at the beach, his own phone in his hand outdoors, steady changing angles indoors."""

LIFE = "He lives a comfortable, successful life: neat haircut, smart well-fitted clothes, polished surroundings. Elegant and relaxed. No work clothes, uniforms or hard hats. No brand logos."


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


def plain_prompt(script, seconds, lang, point=True):
    """The last try after Flow refused a video twice: short and ordinary, like the prompts it always accepted."""
    tongue = "Cebuano (Bisaya)" if lang == "bisaya" else "Tagalog"
    return "\n".join([
        f"A realistic {seconds}-second phone video. The attached image is the first frame. Same man, clothes and place throughout.",
        "He holds his phone at arm's length and talks to the camera like a casual vlog, friendly and relaxed, looking at the lens.",
        "Midway he points down with one finger toward the bottom of the frame." if point else "",
        f"He speaks natural everyday {tongue} with accurate lip sync and says exactly this: \"{safe_say(script, lang)}\"",
        FEEL,
        "He does not say any numbers. Natural movement, natural light, the background keeps moving a little. Sharp background as detailed as he is, no blur, no bokeh. Real unedited phone footage with natural colors, not AI-looking.",
        "No text, subtitles, numbers, logos or watermark on screen."])


def video_prompt(script, avatar, seconds, lang, notes="", look=None, point=True):
    if (look or {}).get("clean"):  # Flow refused the words before: say a rewritten, plain line instead
        script = clean_say(script, lang, look["clean"], point)
    if (look or {}).get("plain", 0) >= 2:
        return plain_prompt(script, seconds, lang, point)
    script = safe_say(script, lang)
    tongue = "Cebuano (Bisaya) exactly as a man born in Cebu City speaks it: fast street rhythm, short clean vowels, crisp consonants, rising energy at the end of each sentence. Never Tagalog intonation, never a foreign or English accent" if lang == "bisaya" else "Tagalog, everyday conversational"
    name, see = ([x.strip() for x in (look or {}).get("place", "").split("|")] + ["", ""])[:2]
    cut, kind = shots(seconds, point, look), scene((look or {}).get("place", ""))
    return "\n".join(x for x in [
        f"A realistic {seconds}-second video made of {len(cut)} shots with clean hard cuts. The attached image is the exact first frame of shot 1. Same man, outfit, place and light in every shot.",
        f"How it is filmed: {film(look)['how']}",
        *cut,
        f"He wears {look['outfit']} in every shot." if (look or {}).get("outfit") else "",
        f"His jewelry stays on and catches the light: {' and '.join(look['jewelry'])}." if (look or {}).get("jewelry") else "",
        f"Keep this in view where the shot allows: {look['phone']}." if (look or {}).get("phone") else "",
        f"Around him in every shot: {look['flex']}." if (look or {}).get("flex") else "",
        f"The {look['cash']} stays on the table in every shot where the table is seen." if (look or {}).get("cash") else "",
        "He faces the camera in every shot, from the first frame to the last: he looks at the lens the whole time, even while he points. Only the distance, height and framing change between shots. His whole face stays in the top 40% of the frame in every shot, even in the closer ones his chin stays above the middle, because text covers the bottom half: nothing ever passes in front of his face.",
        LIFE,
        f"Background: {name + ', ' if name else ''}{see or 'the same real place as in the image'}. It is alive in every shot: {SCENES[kind]['alive']}. Real depth, nothing frozen.",
        f"He speaks native {tongue}, the way Filipinos really talk on Facebook Reels, with accurate lip sync. {FEEL}" + (f". Voice: {avatar['voice']}" if avatar["voice"] else "") + ". It is one unbroken recording: his voice continues smoothly across the cuts, same tone and same room.",
        f'He says exactly this and nothing else: "{script}"' if point else f'He says exactly this, every number clearly and in this order, and nothing else: "{script}"',
        "He does not say any numbers. He only points down toward the bottom of the frame, which stays empty." if point else "",
        "No dead air: he is already talking in the first half second and keeps going, each sentence runs straight into the next with only a quick breath. He points while he is talking, never in silence, and is still smiling or laughing when the clip ends.",
        "Sound: his voice up front as a phone would record it in that place, with the real ambience of the place under it. No music.",
        SHARP,
        "It looks like real unedited phone footage, not AI: natural colors, real light, a real face with natural texture, a slightly handheld camera, the real place staying exactly as in the first frame.",
        "Always follow:\n" + "\n".join("- " + r for r in rules()) if rules() else "",
        f"Correction from the owner: {notes}" if notes else "",
        "No text, subtitles, numbers, logos or watermark on screen."] if x)


def photo_prompt(notes=""):
    return ("Edit the first image. The other images all show one person; if one is a character sheet with several panels, use it only to learn how he looks. "
            "Give the main person in the first image this person's face and head: the same face shape, eyes, nose, mouth, skin tone, facial hair, hairstyle and glasses as in the other images. "
            "Keep everything else in the first image exactly as it is: the pose, body, clothes, hands, background, light, colors, camera angle and framing. "
            "Match the light and skin texture so it looks like one real, untouched photo. Do not blur the background. Output one photo, never a grid or a sheet." + (f" {notes}" if notes else ""))


def swap_prompt(avatars, notes=""):
    if len(avatars) == 1:
        p = "Replace the main person in the video with the person in @image1."
    else:
        p = "Replace the people in the video with the people in the photos, main person first: " + ", ".join(f"@image{i + 1}" for i in range(len(avatars))) + "."
    return p + " If a photo is a character sheet with several panels, it shows one person: use it only for that person's look. Keep each face and outfit exactly as in the photo, at every angle. Keep the motion, timing, background and sound." + (f" {notes}" if notes else "")
