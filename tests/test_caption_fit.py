"""A one-word caption must fit inside the 1080 px frame.

29 Nov 2026 review: the Matt Ratana cartoon showed "TWENTY-THREE-YEAR-OLD" cut off at both
edges (1,203 px wide at 84 px Montserrat Bold). Long words now shrink to fit; normal words
keep the full size.
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _sizes(filter_text):
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"text='([^']+)':fontsize=(\d+):", filter_text)}


class CaptionFitsTheFrame(unittest.TestCase):
    def test_a_long_hyphenated_word_shrinks_to_fit(self):
        from video_composer import build_filter_script, caption_font_size, CAPTION_MAX_WIDTH
        seg = [{"text": "twenty-three-year-old", "start": 0.0, "end": 0.6}]
        size = _sizes(build_filter_script(seg, "scale=1080:1920"))["TWENTY-THREE-YEAR-OLD"]
        self.assertLess(size, 84)
        self.assertEqual(caption_font_size("TWENTY-THREE-YEAR-OLD"), size)
        # The font is downloaded at render time (setup_music.py --font-only), not committed,
        # so the tests workflow doesn't have it: measure with it only when it's there.
        font_path = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "assets", "MontserratBold.ttf")
        if os.path.exists(font_path):
            from PIL import ImageFont
            font = ImageFont.truetype(font_path, size)
            self.assertLessEqual(font.getlength("TWENTY-THREE-YEAR-OLD"), CAPTION_MAX_WIDTH)
        else:
            self.assertLessEqual(len("TWENTY-THREE-YEAR-OLD") * size * 0.68, CAPTION_MAX_WIDTH)

    def test_normal_words_keep_the_full_size(self):
        from video_composer import build_filter_script
        from config import CAPTION_FONT_SIZE
        seg = [{"text": "custody", "start": 0.0, "end": 0.4},
               {"text": "responsibility", "start": 0.4, "end": 0.9}]
        sizes = _sizes(build_filter_script(seg, "scale=1080:1920"))
        self.assertEqual(sizes["CUSTODY"], CAPTION_FONT_SIZE)
        self.assertEqual(sizes["RESPONSIBILITY"], CAPTION_FONT_SIZE)

    def test_never_below_the_floor(self):
        from video_composer import caption_font_size
        self.assertGreaterEqual(caption_font_size("X" * 80), 44)


if __name__ == "__main__":
    unittest.main()
