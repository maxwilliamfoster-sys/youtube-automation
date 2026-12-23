"""Cases abroad are set in streets that look like that part of the world (Max, 23 Dec 2026: "Build them")."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scene3d import catalogue, planner, qc, setting

STORY = ("She left home on a quiet morning. Her family waited for her all day. Police searched the area for weeks. "
         "A letter arrived with no name on it. Detectives opened the file again years later. Nobody has ever been charged. What do you think happened?")
WHERE = {"america": "Ohio, United States", "aus": "Queensland, Australia", "europe": "Lyon, France", "eastasia": "Tokyo, Japan", "southasia": "Colombo, Sri Lanka",
         "seasia": "Bangkok, Thailand", "latin": "Mexico City, Mexico", "carib": "Kingston, Jamaica", "africa": "Lagos, Nigeria", "mideast": "Cairo, Egypt"}


def plan(where, script=STORY, board=None, posts=()):
    words = [{"word": w, "start": i / 2.6, "end": (i + 0.9) / 2.6} for i, w in enumerate(script.split())]
    return planner.plan(script, words, len(words) / 2.6 + 0.5, title="t", use_llm=False, log=lambda *a: None, posts=list(posts), storyboard=board, where=where)


class Zones(unittest.TestCase):
    def test_each_country_finds_its_own_streets(self):
        for zone, where in WHERE.items():
            self.assertEqual(setting.zone(where), zone, where)
        for where, zone in {"Leeds": "", "": "", "Birmingham, Alabama": "america", "London, Ontario, Canada": "america", "Perth, Western Australia": "aus",
                            "Hong Kong": "eastasia", "Albuquerque, New Mexico": "america", "Birmingham, AL": "america", "Sydney, NSW": "aus", "Istanbul, Turkey": "mideast"}.items():
            self.assertEqual(setting.zone(where), zone, where)
        self.assertEqual(setting.zone("", "Hundreds boarded Sri Lankan army buses."), "southasia")

    def test_no_country_we_know_is_left_without_a_zone(self):
        words = lambda pats: [w for w in re.split(r"\|", pats) if re.fullmatch(r"[a-z ,]+", w)]
        for w in words(setting._WARM):
            self.assertTrue(setting._word_zone("warm", w), w)
        for z, pats in setting._ZONES:
            for w in words(pats):
                hits = setting._find(w.title())
                self.assertTrue(hits, w)
                self.assertEqual(setting._word_zone(*hits[0][2:]), z, w)

    def test_every_local_place_is_listed_and_every_zone_has_a_street(self):
        self.assertLessEqual(set(setting.LOCAL), set(catalogue.PLACES))
        self.assertLessEqual(setting.TOWNS, set(setting.LOCAL))
        self.assertEqual({z for zs in setting.LOCAL.values() for z in zs}, set(WHERE))
        for z in WHERE:
            self.assertTrue([n for n in setting.TOWNS if z in setting.LOCAL[n]], z)


class Shown(unittest.TestCase):
    def local(self, pl):
        return set(pl["places"]) & set(setting.LOCAL)

    def test_a_case_abroad_shows_its_own_streets(self):
        generic = {i: {"beats": [{"word": "", "place": "police_desk", "actors": [{"role": "man", "action": "talk", "mood": "neutral"}]}]} for i in range(7)}
        for zone, where in WHERE.items():
            for board in (None, generic):
                pl = plan(where, board=board)
                self.assertTrue(self.local(pl), where)
                self.assertTrue(all(zone in setting.LOCAL[n] for n in self.local(pl)), where)
                self.assertEqual({p["zone"] for p in pl["places"].values()}, {zone})
                self.assertFalse([f for f in qc.check_match(pl) if "country" in f], where)

    def test_never_in_britain_or_when_nobody_says_where(self):
        for where in ("Leeds", ""):
            self.assertFalse(self.local(plan(where)))

    def test_the_gate_blocks_the_wrong_country(self):
        pl = plan("Leeds")
        pl["places"]["lantern_street"] = dict(next(iter(pl["places"].values())))
        self.assertTrue([f for f in qc.check_match(pl) if "lantern street" in f])

    def test_places_abroad_do_not_repeat_and_never_run_out(self):
        for zone, where in WHERE.items():
            posts = []
            for i in range(10):
                pl = plan(where, posts=posts)
                self.assertFalse(set(pl["places"]) & (catalogue.locked(posts) | setting.banned(pl["region"], zone)), where)
                posts.append({"title": str(i), "places": list(pl["places"].values())})

    def test_a_judge_still_goes_to_court_abroad(self):
        pl = plan("Mexico City, Mexico", "The judge sentenced him to life in prison. The town was silent.")
        for b in pl["scenes"][0]["beats"]:
            if "judge" in [a["role"] for a in b["actors"]]:
                self.assertIn(b["place"], planner.COURT)


class Drawn(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, "scene3d", "web", name), encoding="utf-8") as fh:
            return fh.read()

    def test_blocks_stand_on_the_ground(self):
        """Walls placed straight into a scene sank halfway: the police sign and windows hung in the air."""
        self.assertIn("m.userData.lift = o.mid ? 0 : h / 2", self.read("core.js"))
        self.assertIn("y + (o.userData.lift || 0) * s", self.read("places.js"))

    def test_only_british_prisons_say_hm(self):
        self.assertIn("R.region === 'uk' ? 'H.M. PRISON' : 'PRISON'", self.read("places.js"))


if __name__ == "__main__":
    unittest.main()
