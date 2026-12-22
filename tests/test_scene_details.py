"""The small things that make a scene look right (Max, 22 Dec 2026: every little detail on point, in every video)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scene3d import catalogue, planner, render


def actor(sentence, action="talk", role="man", hold=None, mood="neutral", script=None):
    return planner.clean_actor({"role": role, "action": action, "mood": mood, "hold": hold}, sentence, script or sentence, False)


def plan(script):
    words = [{"word": w, "start": i / 2.6, "end": (i + 0.9) / 2.6} for i, w in enumerate(script.split())]
    return planner.plan(script, words, len(words) / 2.6 + 0.5, title="t", use_llm=False, log=lambda *a: None, posts=[])


class TheRightObject(unittest.TestCase):
    def test_the_paper_is_the_one_in_the_sentence(self):
        self.assertEqual(actor("The reporter read the newspaper aloud.", "read")["hold"], "newspaper")
        self.assertEqual(actor("She read his diary that night.", "read")["hold"], "diary")
        self.assertEqual(actor("He went through it again.", "read")["hold"], "report")

    def test_nobody_writes_on_thin_air(self):
        self.assertEqual(actor("The nurse wrote a letter.", "write")["hold"], "letter")
        self.assertEqual(actor("He signed it.", "write")["hold"], "document")

    def test_what_someone_carries_is_in_their_hand(self):
        self.assertEqual(actor("A woman walked home with her bag.", "walk")["hold"], "bag")
        self.assertEqual(actor("He left carrying a small suitcase.", "walk")["hold"], "suitcase")
        self.assertIsNone(actor("Her bag was found by the river.", "walk")["hold"])


class TheRightFace(unittest.TestCase):
    def test_nobody_smiles_on_a_grim_line(self):
        for s in ("The mystery was never solved.", "She vanished that night.", "Nobody ever saw him again."):
            self.assertNotEqual(actor(s, mood="happy")["mood"], "happy", s)
        self.assertEqual(actor("The case was finally solved.", mood="happy")["mood"], "happy")


class TheRightPlace(unittest.TestCase):
    SCRIPT = ("In 1984 a detective opened the old case files. A woman walked home with her bag. Neighbours heard a knock at the door. The reporter read the newspaper aloud. "
              "An officer called the station from the office. Police searched the woods at dawn. A farmer found her diary in a field. Workers dug behind the office. "
              "The judge read the documents in court. The case is still open.")

    def test_judges_are_in_court_and_digging_is_outdoors(self):
        pl = plan(self.SCRIPT)
        seen = set()
        for sh in pl["shots"]:
            place = pl["places"][sh["place"]]["name"] if isinstance(pl["places"][sh["place"]], dict) else sh["place"]
            for a in sh.get("actors") or []:
                if a["role"] == "judge":
                    seen.add("judge")
                    self.assertIn(place, planner.WORKPLACE["judge"])
                if a["action"] == "dig":
                    self.assertNotIn(place, catalogue.INDOOR)
        self.assertIn("judge", seen)
        self.assertLessEqual(len(pl["places"]), catalogue.MAX_PLACES)


class PlaceRules(unittest.TestCase):
    def test_a_search_in_the_woods_is_in_the_woods(self):
        for free in (["police_front", "woodland"], ["woodland", "police_front"], ["police_desk", "police_front", "woodland"]):
            self.assertEqual(planner.best_place("Police went into the woods at dawn.", free), "woodland")
        self.assertEqual(planner.best_place("Police made a statement.", ["woodland", "police_desk"]), "police_desk")

    def test_the_faceless_figure_is_never_at_court(self):
        for place in planner.COURT:
            beat = {"place": place, "actors": [{"role": "shadow", "action": "phone", "hold": "phone", "mood": "angry"}]}
            planner.suit_the_place(beat)
            self.assertEqual((beat["actors"][0]["role"], beat["actors"][0]["action"], beat["actors"][0]["hold"]), ("lawyer", "talk", None))
        pl = plan("A lawyer told the jury about the phone call. Someone knows the truth. The killer was never found. The judge ended the trial. Someone called the court.")
        for sh in pl["shots"]:
            if pl["places"][sh["place"]]["name"] in planner.COURT:
                self.assertFalse([a for a in sh.get("actors") or [] if a["role"] == "shadow" or a["action"] == "phone"])

    def test_when_places_run_out_an_outdoor_line_stays_outdoors(self):
        state = {"places": ["library", "moor", "police_desk", "courtroom"], "place": "police_desk"}
        self.assertEqual(planner.fallback_place("hay_field", "They walked for hours.", state), "moor")


JS = """names => names.map((n) => { const s = { w: 90, h: 160, seed: 's' + n, duration: 2, zones: [], cast: {}, places: { p: { name: 'library', seed: '1', time: 'day', weather: 'clear' } },
    shots: [{ t0: 0, t1: 2, place: 'p', kind: 'insert', actors: [], clue: { name: n, num: 3, tag: '1994' } }] };
  if (!window.S) window.S = new Stage(s); const S = window.S; S.spec = s; S.shots = s.shots.map((x, i) => ({ ...x, i })); S.draw(1);
  const sh = S.shots[0]; return [n, sh.markSpan[1], sh.span[0], sh.span[1], sh.markSpan[0]]; })"""


class CloseUps(unittest.TestCase):
    def test_the_marker_never_covers_the_object_and_both_fit_the_picture(self):
        with render.page() as pg:
            rows = pg.evaluate(JS, list(planner.CLUES))
        self.assertEqual(len(rows), len(planner.CLUES))
        self.assertEqual([r for r in rows if r[1] > r[2]], [], "marker in front of the object")
        self.assertEqual([r for r in rows if r[3] > 0.31 or r[4] < -0.33], [], "runs off the side")


if __name__ == "__main__":
    unittest.main()
