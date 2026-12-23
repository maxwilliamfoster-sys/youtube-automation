"""Nothing a character holds may sink into them, or float away from the hand (Max, 22 Dec 2026: the book was half inside the reader)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scene3d import planner, qc, render

SHAPES = ("man", "detective", "judge")          # shirt, long coat, robe
OWN = {"phone": ("phone", "handset"), "dig": ("shovel",)}      # these actions always bring their own object
JS = """([s, names, acts, own]) => { window.S = new Stage(s); S.draw(1); S.fits = () => {}; const out = [];   // measured raw, without the leave-it-out safety net
  for (const role of Object.keys(s.cast)) for (const n of [...names, 'shovel']) {
    const c = { q: S.person(role), a: { role, hold: n } }; S.cur.cast = [c]; S.cut(S.cur, S.place('p'));
    for (const act of acts) {
      if (own[act] ? !own[act].includes(n) : n === 'shovel') continue;
      if (n === 'parcel' && (act === 'crouch' || act === 'sneak')) continue;
      let sink = 0, reach = 0;
      for (const t of [0, 0.1, 0.2, 0.35, 0.7, 1.1, 1.6, 2.1, 2.7]) { c.q.pose({ action: act, mood: 'neutral', tc: 0, seat: 0 }, t); sink = Math.max(sink, c.q.sink()); reach = Math.max(reach, c.q.reach); }
      out.push([role, n, act, sink, reach]); } }
  return out; }"""


FILM = """async ([s, breakIt, noNet]) => { window.S = new Stage(s); const P = S.person('man').constructor.prototype;
  const clear = P.clear; if (breakIt) P.clear = function () { return clear.call(this).set(0, 0, -0.2); };   // the old bug: pulled into the chest
  if (noNet) S.fits = () => {};
  const f = await S.frames(0, 60, 10, .5); P.clear = clear; return { held: f.map((x) => [x.t, x.held]), putDown: S.putDown }; }"""


class EveryVideoIsChecked(unittest.TestCase):
    """What a real video goes through: the safety net while filming, then the gate before anything is sent."""
    @classmethod
    def setUpClass(cls):
        shot = lambda i, action, hold, role: {"t0": i * 1.5, "t1": i * 1.5 + 1.5, "place": "p", "kind": "medium", "actors": [
            {"id": role, "role": role, "action": action, "mood": "neutral", "hold": hold, "tc": i * 1.5 + 0.3}]}
        spec = {"w": 90, "h": 160, "seed": "h", "duration": 6, "zones": [], "cast": {r: {"role": r} for r in ("man", "detective", "judge")},
                "places": {"p": {"name": "library", "seed": "1", "time": "day", "weather": "clear"}},
                "shots": [shot(0, "read", "book", "detective"), shot(1, "hold", "newspaper", "man"), shot(2, "walk", "bag", "man"), shot(3, "think", "report", "judge")]}
        with render.page() as pg:
            cls.good, cls.netted, cls.broken = (pg.evaluate(FILM, [spec, b, n]) for b, n in ((False, False), (True, False), (True, True)))

    def test_a_good_video_passes_and_keeps_its_objects(self):
        failures, stats = qc.check_held(self.good)
        self.assertEqual((failures, self.good["putDown"], stats["held_frames"]), ([], [], 60))

    def test_an_object_that_would_sink_in_is_left_out_while_filming(self):
        self.assertTrue(self.netted["putDown"])
        self.assertEqual(qc.check_held(self.netted)[0], [])

    def test_the_gate_blocks_a_video_with_the_old_bug(self):
        self.assertTrue(any("the book is inside the character" in f for f in qc.check_held(self.broken)[0]))

    def test_the_gate_blocks_a_video_that_was_not_measured(self):
        for plan in ({}, {"held": []}, {"held": [(0, [["book", None, 0]])]}, {"held": [(0, [["book", 0, 0.2]])]}):
            self.assertTrue(qc.check_held(plan)[0], plan)
        with mock.patch.object(qc, "check_layout", return_value=([], {})), mock.patch.object(qc.base, "check_sync", return_value=([], {})), \
                mock.patch.object(qc, "check_content", return_value=[]), mock.patch.object(qc, "check_places", return_value=[]), \
                mock.patch.object(qc, "check_match", return_value=[]):
            plan = {"places": {}, "shots": [], "scenes": [], "duration": 1, "fps": 30, "wrong": [(i / 30, []) for i in range(30)]}
            self.assertFalse(qc.check(plan, heard_words=[], log=lambda *_: None)["ok"])
            self.assertTrue(qc.check({**plan, "held": self.good["held"]}, heard_words=[], log=lambda *_: None)["ok"])


class HeldObjects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = {"w": 90, "h": 160, "seed": "h", "duration": 3, "shots": [{"t0": 0, "t1": 3, "place": "p", "kind": "medium", "actors": [
            {"id": r, "role": r, "action": "stand", "mood": "neutral"} for r in SHAPES]}],
            "places": {"p": {"name": "library", "seed": "1", "time": "day", "weather": "clear"}}, "cast": {r: {"role": r} for r in SHAPES}, "zones": []}
        with render.page() as pg:
            cls.rows = pg.evaluate(JS, [spec, sorted(planner.HOLDABLE), list(planner.ACTIONS), OWN])

    def test_every_object_and_action_is_measured(self):
        self.assertEqual({r[1] for r in self.rows}, planner.HOLDABLE | {"shovel"})
        self.assertEqual({r[2] for r in self.rows}, set(planner.ACTIONS))

    def test_nothing_held_sinks_into_the_character(self):
        self.assertEqual([r for r in self.rows if r[3] > 0.005], [])

    def test_the_hand_stays_on_what_it_holds(self):
        self.assertEqual([r for r in self.rows if r[4] > 0.055], [])      # 0.055 = the size of the hand

    def test_only_things_that_fit_in_a_hand_are_held(self):
        def held(hold, sentence, action="hold"):
            return planner.clean_actor({"role": "man", "action": action, "mood": "sad", "hold": hold}, sentence, sentence, False)["hold"]
        self.assertIsNone(held("fire", "The fire spread through the house."))
        self.assertIsNone(held("car", "He got into the car."))
        self.assertIsNone(held("parcel", "A parcel was there.", "crouch"))
        self.assertEqual(held("book", "He opened the book."), "book")


if __name__ == "__main__":
    unittest.main()
