"""Nothing a character holds may sink into them, or float away from the hand (Max, 22 Dec 2026: the book was half inside the reader)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scene3d import planner, render

SHAPES = ("man", "detective", "judge")          # shirt, long coat, robe
OWN = {"phone": ("phone", "handset"), "dig": ("shovel",)}      # these actions always bring their own object
JS = """([s, names, acts, own]) => { window.S = new Stage(s); S.draw(1); const out = [];
  for (const role of Object.keys(s.cast)) for (const n of [...names, 'shovel']) {
    const c = { q: S.person(role), a: { role, hold: n } }; S.cur.cast = [c]; S.cut(S.cur, S.place('p'));
    for (const act of acts) {
      if (own[act] ? !own[act].includes(n) : n === 'shovel') continue;
      if (n === 'parcel' && (act === 'crouch' || act === 'sneak')) continue;
      let sink = 0, reach = 0;
      for (const t of [0, 0.1, 0.2, 0.35, 0.7, 1.1, 1.6, 2.1, 2.7]) { c.q.pose({ action: act, mood: 'neutral', tc: 0, seat: 0 }, t); sink = Math.max(sink, c.q.sink()); reach = Math.max(reach, c.q.reach); }
      out.push([role, n, act, sink, reach]); } }
  return out; }"""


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
