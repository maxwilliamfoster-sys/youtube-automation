"""Turn a narrated script into a timed 3D shot list.

1. sentences and word timings (shared with cartoon.planner)
2. the free LLM chain storyboards each sentence as 1-3 beats: where, who, doing what, or a
   clue close-up. It is only offered locations the no-repeat rule leaves free.
3. every beat is checked against fixed vocabularies, the free list and the legal rules;
   sentences it got wrong (or all of them, when no LLM answers) are storyboarded by rules
4. beats become shots of about 2 seconds, cut on spoken words, with the camera angle
   changing every time

Legal rules are cartoon.planner's: on-screen text only repeats the script; nobody who is only
suspected, charged or cleared looks like a villain; "shadow" is an unidentified culprit or
someone convicted; "convict" only once the script says so. No violence, weapons, injuries,
bodies or children exist in the vocabulary.
"""
import json
import random
import re
import zlib

from cartoon.planner import (CLEARED_RE, CONVICTED_RE, ICON_EXTRA, ICON_RULES, LABEL_RE, _cue_index, _flat, align_times,
                             is_convicted, norm, risky_sentence, split_sentences)

from . import catalogue, setting

ROLES = ("man", "woman", "elder_man", "elder_woman", "police", "policewoman", "detective", "judge", "lawyer", "scientist",
         "reporter", "shopkeeper", "worker", "farmer", "nurse", "soldier", "sailor", "clerk", "priest", "shadow", "convict")
CIVILIANS = {"man", "woman", "elder_man", "elder_woman", "shopkeeper", "worker", "farmer", "nurse", "soldier", "sailor", "clerk", "priest"}
ACTIONS = ("stand", "walk", "walk_in", "walk_away", "run", "sneak", "point", "shrug", "talk", "phone", "read", "hold", "carry",
           "write", "think", "look_around", "look_up", "crouch", "dig", "knock", "wave", "cheer", "slam", "hands_up",
           "arms_crossed", "head_hands", "nod")
MOODS = ("neutral", "happy", "sad", "worried", "shocked", "angry", "sly", "thinking")
GESTURES = {"point", "slam", "knock", "wave", "cheer", "hands_up", "shrug", "nod"}   # land on the beat's word
GUILTY_LOOKS = {"sneak", "dig", "run", "carry", "hands_up", "slam"}
VILLAIN_MOODS = {"sly", "angry"}
OFFICIALS = {"police", "policewoman", "detective", "judge", "lawyer", "scientist", "reporter"}

# clue object -> words it belongs to (on top of its own name). It may only appear while the
# narrator says one of them.
CLUES = {
    "phone": r"phones?|mobile|text(?:ed|s)?|messages?|app|online", "telephone": r"called|calls?|rang|phoned?|telephone\w*|999|911",
    "letter": r"letters?|notes?|wrote|written|envelope|mail\w*|posted|sent", "document": r"documents?|statement|warrant|papers?|forms?|contract|will|signed|law",
    "report": r"reports?|files?|records?|case|investigation|findings", "newspaper": r"newspapers?|headlines?|press|media|reported|papers?|news",
    "book": r"books?|novel|author|bible|read", "diary": r"diar\w*|journal|wrote|notebook", "map": r"maps?|miles|area|county|route|where|region|located",
    "photo": r"photos?|photograph\w*|pictures?|images?|portrait|face|identif\w*|recogni[sz]\w*", "key": r"keys?|lock\w*|unlock\w*|door",
    "watch": r"watch|minutes|time|seconds", "clock": r"clock|hours?|minutes?|midnight|\d+ ?[ap]m|night|morning|time|o'clock",
    "calendar": r"days?|weeks?|months?|years?|date|decades?|january|february|march|april|may|june|july|august|september|october|november|december|(?:1[89]|20)\d\d|later|anniversary",
    "bag": r"bags?|handbag|purse|briefcase|belongings", "backpack": r"backpacks?|rucksack|bag|hik\w*|gear", "suitcase": r"suitcases?|luggage|packed|travell\w*|holiday|trip|left",
    "money": r"money|cash|£\S*|\$\S*|pounds|dollars|debts?|paid|ransom|insurance|stole\w*|rob\w*|fortune|reward", "coins": r"coins?|gold|change|treasure|gambl\w*",
    "ring": r"rings?|wedding|engaged|married|marriage|wife|husband|jewel\w*", "jewels": r"jewel\w*|necklace|pearls|diamonds?|gems?",
    "camera": r"cameras?|photograph\w*|filmed|pictures?", "cctv": r"cctv|footage|cameras?|recorded|seen|spotted|surveillance",
    "tv": r"tv|television|broadcast\w*|news|appeal\w*|watched", "radio": r"radio|broadcast\w*|heard|signal", "computer": r"computers?|online|internet|emails?|database|website|software|files?",
    "laptop": r"laptops?|online|internet|emails?|website|computers?", "floppy": r"floppy|disks?|discs?|metadata", "cassette": r"tapes?|cassettes?|recordings?|recorded|audio|voice",
    "dna": r"dna|genetic\w*|genealog\w*|forensic\w*|profile|match\w*", "vial": r"samples?|tests?|tested|lab\w*|poison\w*|toxicolog\w*|chemical\w*|forensic\w*",
    "fingerprint": r"fingerprints?|prints?|identif\w*|match\w*", "magnifier": r"clues?|evidence|investigat\w*|search\w*|examin\w*|detectives?|looked|inquir\w*|found|trace\w*",
    "footprints": r"footprints?|tracks|footsteps|trail|prints?", "tyre_tracks": r"tyres?|tires?|tracks|drove|vehicle", "boot": r"boots?|footwear", "shoe": r"shoes?|trainers?|sneakers?|footwear",
    "coat": r"coat|jacket|clothes|clothing|dressed|wearing|jumper|shirt|uniform", "hat": r"hat|cap|disguise\w*", "glove": r"gloves?|hands?",
    "torch": r"torch\w*|flashlight|dark\w*|light", "shovel": r"dug|dig\w*|buried|spade|shovel|excavat\w*|garden\w*", "rope": r"ropes?|climb\w*|tied", "ladder": r"ladder|climb\w*|roof|window",
    "crowbar": r"crowbar|forced|broke in|break-in|burgl\w*|broken into", "padlock": r"locked|padlock\w*|lock\w*|secure|sealed|shut", "safe": r"safe|vault|valuables|robb\w*|bank|locked",
    "gavel": r"court\w*|trials?|judge|jury|guilty|sentenc\w*|verdict|convicted|acquitted|pleaded|appeal|ruled|overturned|tried",
    "handcuffs": r"arrest\w*|custody|handcuff\w*", "bottle": r"bottles?|drink\w*|alcohol|drunk|wine|beer|whisky|pub|bar",
    "pills": r"pills?|drugs?|tablets?|medic\w*|poison\w*|overdose|prescri\w*|dose", "cup": r"cups?|tea|coffee|mug|breakfast|drink", "cigarette": r"cigarettes?|smok\w*|cigar",
    "food": r"food|meals?|dinner|lunch|supper|ate|eating|restaurant|breakfast|kitchen", "parcel": r"parcels?|packages?|box(?:es)?|delivered|delivery|sent", "crate": r"crates?|box(?:es)?|cargo|storage|stored",
    "ticket": r"tickets?|train|bus|flight|travell\w*|journey|trip", "passport": r"passports?|abroad|fled|country|identity|citizen|border", "wallet": r"wallet|purse|cards?|bank|cash|identity|id",
    "stamp": r"stamp\w*|approved|official|post office", "car": r"cars?|drove|driv\w*|vehicle|parked|taxi", "police_car": r"police|patrol|officers?|squad", "van": r"vans?|lorry|truck|delivery", "bus": r"bus(?:es)?|minibus",
    "bike": r"bikes?|bicycle|cycl\w*", "boat": r"boats?|ship|sail\w*|yacht|ferry|fish\w*", "plane": r"planes?|flight|flew|aircraft|airport|pilot|jet", "train": r"trains?|railway|station|carriage",
    "house": r"homes?|houses?|flat|lived|neighbou?r\w*", "tent": r"tents?|camp\w*", "tree": r"trees?|woods?|forest|woodland", "fire": r"fires?|burn\w*|blaze|smoke|flames|arson",
    "flowers": r"flowers?|tribute\w*|funeral|grave|memory|mourn\w*|remember\w*|garden", "candle": r"candles?|vigil|memory|remember\w*|pray\w*|died|mourn\w*",
    "painting": r"paintings?|art\w*|portrait|gallery|museum|canvas", "question": r"\?|why|how|who|mystery|unknown|unanswered|unsolved|never|nobody|no one|what happened|strange|puzzl\w*|unexplained|vanish\w*|disappear\w*|secret|motive",
    "badge": r"police|sheriff|officers?|badge|detectives?|inspector|fbi|sergeant|force", "dog": r"dogs?|puppy|pet|walker",
}
CLUES["bone_box"] = r"box(?:es)?|remains|stored"
CUFFS_RE = re.compile(r"\b(arrest\w*|custody|handcuff\w*)\b", re.I)   # not "captured": a flash captures a face

MOOD_RULES = [(r"unsolved|(?:never|not|nobody|no one)(?: been)? (?:solved|explained)", "thinking"), (r"shock\w*|stunn\w*|realis\w*|twist|suddenly|horrif\w*", "shocked"), (r"died|death|killed|murder\w*|grie\w*|mourn\w*|funeral|tragic|lost", "sad"),
              (r"missing|vanish\w*|disappear\w*|worr\w*|fear\w*|search\w*|alarm\w*|never came", "worried"),
              (r"solved|celebrat\w*|finally|breakthrough|happy|loved|smil\w*", "happy"), (r"why|how|mystery|unknown|theor\w*|puzzl\w*|unexplained|\?", "thinking")]
ACTION_RULES = [(r"called|calls?|rang|phoned?", "phone"), (r"wrote|writ\w*|signed", "write"), (r"walk\w*|left|set off|headed", "walk"), (r"ran|fled|escap\w*|chas\w*", "run"),
                (r"dug|digging|buried", "dig"), (r"knock\w*|door", "knock"), (r"search\w*|looked", "look_around"), (r"found|discover\w*", "crouch"),
                (r"read|letters?|reports?|files?", "read"), (r"why|how|mystery|unknown|theor\w*", "think"), (r"point\w*|suspect\w*|identif\w*", "point"),
                (r"said|told|claimed|insisted|explained|asked|announced|appeal\w*", "talk"), (r"nobody|no one|never|nothing", "shrug")]
WHO_RULES = [(r"judge|sentenced|ruled", "judge"), (r"priest|vicar|reverend|clergyman|pastor|bishop", "priest"), (r"lawyers?|barrister|prosecut\w*|defen[cs]e|jury|trial|court", "lawyer"), (r"scientists?|forensic\w*|dna|lab\w*|autopsy", "scientist"),
             (r"reporters?|journalists?|news\w*|headlines?|media|press", "reporter"), (r"detectives?|investigat\w*|inspector|case", "detective"), (r"police|officers?|arrest\w*|sergeant|constable|patrol", "police"),
             (r"farmer", "farmer"), (r"doctors?|nurse\w*|hospital", "nurse"), (r"soldiers?|army|military|troops", "soldier"), (r"sailors?|captain|fisherm[ae]n|crew", "sailor"),
             (r"shopkeeper|landlord|owner|cashier", "shopkeeper"), (r"postmaster|clerk|teller|receptionist", "clerk"), (r"builders?|workm[ae]n|workers?|driver|mechanic", "worker"),
             (r"grandmother|elderly woman|old woman", "elder_woman"), (r"grandfather|elderly|old man|pensioner", "elder_man"),
             (r"she|her|woman|girl|mother|wife|daughter|sister|girlfriend|mum", "woman"), (r"he|his|him|man|boy|father|husband|son|brother|boyfriend|dad", "man")]
COMPANY_RE = re.compile(r"\b(met|with|told|asked|friends?|troop|group|family|colleagues?|neighbou?rs?|witness\w*|couple|together|they)\b", re.I)
WEAK_CLUES = {"house", "bone_box", "map", "calendar", "report", "question", "clock", "coat", "hat", "watch", "torch"}
ARMY_RE = re.compile(r"\b(soldiers?|army|military|troops|regiment|barracks|war|marines?|navy|veteran|airm[ae]n|air force|raf|squadron|bomber|pilots?)\b", re.I)
# a costume is a job: it is only worn once the story has said a word that calls for it
JOBS = {
    "worker": r"builders?|workm[ae]n|workers?|labourers?|construction|drivers?|mechanics?|engineers?|miners?|demoli\w*|factory|roadworks?|excavat\w*|dug|digging|dredg\w*"
              r"|repair\w*|lorry|truck\w*|electrician|plumber|carpenter|roofer|renovat\w*|foundations",
    "farmer": r"farm\w*|shepherd|rancher|crops?|cattle|livestock",
    "nurse": r"nurses?|hospital\w*|doctors?|midwi\w+|medic\w*|clinic|ambulance|paramedics?|patients?|surge\w*|poison\w*|carer",
    "sailor": r"sail\w*|ships?|boats?|captain|crew|fisherm\w*|harbou?r|navy|yacht|ferry|coastguard|lifeboat|trawler",
    "shopkeeper": r"shop\w*|stores?|landlord|landlady|owners?|cashier|bar(?:man|maid|tender)|pubs?|cafe|waiters?|waitress|market|restaurant|till|sold|bought|business",
    "clerk": r"clerk|teller|reception\w*|banks?|post ?(?:office|master|mistress)|office\w*|secretary|accountant|officials?|registrar|librarian|hotel|manager|records?|files?"
             r"|company|solicitor|teacher|school|letters?|council|passport|airport",
    "scientist": r"forensic\w*|dna|lab\w*|tests?|tested|scien\w*|autops\w*|post-mortem|samples?|experts?|patholog\w*|evidence|examin\w*|analys\w*|profile|research\w*"
                 r"|fingerprint\w*|toxicolog\w*|genetic\w*|genealog\w*|professor",
    "reporter": r"news\w*|press|media|report\w*|journal\w*|headlines?|tv|television|broadcast\w*|radio|appeal\w*|public\w*|nation\w*|labell?ed|announced|declared"
                r"|famous|infamous|notorious|world|interview\w*|documentar\w*|podcast\w*|dubbed|known as",
}
JOBS_RE = {role: re.compile(rf"\b(?:{p})\b", re.I) for role, p in JOBS.items()}
COURT_RE = re.compile(r"\b(?:court\w*|trials?|tried|judges?|jury|jurors?|verdict|sentenc\w*|guilty|acquit\w*|plead\w*|pled|convict\w*|appeal\w*|lawyers?|barristers?|prosecut\w*|defen[cs]e"
                      r"|inquest|coroner\w*|ruled|magistrates?|life in prison|jailed|testif\w*|charge[ds]?)\b", re.I)
PRIEST_RE = re.compile(r"\b(?:[Pp]riest|[Vv]icar|[Rr]everend|[Cc]lergym[ae]n|pastor|bishop|Father (?!Christmas)[A-Z][a-z]+)\b")   # "Father Francis", not "her father"
DEAD_RE = re.compile(r"\b(?:died|dead|death|killed|murder\w*|body|remains|strangled|stabbed|shot)\b", re.I)
POLICE_ROOMS = {"evidence_store", "records_archive", "map_room", "detectives_office", "control_room"}
SUBJECT_RE = re.compile(r"(?:He|She)\b(?!\s+(?:was|were|is|had been|has been|remains?)\b)")
SHADOW_RE = re.compile(r"\b(killer|murderer|attacker|thief|thieves|robbers?|burglar|kidnapper|stranger|intruder|someone|culprit|whoever)\b", re.I)


# ---------- storyboard by the LLM ----------
SYSTEM = """You are the director of an animated 3D true-crime short. Act out the narration like a film: the viewer should follow the story with the sound off. Each numbered sentence gets 1-3 beats (short: 1, long: 2 or 3). A beat starts on a word of that sentence and shows exactly what is said there.

Reply ONLY with JSON: {"scenes":[{"s":1,"beats":[{"word":"first word of the beat","place":"...","actors":[{"role":"police","action":"knock","mood":"worried"}]},{"word":"letter","clue":"letter","tag":"May 1984"}]}]}
A beat has EITHER place + actors OR a clue, never both.

place (ONLY these are available today): %(places)s
role: %(roles)s   (add 2 for a different person of the same kind: man2, woman2)
action: %(actions)s
mood: %(moods)s
clue (a close-up of one object; ONLY one of these words, never other text): %(clues)s

Rules:
- Use 5 to 7 different places over the whole video. Stay 1-3 sentences in a place, then move. Choose the place where that part really happened; when it is not in the list, choose the closest one that is. Never use a building site, farm, harbour, warehouse or other particular place the narration never mentions: stay where you are instead. Start somewhere striking.
- 1 or 2 actors per beat (3 at most). They DO something: walk, knock, dig, phone, read, point, look_around. Avoid "stand". Keep the same role for the same person all the way through, and never give two people the same role: a husband and a kidnapper are man and man2. Give people their real job: a sergeant or constable is police, not soldier.
- At least every second sentence has one clue beat, for an object the sentence talks about. tag = 1-3 words copied EXACTLY from the sentence (a date, name, number or place).
- "word" is copied from that sentence. Beats are in spoken order.
- A costume is a job. Use worker, farmer, nurse, sailor, shopkeeper, clerk, scientist, reporter, soldier or priest ONLY for somebody the narration gives that job. judge and lawyer appear ONLY in a court, on a sentence about the court. Everybody else is man, woman, elder_man or elder_woman.
- The main person keeps the same role on every sentence about them, also when it only says "he" or "she": a priest stays priest, he never turns into a detective.
- Places, streets and uniforms must suit the country and the time of the case.
- NEVER show violence, weapons, injuries, blood or bodies. Victims appear only alive in everyday moments. Never draw children: show a clue instead. From the moment a sentence says the victim is dead or has been found, the victim is not in the picture: show the finder, the police, or a clue.
- shadow = an unidentified culprit, or someone a court has convicted. convict = someone convicted, after the script says so.
- Anyone only suspected, questioned, arrested, charged, tried, released or cleared is an ordinary man or woman, neutral or worried. Never shadow, convict, sly, angry or sneaking."""


def _llm(title, sentences, places, feedback="", where=""):
    """The bot's own free LLM chain (Groq primary -> Groq siblings -> Gemini)."""
    from story_generator import _groq_call  # lazy: the renderer stays importable on its own
    from config import GROQ_API_KEY, GROQ_MODEL
    from groq import Groq
    system = SYSTEM % {"places": ", ".join(places), "roles": ", ".join(ROLES), "actions": ", ".join(ACTIONS),
                       "moods": ", ".join(MOODS), "clues": ", ".join(CLUES)}
    user = f"Case: {title}\n" + (f"Where it happened: {where}\n" if where else "") + "\n" + "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))
    if feedback:
        user += f"\n\nA reviewer refused the last storyboard. Fix this: {feedback}"
    resp = _groq_call(Groq(api_key=GROQ_API_KEY), model=GROQ_MODEL, temperature=0.5, max_tokens=4000,
                      messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    m = re.search(r"\{.*\}", resp.choices[0].message.content or "", re.S)
    return (json.loads(m.group(0)) if m else {}).get("scenes") or []


# ---------- checks ----------
def clue_fits(clue, sentence):
    """True when the sentence says something this object shows."""
    if clue not in CLUES:
        return False
    if clue == "handcuffs":
        return bool(CUFFS_RE.search(sentence))
    if clue == "question" and "?" in sentence:
        return True
    pats = [CLUES[clue]] + [p for p, ic in ICON_RULES if ic == clue] + ([ICON_EXTRA[clue]] if clue in ICON_EXTRA else [])
    return any(re.search(rf"(?<!\w)(?:{p})(?!\w)" if p is CLUES[clue] else p, sentence, re.I) for p in pats)


def clean_tag(tag, sentence):
    """The tag if it is 1-3 words copied from the sentence, else ''."""
    tag = str(tag or "").strip().strip(".,;:!?\"'")
    ok = 0 < len(tag.split()) <= 3 and len(tag) <= 18 and _flat(tag) and f" {_flat(tag)} " in f" {_flat(sentence)} "
    return tag.upper() if ok else ""


def before_mobiles(script, sentence):
    """True when this sentence happens before mobile phones: the last year said by then (or the
    first one in the story) is before 1998. Muriel McKay's 1969 kidnapper once held a smartphone."""
    said = script[:script.find(sentence) + len(sentence)] if sentence in script else ""
    years = [int(y) for y in re.findall(r"\b(?:1[89]|20)\d\d\b", said)][-1:] or \
            [int(y) for y in re.findall(r"\b(?:1[89]|20)\d\d\b", script)][:1]
    return bool(years) and years[0] < 1998


PAPERS = ("newspaper", "letter", "diary", "book", "map", "photo", "document", "report")
CARRIED = {"bag": "bag", "handbag": "bag", "purse": "bag", "briefcase": "suitcase", "backpack": "backpack", "rucksack": "backpack", "suitcase": "suitcase",
           "parcel": "parcel", "package": "parcel", "torch": "torch", "camera": "camera", "book": "book", "map": "map", "letter": "letter", "flowers": "flowers"}
CARRIES_RE = re.compile(r"\b(?:with|carr(?:y|ied|ying)|holding|held|took|packed|grabbed)\s+(?:his|her|their|a|an|the|some)\s+(?:\w+\s+)?(" + "|".join(CARRIED) + r")\b", re.I)
# nobody smiles on a line like this
GRIM_RE = re.compile(r"\b(died|dead|death|killed|murder\w*|missing|vanish\w*|disappear\w*|body|remains|buried|victims?|funeral|grie\w*|mystery|unsolved|robb\w*|stolen"
                     r"|(?:never|not|nobody|no one)\b[^.]{0,30}\b(?:solved|found|seen|saw|caught|heard from|explain\w*|came|knew|knows))\b", re.I)

# what fits in a hand; anything bigger (a car, a safe, a fire) is only ever shown on its own
HOLDABLE = {"phone", "handset", "letter", "document", "report", "newspaper", "book", "diary", "map", "photo", "key", "watch", "bag", "backpack", "suitcase",
            "money", "ring", "jewels", "camera", "radio", "floppy", "cassette", "vial", "torch", "magnifier", "parcel", "ticket", "cup", "badge", "bottle",
            "pills", "flowers", "fingerprint", "padlock", "passport", "wallet", "gavel", "candle", "glove"}


def clean_actor(ad, sentence, script, convicted):
    """One actor forced into the vocabulary and the legal rules (None if unusable)."""
    if not isinstance(ad, dict):
        return None
    m = re.fullmatch(r"([a-z_]+?)([23]?)", str(ad.get("role") or "").lower().strip())
    role, n = (m.group(1), m.group(2)) if m and m.group(1) in ROLES else ("man", "")
    action = ad.get("action") if ad.get("action") in ACTIONS else "stand"
    mood = ad.get("mood") if ad.get("mood") in MOODS else "neutral"
    risky = risky_sentence(sentence, script, convicted)
    if (role == "shadow" and risky) or (role == "convict" and (not convicted or CLEARED_RE.search(sentence))):
        role, mood, action = "man", "neutral", "stand"
    if role == "soldier" and not ARMY_RE.search(script):      # an "acting sergeant" is a police officer
        role = "police" if re.search(r"\b(police|officers?|sergeant|constable|pc)\b", script, re.I) else "man"
    if role == "priest" and not PRIEST_RE.search(script):
        role = "man"
    if role == "shadow" and not convicted and not SHADOW_RE.search(script):
        # no culprit in this story (an accident, a disappearance): a lurking figure would invent one
        role, n, mood, action = "detective", "", "thinking", "think"
    if role in CIVILIANS:
        if risky and mood in VILLAIN_MOODS:
            mood = "neutral"
        if (risky and action in GUILTY_LOOKS) or action == "sneak":
            action = "stand"
    hold = str(ad.get("hold") or "")
    hold = hold if hold in HOLDABLE and clue_fits(hold, sentence) else None
    if action == "phone":
        hold = "handset" if before_mobiles(script, sentence) else "phone"
    elif action == "dig":
        hold = "shovel"
    elif action in ("read", "write") and hold not in PAPERS:      # the paper the sentence names, else a plain one
        hold = next((p for p in PAPERS if re.search(rf"\b{p}s?\b", sentence, re.I)), "report" if action == "read" else "document")
    elif hold is None and action in ("walk", "walk_in", "walk_away", "run", "carry", "hold", "stand"):
        m = CARRIES_RE.search(sentence)
        hold = CARRIED.get(m.group(1).lower()) if m else None
    if mood == "happy" and GRIM_RE.search(sentence):
        mood = "sad" if role in CIVILIANS else "neutral"
    if hold == "parcel" and action in ("crouch", "sneak"):    # bent double, the arms cannot reach round a box
        hold = None
    return {"id": role + n, "role": role, "action": action, "mood": mood, "hold": hold}


COURT = ("courtroom", "court_steps", "jury_room")
STAFF_ONLY = ("evidence_store", "forensic_lab")
OUTSIDERS = {"worker", "farmer", "shopkeeper", "sailor", "nurse", "priest"}


def suit_the_place(beat, sentence=""):
    """Nobody digs indoors or phones in court, and the faceless figure is never drawn at court: it would point at whoever is on trial."""
    court = beat["place"] in COURT
    for ac in beat["actors"]:
        if beat["place"] in STAFF_ONLY and ac["role"] in OUTSIDERS:      # a hard hat among the evidence shelves (live video, 2026-12-23)
            used = {x["id"] for x in beat["actors"]}
            role = next(r for r in ("police", "detective", "policewoman", "scientist") if r not in used)
            ac.update(id=role, role=role)
        if ac["action"] == "dig" and beat["place"] in catalogue.INDOOR:
            ac.update(action="look_around", hold=None)
        if court and ac["role"] == "shadow":
            stand_in = ("lawyer", "judge") if not sentence or COURT_RE.search(sentence) else ("detective", "police")      # robes only on a line about the court
            ac.update(role=stand_in[any(o["role"] == stand_in[0] for o in beat["actors"])], action="talk", hold=None, mood="neutral")
        if court and ac["action"] == "phone":
            ac.update(action="talk", hold=None)


def belongs(role, place, sentence, said):
    """True when this costume makes sense here. said = the script up to the end of this sentence."""
    if role in ("judge", "lawyer"):
        return place in COURT and bool(COURT_RE.search(sentence))
    if role == "priest":
        return bool(PRIEST_RE.search(said))
    if role in JOBS_RE:
        return bool(JOBS_RE[role].search(said)) and (role in ("scientist", "clerk", "reporter") or place not in POLICE_ROOMS)
    return True


def _anybody(sentence, who):
    """An ordinary man or woman: the first one the sentence names ("her father" is a man), else the last one spoken of."""
    m = re.search(r"\b(?:(she|woman|girl|mother|wife|daughter|sister|girlfriend|mum)|(he|man|boy|father|husband|son|brother|boyfriend|dad))\b", sentence, re.I)
    return ("woman" if m.group(1) else "man") if m else who if who in ("man", "woman") else "man"


def _names(role, sentence):
    """The sentence itself says this kind of person."""
    role = {"policewoman": "police"}.get(role, role)
    return any(r == role and re.search(rf"(?<!\w)(?:{p})(?!\w)", sentence, re.I) for p, r in WHO_RULES)


def dress(beat, sentence, said, script, convicted, state, room):
    """Everybody in the beat wears what the story says they are, and "he" is still the person the last
    sentence was about. room(place) = may the video go there. Runs before the place is settled."""
    if not beat["actors"]:
        return

    def recast(ac, role):
        ac.update(clean_actor({**ac, "role": role}, sentence, script, convicted))

    first, lead = beat["actors"][0], state.get("lead")
    if PRIEST_RE.search(" ".join(sentence.split()[:4])) and first["role"] in ("man", "elder_man") and "priest" not in [x["role"] for x in beat["actors"]]:
        recast(first, "priest")
    elif lead and SUBJECT_RE.match(sentence) and not GRIM_RE.search(sentence) and not DEAD_RE.search(said):
        stranger = first["role"] in OFFICIALS and not _names(first["role"], sentence)
        if stranger or (lead == "priest" and first["role"] in ("man", "elder_man")):
            recast(first, lead)
            if stranger and beat["place"] in POLICE_ROOMS | set(COURT):      # nor does he stand in the detective's office
                beat["place"] = next((p for p in WORKPLACE.get(lead, ()) if p in state["places"]), None) or state["place"] or beat["place"]
    for ac in beat["actors"]:
        if belongs(ac["role"], beat["place"], sentence, said):
            continue
        if ac["role"] in ("judge", "lawyer") and COURT_RE.search(sentence):
            court = next((p for p in COURT if p in state["places"]), None) or next((p for p in COURT if room(p)), None)
            if court:
                beat["place"] = court
                continue
        recast(ac, "detective" if beat["place"] in POLICE_ROOMS | {"interview_room", "forensic_lab", "search_field"}
               else _anybody(sentence, state["who"]))
    beat["actors"] = list({ac["id"]: ac for ac in reversed(beat["actors"])}.values())[::-1]       # one of each


def fallback_place(wanted, sentence, state):
    """The video has all the places it may use: go back to the one that fits best, outdoors for an outdoor line."""
    inside = wanted in catalogue.INDOOR
    alike = [n for n in reversed(state["places"]) if (n in catalogue.INDOOR) == inside and n not in COURT]
    named = best_place(sentence, state["places"])
    if named and (named in catalogue.INDOOR) == inside:
        return named
    return next(iter(alike), None) or named or state["place"]


def clean_beats(raw, sentence, toks, span, script, convicted, free):
    """The LLM's beats for one sentence, checked. [] when nothing usable is left."""
    a, b = span
    out, last = [], a - 1
    for k, bt in enumerate(raw["beats"] if isinstance(raw, dict) and isinstance(raw.get("beats"), list) else []):
        if not isinstance(bt, dict) or len(out) == 3:
            continue
        bt = {**bt, "place": str(bt.get("place") or ""), "clue": str(bt.get("clue") or "")}
        cue = a if not out else _cue_index(bt.get("word"), toks, span, None)
        if cue is None or cue <= last:
            cue = max(last + 1, a + (b - a) * k // max(2, len(raw["beats"])))
        if cue >= b:
            continue
        beat = {"cue": cue, "place": bt.get("place") if bt.get("place") in free else None, "actors": [], "clue": None, "tag": ""}
        if bt.get("clue") in CLUES and clue_fits(bt["clue"], sentence):
            beat["clue"], beat["tag"] = bt["clue"], clean_tag(bt.get("tag"), sentence)
            if beat["clue"] == "phone" and before_mobiles(script, sentence) and clue_fits("telephone", sentence):
                beat["clue"] = "telephone"
        else:
            seen = set()
            for ad in (bt.get("actors") if isinstance(bt.get("actors"), list) else [])[:3]:
                ac = clean_actor(ad, sentence, script, convicted)
                if ac and ac["id"] not in seen:
                    seen.add(ac["id"])
                    beat["actors"].append(ac)
            if not beat["actors"]:
                continue
        out.append(beat)
        last = cue
    return out


# ---------- storyboard by rules ----------
def _first(rules, text, default=None):
    return next((v for p, v in rules if re.search(rf"(?<!\w)(?:{p})(?!\w)", text, re.I)), default)


def best_place(sentence, free, used=()):
    """The free location this sentence's words point to most, or None."""
    # "Police searched the woods" is in the woods: a police building only wins when nothing else is named
    scored = [(catalogue.says(catalogue.PLACES[n], sentence) - 0.4 * (n in used) - 0.05 * n.startswith("police_"), -i, n) for i, n in enumerate(free)]
    top = max(scored, default=(0, 0, None))
    return top[2] if top[0] > 0.5 else None


WORKPLACE = {"judge": ("courtroom", "court_steps", "jury_room"), "lawyer": ("courtroom", "court_steps", "jury_room"), "scientist": ("forensic_lab",),
             "nurse": ("hospital_ward",), "priest": ("church_inside", "churchyard"), "farmer": ("farmyard", "hay_field", "barn_inside", "country_lane"), "sailor": ("harbour", "ship_cabin", "seaside_prom")}
DIG_SITES = ("search_field", "churchyard", "woodland", "hay_field", "moor", "allotment", "farmyard", "building_site", "quarry")


def rule_beats(i, sentence, toks, span, script, convicted, free, state, rnd):
    """Keyword storyboard for one sentence."""
    a, b = span
    named = best_place(sentence, free, state["places"])
    if named and (state["stay"] >= 1 or named != state["place"]) and not (state["stay"] == 1 and len(state["places"]) >= catalogue.MAX_PLACES):
        place = named
    elif state["place"] is None or (state["stay"] >= 1 and len(state["places"]) < catalogue.MAX_PLACES):
        place = next((n for n in state["neutral"] if n in free and n not in state["places"]), state["place"] or free[0])
    else:
        place = state["place"]
    mood = _first(MOOD_RULES, sentence, "neutral")
    role = _first(WHO_RULES, sentence, state["who"])
    act = _first(ACTION_RULES, sentence, rnd.choice(["talk", "think", "look_around", "walk"]))
    home = DIG_SITES if act == "dig" else WORKPLACE.get(role, ())
    if home and place not in home and (act == "dig" or role in ("judge", "lawyer") or not named):
        known = [n for n in home if n in state["places"]]
        room = len(state["places"]) < catalogue.MAX_PLACES
        place = next(iter(known), None) or next((n for n in home if room and n in free), None) or place
    if SHADOW_RE.search(sentence) and not risky_sentence(sentence, script, convicted):
        role = "shadow"
    main = clean_actor({"role": role, "action": act, "mood": mood}, sentence, script, convicted)
    actors = [main]
    if role in ("detective", "police", "reporter", "lawyer", "judge") and rnd.random() < 0.6:
        other = {"detective": "police", "police": "detective", "reporter": "woman", "lawyer": "judge", "judge": "lawyer"}[role]
        actors.append(clean_actor({"role": other, "action": rnd.choice(["nod", "talk", "read", "think"]), "mood": mood}, sentence, script, convicted))
    elif len(actors) == 1 and role != "shadow" and COMPANY_RE.search(sentence):
        actors.append(clean_actor({"role": "man2" if role == "man" else "man", "action": rnd.choice(["talk", "nod", "point"]), "mood": mood},
                                  sentence, script, convicted))
    state["who"] = role if role in CIVILIANS else state["who"]
    beats = [{"cue": a, "place": place, "actors": actors, "clue": None, "tag": ""}]
    extra = rule_clue(sentence, toks, span, state)
    return beats + [dict(extra, place=place)] if extra else beats


def rule_clue(sentence, toks, span, state):
    """A clue close-up for this sentence, on the word that names the object (None if it has none)."""
    a, b = span
    lab = LABEL_RE.search(sentence)
    fresh = [c for c in CLUES if c not in state["clues"][-6:] and c not in WEAK_CLUES and clue_fits(c, sentence)]
    # the object the sentence names beats one it only hints at ("cash" = money before "case" = report)
    clue = next((c for c in fresh if re.search(rf"\b{c.replace('_', ' ')}", sentence, re.I)), None) or next(iter(fresh), None) or ("calendar" if lab and clue_fits("calendar", sentence) else None) \
        or ("question" if clue_fits("question", sentence) and "question" not in state["clues"][-6:] else None)
    if not clue or b - a < 6:
        return None
    hit = next((k for k in range(a + 2, b - 1) if clue_fits(clue, toks[k].strip(".,;:!\"'()"))), a + (b - a) // 2)
    state["clues"].append(clue)
    return {"cue": hit, "place": None, "actors": [], "clue": clue, "tag": clean_tag(lab.group(1), sentence) if lab else ""}


# ---------- shots ----------
OPENING = ("medium", "low")        # the first second has to stop the scroll: big and close
FIRST_LOOK = ("wide", "high", "low", "wide")
SOLO = ("medium", "close", "low", "ots", "close", "wide")
GROUP = ("wide", "medium", "low", "close", "ots", "high")
BIG_MOVES = {"walk", "run", "sneak", "carry", "dig", "crouch", "walk_away", "walk_in"}
MOVES = ("in", "none", "orbit", "in", "out", "pan")
SHOT_LEN, SHOT_MAX, SHOT_MIN = 2.2, 3.1, 0.85


class _Camera:
    """Picks an angle for each shot; never the same one twice running."""
    def __init__(self, rnd):
        self.rnd, self.i, self.last, self.seen = rnd, rnd.randrange(6), None, set()

    def pick(self, place, actors):
        new = place not in self.seen
        self.seen.add(place)
        pool = OPENING if self.last is None else FIRST_LOOK if new else GROUP if len(actors) > 1 else SOLO
        if not new and actors and actors[0]["action"] in BIG_MOVES:
            pool = ("medium", "low", "wide", "high")
        self.i += 1
        kind = next(k for k in (pool[(self.i + j) % len(pool)] for j in range(len(pool))) if k != self.last)
        self.last = kind
        return kind, MOVES[self.i % len(MOVES)]


def _pieces(t0, t1, times, a, b):
    """Cut [t0, t1] into shots of about SHOT_LEN on word starts between tokens a and b."""
    n = max(1, round((t1 - t0) / SHOT_LEN))
    if (t1 - t0) / n > SHOT_MAX:
        n += 1
    cuts = [t0]
    for k in range(1, n):
        want = t0 + (t1 - t0) * k / n
        near = min((times[i] - 0.06 for i in range(a, b)), key=lambda x: abs(x - want), default=want)
        cut = near if abs(near - want) < 0.6 else want
        if cut - cuts[-1] >= SHOT_MIN and t1 - cut >= SHOT_MIN:
            cuts.append(cut)
    return list(zip(cuts, cuts[1:] + [t1]))


def free_places(posts, region, zone=""):
    """Places the no-repeat rule leaves open and that exist in this part of the world, its own streets first."""
    free = [n for n in catalogue.free(posts) if n not in setting.banned(region, zone)]
    local = [n for n in free if n in setting.LOCAL]
    plain = setting.PLAIN_TOWNS if set(local) & setting.TOWNS else ()
    return local + [n for n in free if n not in local and n not in plain]


def show_the_country(beat, sentence, free, state):
    """A case abroad shows its own streets early: until it has, a beat standing somewhere its sentence
    never named moves to a local street. Courts, cells, labs and graves stay what they are."""
    local = [n for n in free if n in setting.TOWNS]
    here = beat["place"]
    if not local or set(state["places"]) & setting.TOWNS or here in local or beat["clue"] or not beat["actors"]:
        return
    if {a["role"] for a in beat["actors"]} & set(WORKPLACE) or any(a["action"] == "dig" for a in beat["actors"]):
        return
    if here and here == state["place"] and state["stay"] < 2:      # still where the story just put them: witnesses near the car park
        return
    if here is None or not catalogue.says(catalogue.PLACES[here], sentence):
        beat["place"] = best_place(sentence, local) or local[0]


def make_storyboard(script, title="", feedback="", log=print, posts=None, where=""):
    """The LLM's raw storyboard, {sentence index: scene}. {} when the LLM fails, and plan() then
    uses its rules. Needs no voice, so story_gate.py can check it before anything is made."""
    toks, spans = split_sentences(script)
    sentences = [" ".join(toks[a:b]) for a, b in spans]
    region, zone = setting.region(where, script), setting.zone(where, script)
    free = free_places(catalogue.load() if posts is None else posts, region, zone)
    raw = {}
    try:
        extra = {k: v for k, v in (("feedback", feedback), ("where", where)) if v}
        for k, r in enumerate(_llm(title, sentences, sorted(free), **extra)):
            if isinstance(r, dict):
                s = r.get("s")
                raw[int(s) - 1 if str(s).isdigit() else k] = r
        log(f"[Scene3D] LLM storyboard: {len(raw)} scenes for {len(sentences)} sentences")
    except Exception as e:      # any LLM failure -> the rule storyboard, never a lost video
        log(f"[Scene3D] LLM storyboard failed ({str(e)[:140]}) - using the rule storyboard")
        raw = {}
    return raw


def plan(script, word_timings, duration, title="", use_llm=True, log=print, posts=None, storyboard=None, where=""):
    """{"scenes" (one per sentence), "shots", "places", "cast", ...}. posts = the location
    memory (default: recent_locations.json). storyboard = one made earlier by make_storyboard():
    the same storyboard, title and memory always give the same pictures, whatever the timings."""
    posts = catalogue.load() if posts is None else posts
    region, zone = setting.region(where, script), setting.zone(where, script)
    free = free_places(posts, region, zone)
    toks, spans = split_sentences(script)
    times = align_times(toks, word_timings, duration)
    sentences = [" ".join(toks[a:b]) for a, b in spans]
    convicted = is_convicted(script)
    seed = f"{title or script[:40]}#{len(posts)}"
    rnd = random.Random(zlib.crc32(seed.encode()))

    raw = storyboard if storyboard is not None else {}
    if use_llm and storyboard is None:
        raw = make_storyboard(script, title, log=log, posts=posts, where=where)

    neutral = [n for n in catalogue.NEUTRAL if n in free]
    rnd.shuffle(neutral)
    neutral = [n for n in free if n in setting.TOWNS] + neutral      # plain narration abroad walks its own streets first
    state = {"place": None, "stay": 0, "places": [], "who": _first(WHO_RULES[-2:], script, "man"), "clues": [], "neutral": neutral, "lead": None}
    # keep one place free for the court when the story gets there: a judge must not end up standing in a field
    court = any(_first(WHO_RULES, s) in ("judge", "lawyer") for s in sentences) and any(n in free for n in WORKPLACE["judge"])
    limit = lambda place: catalogue.MAX_PLACES - (court and place not in WORKPLACE["judge"] and not set(state["places"]) & set(WORKPLACE["judge"]))
    scenes, n_llm = [], 0
    for i, (span, sent) in enumerate(zip(spans, sentences)):
        beats = clean_beats(raw.get(i), sent, toks, span, script, convicted, set(free))
        src = "llm" if beats else "rules"
        n_llm += bool(beats)
        # the LLM often forgets the close-ups: never two sentences running without one
        if beats and not any(x["clue"] for x in beats) and not (scenes and any(x["clue"] for x in scenes[-1]["beats"])):
            extra = rule_clue(sent, toks, span, state)
            if extra:
                beats = sorted([x for x in beats if x is beats[0] or abs(x["cue"] - extra["cue"]) > 2] + [extra], key=lambda x: x["cue"])
        beats = beats or rule_beats(i, sent, toks, span, script, convicted, free, state, rnd)
        said = " ".join(toks[:span[1]])
        room = lambda p: p in free and (p in state["places"] or len(state["places"]) < limit(p))
        lead = next((x["role"] for bt in beats for x in bt["actors"][:1] if x["role"] in CIVILIANS), None)
        for bt in beats:
            if bt["place"] and not catalogue.in_story(bt["place"], script):      # car park witnesses on a building site (sample, 2026-12-23)
                bt["place"] = state["place"]
            show_the_country(bt, sent, free, state)
            if bt["place"] is None:
                bt["place"] = (best_place(sent, free) if bt is beats[0] and bt["actors"] else None) or state["place"] \
                    or best_place(script, free) or next(iter(neutral), free[0])
            if bt["place"] not in state["places"] and len(state["places"]) >= limit(bt["place"]):
                bt["place"] = fallback_place(bt["place"], sent, state)
            dress(bt, sent, said, script, convicted, state, room)
            state["stay"] = state["stay"] + 1 if bt["place"] == state["place"] and bt is beats[0] else 0 if bt["place"] != state["place"] else state["stay"]
            state["place"] = bt["place"]
            suit_the_place(bt, sent)
            if bt["place"] not in state["places"]:
                state["places"].append(bt["place"])
            if bt["clue"] and src == "llm" and bt["clue"] not in state["clues"][-1:]:
                state["clues"].append(bt["clue"])
        lead = next((x["role"] for bt in beats for x in bt["actors"][:1] if x["role"] in CIVILIANS), lead)
        state["lead"] = lead or state["lead"]
        a, b = span
        scenes.append({"text": sent, "span": [a, b], "source": src, "beats": beats, "t0": 0.0 if i == 0 else max(0.0, times[a] - 0.1)})
    for s, nxt in zip(scenes, scenes[1:]):
        s["t1"] = nxt["t0"]
    scenes[-1]["t1"] = duration + 0.6

    _split_villains(scenes)
    used = [p for p in state["places"] if any(bt["place"] == p for sc in scenes for bt in sc["beats"])]
    places = _looks(used, sentences, scenes, posts, seed, rnd)
    shots, cast = _shots(scenes, times, rnd)
    for look in list(places.values()) + list(cast.values()):
        look["region"] = region
        look["zone"] = zone
    log(f"[Scene3D] plan: {len(scenes)} sentences ({n_llm} storyboarded by the LLM), {len(shots)} shots, "
        f"{len(places)} places ({zone or region}): {', '.join(places)}; {len(catalogue.locked(posts))} locked by the no-repeat rule")
    return {"scenes": scenes, "shots": shots, "places": places, "cast": cast, "duration": duration, "convicted": convicted,
            "tokens": toks, "seed": seed, "region": region, "zone": zone}


def _split_villains(scenes):
    """One face is never both the menacing one and the worried one: the LLM gave a kidnapper and the
    victim's husband the same "man" (3D sample, 2026-12-22). The menacing one becomes someone else."""
    actors = [x for sc in scenes for bt in sc["beats"] for x in bt["actors"] if x["role"] in CIVILIANS]
    bad = {x["id"] for x in actors if x["mood"] in VILLAIN_MOODS}
    for who in sorted(bad & {x["id"] for x in actors if x["mood"] in ("sad", "worried", "shocked")}):
        role = next(x["role"] for x in actors if x["id"] == who)
        taken = {x["id"] for x in actors}
        new = next((role + n for n in ("2", "3", "4", "") if role + n not in taken), None)
        for x in actors:
            if x["id"] == who and x["mood"] in VILLAIN_MOODS and new:
                x["id"] = new


def _looks(names, sentences, scenes, posts, seed, rnd):
    """Time of day, weather and seed for each place: what the words say, else something that
    differs from the place before it and from this place's last appearance."""
    out, prev = {}, None
    for name in names:
        said = " ".join(s["text"] for s in scenes if any(b["place"] == name for b in s["beats"]))
        inside = name in catalogue.INDOOR
        before, _ = catalogue.last_look(posts, name)
        time = next((t for t, w in catalogue.TIME_WORDS if t != before and re.search(rf"\b(?:{w})\b", said, re.I)), None)
        if time is None:
            nights = sum(p["time"] in ("night", "dusk") for p in out.values())
            pool = [t for t in catalogue.TIMES if t not in (prev, before) and not (nights >= 2 and t in ("night", "dusk"))]
            time = rnd.choice(pool)
        weather = "clear"
        if not inside:
            weather = next((w for w, p in catalogue.WEATHER_WORDS if re.search(rf"\b(?:{p})\b", said, re.I)), None) \
                or rnd.choices(["clear", "rain", "fog"], [8, 1, 1])[0]
        out[name] = {"name": name, "time": time, "weather": weather, "seed": f"{seed}/{name}"}
        prev = time
    return out


def _shots(scenes, times, rnd):
    """Beats -> timed shots. Also gives every scene the actors/props lists the gate reads."""
    cam, shots, cast, num, last_actors, last_place = _Camera(rnd), [], {}, 0, [], None
    for si, sc in enumerate(scenes):
        a, b = sc["span"]
        # a beat needs room for a shot; one that has none folds into its neighbour
        beats, starts = [], []
        for bt in sc["beats"]:
            t = sc["t0"] if not beats else times[bt["cue"]] - 0.08
            if beats and (t - starts[-1] < SHOT_MIN or sc["t1"] - t < SHOT_MIN):
                continue
            beats.append(bt)
            starts.append(t)
        sc["actors"], sc["props"] = [], []
        for k, (bt, t0) in enumerate(zip(beats, starts)):
            t1 = starts[k + 1] if k + 1 < len(beats) else sc["t1"]
            end = beats[k + 1]["cue"] if k + 1 < len(beats) else b
            tc = times[bt["cue"]]
            if bt["clue"]:
                num += 1
                if bt["place"] != last_place:       # nobody follows a close-up into a place they were not in
                    last_actors = []
                stop = t1 if t1 - t0 <= 2.6 or not last_actors else min(t1 - SHOT_MIN, t0 + 2.0)
                shots.append({"t0": t0, "t1": stop, "scene": si, "place": bt["place"], "kind": "insert", "move": "in", "actors": [],
                              "clue": {"name": bt["clue"], "tag": bt["tag"], "num": num}})
                sc["props"].append({"kind": "clue", "value": bt["clue"], "tag": bt["tag"], "cue": bt["cue"], "t": tc})
                cam.last = "insert"
                t0, actors = stop, [dict(x, action="think" if x["action"] in BIG_MOVES | GESTURES else x["action"], hold=None if x["action"] in BIG_MOVES else x["hold"]) for x in last_actors]
                if t1 - t0 < SHOT_MIN * 0.9:
                    continue
            else:
                actors = bt["actors"]
                for x in actors:
                    sc["actors"].append({"role": x["role"], "action": x["action"], "cue": bt["cue"], "t": tc})
                last_actors, last_place = actors, bt["place"]
            for x in actors:
                cast.setdefault(x["id"], {"role": x["role"]})
            for j, (u0, u1) in enumerate(_pieces(t0, t1, times, bt["cue"], end)):
                kind, move = cam.pick(bt["place"], actors)
                acts = [{**x, "tc": tc if x["action"] in GESTURES and j == 0 else u0, "before": "neutral" if j == 0 and x["mood"] == "shocked" else None} for x in actors]
                shots.append({"t0": u0, "t1": u1, "scene": si, "place": bt["place"], "kind": kind, "move": move,
                              "actors": acts, "focus": j % max(1, len(acts))})
        sc["set"] = beats[0]["place"]
        sc["beats"] = beats
    return shots, cast
