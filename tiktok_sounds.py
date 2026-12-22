"""Real TikTok sounds under the narration, chosen to sound like the calm piano and guitar Max approved (Max, Dec 2026).

TikTok's Commercial Music Library charts are the only sounds an app may attach (Zernio's musicSoundInfo). Space Edits reads
and measures those charts every day and publishes the result in its public repo, so this bot only has to choose.

What makes a sound fit a true-crime story about real people:
  1. a calm genre, and no cheerful, scary, festive, religious or advert title
  2. it measures like assets/calm_music (likeness to assets/sound_reference.json)
  3. nothing sharp in it, and it never swells over the narrator in the part that plays
  4. instrumental: Whisper hears no singing in that part, so no words compete with the narrator
The narrator stays on top: the uploaded video keeps its narration at full level, and the TikTok sound sits as far under it as
the old music did. TikTok adds the sound at posting time; it is never in the uploaded file. Any problem at all: the video
keeps its own calm music and goes out through Buffer.

Off switch: TIKTOK_SOUNDS=0, or removing ZERNIO_API_KEY.
"""
import json
import math
import os
import random
import re
import subprocess
from datetime import datetime, timezone

import numpy as np
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
CHARTS = "https://raw.githubusercontent.com/maxwilliamfoster-sys/space-edits/main/library/tiktok_sounds.json"
REFERENCE = os.path.join(ROOT, "assets", "sound_reference.json")   # Space's make_reference() over assets/calm_music, 22 Dec 2026
STATE = os.path.join(ROOT, "sound_state.json")      # {"posts": {post id: {sound, name, result}}, "bad": {sound id: why}} (committed)
FRESH_DAYS = 3                      # TikTok only takes sounds that chart now
RECENT_GAP = 8                      # posts before a sound may come back
MAX_CHECKS = 6
MAX_LIKENESS = 1.25                 # the approved tracks themselves measure 0.65-1.09
MAX_SHARP = -2.8                    # the approved tracks sit at -3.5 to -4.9
MAX_SWELL_DB = 7.0                  # the loudest moment against the part's average
MAX_WORDS = 6                       # more than this heard = singing (Whisper mishears a word or two in pure piano)
TREND_W = 1.0                       # of the sounds that fit, the ones highest on the charts now win (Space's trend(), 0..1)
UNDER_DB = -22.0                    # the sound's level against the narration: what the old mix measured on average
VOLUME = (2, 40)                    # TikTok's 0-100 slider, taken as a plain multiplier
FEATURES = {"bright": 1.0, "bass": 0.5, "sharp": 1.0, "busy": 1.5, "punch": 1.0, "move": 0.5}
CALM = re.compile(r"EASY_LISTENING|NEW_AGE|CLASSICAL|AMBIENT|FOLK|^ALL$", re.I)       # ALL = TikTok gave it no genre: the measurements decide
TITLE_OFF = re.compile(
    r"horror|suspen[sc]e|scary|haunt|creepy|military|\bwar\b|battle|\bnews\b|psalm|hymn|worship|gospel|\bgod\b|\blord\b|jesus|christ\b|"
    r"allah|islam|quran|ramadan|\beid\b|pray|christmas|xmas|santa|jingle|\bnatal\b|halloween|death|suicid|murder|\bkill|\bgun|drug|\bsex|"
    r"fuck|bitch|nigg|\bsh[!i]t|\*\*|phonk|montagem|"
    r"joy|happy|happi|playful|quirky|funny|comedy|cute|party|celebrat|danc|fairy|elves|magic|wedding|birthday|baby|lullaby|"
    r"love|kiss|sexy|summer|beach|holiday|vacation|sunny|cozy|cosy|coffee|cooking|good morning|smile|adore|snooze|bright|glorify|beautiful day|sunshine|suspicious|help me|louvor", re.I)
GROQ_STT = "https://api.groq.com/openai/v1/audio/transcriptions"


class NoSound(RuntimeError):
    """No TikTok sound for this video: it keeps its own music."""


# ---------------------------------------------------------------- memory --

def load_state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"posts": {}, "bad": {}}


def save_state(st):
    st["posts"] = dict(list(st["posts"].items())[-60:])
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=1, ensure_ascii=False)


def note_result(post_id, status, error=""):
    """Remember how a sound post ended. A refused sound is never used again."""
    st = load_state()
    p = st["posts"].get(post_id)
    if not p or p.get("result") or status not in ("sent", "error"):
        return
    p["result"] = status
    if status == "error":
        st["bad"][p["sound"]] = str(error)[:120]
    save_state(st)


def switched_off(st):
    """Why sounds are off, or None. Two failures in the last three finished sound posts turn them off."""
    if os.environ.get("TIKTOK_SOUNDS") == "0":
        return "TIKTOK_SOUNDS=0"
    ended = [p["result"] for p in st["posts"].values() if p.get("result")][-3:]
    if ended.count("error") >= 2:
        return "2 of the last 3 sound posts failed (clear sound_state.json to try again)"
    return None


# ---------------------------------------------------------------- choice --

def charts():
    r = requests.get(CHARTS, timeout=40)
    r.raise_for_status()
    return r.json()["sounds"]


def likeness(m, ref):
    d = [w * ((m[k] - ref[k]["mid"]) / ref[k]["spread"]) ** 2 for k, w in FEATURES.items()]
    return math.sqrt(sum(d) / sum(FEATURES.values()))


def best_start(m, length):
    """(start s, how evenly it plays), or None if the sound is too short or always swells or drops out."""
    env = np.asarray(m["env"], float)                    # loudness per half second, 0..1
    need = math.ceil(length * 2)
    best = None
    for s in range(0, len(env) - need + 1):
        w = env[s:s + need]
        avg = math.sqrt(float(np.mean(w ** 2)))
        if avg <= 0 or 20 * math.log10(float(w.max()) / avg) > MAX_SWELL_DB:
            continue
        v = -float(w.std()) / avg + 0.2 * min(1.0, float(w[:4].mean()) / avg)       # even, and already playing at the start
        if best is None or v > best[1]:
            best = (s / 2, v)
    return best


def ranked(sounds, length, ref, skip=(), now=None):
    """[(score, start, sound)] best first."""
    now, out = now or datetime.now(timezone.utc), []
    for k, s in sounds.items():
        m = s.get("m")
        if (not m or k in skip or TITLE_OFF.search(f"{s['name']} {s['artist']}")
                or not any(CALM.search(g) for g in s.get("genres") or [])
                or (now - datetime.fromisoformat(s["seen"])).total_seconds() > FRESH_DAYS * 86400
                or m["sharp"] > MAX_SHARP or m["dur"] < length + 0.5):
            continue
        far, at = likeness(m, ref), best_start(m, length)
        if far > MAX_LIKENESS or at is None:
            continue
        out.append((-far + 0.5 * at[1] + TREND_W * s.get("trend", 0), at[0], s))
    return sorted(out, key=lambda x: (-x[0], x[2]["id"]))


def words(path):
    """(text, language) heard by Groq Whisper; NoSound when it cannot listen, so an unchecked sound is never used."""
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise NoSound("no GROQ_API_KEY, so the words cannot be checked")
    try:
        with open(path, "rb") as fh:
            r = requests.post(GROQ_STT, headers={"Authorization": f"Bearer {key}"}, files={"file": ("s.m4a", fh)}, timeout=90,
                              data={"model": "whisper-large-v3-turbo", "response_format": "verbose_json", "temperature": "0"})
    except requests.RequestException as e:
        raise NoSound(f"Whisper: {type(e).__name__}") from None
    if not r.ok:
        raise NoSound(f"Whisper HTTP {r.status_code}")
    j = r.json()
    return j.get("text", ""), j.get("language", "")


def word_problem(text, language=""):
    n = len(re.findall(r"\w+", text or ""))
    return f"singing or speech in it ({n} words)" if n > MAX_WORDS else None


def pick(length, seed, workdir, ffmpeg, st, sounds=None, listen=None, now=None):
    """{"id", "name", "start", "loud"} of the best instrumental. Raises NoSound."""
    with open(REFERENCE, encoding="utf-8") as fh:
        ref = json.load(fh)
    recent = [p["sound"] for p in st["posts"].values()][-RECENT_GAP:]
    top = ranked(sounds if sounds is not None else charts(), length, ref, {*recent, *st["bad"]}, now)
    print(f"[sound] {len(top)} chart sounds fit this video")
    rng = random.Random(f"sound-{seed}")                 # near-equal fits take turns
    top = sorted(top[:MAX_CHECKS], key=lambda x: -(x[0] + rng.uniform(0, 0.25)))
    for _, start, s in top:
        name, cut = f"{s['artist']} - {s['name']}", os.path.join(workdir, f"sound_{s['id']}.m4a")
        raw = os.path.join(workdir, f"sound_{s['id']}.audio")
        try:
            r = requests.get(s["url"], timeout=25)
            r.raise_for_status()
            with open(raw, "wb") as fh:
                fh.write(r.content)
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", raw, "-vn",
                            "-ac", "1", "-ar", "16000", "-b:a", "48k", cut], check=True, capture_output=True, timeout=60)
        except (requests.RequestException, subprocess.SubprocessError, OSError) as e:
            print(f"[sound] skip {name}: {type(e).__name__}")
            continue
        why = word_problem(*(listen or words)(cut))
        if why:
            print(f"[sound] skip {name}: {why}")
            st["bad"][s["id"]] = f"{name}: {why}"[:120]
            continue
        print(f"[sound] {name} from {start:.1f}s")
        return {"id": s["id"], "name": name, "start": start, "loud": s["m"]["loud"]}
    raise NoSound(f"none of {len(top)} fitting sounds passed the checks")


# ------------------------------------------------------------- the video --

def voice_file(video):
    """The narration on its own, mastered, kept beside the video by documentary_composer.keep_voice()."""
    return video + ".voice.m4a"


def seconds(path, ffmpeg):
    err = subprocess.run([ffmpeg, "-i", path], capture_output=True, text=True, timeout=60).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def loudness_db(path, ffmpeg):
    raw = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True, timeout=120).stdout
    x = np.frombuffer(raw, np.float32).astype(np.float64)
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))


def volume(voice_db, sound_db):
    """TikTok's 0-100 volume that puts the sound UNDER_DB below the narrator."""
    return int(round(min(VOLUME[1], max(VOLUME[0], 100 * 10 ** ((voice_db + UNDER_DB - sound_db) / 20)))))


def voice_copy(video, out, length, ffmpeg):
    """The same approved pictures and narration without the music bed: what gets uploaded."""
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", video, "-i", voice_file(video), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "copy", "-t", f"{length:.3f}", "-movflags", "+faststart", out],
                   check=True, capture_output=True, timeout=180)
    return out


def settings(sound, length, vol):
    ms = int(round(sound["start"] * 1000))
    return {"musicSoundInfo": {"musicSoundId": sound["id"], "musicSoundVolume": vol, "musicSoundStart": ms,
                               "musicSoundEnd": ms + int(round(length * 1000))}, "videoOriginalSoundVolume": 100}


def prepare(video, seed, workdir, ffmpeg, st, **kw):
    """(narration-only copy, tiktokSettings, sound) for a finished video. Raises NoSound or an ffmpeg/network error."""
    voice = voice_file(video)
    if not os.path.exists(voice):
        raise NoSound("the narration was not kept on its own")
    length = seconds(video, ffmpeg)
    if abs(seconds(voice, ffmpeg) - length) > 1.5:
        raise NoSound("the narration on its own is not as long as the video")
    sound = pick(length, seed, workdir, ffmpeg, st, **kw)
    vol = volume(loudness_db(voice, ffmpeg), sound["loud"])
    out = voice_copy(video, os.path.join(workdir, "voice_" + os.path.basename(video)), length, ffmpeg)
    return out, settings(sound, length, vol), sound
