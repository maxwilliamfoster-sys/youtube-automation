"""Lever 'style' = 'doodle' (Max's pick, 2026-12-10): stick figures, pencil on paper, 8 drawings a second."""
import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest

import cairo
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "analytics"))      # growth_stats

from cartoon import doodle, engine, kit, planner  # noqa: E402
import experiment_loop as el  # noqa: E402

SCRIPT = ("Police found a letter at the house. Detectives questioned a neighbour. "
          "Then the court said guilty and the judge sent him to prison.")


def _plan(duration=4.0):
    words = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.28} for i, w in enumerate(planner.tokens_of(SCRIPT))]
    pl = planner.plan(SCRIPT, words, duration, use_llm=False, log=lambda *a: None)
    engine.prepare(pl, [], 7)
    return pl


def _px(surf):
    surf.flush()
    return np.ndarray((kit.H, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())[:, :kit.W, :3].copy()


class StickFigure(unittest.TestCase):
    def test_drop_in_for_the_v6_person(self):
        # draw_frame passes the same keywords to either
        self.assertEqual(list(inspect.signature(doodle.stick_person).parameters),
                         list(inspect.signature(kit.person).parameters))

    def test_every_role_and_mood_draws(self):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
        for role in kit.ROLES:
            for mood in kit.MOODS:
                doodle.stick_person(kit.SafeCtx(surf), 540, 1600, role=role, mood=mood, walk=0.5, t=1.0, talk=0.7)

    def test_head_sits_where_the_face_checks_look(self):
        # engine._head_world / cartoon.qc put the face 422*s above the feet; the stick head must be inside it
        for s in (1.0, 0.8):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
            doodle.stick_person(kit.SafeCtx(surf), 540, 1700, s=s, role="man")
            a = _px(surf).max(axis=2) > 0
            neck = int(1700 - 365 * s)
            ys, xs = np.nonzero(a[:neck])
            cy = 1700 - 422 * s
            x0, y0, x1, y1 = engine.HEAD_SAFE
            self.assertGreaterEqual(ys.min(), cy + y0 * s)
            self.assertGreaterEqual(xs.min(), 540 + x0 * s)
            self.assertLessEqual(xs.max(), 540 + x1 * s)
            head_c = (ys.min() + neck) / 2
            self.assertLess(abs(head_c - cy), engine.FACE_R * s)


class Frames(unittest.TestCase):
    def test_default_render_is_the_v6_frame(self):
        pl = _plan()
        a = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
        b = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
        engine.draw_frame(kit.SafeCtx(a), pl, 1.3, 7)
        engine.draw_frame(kit.SafeCtx(b), pl, 1.3, 7, person_fn=kit.person, props=True)
        self.assertTrue(np.array_equal(_px(a), _px(b)))

    def test_doodle_frame_is_pencil_on_paper(self):
        pl = _plan()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
        step = engine._doodle_frame(surf, pl, 1.3, 7)
        self.assertEqual(step, 10)                                  # 1.3 s * 8 drawings a second
        img = _px(surf).astype(np.float32)
        v6 = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
        engine.draw_frame(kit.SafeCtx(v6), pl, 1.3, 7)
        # washed toward the paper colour: far lighter than the dark v6 frame
        self.assertGreater(img.mean(), _px(v6).astype(np.float32).mean() + 20)

    def test_frames_in_one_step_are_identical_and_the_next_step_boils(self):
        pl = _plan()
        f = []
        for t in (1.25, 1.3, 1.375):                               # steps 10, 10, 11
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, kit.W, kit.H)
            engine._doodle_frame(surf, pl, t, 7)
            f.append(_px(surf))
        self.assertTrue(np.array_equal(f[0], f[1]))
        self.assertFalse(np.array_equal(f[1], f[2]))

    def test_unknown_style_is_refused(self):
        with self.assertRaises(ValueError):
            engine.render(_plan(), os.path.join(tempfile.gettempdir(), "x.mp4"), style="clay", log=lambda *a: None)

    def test_render_short_doodle_video(self):
        pl = _plan(3.0)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "bg.mp4")
            engine.render(pl, out, seed_text="t", fps=10, log=lambda *a: None, style="doodle")
            ff = engine._ffmpeg()
            ffprobe = os.path.join(os.path.dirname(ff), os.path.basename(ff).replace("ffmpeg", "ffprobe"))
            dur = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                                 capture_output=True, text=True).stdout.strip()
            self.assertGreaterEqual(float(dur), 3.4)


class Lever(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "levers.json"), encoding="utf-8") as f:
            self.levers = json.load(f)

    def test_style_is_judged_on_views(self):
        style = next(x for x in self.levers["levers"] if x["lever"] == "style")
        # on hold since 2026-12-22: every video is the 3D style (Max)
        self.assertEqual((style["control"], style["variants"], style["planned_variants"], style.get("primary")),
                         ("scene3d", [], ["doodle"], "views72"))
        for v in style["planned_variants"]:
            self.assertIn(v, engine.STYLES)

    def test_on_hold_it_never_starts_but_can_be_queued_again(self):
        ledger = {"experiments": [
            {"id": "hook_card-1", "lever": "hook_card", "variant": False, "status": "reverted"},
            {"id": "length-1", "lever": "length", "variant": "long", "status": "reverted"}]}
        self.assertNotEqual(el.next_candidate(ledger, self.levers, {"values": {"hook_card": True}})[0]["lever"], "style")
        next(x for x in self.levers["levers"] if x["lever"] == "style")["variants"] = ["doodle"]
        lever, control, variant = el.next_candidate(ledger, self.levers, {"values": {"hook_card": True}})
        self.assertEqual((lever["lever"], control, variant), ("style", "scene3d", "doodle"))
        ledger["experiments"].append({"id": "style-1", "lever": "style", "variant": "doodle", "status": "reverted"})
        lever, _, variant = el.next_candidate(ledger, self.levers, {"values": {"hook_card": True}})
        self.assertEqual((lever["lever"], variant), ("length", "short"))

    def test_pipeline_passes_the_style_and_series_sit_out(self):
        src = open(os.path.join(ROOT, "main_documentary.py"), encoding="utf-8").read()
        self.assertIn('story["style"] = loop_vals.get("style") or _C.SCENE_STYLE', src)   # default "scene3d"
        self.assertIn('style=story["style"]', src)
        self.assertIn('loop_vals.pop("style")', src)

    def test_opencv_is_installed_in_the_cloud(self):
        with open(os.path.join(ROOT, "requirements.txt"), encoding="utf-8") as f:
            pins = [l.split("==")[1] for l in f.read().splitlines() if l.startswith("opencv-python-headless==")]
        self.assertEqual(len(pins), 1)
        # documentary.yml installs chatterbox-tts after requirements.txt, and on Python 3.11 it pulls
        # numpy back to 1.26. opencv 4.12+ declares numpy>=2, so keep a build that accepts numpy 1.x too.
        self.assertLess(tuple(int(x) for x in pins[0].split(".")[:2]), (4, 12))


if __name__ == "__main__":
    unittest.main()
