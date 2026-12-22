# 3D scene style for @buriedcasefiles (branch `scene3d`)

Status 2026-12-22: Max chose 3D for EVERY video. Branch pushed; `main` (live) still has the old style until a GitHub sample passes and is fast enough.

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

## Going live
1. Push the branch, run `documentary.yml` with `mode=sample` and `loop_force {"style":"scene3d"}` (Telegram only); check run time.
2. All videos: set `SCENE_STYLE` to `scene3d` in the workflow, and the `style` lever's control in `levers.json` to `scene3d`.
   Half as a test: add `scene3d` as a `style` lever variant; the 70-80 s length test is still running, one main test at a time.
3. After the first post check that `recent_locations.json` was committed.

## Known weak spots
- The keyword fallback tells the story less well (same man in most scenes). It is only used when the LLM call fails.
- Sample 3 uses that fallback; samples 1 and 2 use real LLM storyboards.
