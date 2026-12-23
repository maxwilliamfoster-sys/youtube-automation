"""The gate for 3D scene videos. Same three checks as cartoon.qc, plus the no-repeat rule:

1. no burned-in text over a face or a clue tag (measured every 0.1 s from what was drawn)
2. every sentence's pictures are on screen while it is spoken (Whisper on the finished file)
3. every clue and tag belongs to its sentence; nobody unconvicted is drawn as a villain
4. no location was used in the last few posted videos
5. nothing a character holds is inside them or away from their hand (measured on every frame)
6. the small details: no face or object cut off, hidden, covered or too dark, nobody inside furniture or each other,
   floating or jerking (web/inspect.js re-stages such shots; this blocks whatever is left)
8. the places and costumes suit the country and the story (check_match)
7. the pictures suit the words: no smile on a grim line, nobody faceless at court, no digging indoors, no empty-handed reading
"""
from cartoon import qc as base
from cartoon.layout import active, area, overlap
from cartoon.planner import _flat, risky_sentence

from . import catalogue, planner, setting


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


def check_details(plan):
    """What web/inspect.js measured on the filmed frames. A one-sample graze is not visible; a jerk or a dark picture counts at once."""
    frames, fps = plan.get("wrong") or [], plan.get("fps") or 30
    want = int(plan.get("duration", 0) * fps)
    if not frames or len(frames) < want:
        return [f"the small details were measured on {len(frames)} of {want} frames"], {"detail_frames": len(frames)}
    seen = {}
    for t, things in frames:
        for what, much in things:
            seen.setdefault(what, []).append((t, much))
    failures = []
    for what, hits in seen.items():
        at_once = " jerks " in what or "too dark" in what or "blank" in what
        ts = [t for t, _ in hits]
        if at_once or any(b - a <= 0.15 for a, b in zip(ts, ts[1:])):
            failures.append(f"{what} at {ts[0]:.1f}-{ts[-1]:.1f} s ({hits[0][1]})")
    return failures, {"detail_frames": len(frames)}


def check_story(plan):
    """The planner already follows these rules; this makes sure no video slips past them."""
    failures = []
    for k, sc in enumerate(plan["scenes"]):
        for bt in sc.get("beats") or []:
            for a in bt["actors"]:
                who = f"scene {k + 1}: the {a['role']}"
                if a["mood"] == "happy" and planner.GRIM_RE.search(sc["text"]):
                    failures.append(f"{who} smiles on '{sc['text'][:60]}'")
                if bt["place"] in planner.COURT and (a["role"] == "shadow" or a["action"] == "phone"):
                    failures.append(f"{who} ({a['action']}) does not belong at court")
                if a["action"] == "dig" and bt["place"] in catalogue.INDOOR:
                    failures.append(f"{who} digs indoors")
                if a["action"] in ("read", "write", "phone") and not a.get("hold"):
                    failures.append(f"{who} has nothing in hand to {a['action']}")
    return failures


def check_match(plan):
    """The places belong to the country and every costume to the story. The planner sees to both; this blocks what slips past."""
    region = plan.get("region")
    if region not in setting.REGIONS:
        return ["the country of the case is not known to the scenes, so the places could not be checked"]
    failures = [f"the {n.replace('_', ' ')} does not belong in the country of this case" for n in sorted(set(plan["places"]) & setting.banned(region, plan.get("zone") or ""))]
    script = " ".join(plan["tokens"])
    failures += [f"the {n.replace('_', ' ')} has nothing to do with this story" for n in sorted(plan["places"]) if not catalogue.in_story(n, script)]
    failures += [f"the {n.replace('_', ' ')} is drawn for the wrong country" for n, p in plan["places"].items() if p.get("region") != region]
    failures += [f"the {n.replace('_', ' ')} is dressed for the wrong country" for n, c in plan["cast"].items() if c.get("region") != region]
    for k, sc in enumerate(plan["scenes"]):
        said = " ".join(plan["tokens"][:sc["span"][1]])
        failures += [f"scene {k + 1}: a {a['role']} in the {bt['place'].replace('_', ' ')} does not suit '{sc['text'][:60]}'"
                     for bt in sc["beats"] for a in bt["actors"] if not planner.belongs(a["role"], bt["place"], sc["text"], said)]
    return failures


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
    run("small-detail", lambda: check_details(plan))
    run("story", lambda: check_story(plan))
    run("content", lambda: check_content(plan))
    run("country and costume", lambda: check_match(plan))
    run("no-repeat", lambda: check_places(plan, posts))
    ok = not failures
    log(f"[Scene3DQC] {'PASS' if ok else 'FAIL'}: {stats}" + "".join(f"\n    ! {x}" for x in failures[:8]))
    return {"ok": ok, "failures": failures, "stats": stats}
