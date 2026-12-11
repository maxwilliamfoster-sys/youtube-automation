"""
Upload gate wiring + review fixes (2026-10-16), offline: no Groq, no Buffer, no Telegram.

    py -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import image_generator as ig  # noqa: E402
import main_documentary as md  # noqa: E402
import series_queue  # noqa: E402
import tiktok_buffer  # noqa: E402
import tts_generator  # noqa: E402


class TestCaptionsCoverEveryWord(unittest.TestCase):
    def test_words_whisper_missed_still_get_captions(self):
        script = ("Ricky Reel, a 20-year-old Brunel student, vanished after a night out. "
                  "He was last seen near Options Nightclub — in October.")
        heard = [{"word": w, "start": s, "end": s + 0.3, "duration": 0.3} for w, s in
                 [("Ricky", 0.0), ("Real", 0.4), ("student", 2.5), ("vanished", 3.0),
                  ("nightclub", 8.0), ("October", 9.0)]]
        out = tts_generator._correct_against_script(heard, script)
        words = [w["word"] for w in out]
        self.assertEqual(words, [w for w in script.split() if w != "—"])
        starts = [w["start"] for w in out]
        self.assertEqual(starts, sorted(starts))              # in order, no overlaps back
        self.assertEqual(out[0]["start"], 0.0)
        self.assertLessEqual(out[-1]["end"], 9.3 + 1e-6)

    def test_wrong_audio_is_not_force_fitted(self):
        heard = [{"word": w, "start": i, "end": i + 0.5, "duration": 0.5}
                 for i, w in enumerate("completely different words about the weather".split())]
        out = tts_generator._correct_against_script(heard, "Ricky Reel vanished after a night out.")
        self.assertEqual([w["word"] for w in out], [w["word"] for w in heard])


class TestMoodFootage(unittest.TestCase):
    def test_queries_come_from_the_vetted_list_and_never_repeat(self):
        vetted = {q for _, qs in ig.MOOD_THEMES for q in qs} | set(ig.MOOD_DEFAULT)
        segs = ["On a Saturday afternoon she ate a Sunday roast with her family.",
                "Police searched the woods.", "The trial collapsed.", "He was never seen again.",
                "A sheep farmer found the bag.", "Years passed.", "Nothing.", "Nothing more."]
        qs = ig._generate_pexels_queries("x", segs)
        self.assertEqual(len(qs), len(segs))
        self.assertTrue(set(qs) <= vetted, qs)
        self.assertEqual(len(set(qs)), len(qs))
        self.assertFalse(any(w in " ".join(qs) for w in ("roast", "sheep", "food", "dinner")))

    def test_a_line_gets_footage_matching_what_it_says(self):
        # 28 Oct - 4 Nov 2026: every pattern was unmatchable, so every video used the
        # same 12 fallback moods in the same order and nothing noticed.
        for line, expected in (
            ("Police searched the woods.", {"police tape", "magnifying glass", "documents on desk"}),
            ("The trial collapsed.", {"courthouse", "judge gavel", "law books", "documents on desk"}),
            ("A letter arrived at the house.", {"old photographs", "typewriter", "law books", "documents on desk"}),
            ("The boat drifted off the coast.", {"stormy sea"}),
            ("Her family holds a vigil.", {"candle in the dark"}),
        ):
            for _ in range(10):
                self.assertIn(ig._generate_pexels_queries("x", [line])[0], expected, line)

    def test_a_line_with_no_theme_does_not_always_open_the_same_way(self):
        # Scripts split into 12 short chunks, so many match no theme. A fixed backup order
        # gave storm clouds as the opening shot of nearly every video.
        openings = {ig._generate_pexels_queries("x", ["Nothing to match here."])[0] for _ in range(40)}
        self.assertGreater(len(openings), 4)

    def test_the_same_theme_does_not_always_lead_with_the_same_mood(self):
        moods = {ig._generate_pexels_queries("x", ["The trial collapsed."])[0] for _ in range(40)}
        self.assertGreater(len(moods), 1)

    def test_different_stories_get_different_footage(self):
        court = ["The jury took four hours.", "The judge ordered a retrial.", "He was acquitted."]
        coast = ["The boat drifted off the coast.", "A storm passed.", "Her diary was found."]
        self.assertNotEqual(ig._generate_pexels_queries("x", court),
                            ig._generate_pexels_queries("x", coast))

    def test_no_control_characters_in_the_picker_source(self):
        # How the patterns broke: a patch script wrote the two characters \b as one backspace.
        with open(ig.__file__, "rb") as f:
            source = f.read()
        self.assertEqual([c for c in source if c < 32 and c not in (9, 10, 13)], [])


class TestCredits(unittest.TestCase):
    def test_cc_by_photos_are_credited_in_the_caption(self):
        imgs = [{"licence": "CC BY-SA 4.0", "credit": "Jane Doe"},
                {"licence": "CC BY-SA 4.0", "credit": "Jane Doe"},
                {"licence": "CC0", "credit": "public domain"},
                {"licence": "CC BY 2.0", "credit": "Geograph user"}]
        line = md._credit_line(imgs)
        self.assertEqual(line, "📷 Photos: Jane Doe (CC BY-SA 4.0); Geograph user (CC BY 2.0) via Wikimedia Commons")
        self.assertEqual(md._credit_line([{"licence": "Pexels", "credit": ""}]), "")


class TestSeriesBlocked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False).name
        state = {"pending": [{"case_name": "X", "series_part": 2, "series_total": 3},
                             {"case_name": "X", "series_part": 3, "series_total": 3}]}
        with open(self.tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        mock.patch.object(series_queue, "_load", self.load).start()
        mock.patch.object(series_queue, "_save", self.save).start()

    def load(self):
        with open(self.tmp, encoding="utf-8") as fh:
            return json.load(fh)

    def save(self, state):
        with open(self.tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh)

    def tearDown(self):
        mock.patch.stopall()
        os.remove(self.tmp)

    def pending(self):
        return self.load()["pending"]

    def test_second_block_drops_the_rest_of_the_series(self):
        part = {"case_name": "X", "series_part": 2, "from_series_queue": True}
        series_queue.mark_blocked(part)
        self.assertEqual(len(self.pending()), 2)              # one more try
        series_queue.mark_blocked(part)
        self.assertEqual(self.pending(), [])

    def test_permanent_block_drops_at_once(self):
        series_queue.mark_blocked({"case_name": "X", "series_part": 2, "from_series_queue": True},
                                  permanent=True)
        self.assertEqual(self.pending(), [])


class TestHostingAndGate(unittest.TestCase):
    def test_prune_by_upload_order_not_name(self):
        order = ["Zeta_case.mp4", "Alpha_case.mp4", "Mid_case.mp4"]
        delete, new = tiktok_buffer.prune_plan(set(order), order, "Beta.mp4", keep=3)
        self.assertEqual(delete, ["Zeta_case.mp4"])           # oldest upload, not "Alpha"
        self.assertEqual(new, ["Alpha_case.mp4", "Mid_case.mp4", "Beta.mp4"])

    def test_post_video_refuses_a_file_the_gate_never_approved(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as fh:
            fh.write(b"never checked")
        try:
            with mock.patch.object(tiktok_buffer, "find_channel") as fc, \
                    mock.patch.object(tiktok_buffer, "host_video") as host:
                ok, detail = tiktok_buffer.post_video(fh.name, "caption")
            self.assertFalse(ok)
            self.assertTrue(detail.startswith("BLOCKED by upload gate"))
            fc.assert_not_called()
            host.assert_not_called()
        finally:
            os.remove(fh.name)

    def test_gate_profile_requires_ai_review_and_ai_label(self):
        p = md._gate_profile()
        self.assertEqual(p["ai_review"], "required")
        self.assertTrue(p["ai_realistic"])
        self.assertIsNone(md._gate_profile(sample=True)["ledger"])

    def test_ai_label_only_when_ai_pictures_can_be_in_it(self):
        # Max, 2026-11-24: cartoons drawn by code + a generic TTS narrator aren't realistic
        # AI content, so no label; the stock path can use Pollinations AI photos, so it keeps it
        import config
        with mock.patch.object(config, "NARRATOR_REAL_VOICE", False):
            self.assertFalse(md.needs_ai_label({"visual": "cartoon"}))
            self.assertTrue(md.needs_ai_label({"visual": "stock"}))
            self.assertTrue(md.needs_ai_label({}))
        self.assertFalse(md._gate_profile(ai_realistic=False)["ai_realistic"])

    def test_real_person_voice_clone_always_gets_the_ai_label(self):
        # 2026-12-11: narrator cloned from Max's friend's real voice = realistic AI audio
        import config
        with mock.patch.object(config, "NARRATOR_REAL_VOICE", True):
            self.assertTrue(md.needs_ai_label({"visual": "cartoon"}))
            self.assertTrue(md.needs_ai_label({"visual": "stock"}))

    def test_default_narrator_is_the_mate_clone(self):
        import config
        self.assertEqual(config.CHATTERBOX_REFERENCE, "assets/narrator_ref_mate.wav")
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), config.CHATTERBOX_REFERENCE)))
        self.assertTrue(config.NARRATOR_REAL_VOICE)

    def test_post_video_sends_the_label_it_is_given(self):
        sent = {}
        with mock.patch.object(tiktok_buffer, "find_channel", return_value={"id": "c"}),                 mock.patch.object(tiktok_buffer, "host_video", return_value="https://x/v.mp4"),                 mock.patch.object(tiktok_buffer, "post_time", return_value=None),                 mock.patch.object(tiktok_buffer, "_create_post",
                                  side_effect=lambda q, v: sent.update(v) or {"message": "stop"}):
            for label in (False, True):
                sent.clear()
                with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as fh:
                    fh.write(b"x")
                try:
                    with mock.patch("upload_gate.require", return_value=None):
                        tiktok_buffer.post_video(fh.name, "caption", ai_label=label)
                finally:
                    os.remove(fh.name)
                self.assertIs(sent["i"]["metadata"]["tiktok"]["isAiGenerated"], label)


if __name__ == "__main__":
    unittest.main()


class TestGitErrors(unittest.TestCase):
    def test_git_error_hides_token(self):
        bad = mock.Mock(returncode=1, stdout="",
                        stderr="fatal: https://x-access-token:SECRET123@github.com/o/r.git denied")
        with mock.patch.object(tiktok_buffer.subprocess, "run", return_value=bad), \
                mock.patch.dict(os.environ, {"GITHUB_TOKEN": "SECRET123"}):
            with self.assertRaises(tiktok_buffer.PublishError) as cm:
                tiktok_buffer._git(["push", "origin", "media"], ".")
        self.assertNotIn("SECRET123", str(cm.exception))
        self.assertIn("***", str(cm.exception))
