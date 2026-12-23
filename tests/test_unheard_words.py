"""Words the transcriber missed get sensible times (23 Dec 2026: "scene 10 ('More than 250 police officers
launched...') starts 1.4 s before its first word" threw away a finished video)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tts_generator as tg

SCRIPT = "Her car was still locked. More than 250 police officers launched a search. Nobody was found."
WORDS = SCRIPT.split()


def heard(miss=(), pause=1.6):
    out, t = [], 0.0
    for i, w in enumerate(WORDS):
        if i not in miss:
            out.append({"word": w, "start": round(t, 2), "end": round(t + 0.3, 2)})
        t += 0.33 + (pause if w.endswith(".") else 0)
    return out


class UnheardWords(unittest.TestCase):
    def fixed(self, miss):
        return tg._correct_against_script(heard(miss), SCRIPT), heard()

    def test_a_missed_sentence_start_is_not_timed_in_the_pause(self):
        for miss in ({5}, {5, 6}, {5, 6, 7}, {4, 5, 6}):
            got, true = self.fixed(miss)
            self.assertEqual([w["word"] for w in got], WORDS)
            for i in miss:
                self.assertLess(abs(got[i]["start"] - true[i]["start"]), 0.45, (miss, WORDS[i]))

    def test_times_never_go_backwards(self):
        for miss in ({5}, {4, 5, 6}, {0, 1}, {12, 13, 14, 15}, {8, 9}):
            starts = [w["start"] for w in self.fixed(miss)[0]]
            self.assertEqual(starts, sorted(starts), miss)

    def test_a_word_missed_mid_sentence_is_still_shared_out(self):
        got, true = self.fixed({8})
        self.assertLess(abs(got[8]["start"] - true[8]["start"]), 0.1)


if __name__ == "__main__":
    unittest.main()
