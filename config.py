"""
Configuration for YouTube Shorts Automation
Edit this file to customize your setup.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ─── API Keys ────────────────────────────────────────────────────────────────
# Groq — 100% FREE, fast — get key at https://console.groq.com/
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# OpenRouter — 100% FREE fallback, free models have no daily token cap
# Sign up free (no card) in 60 sec: https://openrouter.ai/
# Then: Dashboard → Keys → Create Key → copy it here
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# Cerebras — the second free token pool. Groq's free tier is 100k tokens/day, which
# 3 videos/day with retries can exhaust; Cerebras adds 1M/day free with no card.
# Optional: leave blank and the pipeline just falls back to OpenRouter as before.
# Free key: https://cloud.cerebras.ai/ -> sign up -> API Keys.
CEREBRAS_API_KEY = os.getenv("CEREBRAS_API_KEY", "")

# ─── TikTok posting ───────────────────────────────────────────────────────────
# Buffer (free, official API) is the only posting route: BUFFER_API_KEY and
# BUFFER_CHANNEL_ID are read by tiktok_buffer.py. The paid Upload-Post fallback was
# removed on 2026-10-23 (audit 2026-10-21: everything must cost nothing).

# PUBLIC_TO_EVERYONE is the whole point — anything else limits or hides the post.
TIKTOK_PRIVACY_LEVEL = os.getenv("TIKTOK_PRIVACY_LEVEL", "PUBLIC_TO_EVERYONE")

# TikTok's synthetic-media policy. Left OFF because the visuals are real stock footage
# and only the narration is AI voiceover — which is not the realistic-AI-scene content
# the label targets. If you would rather disclose to be maximally safe, set
# TIKTOK_LABEL_AI=1; note the "AI-generated" label can dampen reach. A genuine
# judgement call — flip it if you prefer caution over reach.
TIKTOK_LABEL_AI = os.getenv("TIKTOK_LABEL_AI", "") in ("1", "true", "True")

# Google Gemini — kept for regions where it's available
# Get free key: https://aistudio.google.com/app/apikey
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

# ─── Story Settings ───────────────────────────────────────────────────────────
STORY_TYPES = ["horror", "creepy"]          # Types to rotate through
# Groq retired llama-3.3-70b-versatile (and llama-3.1-8b-instant) on 2026-08-16, which
# is exactly when every scheduled run began dying on a 404 model_not_found. This is
# Groq's own recommended replacement for it.
#
# It is a reasoning model, which this pipeline otherwise refuses (see the OpenRouter
# list in story_generator.py — a reasoning model once leaked its chain-of-thought into
# a script and garbled a video). It is safe here for a reason that does not apply to
# those: Groq returns gpt-oss reasoning in a SEPARATE `reasoning` field, so it never
# reaches `message.content`. GROQ_REASONING_EFFORT below keeps it minimal anyway, and
# _sanitize_llm_text still strips <think> blocks as a second line of defence.
GROQ_MODEL = "openai/gpt-oss-120b"          # Free via Groq; replaces retired Llama 3.3 70B

# Only gpt-oss models accept this, and only on Groq — it is applied on the Groq path
# alone, never to the Cerebras/OpenRouter fallbacks. "low" is deliberate: reasoning
# tokens bill against the same 100k/day free allowance the scripts need, and this
# workload is short-form copywriting, not maths.
GROQ_REASONING_EFFORT = "low"

# Voice speed calibration: how many spoken words af_nicole gets through per second
# at KOKORO_SPEED. Empirically ~1.6 w/s (measured from posted videos). The pipeline
# self-corrects this over time and stores the refined value in the history file.
WORDS_PER_SECOND = 1.6

# Fallback target length, used only when the adaptive strategy has no recommendation.
# 70s sits in the best-performing 60–90s band (see adaptive_strategy.py).
TARGET_DURATION_DEFAULT = 70                 # seconds
STORY_WORD_COUNT = int(TARGET_DURATION_DEFAULT * WORDS_PER_SECOND)  # ~112 words

# Hard word-count safety rails — a story outside this band is clamped/regenerated.
# Stops a rambling or garbled LLM response from ever becoming a long video.
STORY_WORD_MIN = 45
STORY_WORD_MAX = 230

# ─── Adaptive Growth Engine ───────────────────────────────────────────────────
# Learns which video LENGTH, horror SUB-THEME and OPENING HOOK perform best, then
# biases future videos toward winners — while always staying in the horror niche.
ADAPTIVE_ENABLED        = True
ADAPTIVE_EXPLORATION    = 0.20    # 20% of the time, explore a non-winning option (avoids tunnel vision)
ADAPTIVE_MIN_SAMPLES    = 4       # per-option samples needed before its score is trusted over the prior
# Candidate target lengths the engine is allowed to choose between (all valid Shorts):
TARGET_DURATION_CANDIDATES = [45, 60, 75, 90]

# Horror sub-themes (the niche never changes — only the flavour within it).
HORROR_THEMES = ["supernatural", "technology", "psychological", "wilderness", "domestic", "body"]
# Opening hook styles the storyteller is told to use.
HOOK_STYLES   = ["cold_detail", "in_action", "discovery", "overheard"]
# Background styles the engine A/B-tests (atmospheric Pexels moods vs gameplay).
# Keys MUST match gameplay_manager.BACKGROUND_CATEGORIES.
BACKGROUND_CATEGORIES = ["fog", "rain", "fire", "storm", "abandoned", "water", "city", "gameplay"]

PERFORMANCE_HISTORY_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "performance_history.json"
)

# ─── TTS (Text-to-Speech) Settings ───────────────────────────────────────────
# Free Microsoft Edge neural voices — great quality, no API key needed
TTS_VOICE = "en-GB-RyanNeural"              # Horror pipeline voice — British, cinematic, eerie
TTS_RATE = "-12%"                            # Slightly slower = more dread
TTS_PITCH = "-5Hz"                           # Slightly lower = more ominous

# Documentary / True Crime voice — Kokoro ONNX (natural, not robotic)
# Install: pip install kokoro-onnx soundfile
# Models auto-downloaded to kokoro_models/ on first run
# ─── Chatterbox narrator (expressive British male) ────────────────────────────
# Kokoro was the flattest voice measured (pitch variation 24.2 vs Chatterbox's 58.6),
# which is what made the narration sound synthetic. Chatterbox clones a British male
# from a reference clip and is far more expressive; it costs ~5 min/run on CPU.
# Set CHATTERBOX_ENABLED=0 to fall straight back to Kokoro/edge-tts.
CHATTERBOX_ENABLED     = os.getenv("CHATTERBOX_ENABLED", "1") not in ("0", "false", "False")
# 2026-10-09 -> v3-calm. The previous voice (energetic reference, exaggeration 1.0,
# cfg 0.42, gap 0.42) drew "sounds like a children's entertainer giving kids a quiz"
# from a viewer and the owner judged the tone wrong for true crime. Voice test round 2
# (voice_test.yml, same script, loudness-matched) measured:
#   A energetic 1.0/0.42  2.58 words/s  145 Hz  pitch p10-p90 11.9 st  (excited)
#   C sombre    0.45/0.5  2.22 words/s  131 Hz  pitch p10-p90  9.7 st  (chosen)
# C keeps real pitch movement (not monotone) but is lower, slower and restrained.
# The reference is an edge-tts Ryan read of a sombre passage at -12% rate / -6 Hz.
# REVERT: CHATTERBOX_REFERENCE=assets/narrator_ref_energetic_ryan.wav,
#         CHATTERBOX_EXAGGERATION=1.0, CHATTERBOX_CFG_WEIGHT=0.42, CHATTERBOX_SENTENCE_GAP=0.42
# 2026-12-11 -> v5-mate-voice: the narrator is now a clone of Max's friend's real voice
# (he gave permission). Opening 10.7 s of his own true-crime read, 24 kHz mono, loudnorm -20.
# Clone vs his real voice 0.82 speaker similarity (sombre Ryan scored 0.31); Whisper read
# every word. Same exaggeration/cfg/gap/tempo as v3. Switched for every video at once.
# REVERT: CHATTERBOX_REFERENCE=assets/narrator_ref_sombre_ryan.wav, NARRATOR_REAL_VOICE=0
CHATTERBOX_REFERENCE   = os.getenv("CHATTERBOX_REFERENCE", "assets/narrator_ref_mate.wav")
# The reference above is a REAL person's voice, so the narration is realistic AI audio and
# TikTok requires its AI-generated label on every video (cartoon ones too).
NARRATOR_REAL_VOICE    = os.getenv("NARRATOR_REAL_VOICE", "1") not in ("0", "false", "False")
CHATTERBOX_EXAGGERATION = float(os.getenv("CHATTERBOX_EXAGGERATION", "0.45"))
# Lower cfg_weight = slower, more deliberate delivery.
CHATTERBOX_CFG_WEIGHT  = float(os.getenv("CHATTERBOX_CFG_WEIGHT", "0.5"))
# Beat between sentences, so each fact lands.
CHATTERBOX_SENTENCE_GAP = float(os.getenv("CHATTERBOX_SENTENCE_GAP", "0.35"))
# 2026-11-02: Chatterbox has no speed setting and speaks about 2 words a second, so 100 words ran 50 s. Under 45 s is watched
# 33% vs 22%. atempo keeps the pitch. REVERT: CHATTERBOX_TEMPO=1.0, CHATTERBOX_SENTENCE_GAP=0.5
CHATTERBOX_TEMPO = float(os.getenv("CHATTERBOX_TEMPO", "1.2"))

# Tag written into analytics/posts_log.csv for every post, so scheduled reviews can
# compare cohorts. Bump it whenever the format/narrator changes; see QUALITY_LOG.md.
#   v2-energetic : 2026-08-28 .. 2026-10-09 (energetic ref, exaggeration 1.0, night grade)
#   v3-calm-world: 2026-10-10 ..            (sombre ref 0.45/0.5, overcast grade, spoken
#                  numbers, worldwide cases ranked by intrigue + Wikipedia pageviews,
#                  occasional 2-3 part series; series parts carry series_part in the log)
#   v5-tight: 2026-11-02 .. (85-100 word scripts, narrator 0.90 -> 1.05, gold numbers and names)
#   v4-mood-visuals: 2026-10-13 .. (hook + 2/3 of scenes use per-line mood footage, real-
#                  place photos only every 3rd scene, title must name the place, vivid/
#                  animal/painting/shop photos refused, EXIF rotation applied)
#   v6-cartoon: 2026-11-19 .. (stock footage replaced by generated 2D cartoon scenes, one per
#                  sentence, actions timed to the spoken words: cartoon/; same voice/captions/gates)
# VISUAL_STYLE: "cartoon" (default since 2026-11-19) or "stock" (the old Pexels b-roll path).
# A cartoon failure falls back to stock for that one video, so a renderer bug never loses a post.
VISUAL_STYLE = os.getenv("VISUAL_STYLE", "cartoon").strip().lower()
FORMAT_VERSION = os.getenv("FORMAT_VERSION", "v6-cartoon" if VISUAL_STYLE == "cartoon" else "v5-tight")

TTS_DOCUMENTARY_VOICE = "bm_george"   # British male, deep documentary narrator
TTS_DOCUMENTARY_SPEED = 1.05          # 2026-11-02: 0.90 turned a 115-word script into 50-60 s. Under 45 s is watched 33% vs 22%, same views
# Good alternatives: "am_michael" (American deep), "am_adam" (American natural)
KOKORO_MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kokoro_models")

# ─── Video Settings ───────────────────────────────────────────────────────────
VIDEO_WIDTH  = 1080
VIDEO_HEIGHT = 1920   # 9:16 for YouTube Shorts
VIDEO_FPS    = 30

# Hard duration guard — a composed video outside this band is REJECTED before upload
# (the pipeline regenerates instead). YouTube Shorts must be ≤ 180s; we cap lower for
# safety margin and to stay in the punchy range the audience actually watches.
MAX_VIDEO_SECONDS = 170
MIN_VIDEO_SECONDS = 15

# ─── Caption Settings ─────────────────────────────────────────────────────────
CAPTION_FONT_SIZE  = 84      # Heavy type is the current look; 60px read thin and dated.
                             # Measured with MontserratBold: the longest word that
                             # realistically appears ("DISAPPEARANCE") is 788px at 86,
                             # so 84 keeps a safe margin inside the 1080px frame.
                             # Two words at this size WOULD overflow — hence 1 below.
CAPTION_FONT_COLOR = "white"
CAPTION_ACCENT_COLOR = "0xFFC42E"   # numbers and names, same gold as the end card
CAPTION_STROKE_COLOR = "black"
CAPTION_STROKE_WIDTH = 8     # Thick outline — what keeps big type readable over moving
                             # footage now that the background boxes are gone.
CAPTION_POSITION   = 0.38    # 38% down — above ALL TikTok UI (pfp, buttons, username bar)
WORDS_PER_CAPTION  = 1       # One word at a time — the karaoke style that dominates
                             # short-form now. Each word lands on the beat of the
                             # narration, which holds the eye far better than a static
                             # two-word block, and it lets the type be much larger.

# ─── Gameplay Sources ─────────────────────────────────────────────────────────
# These are free-to-use gameplay URLs (Creative Commons / no copyright)
GAMEPLAY_SEARCH_QUERIES = [
    "minecraft parkour gameplay no copyright",
    "subway surfers gameplay no copyright free use",
    "satisfying minecraft gameplay no copyright",
]

# ─── YouTube Upload Settings ──────────────────────────────────────────────────
YOUTUBE_CATEGORY_ID = "22"     # People & Blogs (good for storytelling)
YOUTUBE_PRIVACY     = "public" # "public", "private", or "unlisted"
YOUTUBE_TAGS = [
    "horror story", "scary story", "reddit horror", "shorts",
    "creepy", "true scary stories", "horror shorts", "scary shorts"
]
YOUTUBE_DESCRIPTION_TEMPLATE = """#Shorts #Horror #ScaryStory #CreepyStory #HorrorShorts #scary #scarystory #horrortok {story_hashtags}

{title}

Like & Subscribe for daily scary stories!

🎵 Music: Kevin MacLeod (incompetech.com) — Licensed under Creative Commons: By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/
"""

# ─── Documentary / AI Image Settings ────────────────────────────────────────
# Pexels: free real stock photos — get free key at pexels.com/api (takes 30s)
PEXELS_API_KEY      = os.getenv("PEXELS_API_KEY", "")

# Pollinations AI fallback (used when Pexels key not set or returns no results)
POLLINATIONS_MODEL  = "flux"
POLLINATIONS_DELAY  = 16.0     # Seconds between requests (anonymous: 1 req/15s)
                               # Register free at auth.pollinations.ai → set to 6.0
# Use real Pexels video footage for scenes, falling back to a panned still per scene
# when no clip matches. Moving footage is the single biggest step away from looking
# like a slideshow, and Pexels returns usable portrait clips for these queries.
USE_VIDEO_BROLL     = True

# Prefer free-licensed photographs of the REAL UK place a case happened in over
# generic stock. Lawful (CC/CC0 via Wikimedia Commons, licence recorded for the
# copyright gate) and far more specific — the actual street, the actual Old Bailey.
# Falls through to Pexels when a place yields nothing usable.
# OFF since 2026-10-28: Commons returned street maps with road names, photo collages, town
# signs and real houses, and the upload gate's privacy rule blocked those videos (a real home
# beside crime narration reads as the crime scene or a suspect's house). Vetted stock only.
UK_LOCATION_IMAGES  = False
# Real-place photos fill every Nth scene (3, 6, 9, 12 of 12); the rest, including the
# opening hook, use footage matched to that line's mood query. 2026-10-13: when places
# took every scene, the hook frame was e.g. a festive-lit station or a rat.
PLACE_SCENE_EVERY   = 3

NUM_SCENE_IMAGES    = 12       # Atmospheric scenes per video — more scenes = faster cuts = better retention
                               # At 7, scenes held for 8-12s each and the video read as a
                               # slideshow. 12 puts a cut roughly every 3-5s. Costs almost
                               # nothing: Pexels mode has no per-image rate-limit wait, and
                               # total render time is driven by video length, not scene count.
SCENE_IMAGES_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scene_images")

# ─── Background Music Settings ───────────────────────────────────────────────
# Procedurally generated eerie drones — zero copyright risk, completely free
MUSIC_DIR       = os.path.join(os.path.dirname(os.path.abspath(__file__)), "music")
MUSIC_VOLUME    = 0.12   # 12% relative to narration — subtle, not distracting
MUSIC_ENABLED   = True   # Set False to disable background music

# The true-crime documentaries use their OWN committed tracks (2026-10-12): soft,
# warm public-domain guitar/piano (see assets/calm_music/LICENSES.txt). They used to
# share music/ with the horror pipeline, filled by setup_music.py downloads that
# 404'd every run and were horror drones anyway (owner: soft, warm, nothing sharp).
DOC_MUSIC_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "calm_music")
DOC_MUSIC_VOLUME = 0.10  # melodic, so a touch under the old drones' 12%

# Integrated loudness target. TikTok/Instagram/YouTube all normalise playback to
# roughly -14 LUFS; delivering quieter just means the platform turns everything up,
# noise included. The old mix measured -28 LUFS.
AUDIO_LUFS_TARGET = -14.0
# loudnorm resamples to 192 kHz internally, and with no output rate set the AAC encoder
# settled on 96 kHz. Every step that writes audio has to set this. YouTube recommends 48 kHz.
AUDIO_SAMPLE_RATE = 48000

# ─── TikTok Posting Schedule (UK / GMT) ──────────────────────────────────────
# Optimal times based on TikTok analytics research (Sprout Social / Hootsuite 2024)
# True crime content peaks in the evening — tested against UK audience data
# Morning: catches commuters + overnight US traffic
# Evening: UK prime-time true crime viewing window (highest engagement)
POSTING_TIMES   = ["07:30", "20:00"]   # 2 posts/day — optimal for new channels
# Research basis: 2x/day outperforms 1x/day by 47% reach on new accounts.
# 3x/day shows diminishing returns (<5% gain) and risks algorithm suppression.
# Evening slot (19:00-21:00 UK) accounts for 38% of all true crime TikTok views.

# ─── TikTok Upload Settings ──────────────────────────────────────────────────
# Fallback only (used when a story has no caption). No #fyp/#foryou (audit 2026-10-21 #12).
TIKTOK_HASHTAGS = "#truecrime #crimetok #coldcase #unsolved"
TIKTOK_CAPTION_TEMPLATE = "{title}\n\n{hashtags} {story_hashtags}"

# ─── Notifications ───────────────────────────────────────────────────────────
# Free push notifications via ntfy.sh — set in .env: NTFY_TOPIC=your-topic
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")

# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
GAMEPLAY_DIR    = os.path.join(BASE_DIR, "gameplay")
OUTPUT_DIR      = os.path.join(BASE_DIR, "output")
AUDIO_DIR       = os.path.join(BASE_DIR, "audio")
ASSETS_DIR      = os.path.join(BASE_DIR, "assets")
CREDENTIALS_FILE    = os.path.join(BASE_DIR, "client_secrets.json")
TOKEN_FILE          = os.path.join(BASE_DIR, "token.json")
TIKTOK_COOKIES_FILE = os.path.join(BASE_DIR, "tiktok_cookies.json")
