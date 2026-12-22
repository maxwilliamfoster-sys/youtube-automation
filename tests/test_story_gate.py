"""The TikTok check before anything is made (story_gate) and the search that goes on until a story passes."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import case_screen  # noqa: E402
import main_documentary as md  # noqa: E402
import series_queue  # noqa: E402
import story_gate  # noqa: E402
import story_generator as sg  # noqa: E402
from scene3d import planner  # noqa: E402

SCRIPT = ("She left the pub at midnight and walked home along the canal. Her bag was found on the river bridge. "
          "Police searched the woods for three days in 1984. The case remains unsolved. What happened to her?")
quiet = lambda *a, **k: None  # noqa: E731


def story(**kw):
    return {"title": "The midnight walk", "case_name": "Jane Roe", "script": SCRIPT, "hook": "She left the pub at midnight.",
            "cta": "What do you think happened?", "caption": "She never came home.\n\n#truecrime #unsolved",
            "tiktok_title": "The disappearance of Jane Roe", "compliance": {"verdict": "OK"},
            "accuracy_score": 9, "interest_score": 8, **kw}


def board(title, sentences, places, feedback=""):
    return [{"s": i + 1, "beats": [{"word": s.split()[0], "place": places[i % 5], "actors": [{"role": "police", "action": "look_around", "mood": "worried"}]}]}
            for i, s in enumerate(sentences)]


PASS = {"verdict": "PASS", "problem": "none", "reasons": []}


def block(problem):
    return {"verdict": "BLOCK", "problem": problem, "reasons": ["sentence 2: wrong"]}


class Gate(unittest.TestCase):
    def run_gate(self, answers, st=None, style="scene3d", llm=board):
        self.asked, self.boards = [], []
        it = iter(answers)

        def ask(system, user):
            self.asked.append((system, user))
            a = next(it)
            if isinstance(a, Exception):
                raise a
            return a

        def boards(*a, **k):
            self.boards.append(k.get("feedback", ""))
            return llm(*a, **k)
        self.story = st or story()
        with mock.patch.object(story_gate, "_ask", ask), mock.patch.object(planner, "_llm", boards):
            return story_gate.check(self.story, style, "ctx", log=quiet)

    def test_a_good_story_passes_and_keeps_its_storyboard(self):
        self.assertTrue(self.run_gate([PASS])["ok"])
        self.assertEqual(len(self.story["storyboard"]), 3)
        self.assertEqual(len(self.boards), 1)

    def test_the_reviewer_sees_the_words_the_cards_and_every_planned_picture(self):
        self.run_gate([PASS])
        system, user = self.asked[0]
        for part in ("What do you think happened?", "The disappearance of Jane Roe", "police (look around, worried)", "3. "):
            self.assertIn(part, user)
        self.assertIn("TikTok Community Guidelines", system)

    def test_wrong_pictures_get_one_new_storyboard_with_the_reasons(self):
        self.assertTrue(self.run_gate([block("pictures"), PASS])["ok"])
        self.assertEqual(self.boards[0], "")
        self.assertIn("sentence 2: wrong", self.boards[1])

    def test_pictures_wrong_twice_refuses_the_story(self):
        res = self.run_gate([block("pictures")] * 2)
        self.assertEqual((res["ok"], res["problem"]), (False, "pictures"))
        self.assertNotIn("storyboard", self.story)

    def test_a_bad_story_is_refused_at_once(self):
        res = self.run_gate([block("story")])
        self.assertEqual((res["ok"], res["problem"], len(self.boards)), (False, "story", 1))

    def test_word_problems_cost_no_ai_call(self):
        res = self.run_gate([], story(caption="Comment to win! see www.example.com #fyp"))
        self.assertFalse(res["ok"])
        self.assertEqual((self.asked, self.boards), ([], []))

    def test_an_unreviewed_compliance_verdict_is_refused(self):
        self.assertFalse(self.run_gate([], story(compliance={}))["ok"])

    def test_a_dead_reviewer_does_not_lose_the_story(self):
        res = self.run_gate([RuntimeError("429"), RuntimeError("429")])
        self.assertTrue(res["ok"])
        self.assertFalse(res["reviewed"])

    def test_junk_reviews_are_survived(self):
        self.assertFalse(self.run_gate([{}, {"verdict": "block", "reasons": "text", "problem": 3}])["ok"])

    def test_a_wrong_caption_is_replaced_and_the_story_kept(self):
        res = self.run_gate([block("caption"), PASS], story(cta="Where is her body?"))
        self.assertTrue(res["ok"])
        self.assertEqual(len(self.boards), 1)
        self.assertEqual(self.story["caption"], "She left the pub at midnight and walked home along the canal. What do you think happened?\n\n#truecrime #unsolved")
        self.assertEqual(self.story["cta"], "What do you think happened?")
        self.assertFalse(self.run_gate([block("caption"), block("caption")])["ok"])

    def test_a_series_card_is_kept(self):
        self.run_gate([block("caption"), PASS], story(cta="Part 2 next."))
        self.assertEqual(self.story["cta"], "Part 2 next.")

    def test_no_smartphones_before_mobiles(self):
        def held(script, sentence):
            return planner.clean_actor({"role": "man", "action": "phone", "mood": "neutral"}, sentence, script, False)["hold"]
        s = "In 1969 a man rang the house. In 2024 police rang her son."
        self.assertEqual(held(s, "In 1969 a man rang the house."), "handset")
        self.assertEqual(held(s, "In 2024 police rang her son."), "phone")
        self.assertEqual(held("He rang her. It was 1975.", "He rang her."), "handset")
        self.assertEqual(held("He rang her.", "He rang her."), "phone")

    def test_the_husband_and_the_kidnapper_never_share_a_face(self):
        def beat(mood):
            return {"beats": [{"word": "", "place": "farmyard", "actors": [{"role": "man", "action": "talk", "mood": mood}]}]}
        text = "The kidnapper rang at midnight that night. Her husband waited beside the phone all night. The kidnapper rang again before the morning."
        pl = planner.plan(text, [], 20, storyboard={0: beat("angry"), 1: beat("worried"), 2: beat("sly")}, log=quiet, posts=[])
        ids = [x["id"] for sc in pl["scenes"] for bt in sc["beats"] for x in bt["actors"]]
        self.assertEqual(ids, ["man2", "man", "man2"])
        self.assertLessEqual({"man", "man2"}, set(pl["cast"]))

    def test_apostrophes_stay_on_screen(self):
        from video_composer import escape_ffmpeg_text as esc
        self.assertEqual(esc("WHERE IS MCKAY'S 'WIFE'?"), "WHERE IS MCKAY\u2019S WIFE?")
        self.assertNotIn("'", esc("DON'T \u2018x\u2019"))

    def test_other_styles_are_checked_on_the_words_only(self):
        self.assertTrue(self.run_gate([PASS], style="cartoon")["ok"])
        self.assertEqual(self.boards, [])

    def test_what_was_approved_is_what_gets_animated(self):
        self.run_gate([PASS])
        raw = self.story["storyboard"]
        draft = planner.plan(SCRIPT, [], 30, title="t", storyboard=raw, log=quiet, posts=[])
        ws = [{"word": w, "start": i / 2.1, "end": (i + .9) / 2.1} for i, w in enumerate(SCRIPT.split())]
        final = planner.plan(SCRIPT, ws, 42, title="t", storyboard=raw, log=quiet, posts=[])
        self.assertEqual(draft["places"], final["places"])
        self.assertEqual(story_gate.describe(draft), story_gate.describe(final))

    def test_a_failed_storyboard_still_gives_a_plan_to_check(self):
        def dead(*a, **k):
            raise RuntimeError("down")
        self.assertTrue(self.run_gate([PASS], llm=dead)["ok"])
        self.assertEqual(self.story["storyboard"], {})


class Search(unittest.TestCase):
    """generate_true_crime_story with every AI step faked."""
    def setUp(self):
        self.n, self.rejected, self.saved = 0, [], []

        def pick():
            self.n += 1
            return {"title": f"Case {self.n}", "extract": "x", "url": "u", "full_text": "x"}
        for target, attr, val in [
            (sg, "Groq", lambda **k: None), (sg, "_seed_used_cases", quiet), (sg, "_pick_fresh_case", pick),
            (sg, "_USED_CASES", []), (sg, "_is_duplicate", lambda *a: False), (sg, "_valid_case_name", bool),
            (sg, "_prescreen_case", lambda c, s: {"go": True, "category": "", "reason": ""}),
            (sg, "_research_case", lambda c, s: {"case_name": s["title"]}), (sg, "_try_series", lambda *a: None),
            (sg, "_write_script", lambda *a, **k: "script"), (sg, "_fit_length", lambda s: s),
            (sg, "_save_recent_case", self.saved.append), (case_screen, "screen_full_text", lambda t: ""),
            (case_screen, "record_rejection", lambda *a: self.rejected.append(a)),
        ]:
            mock.patch.object(target, attr, val).start()
        self.addCleanup(mock.patch.stopall)

    def finalise(self, fn):
        mock.patch.object(sg, "_finalise", lambda c, case, name, script: fn(int(name.split()[1]), story(case_name=name))).start()

    def test_keeps_searching_past_the_attempt_limit_until_one_passes(self):
        self.finalise(lambda n, s: (s, "approved" if n == 30 else "rejected"))
        out = sg.generate_true_crime_story(max_attempts=8, keep_going=lambda: True)
        self.assertEqual((out["case_name"], out["cases_looked_at"]), ("Case 30", 30))

    def test_a_story_refused_before_animation_is_remembered_and_the_next_one_is_used(self):
        self.finalise(lambda n, s: (s, "approved"))
        accept = lambda s: {"ok": s["case_name"] == "Case 3", "problem": "story", "reasons": []}  # noqa: E731
        out = sg.generate_true_crime_story(max_attempts=8, accept=accept, keep_going=lambda: True)
        self.assertEqual(out["case_name"], "Case 3")
        self.assertEqual([r[:2] for r in self.rejected], [("Case 1", "story_gate"), ("Case 2", "story_gate")])
        self.assertEqual(self.saved, ["Case 3"])

    def test_the_prescreen_never_switches_off_in_a_long_search(self):
        mock.patch.object(sg, "_prescreen_case", lambda c, s: {"go": s["title"] == "Case 25", "category": "gore", "reason": "r"}).start()
        self.finalise(lambda n, s: (s, "approved"))
        self.assertEqual(sg.generate_true_crime_story(keep_going=lambda: True)["case_name"], "Case 25")

    def test_stops_when_time_is_up(self):
        self.finalise(lambda n, s: (s, "rejected"))
        with self.assertRaises(sg.NoSafeCaseError):
            sg.generate_true_crime_story(max_attempts=8, keep_going=lambda: self.n < 20)
        self.assertEqual(self.n, 20)

    def test_a_good_enough_story_is_used_after_the_usual_attempts_if_it_passes_the_gate(self):
        self.finalise(lambda n, s: (dict(s, interest_score=n), "safe_lowq" if n < 4 else "rejected"))
        accept = lambda s: {"ok": s["case_name"] == "Case 2", "problem": "story", "reasons": []}  # noqa: E731
        out = sg.generate_true_crime_story(max_attempts=8, accept=accept, keep_going=lambda: True)
        self.assertEqual((out["case_name"], self.n), ("Case 2", 8))

    def test_dead_sources_and_dead_reviewers_end_the_search(self):
        self.finalise(lambda n, s: (dict(s, compliance={"verdict": "BANNED", "reasons": ["review error"]}), "rejected"))
        with self.assertRaises(sg.NoSafeCaseError):
            sg.generate_true_crime_story(keep_going=lambda: True)
        self.assertEqual(self.n, sg.MAX_REVIEW_ERRORS)
        with mock.patch.object(sg, "_pick_fresh_case", dict), self.assertRaises(sg.NoSafeCaseError):
            sg.generate_true_crime_story(keep_going=lambda: True)

    def test_without_keep_going_the_old_limit_holds(self):
        self.finalise(lambda n, s: (s, "rejected"))
        with self.assertRaises(sg.NoSafeCaseError):
            sg.generate_true_crime_story(max_attempts=4)
        self.assertEqual(self.n, 4)


class TimeSavers(unittest.TestCase):
    def test_a_gesture_may_sit_in_the_pause_before_its_sentence_only(self):
        from cartoon import qc
        text = "A man left. Guests saw him near the lake that night."
        toks = text.split()
        heard = [{"word": w, "start": i * 0.5 + (1.5 if i > 2 else 0), "end": 0} for i, w in enumerate(toks)]

        def fails(cue, early):
            t = heard[cue]["start"] - early
            plan = {"tokens": toks, "scenes": [
                {"span": [0, 3], "t0": 0, "t1": 2.3, "props": [], "actors": []},
                {"span": [3, len(toks)], "t0": 2.3, "t1": 9, "props": [], "actors": [{"role": "man", "action": "point", "cue": cue, "t": t}]}]}
            return qc.check_sync(plan, heard)[0]
        self.assertEqual(fails(3, 0.7), [])
        self.assertTrue(fails(3, 1.4))
        self.assertTrue(fails(3, -0.7))
        self.assertTrue(fails(5, 0.7))

    def test_retakes_stop_only_when_the_checker_hears_the_same_again(self):
        from chatterbox_narrator import _same_mishearing as same
        self.assertTrue(same([0.65], 0.65))
        self.assertFalse(same([], 0.65))
        self.assertFalse(same([0.56], 0.75))
        self.assertFalse(same([0.3], 0.3))


class Wiring(unittest.TestCase):
    def test_a_refused_series_part_is_marked_and_a_new_case_found(self):
        blocked = []
        with mock.patch.object(series_queue, "next_part", lambda: story(from_series_queue=True, series_part=2)), \
                mock.patch.object(series_queue, "mark_blocked", blocked.append), \
                mock.patch.object(story_gate, "check", lambda *a, **k: {"ok": False, "problem": "story", "reasons": []}), \
                mock.patch.object(sg, "generate_true_crime_story", lambda **k: {"case_name": "new"}):
            self.assertEqual(md._find_story("scene3d")["case_name"], "new")
        self.assertEqual(len(blocked), 1)

    def test_the_search_stops_for_time_or_allowance(self):
        with mock.patch.object(md, "SEARCH_UNTIL", 1e12), \
                mock.patch.object(sg, "writer_preflight", lambda: SimpleNamespace(ok=True)):
            self.assertTrue(md._keep_searching())
        with mock.patch.object(md, "SEARCH_UNTIL", 1e12), \
                mock.patch.object(sg, "writer_preflight", lambda: SimpleNamespace(ok=False)):
            self.assertFalse(md._keep_searching())
        with mock.patch.object(md, "SEARCH_UNTIL", 0):
            self.assertFalse(md._keep_searching())

    def test_the_story_is_settled_before_the_voice_and_its_storyboard_reaches_the_renderer(self):
        src = open(os.path.join(ROOT, "main_documentary.py"), encoding="utf-8").read()
        body = src[src.index("def _generate_one()"):]
        self.assertLess(body.index("_find_story("), body.index("chatterbox_narrator.generate"))
        self.assertIn('storyboard=story.get("storyboard")', body)

    def test_the_rejection_code_is_public_safe(self):
        self.assertTrue(case_screen.is_allowed_code(case_screen.reason_code("story_gate", "John Smith did it"), "story_gate"))


if __name__ == "__main__":
    unittest.main()
