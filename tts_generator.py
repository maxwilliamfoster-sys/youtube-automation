"""
TTS Generator — converts story text to speech.

Engines (in priority order):
  1. Kokoro-82M  — natural, non-robotic, runs on CPU, completely free
                   Models auto-downloaded from HuggingFace on first run (~300MB, cached)
  2. edge-tts    — fallback if Kokoro fails for any reason

Word timing always extracted via faster-whisper for accurate caption sync.
"""

import asyncio
import os
import re
import json
import shutil
import subprocess
import edge_tts
from config import TTS_VOICE, TTS_RATE, TTS_PITCH, AUDIO_DIR, KOKORO_MODEL_DIR

_FFMPEG = shutil.which("ffmpeg") or r"C:\ffmpeg\ffmpeg-8.1.1-essentials_build\bin\ffmpeg.exe"

# Kokoro voices: b = British, a = American, m = male, f = female
KOKORO_VOICE  = "af_nicole"   # American female — soft, breathy, naturally unsettling for horror
KOKORO_SPEED  = 0.82          # Slower = more dread and emotional weight


# ─── Text normalisation ───────────────────────────────────────────────────────

_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight",
         "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
         "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty",
         "sixty", "seventy", "eighty", "ninety"]
_ORDINALS = {
    1:"first", 2:"second", 3:"third", 4:"fourth", 5:"fifth",
    6:"sixth", 7:"seventh", 8:"eighth", 9:"ninth", 10:"tenth",
    11:"eleventh", 12:"twelfth", 13:"thirteenth", 14:"fourteenth",
    15:"fifteenth", 16:"sixteenth", 17:"seventeenth", 18:"eighteenth",
    19:"nineteenth", 20:"twentieth", 21:"twenty-first", 22:"twenty-second",
    23:"twenty-third", 24:"twenty-fourth", 25:"twenty-fifth", 26:"twenty-sixth",
    27:"twenty-seventh", 28:"twenty-eighth", 29:"twenty-ninth", 30:"thirtieth",
    31:"thirty-first",
}


def _two_digit(n: int) -> str:
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + ("-" + _ONES[o] if o else "")


def _year_to_words(y: int) -> str:
    """Convert a 4-digit year to how it's spoken in English."""
    if 1100 <= y <= 1999:
        hi, lo = divmod(y, 100)
        hi_w = _ONES[hi] if hi < 20 else _TENS[hi // 10] + ("-" + _ONES[hi % 10] if hi % 10 else "")
        if lo == 0:
            return f"{hi_w} hundred"
        if lo < 10:
            return f"{hi_w} oh {_ONES[lo]}"
        return f"{hi_w} {_two_digit(lo)}"
    if 2000 <= y <= 2009:
        return "two thousand" + (f" and {_ONES[y % 10]}" if y % 10 else "")
    if 2010 <= y <= 2099:
        return f"twenty {_two_digit(y % 100)}"
    return str(y)


def normalize_for_tts(text: str) -> str:
    """
    Rewrite everything numeric the way a British narrator would SAY it, so the voice
    never has to guess. Chatterbox reads raw digits unpredictably ("13" as "one three",
    "April 18" as "April eighteen", "1990s" spelled out, "£5,000" as "pound five
    comma..."), which was the most obvious tell that the narrator wasn't human.

    Order matters: money, decades, dates and clock times are matched as whole phrases
    before the generic number pass, which would otherwise split them apart.
    """
    t = text.replace("‑", "-").replace("–", "-").replace("—", " - ")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)           # 5,000 -> 5000

    # ── Money: £5000, £1.2 million, £50k, $3m ──────────────────────────────────
    def _money(m):
        sym, num, scale = m.group(1), m.group(2), (m.group(3) or "").lower()
        unit = {"£": "pounds", "$": "dollars", "€": "euros"}[sym]
        scale = {"m": "million", "k": "thousand", "bn": "billion"}.get(scale, scale)
        if "." in num and not scale:                     # £4.50 -> four pounds fifty
            whole, pence = num.split(".", 1)
            pence = int((pence + "0")[:2])
            words = _n2w(int(whole)) + " " + ("pound" if unit == "pounds" and whole == "1" else unit)
            return words + (f" {_n2w(pence)}" if pence else "")
        words = _n2w(float(num) if "." in num else int(num))
        if scale:
            return f"{words} {scale} {unit}"
        return f"{words} {'pound' if unit == 'pounds' and num == '1' else unit}"
    t = re.sub(r"([£$€])(\d+(?:\.\d+)?)(?:\s*(million|billion|thousand|bn|m|k)\b)?", _money, t,
               flags=re.I)

    # ── Decades: 1990s, '90s, 2000s ────────────────────────────────────────────
    def _decade(y):
        if y == 2000:
            return "two thousands"
        w = _year_to_words(y)
        if w.endswith("y"):
            return w[:-1] + "ies"                        # twenty -> twenties
        return w + "s"
    t = re.sub(r"\b(1[0-9]{2}0|20[0-9]0)s\b", lambda m: _decade(int(m.group(1))), t)
    t = re.sub(r"(?<![\w])['’]([1-9]0)s\b",
               lambda m: _decade(1900 + int(m.group(1))).split(" ", 1)[1], t)

    # ── Dates → "the eighteenth of April, nineteen ninety-four" ────────────────
    months = (r"(January|February|March|April|May|June|July|August|September|"
              r"October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|"
              r"Nov|Dec)\.?")
    full = {m[:3].lower(): m for m in ["January", "February", "March", "April", "May",
            "June", "July", "August", "September", "October", "November", "December"]}

    def _date(day, month, year):
        s = f"the {_n2w(int(day), to='ordinal')} of {full[month[:3].lower()]}"
        return s + (f", {_year_to_words(int(year))}" if year else "")
    # "18 April 1994", "18th of April"
    t = re.sub(rf"\b(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{months}(?:,?\s+(\d{{4}}))?\b",
               lambda m: _date(m.group(1), m.group(2), m.group(3)), t)
    # "April 18, 1994", "April 18th"
    t = re.sub(rf"\b{months}\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?",
               lambda m: _date(m.group(2), m.group(1), m.group(3)), t)

    # ── Clock times → "ten past two in the afternoon" ──────────────────────────
    def _clock(h, mins, period):
        if period:                                       # 12-hour with am/pm
            h24 = (h % 12) + (12 if period == "pm" else 0)
        elif h > 12 or m_lead:                           # 24-hour ("14:10", "07:30")
            h24 = h
        else:
            h24 = None                                   # "2:10" - can't tell
        h12 = h % 12 or 12
        if mins == 0:
            spoken = _n2w(h12) if period else f"{_n2w(h12)} o'clock"
        elif mins == 15:
            spoken = f"quarter past {_n2w(h12)}"
        elif mins == 30:
            spoken = f"half past {_n2w(h12)}"
        elif mins == 45:
            spoken = f"quarter to {_n2w(h12 % 12 + 1)}"
        elif mins < 10:
            spoken = f"{_n2w(h12)} oh {_n2w(mins)}"
        else:
            spoken = f"{_n2w(h12)} {_n2w(mins)}"
        if h24 is None:
            return spoken
        if h24 == 0 and mins == 0:
            return "midnight"
        tail = ("at night" if h24 >= 21 else "in the morning" if h24 < 12
                else "in the afternoon" if h24 < 18 else "in the evening")
        return f"{spoken} {tail}"

    def _clock_m(m):
        nonlocal m_lead
        h, mins = int(m.group(1)), int(m.group(2) or 0)
        m_lead = m.group(1).startswith("0")
        p = re.sub(r"[^ap]", "", (m.group(3) or "").lower())
        p = {"a": "am", "p": "pm"}.get(p[:1]) if p else None
        if h > 23 or mins > 59:
            return m.group(0)
        return _clock(h, mins, p)
    m_lead = False
    # The final dot of "p.m." is only eaten mid-sentence; at a sentence end it stays.
    ampm = r"(a\.?\s?m|p\.?\s?m)\b(?:\.(?=\s+(?-i:[a-z])|[,;:]))?"
    t = re.sub(r"\b(\d{1,2}):(\d{2})(?:\s*" + ampm + ")?", _clock_m, t, flags=re.I)
    t = re.sub(r"\b(\d{1,2})\.(\d{2})\s*" + ampm, _clock_m, t, flags=re.I)
    t = re.sub(r"\b(\d{1,2})()\s*" + ampm, _clock_m, t, flags=re.I)

    # ── Percentages, ordinals, years, then every other number ──────────────────
    t = re.sub(r"\b999\b", "nine nine nine", t)          # the UK emergency number
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s?(ft|feet)\b", lambda m: f"{m.group(1)} feet", t)
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s?%", lambda m: f"{_n2w(_num(m.group(1)))} per cent", t)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: _n2w(int(m.group(1)), to="ordinal"), t,
               flags=re.I)
    t = re.sub(r"\b(1[1-9][0-9]{2}|20[0-9]{2})\b(?![.,]\d)", lambda m: _year_to_words(int(m.group(0))), t)
    t = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)\b", lambda m: _n2w(_num(m.group(1))), t)

    t = re.sub(r"\bNo\.\s?(?=\w)", "number ", t)
    t = re.sub(r"\bDr\.\s", "Doctor ", t)
    # A sentence that opened with a digit now opens lower-case ("eighteen years later")
    t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return re.sub(r"[ \t]{2,}", " ", t)


def _num(s: str):
    return float(s) if "." in s else int(s)


def _n2w(n, to: str = "cardinal") -> str:
    from num2words import num2words
    return num2words(n, lang="en", to=to).replace(",", "")


# ─── Kokoro engine (ONNX — lightweight, no PyTorch) ──────────────────────────

# ONNX model files are stored as a GitHub Release asset to avoid committing
# 310 MB to the repo.  They are downloaded once and cached in kokoro_models/.
_KOKORO_RELEASE = (
    "https://github.com/maxwilliamfoster-sys/youtube-automation"
    "/releases/download/model-files-v1"
)
_KOKORO_MODEL_FILE  = "kokoro-v1.0.onnx"
_KOKORO_VOICES_FILE = "voices-v1.0.bin"


def _get_kokoro_model_paths() -> tuple[str, str]:
    """
    Return (model_path, voices_path).
    In GitHub Actions the workflow downloads files via 'gh release download'
    before the pipeline runs.  Locally, falls back to urllib with GITHUB_TOKEN
    if the token env var is set.
    """
    import urllib.request

    os.makedirs(KOKORO_MODEL_DIR, exist_ok=True)
    model_path  = os.path.join(KOKORO_MODEL_DIR, _KOKORO_MODEL_FILE)
    voices_path = os.path.join(KOKORO_MODEL_DIR, _KOKORO_VOICES_FILE)

    missing = [
        (fname, dest)
        for fname, dest in [(_KOKORO_MODEL_FILE, model_path), (_KOKORO_VOICES_FILE, voices_path)]
        if not os.path.exists(dest)
    ]

    if missing:
        token = os.environ.get("GITHUB_TOKEN", "")
        if not token:
            raise FileNotFoundError(
                f"Kokoro model files missing from {KOKORO_MODEL_DIR}. "
                "Run: gh release download model-files-v1 --dir kokoro_models/"
            )
        for fname, dest in missing:
            url = f"{_KOKORO_RELEASE}/{fname}"
            print(f"[TTS] Downloading {fname} from release...")
            req = urllib.request.Request(url, headers={"Authorization": f"token {token}"})
            with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
                f.write(r.read())
            print(f"[TTS] Saved {fname} ({os.path.getsize(dest) // 1_048_576} MB)")

    return model_path, voices_path


def _generate_audio_kokoro(text: str, output_path: str,
                            voice: str = KOKORO_VOICE,
                            speed: float = KOKORO_SPEED) -> None:
    """
    Generate audio with Kokoro-82M via kokoro-onnx (no PyTorch).
    Model files downloaded from GitHub Release on first run (~340 MB, then cached).
    af_nicole — soft, breathy American female, naturally unsettling for horror.
    """
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model_path, voices_path = _get_kokoro_model_paths()
    print(f"[TTS] Kokoro ONNX — voice: {voice}, speed: {speed}")

    kokoro = Kokoro(model_path, voices_path)
    samples, sample_rate = kokoro.create(text, voice=voice, speed=speed, lang="en-us")

    wav_path = output_path.replace(".mp3", "_tmp.wav")
    sf.write(wav_path, samples, sample_rate)
    subprocess.run(
        [_FFMPEG, "-y", "-i", wav_path, "-b:a", "192k", output_path],
        capture_output=True, check=True,
    )
    os.remove(wav_path)
    print(f"[TTS] Kokoro audio saved: {output_path}")


# ─── edge-tts fallback ────────────────────────────────────────────────────────

async def _generate_audio_edge(text: str, output_path: str,
                                voice: str, rate: str, pitch: str) -> None:
    # edge-tts 7 defaults to SentenceBoundary; word boundaries give word-level timing
    # events (audit 2026-10-21 #12, for captions that start at frame 0).
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch,
                                       boundary="WordBoundary")
    chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    with open(output_path, "wb") as f:
        for c in chunks:
            f.write(c)


# ─── Whisper word timing ──────────────────────────────────────────────────────

UNHEARD_WORD_S = 0.4      # how long a word lasts when Whisper missed it


def _correct_against_script(word_timings: list, script: str) -> list:
    """
    Replace Whisper's transcribed words with the words we actually wrote.

    Whisper is used for TIMING, not for content: the exact narration text is already
    known, so letting a speech model guess it can only introduce errors. Captions are
    a big part of these videos, and a wrong word on screen is worse than no caption.

    The two sequences are aligned with difflib, so Whisper keeps supplying the
    timings while every displayed word comes from the script. Mismatched runs are
    mapped across proportionally, and a wildly divergent transcript is left alone
    rather than force-fitted.
    """
    import difflib

    if not word_timings or not script:
        return word_timings

    def norm(w):
        return re.sub(r"[^a-z0-9]", "", w.lower())

    heard = [norm(w["word"]) for w in word_timings]
    real_words = script.split()
    real = [norm(w) for w in real_words]
    if not any(real):
        return word_timings

    matcher = difflib.SequenceMatcher(a=heard, b=real, autojunk=False)
    matched = sum(b.size for b in matcher.get_matching_blocks())
    ratio = matched / max(1, len([w for w in real if w]))      # share of the script heard
    if matched < 0.5 * len(heard) or matched < 3:
        # Most of what Whisper heard isn't in the script: a garbled take or the wrong
        # audio. Don't force-fit; the upload gate's speech check blocks such a video.
        print(f"[TTS] Caption correction skipped (only {matched}/{len(heard)} heard words are in the script).")
        return word_timings

    # ONE caption per SCRIPT word (2026-10-16). The old version only relabelled the
    # words Whisper heard, so every word it missed had no caption at all: CI logged
    # "52% match, 46 words timed" for a 107-word script and the Ricky Reel video showed
    # no captions for its first 29 seconds. Now matched words keep Whisper's times,
    # mismatched runs share the time span of the heard words they replace, and words
    # Whisper never heard are spread across the gap between their timed neighbours.
    keep = [k for k, w in enumerate(real) if w]
    real_words = [real_words[k] for k in keep]
    real = [real[k] for k in keep]
    matcher = difflib.SequenceMatcher(a=heard, b=real, autojunk=False)
    times = [None] * len(real)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[j1 + k] = (word_timings[i1 + k]["start"], word_timings[i1 + k]["end"])
        elif tag == "replace" and (j2 - j1) <= (i2 - i1) + 1:
            # similar-sized run: misheard words, so their times are right
            t0, t1 = word_timings[i1]["start"], word_timings[i2 - 1]["end"]
            n = j2 - j1
            for k in range(n):
                times[j1 + k] = (t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n)
    total = max(w["end"] for w in word_timings)
    k = 0
    filled = 0
    while k < len(times):                       # "insert" runs: never heard by Whisper
        if times[k] is not None:
            k += 1
            continue
        end_k = k
        while end_k < len(times) and times[end_k] is None:
            end_k += 1
        t0 = times[k - 1][1] if k > 0 else 0.0
        t1 = times[end_k][0] if end_k < len(times) else total
        n = end_k - k
        # A sentence starts after its pause, not in it: words missed at the start of a sentence are timed
        # back from the next heard word. Spread over the pause they put the picture and the captions up to
        # 1.4 s early, and the gate threw away a finished video (2026-12-23, "More than 250 police officers").
        ends = lambda i: bool(re.search(r"[.!?][\"'\u201d\u2019)]*$", real_words[i]))
        brk = next((m for m in range(n) if k + m > 0 and ends(k + m - 1)), None) if end_k < len(times) else None
        if brk is None:
            for m in range(n):
                times[k + m] = (t0 + (t1 - t0) * m / n, t0 + (t1 - t0) * (m + 1) / n)
        else:
            step = min((t1 - t0) / n, UNHEARD_WORD_S)
            for m in range(brk):
                times[k + m] = (t0 + step * m, t0 + step * (m + 1))
            for m in range(brk, n):
                times[k + m] = (t1 - step * (n - m), t1 - step * (n - m - 1))
        filled += n
        k = end_k
    corrected = [{"word": w, "start": round(a, 3), "end": round(max(b, a + 0.05), 3),
                  "duration": round(max(b - a, 0.05), 3)} for w, (a, b) in zip(real_words, times)]

    print(f"[TTS] Captions aligned to the script ({ratio:.0%} heard, {filled} unheard word(s) "
          f"interpolated, {len(corrected)} words).")
    return corrected


def _transcribe_for_timing(audio_path: str, script: str = "") -> list:
    """Word-level timings from faster-whisper, with the words corrected to the script."""
    from faster_whisper import WhisperModel

    # "small", not "tiny". Tiny is the least accurate model there is and it was
    # mis-hearing words that then appeared on screen. Transcribing ~45s of clean TTS
    # costs seconds either way, and the run has a 50-minute budget.
    print("[TTS] Transcribing for word timing (Whisper small)...")
    model = WhisperModel("small", device="cpu", compute_type="int8")

    def _run(**kw):
        segments, _ = model.transcribe(audio_path, word_timestamps=True, language="en", **kw)
        out = []
        for segment in segments:
            for word in (segment.words or []):
                out.append({
                    "word":     word.word.strip(),
                    "start":    round(word.start, 3),
                    "end":      round(word.end,   3),
                    "duration": round(word.end - word.start, 3),
                })
        return out

    # Plain decoding first. The old settings (script as initial_prompt + VAD) made
    # Whisper skip whole sentences on Chatterbox audio in CI (46 of 107 words heard),
    # a known failure of prompted decoding. The prompted pass is kept only as a
    # second try, and whichever hears more of the script wins.
    n_script = max(1, len(script.split())) if script else 0
    word_timings = _run(vad_filter=False, condition_on_previous_text=False)
    if script and len(word_timings) < 0.9 * n_script:
        alt = _run(vad_filter=False, initial_prompt=script[:900])
        print(f"[TTS] Whisper heard {len(word_timings)}/{n_script} words; prompted retry heard {len(alt)}.")
        if len(alt) > len(word_timings) and len(alt) <= 1.2 * n_script:
            word_timings = alt

    word_timings = _correct_against_script(word_timings, script)
    print(f"[TTS] {len(word_timings)} words timed")
    return word_timings


# ─── Public interface ─────────────────────────────────────────────────────────

def generate_tts(
    text: str,
    filename_prefix: str = "story",
    voice: str = None,
    speed: float = None,
    rate: str = None,
    pitch: str = None,
) -> dict:
    """
    Generate TTS audio + word-level timing.
    Tries Kokoro first (natural voice), falls back to edge-tts.

    Returns dict with: audio_path, timings_path, word_timings, duration
    """
    os.makedirs(AUDIO_DIR, exist_ok=True)
    audio_path   = os.path.join(AUDIO_DIR, f"{filename_prefix}.mp3")
    timings_path = os.path.join(AUDIO_DIR, f"{filename_prefix}_timings.json")

    text = normalize_for_tts(text)

    # --- Try Kokoro first ---
    kokoro_ok = False
    try:
        _kokoro_voice = voice if voice and not voice.startswith("en-") else KOKORO_VOICE
        _kokoro_speed = speed if speed is not None else KOKORO_SPEED
        _generate_audio_kokoro(text, audio_path, voice=_kokoro_voice, speed=_kokoro_speed)
        kokoro_ok = True
    except Exception as e:
        print(f"[TTS] Kokoro unavailable ({e}) — falling back to edge-tts")

    # --- edge-tts fallback ---
    if not kokoro_ok:
        # Use TTS_VOICE default — never pass a Kokoro voice name to edge-tts
        _voice = TTS_VOICE if (not voice or not voice.startswith("en-")) else voice
        _rate  = rate  or TTS_RATE
        _pitch = pitch or TTS_PITCH
        print(f"[TTS] edge-tts — voice: {_voice}")
        asyncio.run(_generate_audio_edge(text, audio_path, _voice, _rate, _pitch))

    # Same here: the fallback engine knows the text too, so captions are
    # corrected against it rather than trusted from the transcript.
    word_timings = _transcribe_for_timing(audio_path, script=normalize_for_tts(text))
    duration = word_timings[-1]["end"] + 0.5 if word_timings else 30.0

    with open(timings_path, "w", encoding="utf-8") as f:
        json.dump(word_timings, f, indent=2)

    print(f"[TTS] Duration: {duration:.1f}s | Words: {len(word_timings)}")
    return {
        "audio_path":   audio_path,
        "timings_path": timings_path,
        "word_timings": word_timings,
        "duration":     duration,
    }
