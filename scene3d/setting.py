"""Which part of the world a case happened in, so the streets, buildings and court dress belong there.

region: "uk" (Britain and Ireland), "warm" (flat roofs and palms), "west" (everywhere else), or
"any" when neither the case nor the script says. British-only places are offered for "uk" alone, so a
case with an unknown country gets neutral places and never a wrong one.
"""
import re

UK_ONLY = {"terrace_street", "phone_box_corner", "village_green", "allotment", "canal", "seaside_prom", "corner_shop"}
NOT_WARM = {"pub", "moor", "snow_field", "country_lane", "hay_field", "pine_trail", "barn_inside"}
REGIONS = ("uk", "warm", "west", "any")

# Places built for one part of the world (web/abroad.js) -> the zones they belong to. Never offered anywhere else.
LOCAL = {
    "suburb_street": {"america"}, "main_street": {"america"}, "roadside_motel": {"america"}, "diner": {"america"},
    "veranda_street": {"aus"}, "gum_tree_track": {"aus"},
    "old_town_square": {"europe"}, "tram_street": {"europe"},
    "lantern_street": {"eastasia"}, "temple_garden": {"eastasia"},
    "paddy_field": {"eastasia", "southasia", "seasia"}, "bazaar_street": {"southasia", "seasia"},
    "bungalow_lane": {"southasia", "seasia", "latin", "carib", "africa"},
    "plaza": {"latin"}, "painted_street": {"latin"},
    "souk_lane": {"mideast"}, "old_city": {"mideast"},
    "roadside_market": {"africa"}, "acacia_plain": {"africa"},
}
TOWNS = {"suburb_street", "main_street", "veranda_street", "old_town_square", "tram_street", "lantern_street", "bazaar_street",
         "bungalow_lane", "plaza", "painted_street", "souk_lane", "old_city", "roadside_market"}
PLAIN_TOWNS = {"high_street", "market_square"}      # give way to a local street whenever one is free
# Zone of a country's name. America is what is left of _WEST, so a new state only has to be added there.
_ZONES = (
    ("aus", r"new south wales|australian?|queensland|tasmania|sydney|melbourne|perth, western|new zealand|NSW|VIC|QLD|TAS"),
    ("eastasia", r"japan|japanese|south korean?|china|chinese|hong kong|taiwan"),
    ("europe", r"france|french|germany?|spain|spanish|portugal|portuguese|italy|italian|sicily|netherlands|dutch|belgi\w+|switzerland|swiss|austrian?|"
               r"sweden|swedish|norway|norwegian|denmark|danish|finland|finnish|iceland|poland|polish|czech\w*|slovakia|hungar\w+|romanian?|bulgarian?|"
               r"greece|greek|croatian?|serbian?|ukrain\w+|russian?|soviet"),
    ("southasia", r"sri lankan?|indian?|pakistani?|bangladeshi?|nepal|maldives"),
    ("seasia", r"thailand|thai|vietnam\w*|cambodian?|laos|malaysian?|singapore|indonesian?|bali|philippines|filipino|burma|myanmar"),
    ("carib", r"jamaican?|haiti|bahamas|barbados|trinidad|bermuda|aruba"),
    ("latin", r"mexic\w+|guatemalan?|honduras|el salvador|nicaragua|costa rica|panama|colombian?|venezuelan?|ecuador|peru\w*|brazil\w*|bolivia|paraguay|"
              r"uruguay|argentin\w+|chile|cuban?|puerto rico|dominican republic"),
    ("africa", r"nigerian?|ghana|kenyan?|ugandan?|tanzania|zambia|zimbabwe|south african?|mozambique|namibia|botswana|ethiopian?|somalia|sudan|rwandan?|congo|"
               r"cameroon|senegal"),
    ("mideast", r"egypt\w*|morocc\w+|algerian?|tunisia|libyan?|israel|palestin\w+|lebanon|syrian?|iraqi?|iran\w*|jordanian|saudi arabia|yemen|dubai|"
                r"emirates|qatar|kuwait|turkey|turkish"),
)

# Looked for in this order: "Birmingham, Alabama" and "London, Ontario" are not in Britain, "New Mexico" is not Mexico.
_WEST = (r"new england|new mexico|new south wales|united states|u\.?s\.?a|u\.s\.|america|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|"
         r"florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|"
         r"mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new york|north carolina|south carolina|north dakota|south dakota|ohio|oklahoma|oregon|"
         r"pennsylvania|rhode island|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|chicago|los angeles|san francisco|"
         r"canada|canadian|ontario|quebec|toronto|vancouver|british columbia|alberta|manitoba|nova scotia|saskatchewan|newfoundland|"
         r"australian?|queensland|tasmania|sydney|melbourne|perth, western|new zealand|"
         r"france|french|germany|german|spain|spanish|portugal|portuguese|italy|italian|sicily|netherlands|dutch|belgium|belgian|switzerland|swiss|austrian?|"
         r"sweden|swedish|norway|norwegian|denmark|danish|finland|finnish|iceland|poland|polish|czech\w*|slovakia|hungary|hungarian|romanian?|bulgarian?|"
         r"greece|greek|croatian?|serbian?|ukraine|ukrainian|russian?|soviet|japan|japanese|south korean?|china|chinese")
_WARM = (r"sri lankan?|indian?|pakistani?|bangladeshi?|nepal|maldives|thailand|thai|vietnam\w*|cambodian?|laos|malaysian?|singapore|indonesian?|bali|philippines|filipino|"
         r"hong kong|taiwan|burma|myanmar|mexico|mexican|guatemalan?|honduras|el salvador|nicaragua|costa rica|panama|colombian?|venezuelan?|ecuador|peru|peruvian|"
         r"brazil|brazilian|bolivia|paraguay|uruguay|argentin\w+|chile|cuban?|jamaican?|haiti|bahamas|barbados|trinidad|puerto rico|dominican republic|bermuda|aruba|"
         r"nigerian?|ghana|kenyan?|ugandan?|tanzania|zambia|zimbabwe|south african?|mozambique|namibia|botswana|ethiopian?|somalia|sudan|rwandan?|congo|cameroon|senegal|"
         r"egypt|egyptian|morocco|moroccan|algerian?|tunisia|libyan?|israel|palestin\w+|lebanon|syrian?|iraqi?|iran|iranian|jordanian|saudi arabia|yemen|dubai|emirates|qatar|kuwait|turkey|turkish")
_UK = (r"england|english|scotland|scottish|wales|welsh|northern ireland|ireland|irish|united kingdom|u\.?k|great britain|britain|british|"
       r"london|manchester|birmingham|liverpool|leeds|sheffield|bristol|nottingham|leicester|coventry|bradford|hull|stoke|wolverhampton|derby|southampton|portsmouth|"
       r"plymouth|exeter|newcastle|sunderland|middlesbrough|blackpool|bolton|oldham|rochdale|brighton|oxford|cambridge|norwich|ipswich|york|lincoln|"
       r"glasgow|edinburgh|aberdeen|dundee|inverness|cardiff|swansea|newport|belfast|dublin|cork|galway|limerick|"
       r"bedfordshire|berkshire|buckinghamshire|cambridgeshire|cheshire|cornwall|cumbria|derbyshire|devon|dorset|durham|essex|gloucestershire|hampshire|herefordshire|"
       r"hertfordshire|kent|lancashire|leicestershire|lincolnshire|merseyside|norfolk|northamptonshire|northumberland|nottinghamshire|oxfordshire|shropshire|somerset|"
       r"staffordshire|suffolk|surrey|sussex|tyneside|warwickshire|midlands|wiltshire|worcestershire|yorkshire|isle of wight|isle of man|"
       r"fife|highlands|lanarkshire|ayrshire|gwynedd|dyfed|glamorgan|powys|county (?:down|antrim|armagh|tyrone|fermanagh|londonderry)")


# "Birmingham, AL" and "London, ON": the two letters after the comma say it is North America or Australia
_STATE_CODE = re.compile(r",\s*(?!UK\b|NI\b|GB\b)([A-Z]{2}|NSW|VIC|QLD|TAS)\b(?!\w)")


def _find(text):
    text = re.sub(r"\(.*?\)", " ", text) + " " + " ".join(re.findall(r"\((.*?)\)", text))      # the main name first, brackets after
    hits = [(m.start(1), m.end(1), "west", m.group(1)) for m in _STATE_CODE.finditer(text)]
    for name, pats in (("west", _WEST), ("warm", _WARM), ("uk", _UK)):
        for m in re.finditer(rf"(?<![\w-])(?:{pats})(?!\w)", text, re.I):
            if m.group(0)[0].isupper():      # a country is written with a capital: "polish" and "turkey" are not places
                hits.append((m.start(), m.end(), name, m.group(0)))
    return hits


def _word_zone(name, word):
    if name in ("uk", "any"):
        return ""
    return next((z for z, p in _ZONES if re.fullmatch(p, word, re.I)), "america" if name == "west" else "")


def region(where, script=""):
    """Where the case happened. The case's own location decides; the script only when there is none."""
    return _settle(where, script)[0]


def zone(where, script=""):
    """The part of the world whose own streets are drawn (a key in LOCAL), "" for Britain or when nobody says."""
    return _settle(where, script)[1]


def _settle(where, script):
    for text, is_place in ((str(where or ""), True), (str(script or ""), False)):
        hits = _find(text)
        if not hits:
            continue
        if is_place:                         # "Boston, Lincolnshire": the last, widest name wins, unless it is inside a longer one
            hits = [h for h in hits if not any(o[0] <= h[0] and h[1] <= o[1] and o != h and o[1] - o[0] > h[1] - h[0] for o in hits)]
            return max(hits)[2], _word_zone(*max(hits)[2:])
        names = [h[2] for h in hits]         # in a story the place named most often wins, the first one on a tie
        reg = max(names, key=lambda n: (names.count(n), -names.index(n)))
        zones = [_word_zone(*h[2:]) for h in hits if h[2] == reg]
        return reg, max(zones, key=lambda z: (zones.count(z), -zones.index(z)))
    return "any", ""


def banned(reg, zone=""):
    """Places that would look wrong in this part of the world."""
    foreign = {n for n, zones in LOCAL.items() if zone not in zones}
    return foreign if reg == "uk" else foreign | UK_ONLY | (NOT_WARM if reg == "warm" else set())
