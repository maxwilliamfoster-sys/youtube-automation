"""
Documentary Composer — cinematic Ken Burns animation from AI-generated images.
Replaces gameplay footage with atmospheric still images + slow zoom/pan motion.
Output: 1080x1920, 30fps, with crossfade transitions between scenes.
"""

import glob
import os
import random as _random
import shutil
import subprocess
import threading
from datetime import datetime
from typing import List, Dict, Optional
from PIL import Image, ImageOps

import image_safety
from video_composer import (FFMPEG, escape_ffmpeg_text, build_filter_script,
                            get_video_duration, get_stream_durations)
from config import (
    VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS,
    CAPTION_FONT_SIZE, CAPTION_FONT_COLOR,
    CAPTION_STROKE_COLOR, CAPTION_STROKE_WIDTH,
    CAPTION_POSITION, OUTPUT_DIR,
    MUSIC_ENABLED, DOC_MUSIC_DIR, DOC_MUSIC_VOLUME,
    AUDIO_LUFS_TARGET, AUDIO_SAMPLE_RATE,
)


# ─── Ken Burns motion styles ──────────────────────────────────────────────────
# Each tuple: (zoom_start, zoom_end, cx_start, cy_start, cx_end, cy_end, label)
# cx/cy are 0.0–1.0 fractions of the image width/height (centre of visible window).

# Motion is deliberately stronger than a classic documentary pan. These clips are now
# ~3-5s rather than ~9s, and the old 1.00->1.25 drift was so slow over a long hold that
# the video read as a still slideshow. Wider zoom ranges and lateral drifts give each
# cut visible movement. Keep end zoom <= ~1.45: beyond that, upscaling gets soft.
KEN_BURNS_STYLES = [
    (1.00, 1.38, 0.50, 0.50, 0.50, 0.50, "push-in center"),
    (1.38, 1.00, 0.50, 0.50, 0.50, 0.50, "pull-back center"),
    (1.05, 1.42, 0.85, 0.15, 0.70, 0.30, "push-in top-right"),
    (1.05, 1.42, 0.15, 0.85, 0.30, 0.70, "push-in bottom-left"),
    (1.40, 1.05, 0.50, 0.12, 0.50, 0.30, "pull-back upper"),
    (1.05, 1.40, 0.15, 0.15, 0.30, 0.30, "push-in top-left"),
    # Pure lateral pans. The crop window is clamped to the image, so travel is capped
    # at (1 - 1/zoom) of the width — at zoom 1.20 that is only ±8%, barely visible.
    # 1.32 buys a ~24% sweep, which actually reads as a camera move.
    (1.32, 1.32, 0.00, 0.50, 1.00, 0.50, "drift right"),
    (1.32, 1.32, 1.00, 0.50, 0.00, 0.50, "drift left"),
    (1.10, 1.35, 0.50, 0.80, 0.50, 0.25, "rise up"),
    (1.35, 1.10, 0.50, 0.25, 0.50, 0.75, "sink down"),
]


# ─── B-roll clip (real Pexels footage) ────────────────────────────────────────

def make_broll_clip(video_path: str, duration: float, output_path: str,
                    scene_index: int = 0) -> str:
    """
    Cut a downloaded Pexels clip to `duration`, filled to a 1080x1920 frame.

    Source clips are already portrait but rarely exactly 9:16, so they are scaled to
    cover and centre-cropped. Clips shorter than the scene are looped. Longer clips
    start at a random offset, so a query that returns the same footage twice does not
    show the identical opening seconds.
    """
    print(f"[DocCompose] B-roll -- {os.path.basename(video_path)} ({duration:.1f}s)...")

    try:
        src_duration = get_video_duration(video_path)
    except Exception:
        src_duration = 0.0

    # Every source is looped (audit 2026-10-21 #7): a clip whose probed length is wrong,
    # or that runs out after a random -ss, still fills the scene. -t below cuts it.
    pre_input, start = ["-stream_loop", "-1"], 0.0
    if src_duration >= duration + 0.4:
        # Leave the last 0.2s alone; some encodes have a ragged final frame.
        start = _random.uniform(0.0, max(0.0, src_duration - duration - 0.2))
        pre_input += ["-ss", f"{start:.2f}"]

    # Slow camera move on every clip, alternating push-in and pull-back. Three reasons:
    # the b-roll played completely static before, which is what made the videos feel
    # inert; the research on this niche is explicit that varying the framing per scene
    # is what maintains visual momentum; and TikTok's originality system demotes
    # imported media carried with no creative edit, which is a plausible contributor to
    # the flat ~200-view ceiling. Motion, grade and captions together are that edit.
    #
    # Rendered at 2x then zoompan'd down: zoompan quantises its crop to whole source
    # pixels, so zooming a frame that is already the output size makes the move stutter
    # visibly. Working from an oversized source keeps it smooth.
    frames = max(1, int(round(duration * VIDEO_FPS)))
    push_in = (scene_index % 2 == 0)
    if push_in:
        z_expr = f"1.0+0.14*on/{frames}"
    else:
        z_expr = f"1.14-0.14*on/{frames}"
    # fps FIRST: zoompan emits one frame per input frame (d=1), so a 24/25 fps source
    # fed straight in came out ~20% short at 30 fps and the background ended before
    # the narration. Resampling to 30 fps before zoompan gives exactly `frames` frames.
    vf = (
        f"fps={VIDEO_FPS},"
        f"scale={VIDEO_WIDTH * 2}:{VIDEO_HEIGHT * 2}:force_original_aspect_ratio=increase,"
        f"crop={VIDEO_WIDTH * 2}:{VIDEO_HEIGHT * 2},"
        f"zoompan=z='{z_expr}':d=1:"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={VIDEO_FPS},"
        f"setsar=1,format=yuv420p"
    )

    cmd = [
        FFMPEG, "-y",
        *pre_input,
        "-i", os.path.abspath(video_path).replace("\\", "/"),
        "-t", f"{duration:.2f}",
        "-vf", vf,
        "-an",                                  # scene audio is never used
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(VIDEO_FPS),
        os.path.abspath(output_path).replace("\\", "/"),
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"B-roll clip failed for {video_path}:\n"
            f"{result.stderr[-800:].decode(errors='replace')}"
        )
    _pad_video_to(output_path, duration)       # xfade offsets assume the exact length
    return output_path


def _pad_video_to(path: str, target: float) -> float:
    """If the clip's video stream is more than one frame shorter than `target`, extend it
    by cloning the last frame (tpad) and cut at `target`. Returns the final length."""
    vdur, _ = get_stream_durations(path)
    if vdur <= 0 or vdur >= target - 1.0 / VIDEO_FPS:
        return vdur
    gap = target - vdur
    print(f"[DocCompose] {os.path.basename(path)} is {gap:.2f}s short - padding.")
    tmp = path + ".pad.mp4"
    cmd = [
        FFMPEG, "-y", "-i", os.path.abspath(path).replace("\\", "/"),
        "-vf", f"tpad=stop_mode=clone:stop_duration={gap + 0.1:.3f}",
        "-t", f"{target:.3f}", "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(VIDEO_FPS),
        os.path.abspath(tmp).replace("\\", "/"),
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0 or not os.path.exists(tmp):
        raise RuntimeError(f"Padding {path} failed:\n"
                           f"{result.stderr[-600:].decode(errors='replace')}")
    os.replace(tmp, path)
    return get_stream_durations(path)[0]


# The background must outlast the narration (the final pass cuts at audio + 0.5 s).
BG_TAIL_S = 0.5
BG_MAX_PAD_S = 1.0     # pad a small shortfall; anything bigger is a real bug - fail early


def _ensure_background_covers(bg_path: str, audio_duration: float) -> float:
    """Assert background length >= audio + BG_TAIL_S. A shortfall up to BG_MAX_PAD_S is
    padded with the last frame; a larger one raises before the upload gate ever sees a
    video whose picture stops before the narration does."""
    need = audio_duration + BG_TAIL_S
    vdur, _ = get_stream_durations(bg_path)
    if vdur >= need - 1.0 / VIDEO_FPS:
        return vdur
    if need - vdur > BG_MAX_PAD_S:
        raise RuntimeError(f"Background video is {vdur:.2f}s but the narration needs "
                           f"{need:.2f}s - scene clips came out short.")
    vdur = _pad_video_to(bg_path, need)
    if vdur < need - 1.0 / VIDEO_FPS:
        raise RuntimeError(f"Background video is {vdur:.2f}s after padding; need {need:.2f}s.")
    return vdur


# ─── Ken Burns single clip (PIL — sub-pixel accurate, zero jitter) ────────────

def make_ken_burns_clip(
    image_path: str,
    duration: float,
    style_idx: int,
    output_path: str,
) -> str:
    """
    Apply Ken Burns motion to a still image using PIL affine transforms.

    PIL renders each frame with sub-pixel accuracy (no integer-rounding jitter).
    Frames are piped directly to FFmpeg for H.264 encoding.
    """
    total_frames = max(1, int(round(duration * VIDEO_FPS)))
    out_w, out_h = VIDEO_WIDTH, VIDEO_HEIGHT
    zs, ze, cxs, cys, cxe, cye, label = KEN_BURNS_STYLES[style_idx % len(KEN_BURNS_STYLES)]

    print(f"[DocCompose] Ken Burns ({label}) -- {os.path.basename(image_path)} ({duration:.1f}s)...")

    # Last line of defence: an oversized image (anything that slipped past the
    # download check) becomes a dark frame for this one scene instead of killing the
    # whole video. Pillow's decompression-bomb limit itself stays on.
    too_big = image_safety.oversized_reason(image_path)
    if too_big:
        print(f"[DocCompose] {os.path.basename(image_path)} unusable ({too_big}) "
              f"-- using a dark frame for this scene.")
        img = Image.new("RGB", (out_w, out_h), (10, 10, 10))
    else:
        # exif_transpose: some Commons originals store sideways pixels plus an EXIF
        # "rotate 90" flag, which Pillow ignores unless asked. That is how the
        # Benjamin Franklin Parkway photo appeared on its side on 2026-10-12.
        img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    iw, ih = img.size

    # Crop source to 9:16 aspect ratio
    target_ar = out_w / out_h
    if iw / ih > target_ar:
        nw = int(ih * target_ar)
        img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
    elif iw / ih < target_ar:
        nh = int(iw / target_ar)
        img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
    iw, ih = img.size

    # Ensure source is large enough for the maximum zoom level
    min_dim = max(out_w, out_h) * max(zs, ze) * 1.05
    if max(iw, ih) < min_dim:
        scale = min_dim / max(iw, ih)
        img = img.resize((int(iw * scale), int(ih * scale)), Image.LANCZOS)
        iw, ih = img.size

    # Pipe raw RGB frames into FFmpeg for encoding
    cmd = [
        FFMPEG, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{out_w}x{out_h}", "-pix_fmt", "rgb24",
        "-r", str(VIDEO_FPS), "-i", "pipe:0",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(VIDEO_FPS),
        os.path.abspath(output_path).replace("\\", "/"),
    ]
    # Read stderr in a background thread to avoid deadlock when pipe buffer fills
    stderr_chunks: list = []

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def _read_stderr():
        try:
            while True:
                chunk = proc.stderr.read(4096)
                if not chunk:
                    break
                stderr_chunks.append(chunk)
        except Exception:
            pass

    stderr_thread = threading.Thread(target=_read_stderr, daemon=True)
    stderr_thread.start()

    try:
        for n in range(total_frames):
            t = n / max(1, total_frames - 1)

            zoom = zs + (ze - zs) * t
            cx = (cxs + (cxe - cxs) * t) * iw
            cy = (cys + (cye - cys) * t) * ih
            cw = iw / zoom
            ch = ih / zoom

            # Clamp so the crop window never goes outside the image
            cx = max(cw / 2, min(cx, iw - cw / 2))
            cy = max(ch / 2, min(cy, ih - ch / 2))
            tx = cx - cw / 2
            ty = cy - ch / 2

            # PIL affine: output pixel (x,y) maps to source pixel (sx*x+tx, sy*y+ty)
            sx = cw / out_w
            sy = ch / out_h
            frame = img.transform(
                (out_w, out_h), Image.AFFINE,
                (sx, 0, tx, 0, sy, ty),
                Image.BICUBIC,
            )
            try:
                proc.stdin.write(frame.tobytes())
            except (BrokenPipeError, OSError):
                break   # FFmpeg exited early; let the finally block clean up

    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        stderr_thread.join(timeout=30)
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    stderr = b"".join(stderr_chunks)
    if proc.returncode != 0:
        print(f"[DocCompose] Ken Burns error:\n{stderr[-2000:].decode(errors='replace')}")
        raise RuntimeError(f"Ken Burns failed for {image_path}")

    return output_path


# ─── Crossfade chain ──────────────────────────────────────────────────────────

def crossfade_clips(
    clip_paths: List[str],
    clip_durations,          # float (equal) or List[float] (per-clip)
    fade_duration: float,
    output_path: str,
) -> str:
    """
    Chain multiple Ken Burns clips with smooth crossfade transitions.
    clip_durations can be a single float (all clips equal) or a list.
    """
    n = len(clip_paths)
    if n == 0:
        raise ValueError("No clips provided")
    if n == 1:
        shutil.copy(clip_paths[0], output_path)
        return output_path

    # Normalise to a list
    if isinstance(clip_durations, (int, float)):
        clip_durations = [float(clip_durations)] * n

    print(f"[DocCompose] Crossfading {n} clips ({fade_duration}s fade)...")

    inputs = []
    for p in clip_paths:
        inputs += ["-i", os.path.abspath(p).replace("\\", "/")]

    # Build xfade filter chain.
    # offset_i = time in the merged timeline where transition i begins
    #           = sum(clip_durations[0..i-1]) - i * fade_duration
    filter_parts = []
    last_label = "[0:v]"
    cumulative_offset = 0.0
    for i in range(1, n):
        out_label = f"[x{i}]" if i < n - 1 else "[vout]"
        cumulative_offset += clip_durations[i - 1] - fade_duration
        offset = round(cumulative_offset, 4)
        filter_parts.append(
            f"{last_label}[{i}:v]xfade=transition=fade"
            f":duration={fade_duration:.2f}:offset={offset:.4f}{out_label}"
        )
        last_label = f"[x{i}]"

    cmd = (
        [FFMPEG, "-y"]
        + inputs
        + [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-r", str(VIDEO_FPS),
            os.path.abspath(output_path).replace("\\", "/"),
        ]
    )

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[DocCompose] Crossfade error:\n{result.stderr[-2000:]}")
        raise RuntimeError("Crossfade composition failed")

    return output_path


# ─── Word-timed scene duration calculator ────────────────────────────────────

def _segment_durations(
    caption_segments: List[Dict],
    word_segments: List[str],
    audio_duration: float,
    fade_duration: float,
) -> List[float]:
    """
    Calculate how long each image scene should display, derived from the
    fraction of script words it covers mapped onto the caption timeline.

    Returns a list of scene durations that sum to audio_duration.
    """
    n = len(word_segments)
    if not caption_segments or n <= 1:
        return [audio_duration / n] * n

    # Word count per scene segment
    scene_word_counts = [len(seg.split()) for seg in word_segments]
    total_script_words = max(1, sum(scene_word_counts))

    # Build a flat word-time list from captions (one timestamp per spoken word)
    word_times: List[float] = []
    for cap in sorted(caption_segments, key=lambda s: s["start"]):
        words = cap["text"].split()
        nw = len(words)
        for i in range(nw):
            frac = i / max(1, nw - 1) if nw > 1 else 0.0
            word_times.append(cap["start"] + (cap["end"] - cap["start"]) * frac)

    total_timed = len(word_times)
    if total_timed == 0:
        return [audio_duration / n] * n

    # Scene boundary timestamps based on cumulative word-count fractions
    scene_starts = [0.0]
    cumulative = 0
    for i in range(n - 1):
        cumulative += scene_word_counts[i]
        frac = cumulative / total_script_words
        idx = min(int(frac * total_timed), total_timed - 1)
        scene_starts.append(word_times[idx])
    scene_starts.append(audio_duration)

    # Raw durations, enforce a minimum so short clips don't break xfade
    min_dur = fade_duration + 1.5
    raw = [max(scene_starts[i + 1] - scene_starts[i], min_dur) for i in range(n)]

    # Rescale so durations sum exactly to audio_duration
    total = sum(raw)
    durations = [d * audio_duration / total for d in raw]

    # Retention safety net: cap any single scene at ~1.8x the average so one image
    # can never sit nearly-static for half the video, then redistribute the excess
    # to the scenes that have room. Capacity (n * cap) always exceeds audio_duration.
    avg = audio_duration / n
    cap = max(min_dur, avg * 1.8)
    for _ in range(6):
        excess = sum(max(0.0, d - cap) for d in durations)
        if excess < 0.05:
            break
        durations = [min(d, cap) for d in durations]
        room = [cap - d for d in durations]
        total_room = sum(room) or 1.0
        durations = [d + excess * (r / total_room) for d, r in zip(durations, room)]
    return durations


# ─── Background music mixer ──────────────────────────────────────────────────

def mix_background_music(narration_path: str, duration: float, work_dir: str) -> str:
    """
    Mix a quiet drone track under the narration and master the result for TikTok.

    Three things happen here, and the first is a bug fix worth spelling out:

    1. amix runs with normalize=0. Its default (normalize=1) divides every input by
       the input count, so the narration was silently halved — measured at -28.1 LUFS
       out of the mixer versus -22.1 for the narration alone. Every video shipped ~6 dB
       quiet.
    2. The music is side-chained to the narration, so it ducks automatically while the
       narrator speaks and swells back in the gaps.
    3. loudnorm masters to -14 LUFS / -1.5 dBTP, the level TikTok and streaming
       services normalise to. Delivering at -28 meant the platform boosted the whole
       track, noise and all.

    Returns the mastered AAC, or the raw narration if no music or FFmpeg fails.

    Music source, in order (2026-10-12): the committed calm tracks in
    assets/calm_music/, else a quiet warm pad generated by FFmpeg, else narration
    only. It never touches the network, so a dead download host can't affect a run.
    """
    tracks = sorted(glob.glob(os.path.join(DOC_MUSIC_DIR, "*.mp3")))
    if tracks:
        drone_path = _random.choice(tracks)
    else:
        print(f"[DocCompose] No calm tracks in {DOC_MUSIC_DIR} — generating an ambient pad.")
        drone_path = _generate_ambient_pad(duration + 3.0, work_dir)
        if not drone_path:
            print("[DocCompose] Ambient pad failed too — narration only, no music.")
            return _master_narration_only(narration_path, duration, work_dir)
    mixed_path = os.path.join(work_dir, "mixed_audio.aac")

    print(f"[DocCompose] Music: {os.path.basename(drone_path)} @ {DOC_MUSIC_VOLUME * 100:.0f}% vol")

    filter_chain = (
        # Broadcast-style narration treatment before anything else touches it:
        # highpass strips rumble/breath thump below the voice, and gentle compression
        # evens out the loud/quiet swings of TTS delivery so quiet lines stay audible
        # under the music instead of disappearing.
        f"[0:a]highpass=f=85,"
        f"acompressor=threshold=-18dB:ratio=3:attack=5:release=120,"
        f"asplit=2[voice][key];"
        # Soft and warm: roll off the top end and fade in, so nothing is sharp.
        f"[1:a]lowpass=f=6000,afade=t=in:d=1.5,volume={DOC_MUSIC_VOLUME}[bg];"
        # Music ducks whenever the narrator speaks, keyed off the narration itself.
        f"[bg][key]sidechaincompress="
        f"threshold=0.02:ratio=8:attack=15:release=350[duck];"
        # normalize=0 is the fix — the default halves the narration.
        f"[voice][duck]amix=inputs=2:duration=first:normalize=0[mix];"
        # Master to the level TikTok normalises to, with headroom for the AAC encoder.
        f"[mix]loudnorm=I={AUDIO_LUFS_TARGET}:TP=-1.5:LRA=11[aout]"
    )

    cmd = [
        FFMPEG, "-y",
        "-i",             os.path.abspath(narration_path).replace("\\", "/"),
        "-stream_loop",   "-1",
        "-i",             os.path.abspath(drone_path).replace("\\", "/"),
        "-filter_complex", filter_chain,
        "-map",   "[aout]",
        "-t",     str(round(duration + 1.5, 2)),
        "-c:a",   "aac",
        "-ar",    str(AUDIO_SAMPLE_RATE),
        "-b:a",   "192k",
        mixed_path,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[DocCompose] Music mix skipped (FFmpeg error): {result.stderr[-400:]}")
        return _master_narration_only(narration_path, duration, work_dir)

    return mixed_path


def _generate_ambient_pad(duration: float, work_dir: str) -> str:
    """
    A quiet, warm A-major pad made by FFmpeg: four low sine tones, each breathing
    slowly, low-passed to 900 Hz so there is nothing sharp in it. Only used when the
    committed tracks are missing. Returns the WAV path, or "" on failure.
    """
    pad = os.path.join(work_dir, "ambient_pad.wav")
    dur = max(5.0, round(duration, 2))
    expr = ("0.20*sin(2*PI*110*t)*(0.8+0.2*sin(2*PI*0.10*t))"
            "+0.14*sin(2*PI*164.81*t)*(0.8+0.2*sin(2*PI*0.13*t+1))"
            "+0.10*sin(2*PI*220*t)*(0.8+0.2*sin(2*PI*0.08*t+2))"
            "+0.06*sin(2*PI*277.18*t)*(0.7+0.3*sin(2*PI*0.07*t))")
    cmd = [
        FFMPEG, "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=44100:d={dur}",
        "-af", f"lowpass=f=900,afade=t=in:d=3,afade=t=out:st={max(0.0, dur - 3):.2f}:d=3,"
               f"loudnorm=I=-20:TP=-2",
        "-ar", "44100", "-ac", "1", pad,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(pad):
        print(f"[DocCompose] Ambient pad generation failed: {result.stderr[-300:]}")
        return ""
    return pad


def _master_narration_only(narration_path: str, duration: float, work_dir: str) -> str:
    """Same voice treatment and -14 LUFS master as the music mix, without music."""
    out = os.path.join(work_dir, "narration_master.aac")
    cmd = [
        FFMPEG, "-y", "-i", os.path.abspath(narration_path).replace("\\", "/"),
        "-af", (f"highpass=f=85,acompressor=threshold=-18dB:ratio=3:attack=5:release=120,"
                f"loudnorm=I={AUDIO_LUFS_TARGET}:TP=-1.5:LRA=11"),
        "-t", str(round(duration + 1.5, 2)), "-c:a", "aac", "-ar", str(AUDIO_SAMPLE_RATE),
        "-b:a", "192k", out,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("[DocCompose] Narration mastering failed — using the raw narration.")
        return narration_path
    return out


def keep_voice(narration_path: str, duration: float, video_path: str) -> str:
    """For a post with a TikTok sound: the finished narration without the music bed, beside the video and exactly as long
    (tiktok_sounds.prepare). Only made when such a post is possible; "" on any problem, and the video keeps its own music."""
    if not os.environ.get("ZERNIO_API_KEY"):
        return ""
    out, total = video_path + ".voice.m4a", duration + 0.5
    fade = f",afade=t=out:st={total - 0.3:.3f}:d=0.3" if LOOP_END else ""       # as add_loop_end does to the mix
    cmd = [FFMPEG, "-y", "-i", os.path.abspath(narration_path).replace("\\", "/"),
           "-af", ("highpass=f=85,acompressor=threshold=-18dB:ratio=3:attack=5:release=120,"
                   f"loudnorm=I={AUDIO_LUFS_TARGET}:TP=-1.5:LRA=11,apad{fade}"),
           "-t", f"{total:.3f}", "-c:a", "aac", "-ar", str(AUDIO_SAMPLE_RATE), "-b:a", "192k", out]
    try:
        if subprocess.run(cmd, capture_output=True, text=True, timeout=180).returncode == 0:
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    print("[DocCompose] Could not keep the narration on its own: this video keeps its own music.")
    if os.path.exists(out):
        os.remove(out)
    return ""


# ─── Audio + caption overlay ──────────────────────────────────────────────────

def add_audio_and_captions(
    bg_video: str,
    audio_path: str,
    caption_segments: List[Dict],
    audio_duration: float,
    output_path: str,
    hook_text: str = None,
    cta_text: str = None,
    grade_name: str = None,
) -> str:
    """Burn captions (plus optional hook + follow CTA overlays) and mix audio
    onto the background documentary video. grade_name='none' skips the colour
    grade (the cartoon visuals are already graded and must stay vivid)."""

    # A single cinematic grade over everything. Each video stitches ~12 stock clips
    # shot by different people in different light, and untouched they read as a pile
    # of unrelated footage — the main reason the result looked amateur rather than
    # produced. One grade across the whole timeline makes them look like one shoot:
    #   eq           lifts contrast and pulls saturation back (documentary, not advert)
    #   colorbalance cools the shadows slightly — the true-crime house look
    #   vignette     darkens the corners, pushing the eye to the centre and the text
    # Tuned by rendering real Pexels night footage and looking at it. The first
    # attempt (contrast 1.12, brightness -0.015, vignette PI/4.2) crushed the frame to
    # near-black: this b-roll is ALREADY dark, so darkening it destroyed the brickwork
    # and parked cars entirely. Murky footage also does not catch the eye on a bright
    # feed. So the curve LIFTS the shadows (0/0.04) instead of sinking them.
    #
    # 2026-10-09: the visuals are now mostly BRIGHT daytime Wikimedia photos of the
    # real place (sunny cottages, blue skies), not dark night b-roll, and the "night"
    # grade left them looking like a tourism slideshow under a murder story. The
    # "overcast" grade pulls highlights down, desaturates and cools — checked on real
    # frames of the Nicola Bulley video. VISUAL_GRADE=night restores the old look.
    grades = {
        "night": (
            "curves=all='0/0.04 0.5/0.56 1/1',"     # lift blacks, gentle S in the mids
            "eq=contrast=1.10:saturation=0.92,"      # a touch of punch, barely desaturated
            "colorbalance=bs=0.05:rh=0.02,"          # cool shadows, warm highlights
            "vignette=PI/7"                          # subtle — PI/4.2 was a black tunnel
        ),
        "overcast": (
            "curves=all='0/0.03 0.5/0.47 1/0.88',"  # tame bright skies, slightly lower mids
            "eq=contrast=1.06:saturation=0.62:gamma=0.96,"
            "colorbalance=bs=0.06:bm=0.03:rh=-0.02,"  # cool, grey-blue cast
            "vignette=PI/5.5"
        ),
    }
    grades["none"] = "null"
    grade = grades.get(grade_name or os.getenv("VISUAL_GRADE", "overcast"), grades["overcast"])
    # Safety net only (the background is already asserted >= audio + 0.5 s): a
    # sub-second clone of the last frame so a stray frame shortfall can never leave
    # the end of the video undecodable. -t below still sets the exact length; no
    # -shortest, which would cut the 0.5 s tail after the narration.
    scale_pass = (f"tpad=stop_mode=clone:stop_duration={BG_TAIL_S},"
                  f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},setsar=1,{grade}")
    vf_filter = build_filter_script(
        caption_segments, scale_pass,
        hook_text=hook_text, cta_text=cta_text, total_duration=audio_duration,
    )

    # Windows caps a command line at 32,767 chars and a long caption filter can pass that
    # (WinError 206). There the filter goes in a file read with FFmpeg 7+'s "-/vf"; Linux CI
    # (FFmpeg 6, no such limit) keeps the plain -vf.
    vf_args = ["-vf", vf_filter]
    filter_file = None
    if os.name == "nt" and len(vf_filter) > 20000:
        filter_file = os.path.abspath(output_path) + ".vf.txt"
        with open(filter_file, "w", encoding="utf-8") as fh:
            fh.write(vf_filter)
        vf_args = ["-/vf", filter_file.replace("\\", "/")]

    cmd = [
        FFMPEG, "-y",
        "-i", os.path.abspath(bg_video).replace("\\", "/"),
        "-i", os.path.abspath(audio_path).replace("\\", "/"),
        *vf_args,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-t", str(audio_duration + 0.5),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-c:a", "aac",
        "-ar", str(AUDIO_SAMPLE_RATE),
        "-b:a", "192k",
        "-r", str(VIDEO_FPS),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        os.path.abspath(output_path).replace("\\", "/"),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if filter_file and os.path.exists(filter_file):
        os.remove(filter_file)
    if result.returncode != 0:
        print(f"[DocCompose] Caption/audio error:\n{result.stderr[-2000:]}")
        raise RuntimeError("Audio + caption overlay failed")

    return output_path


# ─── Seamless loop end ────────────────────────────────────────────────────────
# The length lever's 'short' arm (2026-11-12) also ends on a 0.5 s dissolve into the video's own first frame
# (hook text and all), with the sound faded over the last 0.3 s, so TikTok's automatic replay looks seamless
# and replays add watch time. main_documentary sets LOOP_END for that arm only.
LOOP_END = False
LOOP_D = 0.5


def loop_filter(duration: float, d: float = LOOP_D) -> str:
    return (f"[0:v]split[m][f];[f]trim=end_frame=1,setpts=PTS-STARTPTS,"
            f"tpad=stop_mode=clone:stop_duration={d}[f0];"
            f"[m][f0]xfade=transition=fade:duration={d}:offset={duration - d:.3f},format=yuv420p[v]")


def add_loop_end(path: str) -> str:
    """Re-encode `path` in place so its last LOOP_D s dissolve into its first frame. On any ffmpeg error the
    video is kept as it was (a plain ending is still a good video)."""
    dur = get_video_duration(path)
    tmp = path[:-4] + "_loop.mp4"
    cmd = [FFMPEG, "-y", "-i", os.path.abspath(path).replace("\\", "/"),
           "-filter_complex", loop_filter(dur), "-map", "[v]", "-map", "0:a:0",
           "-af", f"afade=t=out:st={dur - 0.3:.3f}:d=0.3", "-t", f"{dur:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac",
           "-ar", str(AUDIO_SAMPLE_RATE), "-b:a", "192k", "-r", str(VIDEO_FPS), "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", os.path.abspath(tmp).replace("\\", "/")]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(tmp):
        print(f"[DocCompose] Loop end failed, keeping the plain ending:\n{result.stderr[-600:]}")
        return path
    os.replace(tmp, path)
    print(f"[DocCompose] Loop end: last {LOOP_D}s dissolves into the first frame.")
    return path


# ─── Cartoon composer (2026-11-19) ────────────────────────────────────────────
def compose_cartoon(
    bg_path: str,
    audio_path: str,
    caption_segments: List[Dict],
    title: str = "true_crime",
    audio_duration: float = None,
    hook_text: str = None,
    cta_text: str = "Follow for more unsolved cases",
) -> str:
    """Finish a cartoon background (cartoon.make_background) exactly like a stock-footage
    one: same captions, hook + CTA cards, music bed and loop end - minus the colour grade."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_title = "".join(c for c in title if c.isalnum() or c in " _-").replace(" ", "_")[:40]
    output_path = os.path.join(OUTPUT_DIR, f"{safe_title}_{timestamp}.mp4")
    work_dir = os.path.join(OUTPUT_DIR, f"_tmp_{timestamp}")
    os.makedirs(work_dir, exist_ok=True)
    if audio_duration is None:
        audio_duration = get_video_duration(audio_path)
    _ensure_background_covers(bg_path, audio_duration)
    final_audio = mix_background_music(audio_path, audio_duration, work_dir) if MUSIC_ENABLED else audio_path
    add_audio_and_captions(bg_path, final_audio, caption_segments, audio_duration, output_path,
                           hook_text=hook_text, cta_text=cta_text, grade_name="none")
    if LOOP_END:
        add_loop_end(output_path)
    keep_voice(audio_path, audio_duration, output_path)
    shutil.rmtree(work_dir, ignore_errors=True)
    print(f"\n[DocCompose] Cartoon complete: {output_path} "
          f"({os.path.getsize(output_path) / (1024 * 1024):.1f} MB)")
    return output_path


# ─── Main composer ────────────────────────────────────────────────────────────

def compose_documentary(
    image_paths: List[str],
    audio_path: str,
    caption_segments: List[Dict],
    title: str = "true_crime",
    audio_duration: float = None,
    work_dir: str = None,
    # 0.5s, not 1.0s: scenes are now ~3-5s, and a 1s crossfade spent a quarter of each
    # one dissolving, which blunted exactly the snappier cutting the extra scenes buy.
    fade_duration: float = 0.5,
    word_segments: Optional[List[str]] = None,
    hook_text: str = None,
    cta_text: str = "Follow for more unsolved cases",
) -> str:
    """
    Full documentary composition pipeline.

    Flow:
      AI images -> Ken Burns clips -> crossfade background -> audio + captions -> final MP4

    Args:
        image_paths:       List of atmospheric scene image paths
        audio_path:        TTS narration audio (.mp3)
        caption_segments:  Word-timed caption data from caption_generator
        title:             Video title (used for filename)
        audio_duration:    Duration of narration in seconds (auto-detected if None)
        work_dir:          Temp directory for intermediate clips (auto-cleaned)
        fade_duration:     Crossfade duration in seconds between scenes
        word_segments:     Script text for each image scene (enables word-timed
                           display so images match what is being said). If None,
                           falls back to equal-duration distribution.

    Returns:
        Path to the final composed MP4 file
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_title = "".join(c for c in title if c.isalnum() or c in " _-").replace(" ", "_")[:40]
    output_path = os.path.join(OUTPUT_DIR, f"{safe_title}_{timestamp}.mp4")

    if work_dir is None:
        work_dir = os.path.join(OUTPUT_DIR, f"_tmp_{timestamp}")
    os.makedirs(work_dir, exist_ok=True)

    if audio_duration is None:
        audio_duration = get_video_duration(audio_path)

    n = len(image_paths)
    print(f"\n[DocCompose] Building documentary: {n} scenes x {audio_duration:.1f}s total")

    # ── Calculate per-scene display durations ──────────────────────────────────
    if word_segments and len(word_segments) == n:
        print("[DocCompose] Using word-timed scene durations...")
        scene_durations = _segment_durations(
            caption_segments, word_segments, audio_duration, fade_duration
        )
        for i, d in enumerate(scene_durations):
            print(f"  Scene {i+1}: {d:.1f}s")
    else:
        base = audio_duration / n
        scene_durations = [base] * n
        print(f"[DocCompose] Equal scene durations: {base:.1f}s each")

    # Each clip is the scene duration + fade overlap so there are no gaps
    clip_durations = [round(d + fade_duration + 0.1, 2) for d in scene_durations]

    # ── Step 1: Scene clips (real footage where available, else Ken Burns) ─────
    print("\n[DocCompose] Step 1/4 -- Building scene clips...")
    clip_paths = []
    for i, media_path in enumerate(image_paths):
        clip_path = os.path.join(work_dir, f"clip_{i:02d}.mp4")
        if str(media_path).lower().endswith(".mp4"):
            try:
                make_broll_clip(media_path, clip_durations[i], clip_path, scene_index=i)
            except Exception as e:
                # Never drop the scene: every clip duration is a slice of the narration
                # timeline, so a missing clip would slide the video out of sync with the
                # audio. Freeze a frame from the clip and pan it instead.
                print(f"[DocCompose] B-roll failed ({e})\n"
                      f"[DocCompose] Falling back to a still frame for scene {i+1}.")
                frame = os.path.join(work_dir, f"fallback_{i:02d}.jpg")
                subprocess.run(
                    [FFMPEG, "-y", "-i", os.path.abspath(media_path).replace("\\", "/"),
                     "-vframes", "1", "-q:v", "2", frame],
                    capture_output=True,
                )
                if not os.path.exists(frame):
                    raise RuntimeError(f"Scene {i+1}: b-roll unusable and no frame "
                                       f"could be extracted from {media_path}") from e
                make_ken_burns_clip(frame, clip_durations[i], i, clip_path)
        else:
            make_ken_burns_clip(media_path, clip_durations[i], i, clip_path)
        _pad_video_to(clip_path, clip_durations[i])   # no-op when already full length
        clip_paths.append(clip_path)

    # ── Step 2: Crossfade ──────────────────────────────────────────────────────
    print("\n[DocCompose] Step 2/4 -- Crossfading clips...")
    bg_path = os.path.join(work_dir, "background.mp4")
    crossfade_clips(clip_paths, clip_durations, fade_duration, bg_path)
    _ensure_background_covers(bg_path, audio_duration)

    # ── Step 3: Background music ───────────────────────────────────────────────
    if MUSIC_ENABLED:
        print("\n[DocCompose] Step 3/4 -- Mixing background music...")
        final_audio = mix_background_music(audio_path, audio_duration, work_dir)
    else:
        print("\n[DocCompose] Step 3/4 -- Music disabled, skipping...")
        final_audio = audio_path

    # ── Step 4: Audio + captions (+ hook & follow CTA overlays) ─────────────────
    print("\n[DocCompose] Step 4/4 -- Adding narration, captions, hook & CTA...")
    add_audio_and_captions(
        bg_path, final_audio, caption_segments, audio_duration, output_path,
        hook_text=hook_text, cta_text=cta_text,
    )
    if LOOP_END:
        add_loop_end(output_path)
    keep_voice(audio_path, audio_duration, output_path)

    # ── Cleanup ────────────────────────────────────────────────────────────────
    try:
        shutil.rmtree(work_dir)
    except Exception:
        pass

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\n[DocCompose] Complete: {output_path} ({size_mb:.1f} MB)")
    return output_path
