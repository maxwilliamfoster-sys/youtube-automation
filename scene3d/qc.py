"""The gate for 3D scene videos. Same three checks as cartoon.qc, plus the no-repeat rule:

1. no burned-in text over a face or a clue tag (measured every 0.1 s from what was drawn)
2. every sentence's pictures are on screen while it is spoken (Whisper on the finished file)
3. every clue and tag belongs to its sentence; nobody unconvicted is drawn as a villain
4. no location was used in the last few posted videos
5. nothing a character holds is inside them or away from their hand (measured on every frame)
"""
from cartoon import qc as base
from cartoon.layout import active, area, overlap
from cartoon.planner import _flat, risky_sentence

from . import catalogue, planner


def check_layout(plan):
    zones, clashes = plan.get("zones") or [], {}
    samples = plan.get("boxes") or []
    if not samples:
        return ["no face positions were recorded, so text over faces could not be checked"], {"frames_checked": 0}
    for t, boxes in samples:
        for what, b in boxes:
            for z in active(zones, t):
                if overlap(b, z["box"]) > base.COVER_MAX * max(1.0, area(b)):
                    clashes.setdefault((what.replace("_", " "), z["name"]), []).append(t)
    failures = [f"the {by} covers {what} at {a:.1f}-{b:.1f} s" for (what, by), ts in clashes.items()
                for a, b in base._runs(ts) if b - a >= base.MIN_CLASH_S]
    return failures, {"frames_checked": len(samples)}


SINK_MAX, GAP_MAX = 0.01, 0.06     # metres (the hand is 0.055 across); same limits as web/stage.js


def check_held(plan):
    frames = plan.get("held") or []
    if not frames:
        return ["held objects were not measured, so one could be inside a character"], {"held_frames": 0}
    bad = {}
    for t, things in frames:
        for what, sink, gap in things:
            if not (isinstance(sink, (int, float)) and sink <= SINK_MAX):       # a missing number fails too
                bad.setdefault((what, "is inside the character"), []).append(t)
            elif not (isinstance(gap, (int, float)) and gap <= GAP_MAX):
                bad.setdefault((what, "is away from the hand"), []).append(t)
    return ([f"the {what} {how} at {ts[0]:.1f}-{ts[-1]:.1f} s" for (what, how), ts in bad.items()],
            {"held_frames": sum(1 for _, things in frames if things)})


def check_content(plan):
    script, failures = " ".join(plan["tokens"]), []
    for k, sc in enumerate(plan["scenes"]):
        sent = sc["text"]
        for pr in sc["props"]:
            if not planner.clue_fits(pr["value"], sent):
                failures.append(f"scene {k + 1}: the {pr['value']} close-up has nothing to do with '{sent[:60]}'")
            if pr["tag"] and f" {_flat(pr['tag'])} " not in f" {_flat(sent)} ":
                failures.append(f"scene {k + 1}: the tag '{pr['tag']}' is not in the sentence it appears on")
        if risky_sentence(sent, script, plan["convicted"]):
            for a in sc["actors"]:
                if a["role"] in ("shadow", "convict") or (a["role"] in planner.CIVILIANS and a["action"] in planner.GUILTY_LOOKS):
                    failures.append(f"scene {k + 1}: a {a['role']} drawn as guilty on a sentence about someone not convicted")
    return failures


def check_places(plan, posts=None):
    again = catalogue.locked(catalogue.load() if posts is None else posts) & set(plan["places"])
    return [f"location '{n.replace('_', ' ')}' was already used in the last {catalogue.LOCK_POSTS} posts" for n in sorted(again)]


def check(plan, video_path=None, heard_words=None, log=print, posts=None):
    """All checks. Fails closed: a check that cannot run is a failure."""
    failures, stats = [], {"places": len(plan["places"]), "shots": len(plan["shots"])}

    def run(name, fn):
        try:
            r = fn()
            f, s = r if isinstance(r, tuple) else (r, {})
            failures.extend(f)
            stats.update(s)
        except Exception as e:
            failures.append(f"{name} check could not run ({str(e)[:120]})")

    run("text-over-picture", lambda: check_layout(plan))
    # clue close-ups start on their word; cartoon.qc's cue rule reads the same fields
    run("picture-to-narration timing", lambda: base.check_sync(plan, heard_words if heard_words is not None else base.transcribe(video_path)))
    run("held-object", lambda: check_held(plan))
    run("content", lambda: check_content(plan))
    run("no-repeat", lambda: check_places(plan, posts))
    ok = not failures
    log(f"[Scene3DQC] {'PASS' if ok else 'FAIL'}: {stats}" + "".join(f"\n    ! {x}" for x in failures[:8]))
    return {"ok": ok, "failures": failures, "stats": stats}
