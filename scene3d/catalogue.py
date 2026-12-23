"""Every location the 3D scenes can use, the words that call for it, and the no-repeat rule.

THE NO-REPEAT RULE: a location used in any of the last LOCK_POSTS posted videos cannot be
used in the next one. The storyboard LLM is only shown the locations that are free, the
validator refuses the rest, and the keyword fallback picks from the same free list, so
there is no path to a repeat. When a location is free again it comes back with a new seed
(new colours, layout, furniture, window side) and a different time of day from last time.

The memory is recent_locations.json, written only once a video has really been posted.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEMORY = os.path.join(ROOT, "recent_locations.json")
MAX_PLACES = 7          # in one video, so the locked list never swallows the catalogue
LOCK_POSTS = 6          # posts a location sits out after being used
KEEP_POSTS = 40         # posts remembered (for "last time it was at dusk")

# name -> words in a sentence that are said to happen there. Order = priority on a tie.
PLACES = {
    # the case
    "courtroom": r"court(?:room)?|trial|judge|verdict|sentenc\w*|guilty|acquit\w*|plead\w*|testif\w*|prosecut\w*",
    "jury_room": r"jury|jurors?|deliberat\w*|verdict",
    "court_steps": r"court|trial|verdict|sentenc\w*|acquit\w*|appeal|lawyers?|guilty|plead\w*",
    "prison_cell": r"cell|prison|jail\w*|behind bars|inmate|custody|locked up|life sentence",
    "prison_wing": r"prison|jail\w*|inmates?|behind bars|wing|sentence|years in",
    "prison_gate": r"prison|jail\w*|released|parole|freed|walked free|sentence",
    "forensic_lab": r"dna|forensic\w*|lab|laborator\w*|samples?|tests?|tested|scientists?|autops\w*|post-mortem|analys\w*",
    "interview_room": r"interview\w*|question\w*|interrogat\w*|confess\w*|asked|arrest\w*|suspects?",
    "police_desk": r"police|officers?|reported|statement|report|station|sergeant",
    "police_front": r"police|officers?|station|arrest\w*|inspector|force|charged",
    "detectives_office": r"detectives?|investigat\w*|case|theor\w*|leads?|clues?",
    "evidence_store": r"evidence|exhibits?|stored?|cold case|boxes?|clothing|items?",
    "records_archive": r"files?|records?|archiv\w*|cold case|decades?|years later|reopen\w*|unsolved|re-?examin\w*",
    "map_room": r"map|miles|county|region|area|border|state|search|route|distance",
    "control_room": r"cctv|cameras?|footage|recorded|surveillance|spotted|999|911|emergency|calls?",
    "search_field": r"search\w*|volunteers?|fields?|remains|scene|cordon|dogs|discovered|found",
    "newsroom": r"news|tv|television|broadcast|bulletin|appeal|press|media",
    "print_room": r"newspapers?|headlines?|press|media|reported|papers?|journalists?|printed|published",
    # town
    "post_office": r"post office|letters?|mail\w*|posted|parcels?|postmarks?|packages?|sent|stamps?|envelope",
    "bank": r"banks?|money|cash|accounts?|cheques?|loan|withdr\w*|robb\w*|insurance|savings",
    "bank_vault": r"vaults?|safe|gold|robb\w*|heist|deposit|stolen|fortune|millions?",
    "pub": r"pubs?|bar|drink\w*|landlord|beer|tavern|inn|regulars",
    "cafe": r"cafe|coffee|tea|breakfast|met up|diner|waitress",
    "restaurant": r"restaurant|dinner|meal|lunch|waiter|chef|date|table",
    "corner_shop": r"shops?|store|shopkeeper|milk|cigarettes|bought|till|convenience",
    "supermarket": r"supermarkets?|shopping|groceries|aisle|food|store|mall|bought",
    "laundrette": r"laundr\w*|launderette|wash\w*|clothes|laundromat",
    "hotel_lobby": r"hotels?|motel|reception|guests?|checked in|check-in|resort|lobby",
    "hotel_corridor": r"hotels?|rooms?|corridor|hallway|door|knock\w*|motel|apartment|flat",
    "hospital_ward": r"hospitals?|injur\w*|pass(?:ed|ing) away|recover\w*|doctors?|nurses?|patients?|ill|sick|medical|clinic|ambulance|poison\w*|pills?",
    "open_office": r"office|work(?:ed|er|ing)?|boss|colleagues?|company|business|job|employ\w*|emails?|computers?",
    "library": r"library|books?|research\w*|author|read|studied|university|professor|history",
    "museum": r"museums?|painting|art|gallery|jewel\w*|diamonds?|antiques?|treasure|stolen|artefacts?",
    "theatre": r"theatre|theater|stage|actors?|actress|show|audience|perform\w*|singer|music|fame|famous",
    "school_hall": r"schools?|teachers?|students?|class|college|pupils?|assembly|community|meeting|townspeople",
    "church_inside": r"church|priest|vicar|pray\w*|funeral|wedding|married|congregation|sunday|vigil",
    "airport_hall": r"airports?|flights?|flew|fled|passport|abroad|departure|overseas|country|holiday",
    "garage_workshop": r"garage|mechanic|car|repair\w*|tools?|vehicle|workshop|engine",
    "factory": r"factory|machines?|workers?|shift|plant|mill|manufactur\w*",
    "warehouse": r"warehouse|crates?|storage|hidden|hid|stored|lock-?up|smuggl\w*|unit",
    "train_carriage": r"trains?|carriage|travell\w*|commut\w*|passengers?|journey|railway",
    "ship_cabin": r"ships?|captain|crew|sail\w*|voyage|navy|ferry|yacht",
    "barn_inside": r"barn|farm\w*|hay|stable|hid|animals?|horses?|cattle",
    # outdoors
    "village_green": r"village|neighbou?rs?|locals?|residents?|community|quiet|everyone|home",
    "terrace_street": r"street|neighbou?rs?|houses?|lived|home|doors?|terrace\w*|road|flat|family",
    "high_street": r"town|high street|shops?|walk\w*|afternoon|crowd|busy|shopping|centre",
    "city_street": r"city|streets?|taxi|traffic|downtown|busy|crowd\w*|london|new york|chicago|avenue",
    "back_alley": r"alley\w*|night|dark\w*|followed|shadow\w*|lurk\w*|attack\w*|stranger|stalk\w*|prowl\w*",
    "market_square": r"market|square|town|stalls?|crowd|traders?|festival",
    "phone_box_corner": r"phone ?box|payphone|called|phoned?|calls?|rang|telephone|anonymous",
    "bus_stop": r"bus(?:es)?|bus stop|waiting|waited|lift|last seen|on (?:his|her) way|walking home",
    "rail_platform": r"train|platform|railway|station|tracks|travell\w*|departed|arrived",
    "car_park": r"car park|parking|parked|car|vehicle|parking lot|drove",
    "petrol_station": r"petrol|gas station|fuel|garage|filled|stopped|drove|forecourt",
    "motorway": r"motorway|highway|drove|driv\w*|lorry|truck|interstate|van|speed\w*|hitchhik\w*",
    "country_lane": r"lane|road|drove|driv\w*|rural|cycl\w*|walk\w*|countryside|headlights",
    "desert_road": r"desert|nevada|arizona|texas|california|mexico|outback|heat|remote|highway",
    "park_pond": r"park|pond|lake|jogg\w*|dog|bench|morning|walk\w*|ducks?",
    "woodland": r"woods?|woodland|trees?|forest|hik\w*|buried|undergrowth|leaves",
    "pine_trail": r"trail|cabin|bushland|hik\w*|forest|pines?|national park|mountains?|wilderness|track|walkers?",
    "campsite": r"camp\w*|cabin|tents?|campfire|wilderness|night|hikers?|scouts?",
    "farmyard": r"farm\w*|tractor|barn|cattle|rural|land|livestock",
    "hay_field": r"fields?|harvest|summer|countryside|farm\w*|crops?|hay",
    "moor": r"moors?|moorland|heath|remote|bleak|hills?|wild|lonely|shallow",
    "mountain_pass": r"mountains?|mount|slopes?|steep|summit|climb\w*|peak|cliffs?|pass|valley|expedition",
    "snow_field": r"snow\w*|winter|ic[ey]|frozen|cold|freezing|blizzard|december|january|christmas",
    "beach": r"beach|sand|sea|shore|coast\w*|tide|swim\w*|washed up|island|surf\w*",
    "seaside_prom": r"seaside|pier|holiday|promenade|coast\w*|resort|summer|ocean|sea",
    "harbour": r"harbou?r|boats?|docks?|port|fish\w*|sail\w*|ferry|quay|marina|island",
    "canal": r"canal|towpath|narrowboat|barge|lock|water|dredg\w*",
    "river_bridge": r"river|bridge|thames|water|bank of|crossed|divers?",
    "churchyard": r"graves?|memorial|cemetery|buried|funeral|graveyard|headstone|churchyard|mourn\w*|died|laid to rest",
    "building_site": r"building site|construction|builders?|concrete|foundations|dug|demolish\w*|workmen|built",
    "airfield": r"plane|aircraft|pilot|airfield|runway|flew|flight|crash\w*|hijack\w*|parachut\w*",
    "quarry": r"quarry|rocks?|pit|mine|stone|dug|remote|gravel",
    "scrapyard": r"scrap\w*|junk|crushed|wreck\w*|abandoned|rust\w*|dump\w*|landfill",
    "allotment": r"allotment|garden\w*|shed|vegetables|dug|digging|patio|soil",
    # abroad: setting.LOCAL says which part of the world each belongs to
    "suburb_street": r"street|neighbou?r\w*|houses?|lived|home|family|suburb\w*|driveway|quiet|road|community",
    "main_street": r"town|main street|shops?|stores?|walk\w*|downtown|locals?|residents?|busy|sheriff|county",
    "roadside_motel": r"motels?|hotels?|checked in|guests?|overnight|drifter",
    "diner": r"diner|cafe|coffee|breakfast|waitress|restaurant|meal|lunch|bar",
    "veranda_street": r"street|town|neighbou?r\w*|houses?|lived|home|family|suburb\w*|quiet|road|locals?|community|residents?",
    "gum_tree_track": r"bush|outback|track|trail|remote|woods?|forest|hik\w*|camp\w*|backpackers?|national park|wilderness|dirt road",
    "old_town_square": r"town|square|market|cafe|crowd|tourists?|village|centre|center|locals?|residents?|community",
    "tram_street": r"city|streets?|flat|apartments?|tram|neighbou?r\w*|lived|home|busy|road|downtown|capital",
    "lantern_street": r"city|streets?|town|shops?|night|neighbou?r\w*|lived|home|busy|restaurant|bar|alley\w*|market|locals?",
    "temple_garden": r"temple|shrine|gardens?|park|monks?|pray\w*|vigil",
    "paddy_field": r"fields?|farm\w*|village|villagers?|rural|countryside|crops?|rice|paddy",
    "bazaar_street": r"city|town|streets?|market|shops?|bazaar|crowd\w*|busy|traders?|traffic|bus(?:es)?|locals?",
    "bungalow_lane": r"village|villagers?|neighbou?r\w*|houses?|lived|home|family|lane|road|street|community|residents?|town",
    "plaza": r"town|square|plaza|church|crowd|city|market|protest\w*|locals?|residents?|community|centre|center|cathedral",
    "painted_street": r"streets?|neighbou?r\w*|houses?|lived|home|family|road|city|flat|apartments?|quiet|walk\w*",
    "souk_lane": r"market|souk|bazaar|shops?|alley\w*|crowd\w*|traders?|stalls?|busy|lane|tourists?",
    "old_city": r"city|town|streets?|neighbou?r\w*|houses?|lived|home|family|village|road|locals?|residents?|capital",
    "roadside_market": r"market|town|shops?|road|streets?|stalls?|crowd\w*|busy|bus(?:es)?|traders?|locals?|city|community",
    "acacia_plain": r"bush|safari|plains?|national park|reserve|remote|fields?|farm\w*|rural|dirt road|wild\w*|search\w*",
}
INDOOR = {"courtroom", "jury_room", "prison_cell", "prison_wing", "forensic_lab", "interview_room", "police_desk",
          "detectives_office", "evidence_store", "records_archive", "map_room", "control_room", "newsroom", "print_room",
          "post_office", "bank", "bank_vault", "pub", "cafe", "restaurant", "corner_shop", "supermarket", "laundrette",
          "hotel_lobby", "hotel_corridor", "hospital_ward", "open_office", "library", "museum", "theatre", "school_hall",
          "church_inside", "airport_hall", "garage_workshop", "factory", "warehouse", "train_carriage", "ship_cabin",
          "barn_inside", "diner"}
# Used when a sentence names no place at all, so plain narration still travels.
NEUTRAL = ["village_green", "high_street", "park_pond", "library", "cafe", "seaside_prom", "terrace_street", "map_room",
           "market_square", "detectives_office", "river_bridge", "print_room", "city_street", "records_archive", "canal",
           "rail_platform", "churchyard", "bus_stop", "country_lane", "hay_field", "police_front", "open_office",
           "hotel_lobby", "restaurant", "museum", "car_park", "theatre"]
# Places so particular that showing one says it is part of the story: only when the script gives a reason to be there.
# name -> more words that do, on top of its own in PLACES ("" = none).
DIGGING = r"dig|digging|buried|bury|excavat\w*"
PARTICULAR = {"building_site": DIGGING, "farmyard": DIGGING, "allotment": DIGGING, "quarry": DIGGING + r"|cliffs?|cave\w*", "barn_inside": r"outbuilding",
              "scrapyard": r"tip|rubbish|burnt[- ]out", "factory": r"factories|works|industrial", "warehouse": r"depot|industrial|cargo|goods|loot",
              "garage_workshop": r"van|lorry|truck|cars|motorbike", "laundrette": "", "harbour": r"sea|ships?|yacht|trawler|sailors?|crew|captain|ashore|coastguard",
              "ship_cabin": r"boats?|sea|trawler|sailors?|cruise|liner|vessel", "airfield": r"planes|flights|jet|airport|helicopter|air force|raf",
              "airport_hall": r"airline|plane|jet|hijack\w*|extradit\w*", "bank_vault": r"banks?|jewel\w*|diamonds?|bullion", "campsite": r"woods?|forest|mountains?|outdoors",
              "snow_field": r"ski\w*|avalanche|arctic|antarctic|mountains?",
              "roadside_motel": "", "diner": "", "temple_garden": r"worship\w*|buddhis\w*", "paddy_field": "", "acacia_plain": r"savanna\w*|game reserve"}
TIMES = ("day", "golden", "overcast", "dusk", "night", "dawn")
WEATHER_WORDS = [("snow", r"snow\w*|blizzard|frozen|freezing"), ("rain", r"rain\w*|storm\w*|wet|flood\w*|downpour"),
                 ("fog", r"fog\w*|mist\w*")]
TIME_WORDS = [("night", r"midnight|night|darkness|\d+ ?pm|asleep|after dark"), ("dawn", r"dawn|sunrise|early (?:hours|morning)|\d ?am"),
              ("dusk", r"dusk|evening|sunset|twilight"), ("golden", r"afternoon|summer|teatime"), ("day", r"morning|noon|midday|lunchtime")]


def says(pattern, text):
    return len({m.group(0).lower() for m in re.finditer(rf"\b(?:{pattern})\b", text, re.I)})


def in_story(name, script):
    """False when this is a particular place the script gives no reason to show."""
    if name not in PARTICULAR:
        return True
    return says("|".join(p for p in (PLACES[name], PARTICULAR[name]) if p), script) > 0


# ---------- memory ----------
def load(path=None):
    try:
        with open(path or MEMORY, encoding="utf-8") as fh:
            posts = json.load(fh).get("posts") or []
        return [p for p in posts if isinstance(p, dict) and isinstance(p.get("places"), list)]
    except (OSError, ValueError, AttributeError):
        return []


def locked(posts):
    """Locations that may not be used in the next video."""
    return {p["name"] for post in posts[-LOCK_POSTS:] for p in post["places"] if p.get("name")}


def free(posts):
    """Locations open to the next video, longest-unused first."""
    last = {}
    for i, post in enumerate(posts):
        for p in post["places"]:
            last[p.get("name")] = i
    no = locked(posts)
    return sorted((n for n in PLACES if n not in no), key=lambda n: last.get(n, -1))


def last_look(posts, name):
    """(time of day, seed) of a location's most recent appearance."""
    for post in reversed(posts):
        for p in post["places"]:
            if p.get("name") == name:
                return p.get("time"), p.get("seed")
    return None, None


def remember(plan, title="", when="", path=None):
    """Store the locations a POSTED video used, so the next ones avoid them."""
    path = path or MEMORY
    posts = load(path)
    used = [{"name": p["name"], "time": p["time"], "seed": p["seed"]} for p in plan["places"].values()]
    posts.append({"title": title[:90], "date": when, "places": used})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"posts": posts[-KEEP_POSTS:]}, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, path)
    return used
