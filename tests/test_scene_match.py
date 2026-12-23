"""The places and costumes suit the story (Max, 23 Dec 2026). The first 3D post told a Sri Lankan case in a
British street: a priest in a striped jumper who turned into a detective, a builder and a robed judge in the
evidence store, and a reporter whose spiky hair looked like a crown."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import story_gate
from cartoon.planner import split_sentences
from scene3d import catalogue, planner, qc, setting

SCRIPT = ("Army buses vanished after crossing Vattuvagal bridge on May 18. Hundreds vanished after boarding Sri Lankan army buses on May 18. "
          "Father Francis, a Tamil Catholic priest and former St. Patrick's principal. He warned the Vatican of genocide in a May 10 letter. "
          "He knew the warning could cost his life, yet he stayed. Soldiers placed them on army buses that vanished without trace. "
          "The UN labelled it the largest enforced disappearance by the army. No bodies, no records, no official answer followed. "
          "What do you think happened?")
WHERE = "Sri Lanka (Vattuvagal bridge area)"
N = {"priest": 2, "letter": 3, "stayed": 4, "no_records": 7, "think": 8}


def plan(script, where="", board=None, posts=()):
    words = [{"word": w, "start": i / 2.6, "end": (i + 0.9) / 2.6} for i, w in enumerate(script.split())]
    return planner.plan(script, words, len(words) / 2.6 + 0.5, title="t", use_llm=False, log=lambda *a: None, posts=list(posts),
                        storyboard=board, where=where)


def beat(place, *actors):
    return {"beats": [{"word": "", "place": place, "actors": [dict({"action": "talk", "mood": "neutral"}, role=r) for r in actors]}]}


def roles(pl, i):
    return [a["role"] for b in pl["scenes"][i]["beats"] for a in b["actors"]]


class TheCountry(unittest.TestCase):
    def test_where_a_case_happened(self):
        for where, want in {WHERE: "warm", "Southwest England (Devon and Cornwall)": "uk", "Nottingham": "uk", "Boston, Lincolnshire": "uk",
                            "Boston, Massachusetts": "west", "London, Ontario, Canada": "west", "Birmingham, Alabama": "west", "Lagos, Nigeria": "warm",
                            "New South Wales, Australia": "west", "Dublin, Ireland": "uk", "Mexico City": "warm", "Albuquerque, New Mexico": "west",
                            "Paris, France": "west", "Birmingham, AL": "west", "London, UK": "uk", "Tehran, Iran": "warm", "New England": "west", "Atlanta, Georgia": "west", "Durham, North Carolina": "west", "": "any"}.items():
            self.assertEqual(setting.region(where), want, where)

    def test_the_script_says_where_when_the_case_does_not(self):
        self.assertEqual(setting.region("", "She lived in Leeds."), "uk")
        self.assertEqual(setting.region("", "Hundreds boarded Sri Lankan army buses."), "warm")
        self.assertEqual(setting.region("", "He sat down for a turkey dinner."), "any")

    def test_a_british_street_is_never_shown_abroad(self):
        board = {i: beat("terrace_street" if i % 2 else "phone_box_corner", "man") for i in range(9)}
        for where, script in ((WHERE, SCRIPT), ("Ohio, United States", SCRIPT), ("", "She lived on a quiet street. The phone rang at midnight.")):
            self.assertFalse(set(plan(script, where, board)["places"]) & setting.UK_ONLY, where)
        self.assertIn("terrace_street", plan("She lived on a quiet street in Leeds. Her neighbours heard nothing at all.", "Leeds",
                                             {0: beat("terrace_street", "woman")})["places"])

    def test_the_storyboard_ai_is_told_the_country_and_not_offered_british_streets(self):
        seen = {}

        def llm(title, sentences, places, where="", feedback=""):
            seen.update(places=places, where=where)
            return []
        old, planner._llm = planner._llm, llm
        try:
            planner.make_storyboard(SCRIPT, "t", log=lambda *a: None, posts=[], where=WHERE)
        finally:
            planner._llm = old
        self.assertEqual(seen["where"], WHERE)
        self.assertFalse(set(seen["places"]) & setting.UK_ONLY)

    def test_the_drawing_is_told_the_region(self):
        pl = plan(SCRIPT, WHERE)
        self.assertEqual({p["region"] for p in pl["places"].values()} | {c["region"] for c in pl["cast"].values()}, {"warm"})

    def test_enough_places_are_left_abroad_after_many_posts(self):
        posts = []
        for i in range(20):
            pl = plan(SCRIPT, WHERE, posts=posts)
            self.assertFalse(set(pl["places"]) & (catalogue.locked(posts) | setting.banned("warm", "southasia")))
            posts.append({"title": str(i), "places": list(pl["places"].values())})


class TheCostume(unittest.TestCase):
    def test_a_priest_is_a_priest_and_stays_one(self):
        pl = plan(SCRIPT, WHERE, {N["priest"]: beat("church_inside", "man"), N["letter"]: beat("post_office", "man"), N["stayed"]: beat("detectives_office", "detective")})
        for k in ("priest", "letter", "stayed"):
            self.assertEqual(roles(pl, N[k])[:1], ["priest"], k)

    def test_a_dad_is_not_a_priest(self):
        pl = plan("Her father walked home from work that night. He never arrived at the house.", "Leeds", {0: beat("high_street", "man")})
        self.assertNotIn("priest", roles(pl, 0) + roles(pl, 1))
        self.assertEqual(roles(plan("Her father walked home from work.", "Leeds", {0: beat("high_street", "priest")}), 0), ["man"])

    def test_no_builder_or_judge_among_the_evidence(self):
        pl = plan(SCRIPT, WHERE, {N["no_records"]: beat("evidence_store", "worker"), N["think"]: beat("evidence_store", "judge")})
        self.assertFalse({"worker", "judge", "lawyer"} & set(roles(pl, N["no_records"]) + roles(pl, N["think"])))

    def test_people_with_a_named_job_keep_it(self):
        for text, place, role in (("Two workers dug up the patio behind the house.", "building_site", "worker"), ("A nurse found him at the hospital.", "hospital_ward", "nurse"),
                                  ("The judge sentenced him to life in prison.", "courtroom", "judge"), ("DNA tests at the lab matched one man.", "forensic_lab", "scientist"),
                                  ("A detective opened the old files again.", "records_archive", "detective")):
            self.assertIn(role, roles(plan(text, "Leeds", {0: beat(place, role)}), 0), text)

    def test_a_judge_is_only_ever_in_court(self):
        pl = plan("The judge sentenced him to life in prison. The town was silent.", "Leeds", {0: beat("park_pond", "judge")})
        for b in pl["scenes"][0]["beats"]:
            if "judge" in [a["role"] for a in b["actors"]]:
                self.assertIn(b["place"], planner.COURT)

    def test_the_shadow_in_court_becomes_a_lawyer_only_on_a_line_about_the_court(self):
        s = "The robbers had tunnelled in from the shop next door. A jury found both of the robbers guilty."
        pl = plan(s, "Leeds", {0: beat("court_steps", "shadow"), 1: beat("court_steps", "shadow")})
        self.assertEqual((roles(pl, 0)[0], roles(pl, 1)[0]), ("detective", "lawyer"))
        self.assertEqual(qc.check_match(pl), [])

    def test_the_dead_are_not_brought_back(self):
        pl = plan("Her body was found by the river in 1984. She loved the old town and its market.", "Leeds",
                  {0: beat("river_bridge", "woman"), 1: beat("detectives_office", "detective")})
        self.assertEqual(roles(pl, 1)[:1], ["detective"])


class ThePlaceIsInTheStory(unittest.TestCase):
    """23 Dec 2026 sample: people near a station car park heard a woman shout, and were drawn on a building site."""
    CASE = ("She stepped off a train and crossed the car park towards her Honda. Then came a chilling detail from witnesses nearby. "
            "Around the time she vanished, people in the area heard a woman shouting.")

    def test_a_place_the_story_never_mentions_is_not_used(self):
        pl = plan(self.CASE, "Melbourne, Australia", {0: beat("car_park", "woman"), 1: beat("building_site", "man"), 2: beat("scrapyard", "woman2")})
        self.assertEqual(set(pl["places"]), {"car_park"})
        self.assertEqual(qc.check_match(pl), [])

    def test_a_place_the_story_does_mention_is_kept(self):
        for text, place in (("Two workers dug up the patio behind the house.", "building_site"), ("Police were digging behind the old shed for days.", "allotment"),
                            ("His fishing boat was found drifting at dawn.", "harbour"), ("The gang hid the lorry in a warehouse outside town.", "warehouse")):
            self.assertIn(place, plan(text, "Leeds", {0: beat(place, "man")})["places"], text)

    def test_the_gate_blocks_it(self):
        pl = plan(self.CASE, "Melbourne, Australia", {i: beat("car_park", "woman") for i in range(3)})
        self.assertEqual(qc.check_match(pl), [])
        pl["places"]["building_site"] = dict(pl["places"]["car_park"], name="building_site")
        self.assertTrue(qc.check_match(pl))

    def test_the_storyboard_ai_is_told(self):
        self.assertIn("never mentions", planner.SYSTEM)


class TheGate(unittest.TestCase):
    def bad(self, change):
        pl = plan(SCRIPT, WHERE)
        self.assertEqual(qc.check_match(pl), [])
        change(pl)
        return qc.check_match(pl)

    def test_each_mismatch_is_blocked(self):
        def costume(role, place):
            def f(pl):
                b = next(b for b in pl["scenes"][N["no_records"]]["beats"] if b["actors"])
                b["actors"][0]["role"], b["place"] = role, place
            return f
        self.assertTrue(self.bad(costume("worker", "evidence_store")))
        self.assertTrue(self.bad(costume("judge", "evidence_store")))
        self.assertTrue(self.bad(costume("nurse", "river_bridge")))
        self.assertTrue(self.bad(lambda pl: pl["places"].update(terrace_street={"name": "terrace_street", "region": "warm"})))
        self.assertTrue(self.bad(lambda pl: pl["places"][next(iter(pl["places"]))].update(region="uk")))
        self.assertTrue(self.bad(lambda pl: pl.pop("region")))          # not known = fail closed

    def test_the_gate_runs_it(self):
        pl = plan(SCRIPT, WHERE)
        pl.pop("region")
        self.assertTrue(any("country" in f for f in qc.check(pl, heard_words=[], log=lambda *a: None, posts=[])["failures"]))

    def test_the_reviewer_is_told_where_it_happened(self):
        sent = []
        old, story_gate._ask = story_gate._ask, lambda s, u: sent.append((s, u)) or {"verdict": "PASS"}
        try:
            story_gate.review({"script": SCRIPT, "location": WHERE}, "1. pictures", "ctx", log=lambda *a: None)
        finally:
            story_gate._ask = old
        self.assertIn(WHERE, sent[0][1])
        self.assertIn("costume", sent[0][0])


class TheDrawing(unittest.TestCase):
    def read(self, *name):
        with open(os.path.join(ROOT, *name), encoding="utf-8") as fh:
            return fh.read()

    def test_hair_is_not_a_crown(self):
        tuft = re.search(r"st\.hairStyle === 'tuft'.*", self.read("scene3d", "web", "people.js")).group(0)
        self.assertNotIn("cyl(0.005", tuft)

    def test_wigs_are_british_and_the_bus_sign_is_not_londons(self):
        self.assertIn("region === 'uk'", self.read("scene3d", "web", "people.js"))
        bus = re.search(r"  bus_stop\(L\).*", self.read("scene3d", "web", "places.js")).group(0)
        self.assertNotIn("cyl(0.24, 0.24", bus)

    def test_the_renderer_is_given_the_case_location(self):
        src = self.read("main_documentary.py")
        call = src[src.index("scene3d.make_background("):][:320]
        self.assertIn('where=story.get("location")', call)


class TheSentences(unittest.TestCase):
    def test_saint_and_mister_do_not_end_a_sentence(self):
        text = "He was a priest and former St. Patrick's principal. Then Mr. Jones wrote a long letter to the police."
        self.assertEqual(len(split_sentences(text)[1]), 2)
        import chatterbox_narrator
        self.assertEqual(len(chatterbox_narrator._sentences(text)), 2)


if __name__ == "__main__":
    unittest.main()
