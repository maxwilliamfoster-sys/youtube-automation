"""The 3D scene style (scene3d/): no repeated locations, legal rules, timing and wiring."""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import scene3d
from scene3d import catalogue, planner, qc

SCRIPTS = [
    "He waited by the post office in the village. Police searched the woods for three days in 1984. A detective found a letter "
    "in the car park. DNA tests at the lab matched one man. The jury found him guilty and the judge sentenced him to life in prison.",
    "She left the pub at midnight and walked home along the canal. Her bag was found on the river bridge. CCTV footage showed a "
    "stranger near the train station. Officers questioned a suspect, but he was released without charge. The case remains unsolved. "
    "Who was he?",
    "In 2011 a hiker vanished on a mountain trail. Her tent stood untouched at the campsite. Volunteers searched the moor in the snow. "
    "A newspaper printed her photo. Nobody ever called. What happened to her?",
    "The bank vault was empty by morning. The robbers had tunnelled from the shop next door. The owner told the police he heard "
    "nothing. A court heard the trial for six weeks. He was acquitted. The money was never found.",
]


def words(script, wps=2.6):
    return [{"word": w, "start": i / wps, "end": (i + 0.9) / wps} for i, w in enumerate(script.split())]


def make(script, posts=(), llm=None, title="t", where=""):
    dur = len(script.split()) / 2.6 + 0.5
    old = planner._llm
    if llm is not None:
        planner._llm = llm
    try:
        return planner.plan(script, words(script), dur, title=title, use_llm=llm is not None, log=lambda *a: None, posts=list(posts), where=where)
    finally:
        planner._llm = old


class NoRepeat(unittest.TestCase):
    def run_posts(self, n, llm=None, where=""):
        posts = []
        for i in range(n):
            pl = make(SCRIPTS[i % len(SCRIPTS)], posts, llm, title=f"case {i}", where=where)
            recent = {p["name"] for post in posts[-catalogue.LOCK_POSTS:] for p in post["places"]}
            self.assertFalse(recent & set(pl["places"]), f"post {i} repeats {recent & set(pl['places'])}")
            for name, p in pl["places"].items():
                t, seed = catalogue.last_look(posts, name)
                self.assertNotEqual(p["time"], t, f"{name} came back at the same time of day")
                self.assertNotEqual(p["seed"], seed)
            posts.append({"title": str(i), "places": list(pl["places"].values())})
        return posts

    def test_eighty_posts_in_a_row_with_rules(self):
        # British cases have the whole set; abroad the British-only streets are left out (setting.py)
        for where, least in (("Leeds, England", 35), ("Ohio, United States", 30), ("Sri Lanka", 27)):
            posts = self.run_posts(80, where=where)
            self.assertGreater(len({p["name"] for x in posts for p in x["places"]}), least, where)

    def test_an_llm_that_always_asks_for_the_same_places_is_refused(self):
        def stubborn(title, sentences, places):
            return [{"s": i + 1, "beats": [{"word": s.split()[0], "place": ["courtroom", "detectives_office"][i % 2],
                                            "actors": [{"role": "detective", "action": "point", "mood": "neutral"}]}]}
                    for i, s in enumerate(sentences)]
        self.run_posts(20, stubborn)

    def test_one_video_never_uses_more_than_the_cap(self):
        def tourist(title, sentences, places):
            return [{"s": i + 1, "beats": [{"word": w, "place": places[(i * 3 + k) % len(places)], "actors": [{"role": "man", "action": "talk"}]}
                                          for k, w in enumerate(s.split()[::5][:3])]} for i, s in enumerate(sentences)]
        for s in SCRIPTS:
            self.assertLessEqual(len(make(s, llm=tourist)["places"]), catalogue.MAX_PLACES)

    def test_the_llm_is_only_offered_free_places(self):
        posts = [{"places": [{"name": "courtroom", "time": "day", "seed": "x"}]}]
        seen = []
        make(SCRIPTS[0], posts, lambda t, s, places: seen.extend(places) or [])
        self.assertNotIn("courtroom", seen)
        self.assertIn("court_steps", seen)

    def test_places_come_back_after_the_lock(self):
        posts = [{"places": [{"name": "pub", "time": "day", "seed": "x"}]}] + [{"places": []}] * catalogue.LOCK_POSTS
        self.assertIn("pub", catalogue.free(posts))
        self.assertNotIn("pub", catalogue.free(posts[:-1]))

    def test_memory_file_round_trip_and_damage(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "m.json")
            self.assertEqual(catalogue.load(f), [])
            catalogue.remember(make(SCRIPTS[0]), "A", "2026-12-22", path=f)
            self.assertTrue(catalogue.locked(catalogue.load(f)))
            with open(f, "w") as fh:
                fh.write("{broken")
            self.assertEqual(catalogue.load(f), [])

    def test_gate_blocks_a_repeat(self):
        pl = make(SCRIPTS[0])
        self.assertEqual(qc.check_places(pl, []), [])
        self.assertTrue(qc.check_places(pl, [{"places": list(pl["places"].values())}]))


class Catalogue(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, "scene3d", "web", name), encoding="utf-8") as fh:
            return fh.read()

    def test_every_place_is_drawn_and_listed(self):
        js = self.read("places.js").split("const B = {")[1].split("export const PLACES")[0] + self.read("abroad.js").split("export const ABROAD = {")[1]
        self.assertEqual(set(re.findall(r"^  (\w+)\(L\) \{", js, re.M)), set(catalogue.PLACES))
        self.assertTrue(catalogue.INDOOR <= set(catalogue.PLACES))
        self.assertTrue(set(catalogue.NEUTRAL) <= set(catalogue.PLACES))
        # inside in the list = has a room in the drawing
        for name in catalogue.PLACES:
            body = js.split(f"\n  {name}(L) {{")[1].split("\n  ")[0]
            self.assertEqual("L.room(" in body, name in catalogue.INDOOR, name)

    def test_every_clue_role_and_action_is_drawn(self):
        props, people = self.read("props.js"), self.read("people.js")
        clues = props.split("export const CLUES")[1].split("export const HAND_SIZE")[0]
        for c in planner.CLUES:
            self.assertRegex(clues, rf"\b{c}: \(")
        for r in planner.ROLES:
            self.assertRegex(people, rf"\b{r}: ?\{{")
        for a in planner.ACTIONS:
            self.assertIn(a, people)

    def test_sleeves_reach_the_hands(self):
        self.assertIn("0.27, 0.27, sleeve, sleeve, hand()", self.read("people.js"))   # black forearms looked like a fault

    def test_patterns_compile(self):
        for p in list(catalogue.PLACES.values()) + list(planner.CLUES.values()):
            re.compile(p)

    def test_no_private_home_interiors(self):
        self.assertFalse({"bedroom", "kitchen", "living_room", "house", "home", "home_interior"} & set(catalogue.PLACES))


class Legal(unittest.TestCase):
    def one(self, script, actor, sentence=0):
        def llm(title, sentences, places):
            return [{"s": sentence + 1, "beats": [{"word": sentences[sentence].split()[0], "place": places[0], "actors": [actor]}]}]
        return make(script, llm=llm)["scenes"][sentence]["beats"][0]["actors"][0]

    def test_a_released_suspect_never_looks_guilty(self):
        s = "Police questioned the neighbour but released him without charge. The case remains unsolved to this day."
        for role in ("shadow", "convict", "man"):
            a = self.one(s, {"role": role, "action": "sneak", "mood": "sly"})
            self.assertEqual((a["role"], a["action"], a["mood"]), ("man", "stand", "neutral"))

    def test_convict_only_after_a_standing_conviction(self):
        a = {"role": "convict", "action": "stand", "mood": "sad"}
        self.assertEqual(self.one("The jury found him guilty of the robbery in May. He got life in prison.", a)["role"], "convict")
        self.assertEqual(self.one("The jury found him guilty of the robbery in May. His conviction was overturned on appeal.", a)["role"], "man")

    def test_unknown_culprit_may_be_a_shadow(self):
        a = self.one("A stranger followed her through the empty streets. Nobody saw his face that night.", {"role": "shadow", "action": "walk"})
        self.assertEqual(a["role"], "shadow")

    def test_a_sergeant_is_police_not_army(self):
        a = {"role": "soldier", "action": "walk"}
        self.assertEqual(self.one("Sergeant Bishop waited by the hidden cash all day. The robber came back for the money.", a)["role"], "police")
        self.assertEqual(self.one("The soldier left his barracks late that evening. He never came back to his regiment.", a)["role"], "soldier")

    def test_an_airman_is_not_drawn_as_police(self):
        s = "An airman walked out to his plane in 1943. Police searched for him."
        ac = planner.clean_actor({"role": "soldier", "action": "walk", "mood": "neutral"}, s, s, False)
        self.assertEqual(ac["role"], "soldier")

    def test_a_priest_is_dressed_as_one_all_the_way_through(self):
        # the first live 3D video drew Father Francis in a striped jumper (2026-12-23)
        def llm(title, sentences, places):
            return [{"s": i + 1, "beats": [{"word": x.split()[0], "place": places[0], "actors": [{"role": r, "action": "talk"} for r in ("man", "woman")]}]} for i, x in enumerate(sentences)]
        s = "Father Francis was a priest in the old town. He wrote a letter to the Vatican in May."
        roles = [[x["role"] for x in bt["actors"]] for sc in make(s, llm=llm)["scenes"] for bt in sc["beats"] if bt["actors"]]
        self.assertTrue(roles and all(r == ["priest", "woman"] for r in roles), roles)
        s = "Her father walked home along the old road. He was never seen again after that night."
        self.assertEqual({x["role"] for sc in make(s, llm=llm)["scenes"] for bt in sc["beats"] for x in bt["actors"]}, {"man", "woman"})
        self.assertEqual(self.one(s, {"role": "priest", "action": "walk"})["role"], "man")

    def test_an_accused_priest_never_looks_guilty(self):
        s = "Police questioned the priest but released him without charge. The case remains unsolved to this day."
        a = self.one(s, {"role": "priest", "action": "sneak", "mood": "sly"})
        self.assertEqual((a["role"], a["action"], a["mood"]), ("priest", "stand", "neutral"))

    def test_no_hard_hats_among_the_evidence(self):
        bt = {"place": "evidence_store", "actors": [{"id": r, "role": r, "action": "shrug", "mood": "sad", "hold": None} for r in ("worker", "police", "man")]}
        planner.suit_the_place(bt)
        self.assertEqual([x["role"] for x in bt["actors"]], ["detective", "police", "man"])

    def test_a_story_about_buses_can_show_one(self):
        self.assertTrue(planner.clue_fits("bus", "Soldiers placed them on army buses that vanished without trace."))
        self.assertFalse(planner.clue_fits("bus", "His business was busy all year."))

    def test_no_shadow_when_the_story_has_no_culprit(self):
        s = "She probably died in the bushland near the coast that night. The coroner recorded an open finding in May."
        self.assertEqual(self.one(s, {"role": "shadow", "action": "crouch"})["role"], "detective")

    def test_rules_storyboards_pass_the_content_check(self):
        for s in SCRIPTS:
            self.assertEqual(qc.check_content(make(s)), [])

    def test_clues_and_tags_must_come_from_the_sentence(self):
        def llm(title, sentences, places):
            return [{"s": 1, "beats": [{"word": "He", "place": places[0], "actors": [{"role": "man"}]}, {"word": "1984", "clue": "dna", "tag": "GUILTY MAN"}]}]
        pl = make("He waited by the old church in 1984 for hours. Nobody ever saw him again after that.", llm=llm)
        self.assertNotIn("dna", [p["value"] for p in pl["scenes"][0]["props"]])
        self.assertEqual(planner.clean_tag("in 1984", "He waited in 1984."), "IN 1984")
        self.assertEqual(planner.clean_tag("killer", "He waited in 1984."), "")
        self.assertFalse(planner.clue_fits("handcuffs", "He was found guilty."))
        self.assertFalse(planner.clue_fits("handcuffs", "The flash captured only his eyes and nose."))
        self.assertTrue(planner.clue_fits("handcuffs", "Police arrested a man in May."))


class Shots(unittest.TestCase):
    def test_shots_cover_the_video_without_gaps_and_change_angle(self):
        for s in SCRIPTS:
            pl = make(s)
            sh = pl["shots"]
            self.assertEqual(sh[0]["t0"], 0.0)
            self.assertGreaterEqual(sh[-1]["t1"], pl["duration"])
            for a, b in zip(sh, sh[1:]):
                self.assertAlmostEqual(a["t1"], b["t0"], places=6)
                self.assertNotEqual((a["kind"], a["place"]), (b["kind"], b["place"]))
            self.assertLess(max(x["t1"] - x["t0"] for x in sh), 4.0)
            self.assertGreater(min(x["t1"] - x["t0"] for x in sh), 0.6)

    def test_junk_from_the_llm_never_breaks_a_plan(self):
        for junk in ([None, 3, {"s": "x"}], [{"s": 1, "beats": "no"}], [{"s": 1, "beats": [{"actors": [5], "word": None}]}],
                     [{"beats": [{"place": "mars", "actors": [{"role": 7, "hold": ["a"], "action": {}}]}]}]):
            self.assertTrue(make(SCRIPTS[1], llm=lambda *a, j=junk: j)["shots"])

    def test_layout_check_reads_recorded_boxes(self):
        pl = make(SCRIPTS[0])
        pl["zones"] = scene3d.text_zones(pl["duration"], hook_text="A hook card")
        self.assertTrue(qc.check_layout(pl)[0])                      # nothing recorded = fail closed
        cap = pl["zones"][0]["box"]
        pl["boxes"] = [(i / 10, [["man face", [400, cap[1] - 60, 700, cap[3] + 60]]]) for i in range(10)]
        self.assertTrue(qc.check_layout(pl)[0])
        pl["boxes"] = [(i / 10, [["man face", [400, 700, 700, 1000]]]) for i in range(10)]
        self.assertEqual(qc.check_layout(pl)[0], [])


class Wiring(unittest.TestCase):
    def test_text_positions_match_the_composer_and_the_old_style_is_unchanged(self):
        import config
        import video_composer as vc
        self.assertEqual(vc.TEXT_LAYOUT, {"caption_pos": config.CAPTION_POSITION, "caption_size": config.CAPTION_FONT_SIZE, "end_top": 0.62})
        old = vc.TEXT_LAYOUT
        try:
            vc.TEXT_LAYOUT = scene3d.composer_layout()
            f = vc.build_filter_script([{"text": "hi", "start": 0, "end": 1}], "scale=1", cta_text="Follow", total_duration=9)
        finally:
            vc.TEXT_LAYOUT = old
        z = {q["name"]: q for q in scene3d.text_zones(9, cta_text="Follow")}
        self.assertIn(f"y={z['captions']['box'][1] + 14}:", f)
        self.assertIn(f"y={z['end card']['box'][1] + 14}", f)

    def test_memory_is_committed_and_saved_only_after_posting(self):
        with open(os.path.join(ROOT, ".github", "workflows", "documentary.yml"), encoding="utf-8") as fh:
            self.assertRegex(fh.read(), r"for f in [^\n]*\brecent_locations\.json\b")
        with open(os.path.join(ROOT, "main_documentary.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertEqual(src.count("_remember_places(story)"), 1)
        self.assertLess(src.index("if ok:\n        print(f\"[TikTok] Posted"), src.index("        _remember_places(story)\n"))

    def test_every_video_is_3d_by_default(self):
        import config
        if not os.getenv("SCENE_STYLE"):
            self.assertEqual(config.SCENE_STYLE, "scene3d")

    def test_plan_is_json(self):
        json.dumps(make(SCRIPTS[0]))


if __name__ == "__main__":
    unittest.main()
