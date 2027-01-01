"""Years and long numbers are timed on their own words (1 Jan 2027).

The script says "14 May 2008" but the narrator's timed words say "the fourteenth of May two thousand and eight".
Years never matched, so their time was guessed from the neighbours, 0.6-0.9 s out, and the cartoon gate threw away
finished videos ("the 'calendar' pop-up comes 0.8 s after '2008' is said", 8 of the 15 failed runs 23-31 Dec 2026 had a
timing block). The matcher also looked only 6 words ahead: a longer slip and nothing after it ever matched."""
import unittest

from cartoon import planner, qc


def timed(text, step=0.4):
    return [{"word": w, "start": round(i * step, 3), "end": round(i * step + step, 3)} for i, w in enumerate(text.split())]


SAID = "On the fourteenth of May two thousand and eight, nineteen-year-old Brandon called his parents from a ditch."
SCRIPT = "On 14 May 2008, 19-year-old Brandon called his parents from a ditch."


class NumberTiming(unittest.TestCase):
    def at(self, script, said, word):
        toks = planner.tokens_of(script)
        return planner.match_times(toks, timed(said))[toks.index(word)]

    def test_year_is_timed_on_its_first_spoken_word(self):
        self.assertAlmostEqual(self.at(SCRIPT, SAID, "2008,"), 5 * 0.4)
        self.assertAlmostEqual(self.at(SCRIPT, SAID, "14"), 2 * 0.4)
        self.assertAlmostEqual(self.at(SCRIPT, SAID, "19-year-old"), 9 * 0.4)

    def test_other_years_and_money(self):
        self.assertAlmostEqual(self.at("He left in 1994 alone.", "He left in nineteen ninety-four alone.", "1994"), 3 * 0.4)
        self.assertAlmostEqual(self.at("It was 2014 by then.", "It was twenty fourteen by then.", "2014"), 2 * 0.4)
        self.assertAlmostEqual(self.at("They took £5,000 in cash.", "They took five thousand pounds in cash.", "£5,000"), 2 * 0.4)
        self.assertAlmostEqual(self.at("It was the 1990s again.", "It was the nineteen nineties again.", "1990s"), 3 * 0.4)

    def test_digits_heard_as_digits_still_match(self):
        self.assertAlmostEqual(self.at(SCRIPT, "On the 14th of May 2008, 19 -year -old Brandon called his parents from a ditch.",
                                       "2008,"), 5 * 0.4)

    def test_a_long_slip_does_not_lose_the_rest(self):
        said = SAID.replace("Brandon", "la la la la la la la la la la la la Brandon")
        toks = planner.tokens_of(SCRIPT)
        times = planner.match_times(toks, timed(said))
        self.assertTrue(all(t is not None for t in times[toks.index("Brandon"):]), times)

    def test_times_never_run_backwards(self):
        times = [t for t in planner.match_times(planner.tokens_of(SCRIPT), timed(SAID)) if t is not None]
        self.assertEqual(times, sorted(times))

    def test_unrelated_speech_is_still_unheard(self):
        times = planner.match_times(planner.tokens_of(SCRIPT), timed("completely different words about gardening tools"))
        self.assertLess(sum(t is not None for t in times), 3)


class SecondHearing(unittest.TestCase):
    """A garbled first transcript is listened to once more; a video that really is out of step still fails."""
    def setUp(self):
        self.toks = planner.tokens_of(SCRIPT)
        self.plan = {"tokens": self.toks, "scenes": [{"t0": 0.0, "t1": 30.0, "span": (0, len(self.toks)), "props": [],
                                                       "actors": []}]}
        self.real = qc.transcribe

    def tearDown(self):
        qc.transcribe = self.real

    def hear(self, *replies):
        calls = []

        def fake(path, model="small", again=False):
            calls.append(again)
            return timed(replies[len(calls) - 1])
        qc.transcribe = fake
        return qc.hear_and_check(self.plan, "x.mp4"), calls

    def test_garbled_then_clear_passes(self):
        (failures, stats), calls = self.hear("static", SAID)
        self.assertEqual(failures, [])
        self.assertEqual(calls, [False, True])

    def test_garbled_twice_still_blocks(self):
        (failures, _), calls = self.hear("static", "more static")
        self.assertIn("of the script was heard", failures[0])
        self.assertEqual(len(calls), 2)

    def test_clear_first_time_listens_once(self):
        self.assertEqual(self.hear(SAID)[1], [False])


if __name__ == "__main__":
    unittest.main()
