"""Cartoon on-screen text never draws a missing-glyph box.

29 Nov 2026 run 46292176837: the AI review blocked a cartoon for 'president□army chief'
and '2□1 decision' (an en dash the cairo toy text API can't draw; it has no font
fallback). 28 Nov it quoted 'nonÜte'. Typographic punctuation is turned into plain
ASCII and characters outside Latin-1 / Latin Extended-A are spelled with their base letter
or dropped, before anything is drawn.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cartoon import kit  # noqa: E402


class CleanText(unittest.TestCase):
    def test_dashes_become_hyphens(self):
        self.assertEqual(kit.clean_text("president–army chief"), "president-army chief")
        self.assertEqual(kit.clean_text("2–1 decision"), "2-1 decision")
        self.assertEqual(kit.clean_text("a—b‑c−d"), "a-b-c-d")

    def test_quotes_spaces_and_ellipsis(self):
        self.assertEqual(kit.clean_text("‘it’s’ “no”…"), "'it's' \"no\"...")
        self.assertEqual(kit.clean_text("11 pm on"), "11 pm on")

    def test_names_with_accents_are_kept(self):
        self.assertEqual(kit.clean_text("José Müller Łódź"), "José Müller Łódź")

    def test_other_characters_fall_back_to_the_base_letter_or_go(self):
        self.assertEqual(kit.clean_text("Nguyễn"), "Nguyen")
        self.assertEqual(kit.clean_text("case ★ file → closed"), "case  file  closed".replace("  ", " "))

    def test_text_draws_the_cleaned_string(self):
        import cairo
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 100)
        ctx = cairo.Context(surf)
        self.assertAlmostEqual(kit.text_width(ctx, "2–1", 40), kit.text_width(ctx, "2-1", 40), places=3)


class OverturnedIsNotClosed(unittest.TestCase):
    """29 Nov 2026: an overturned death sentence was stamped CASE CLOSED (AI review block)."""

    def test_overturned_conviction_counts_as_not_convicted(self):
        from cartoon import planner
        self.assertTrue(planner.is_convicted("In 2019 he was convicted and sentenced to life."))
        self.assertFalse(planner.is_convicted(
            "He was convicted and sentenced to death. In 2021 the verdict was overturned on a 2-1 decision."))
        self.assertFalse(planner.is_convicted("She was convicted in 1990, but her conviction was quashed in 2003."))

    def test_no_case_closed_stamp_when_overturned(self):
        from cartoon import planner
        script = ("He was convicted and sentenced to death in 2015. "
                  "Six years later the conviction was overturned and he walked free.")
        words, t = [], 0.0
        for w in script.split():
            words.append({"word": w, "start": t, "end": t + 0.3})
            t += 0.33
        p = planner.plan(script, words, t + 0.5, use_llm=False, log=lambda *a: None)
        self.assertFalse(p["convicted"])
        self.assertNotIn("CASE CLOSED", str(p["scenes"]))
        # and the same script without the appeal line DOES get the stamp (the test can fail)
        plain = "He was convicted and sentenced to death in 2015."
        words = [{"word": w, "start": i * 0.33, "end": i * 0.33 + 0.3} for i, w in enumerate(plain.split())]
        q = planner.plan(plain, words, len(words) * 0.33 + 0.5, use_llm=False, log=lambda *a: None)
        self.assertTrue(q["convicted"])
        self.assertIn("CASE CLOSED", str(q["scenes"]))


if __name__ == "__main__":
    unittest.main()
