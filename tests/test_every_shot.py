"""Every shot of every video is acted out, inspected, staged again if anything is wrong, and measured once more while it is
filmed (Max, 22 Dec 2026: every little detail on point, the same for every future upload)."""
import os
import random
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scene3d
from scene3d import planner, qc, render

SCRIPT = ("In 1984 a detective opened the old case files. A woman walked home with her bag. The reporter read the newspaper aloud. "
          "Police searched the woods at dawn. The judge read the documents in court. Money was missing from the safe.")


def random_storyboard(seed):
    rnd = random.Random(seed)

    def llm(title, sentences, places):
        pl = list(places)
        rnd.shuffle(pl)
        return [{"s": i + 1, "beats": [{"word": s.split()[0], "place": pl[i % 7], "actors": [
            {"role": rnd.choice(planner.ROLES), "action": rnd.choice(planner.ACTIONS), "mood": rnd.choice(planner.MOODS),
             "hold": rnd.choice(sorted(planner.HOLDABLE)) if rnd.random() < 0.35 else None} for _ in range(rnd.choice((1, 2, 3)))]}]} for i, s in enumerate(sentences)]
    return llm


def plan(seed):
    words, t = [], 0.2
    for w in SCRIPT.split():
        words.append({"word": w, "start": round(t, 2), "end": round(t + 0.3, 2)})
        t += 0.36 + (0.3 if w.endswith(".") else 0)
    with mock.patch.object(planner, "_llm", random_storyboard(seed)):
        return planner.plan(SCRIPT, words, t, title=f"shots {seed}", use_llm=True, log=lambda *_: None, posts=[])


# films every shot without saving pictures. The canvas is small because GitHub draws without a graphics card; everything is
# still measured on the full 1080x1920 layout. `spoil` breaks the staging after the inspection, as a bug would
FILM = """([s, spoil]) => { if (window.S) { S.r.dispose(); S.r.forceContextLoss(); } window.S = new Stage(s); S.r.setSize(270, 480, false); const w = [], fps = 30;
  for (const sh of S.shots) { let first = true;
    for (let f = Math.ceil(sh.t0 * fps - 1e-6); f / fps < sh.t1; f++) { const t = f / fps; if (t < sh.t0) continue;
      if (first || f % 15 === 0) S.draw(t);
      if (first && spoil) new Function('S', 'sh', spoil)(S, sh);
      const L = S.place(sh.place); S.poseAll(sh, t, L); S.aim(sh, t, L, sh.o); S.showObj(sh, t);
      if (spoil && f % 15 === 0) S.r.render(S.scene, S.cam);
      w.push([t, S.wrong(sh, t, f, fps)]); first = false; } }
  return { wrong: w, left: S.left, restaged: S.restaged }; }"""


# someone crossing alone: is the head (hat and all) always in the picture, and is the camera on the side they are heading to?
CROSS = """s => { if (window.S) { S.r.dispose(); S.r.forceContextLoss(); } window.S = new Stage(s); S.r.setSize(270, 480, false);
  const sh = S.shots[0]; let inside = true, front = true;
  for (let t = 0; t < sh.t1; t += 0.2) { S.draw(t); const q = sh.cast[0].q, p = q.headWorld(), b = S.ballBox(p, 0.36);
    if (b[0] < 0 || b[2] > S.W) inside = false; if ((S.cam.position.x - p.x) * Math.sin(q.root.rotation.y) < 0) front = false; }
  return [inside, front]; }"""


def one_shot(kind="medium", actors=(("man", "talk"),), clue=None, place="library"):
    acts = [{"id": r + str(i), "role": r, "action": a, "mood": "neutral", "tc": 0.2} for i, (r, a) in enumerate(actors)]
    shot = {"t0": 0, "t1": 2, "place": "p", "kind": kind, "move": "in", "actors": [] if clue else acts}
    if clue:
        shot["clue"] = {"name": clue, "num": 1, "tag": "1984"}
    return {"w": 1080, "h": 1920, "seed": "x", "duration": 2, "zones": [], "cast": {a["id"]: {"role": a["role"]} for a in acts},
            "places": {"p": {"name": place, "seed": "1", "time": "day", "weather": "clear"}}, "shots": [shot]}


class EveryShot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = [plan(s) for s in range(4)]
        spoils = {
            "cut off": (one_shot(), "sh.o.at.x += 0.9"),
            "hair is under their chin": (one_shot(actors=(("woman", "talk"),)), "const q = sh.cast[0].q; q.st.hairStyle = 'long'; const h = q.head.children[0].clone(); h.position.set(0, -0.36, 0.1); h.scale.multiplyScalar(0.4); q.head.add(h)"),
            "face is hidden": (one_shot(), "const b = sh.cast[0].q.headWorld(); const c = S.place(sh.place).root.children[0].clone(); c.scale.setScalar(0.2); c.position.set(b.x, b.y, b.z + 0.6); c.rotation.set(0, 0, 0); S.place(sh.place).root.add(c)"),
            "floating": (one_shot(), "S.state = ((old) => function (...a) { const s = old.apply(this, a); s.y += 0.2; return s; })(S.state)"),
            "inside each other": (one_shot("wide", (("man", "talk"), ("woman", "nod"))), "sh.cast.forEach((c) => { c.s = [0, 0.4, 0]; })"),
            "jerks": (one_shot(), "S.state = ((old) => function (c, h, t, L) { const s = old.call(this, c, h, t, L); if (t > 1) s.x += 0.3; return s; })(S.state)"),
            "too dark": (one_shot(), "S.hemi.intensity = 0.02; S.sun.intensity = 0; S.pts.forEach((p) => { p.intensity = 0; })"),
            "the key is cut off": (one_shot("insert", clue="key"), "sh.o.at.x += 0.35"),
            "the marker covers the key": (one_shot("insert", clue="key"), "sh.mark.position.x = 0; sh.mark.position.z = 0.2"),
        }
        with render.page() as pg:
            cls.films = [pg.evaluate(FILM, [scene3d.spec(p, scene3d.text_zones(p["duration"], "A hook line that is quite long", "Follow for more", "CASE 12")), ""]) for p in cls.plans]
            cls.crossings = {}
            for action in ("walk", "run", "sneak", "carry"):
                for seed in "abc":
                    sp = {**one_shot(actors=(("police", action),), place="map_room"), "seed": seed}
                    sp["shots"][0]["move"] = "pan"
                    cls.crossings[action, seed] = pg.evaluate(CROSS, sp)
            cls.spoiled = {k: (pg.evaluate(FILM, [s, ""]), pg.evaluate(FILM, [s, js])) for k, (s, js) in spoils.items()}

    @staticmethod
    def gate(film, seconds=0):
        return qc.check_details({"wrong": film["wrong"], "fps": 30, "duration": seconds})[0]

    def test_random_videos_come_out_clean(self):
        for p, f in zip(self.plans, self.films):
            self.assertEqual((f["left"], self.gate(f), qc.check_story(p)), ([], [], []))

    def test_someone_crossing_alone_is_filmed_from_ahead(self):
        for (action, seed), (inside, front) in self.crossings.items():
            self.assertTrue(inside and front, f"{action} {seed}: in frame {inside}, camera ahead {front}")

    def test_bad_shots_were_staged_again(self):
        self.assertTrue(any(f["restaged"] for f in self.films))

    def test_the_gate_catches_every_kind_of_mistake(self):
        for what, (good, bad) in self.spoiled.items():
            self.assertEqual(self.gate(good), [], f"clean shot blocked ({what})")
            self.assertTrue(any(what in x for x in self.gate(bad)), f"{what}: {self.gate(bad)}")


class TheGate(unittest.TestCase):
    def test_a_video_that_was_not_measured_is_blocked(self):
        self.assertTrue(qc.check_details({"duration": 10, "fps": 30})[0])
        self.assertTrue(qc.check_details({"duration": 10, "fps": 30, "wrong": [(0, [])] * 200})[0])
        self.assertEqual(qc.check_details({"duration": 10, "fps": 30, "wrong": [(i / 30, []) for i in range(300)]})[0], [])

    def test_story_rules_are_checked_on_the_finished_plan(self):
        def story(text, place, **actor):
            return qc.check_story({"scenes": [{"text": text, "beats": [{"place": place, "actors": [{"role": "man", "action": "talk", "mood": "neutral", "hold": None, **actor}]}]}]})
        self.assertTrue(story("She was never found.", "library", mood="happy"))
        self.assertTrue(story("The trial began.", "courtroom", role="shadow"))
        self.assertTrue(story("They dug all day.", "library", action="dig", hold="shovel"))
        self.assertTrue(story("He read it.", "library", action="read"))
        self.assertEqual(story("He read it.", "library", action="read", hold="book"), [])


if __name__ == "__main__":
    unittest.main()
