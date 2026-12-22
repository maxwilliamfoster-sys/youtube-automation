# 3D scene style for @buriedcasefiles (branch `scene3d`)

Status 2026-12-22 ~20:20 UTC: **LIVE for every video** (`main`). Sample run 51144148394 passed (video 2 of 2; 12 min voice + 10-18 min animation each).

Held objects (22 Dec, Max: "the book half squishes into the character"): `Person.take()`/`clear()` in `scene3d/web/people.js` push whatever is held clear of the body and head and bring the hands to it; `planner.HOLDABLE` = what may be held at all; `tests/test_held_objects.py` measures every object x action x body shape.

## Why
Every post reused about six flat sets (blue pinboard room, teal office, lab, purple NEWS room), because `cartoon/planner.py`
maps keywords to a handful of sets and remembers nothing between posts. Views flat at about 650-700.
Reference: Ricks Clips (youtube.com/@RicksClips3000, 253K subscribers): real 3D places, a new shot every 2-2.5 s,
characters act out each sentence, small captions. Exact clones of it get few views, so ours has its own mark:
numbered yellow evidence markers and paper tags on clue close-ups.

## How it works (`scene3d/`)
- `catalogue.py`: 78 places. A place used in any of the last 6 posts is locked. Memory = `recent_locations.json`,
  written only after a real post. A place that comes back gets a new layout and a different time of day. Max 7 places a video.
- `planner.py`: the LLM storyboards each sentence from the free places only (keyword rules if it fails). Legal rules are forced in code:
  no guilty look for anyone not convicted, no culprit figure in a story without one.
- `web/`: three.js scenes, people, 77 clue objects, cameras. `render.py`: headless Chrome -> FFmpeg.
- `qc.py`: gate for text over faces, sync, legal content and repeated places.

## Check before animation (`story_gate.py`, 2026-12-22)
Run 51114725892 made three finished videos and the upload gate's AI review blocked all three. Now, before the voice or animation:
word checks -> storyboard -> one AI review of script, caption, cards and planned pictures. Wrong pictures get one new storyboard;
a bad story is dropped. The search (`generate_true_crime_story(keep_going=...)`) no longer stops at 8 cases: it runs until a story passes,
or there is no time left to make and post it, or the free AI allowance is gone. The final upload gate is unchanged.
Tried on the real reviewer: a good story passed; dead-man-waving, random-pictures and blames-a-neighbour stories were blocked.

## Checks
- `py -m pytest tests`: 438 pass (25 new, including 80 posts in a row with no repeat within 6).
- Three samples pass the gate and share no place: `output/samples/` (git-ignored).
- Speed: about 0.17 s a frame without a graphics card on this PC. NOT measured on GitHub's machines yet.

## After going live
- Check the first real post: 3D style in the log, posted, and `recent_locations.json` committed.
- Undo: `SCENE_STYLE` default in `config.py` back to `cartoon`'s old value (see git show 5c9097e) and the `style` lever in `levers.json`.

Fixed after watching the sample: smartphone in 1969 (handset before 1998), husband and kidnapper with one face, caption that assumed
where the body was, missing apostrophes, and the final reviewer blocking the words "found dead" (it now knows that rule is about pictures).

## Known weak spots
- The keyword fallback tells the story less well (same man in most scenes). It is only used when the LLM call fails.
- Sample 3 uses that fallback; samples 1 and 2 use real LLM storyboards.

## 22 Dec 2026, evening: small details
Phones, hats, legs, pen, markers, flowers, lamps, night light, clouds, CCTV screens; the right paper, face and place for each sentence; no faceless figure or phone call at court. Tests: tests/test_scene_details.py (9). All 489 tests pass.

## 22 Dec 2026, late: every shot inspected
`web/inspect.js` acts out each shot before filming; `Stage.restage()` films the first clean version; `qc.check_details()` and `qc.check_story()` block what is left. Tests: tests/test_every_shot.py. 39 new random videos (487 shots) on the final version: 0 blocked. All 495 tests pass. People crossing alone or sitting side-on are filmed from the side they face; long hair stays behind the neck.
