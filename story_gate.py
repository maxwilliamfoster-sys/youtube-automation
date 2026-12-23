"""The TikTok check BEFORE anything is made (2026-12-22).

Three finished videos in one run were blocked by upload_gate's AI review, after about 80 minutes
of searching, narrating and animating. Everything that review judges, except how the finished
frames look, is known as soon as the script and the storyboard exist. So this asks the same
questions then, before the voice and the animation:

    1. the word checks (publish_checks, upload_gate.check_text): free and instant
    2. the storyboard (scene3d), planned now and reused as it is by the renderer
    3. one AI review of script + caption + cards + planned pictures, against upload_gate's own rules

A storyboard problem gets one new storyboard. A caption or card problem gets the plain wording below,
taken from the approved script. A story problem drops the story and the search goes on.
upload_gate still checks the finished video: this saves time, it does not replace that gate.
If the reviewer cannot be reached the story goes ahead unreviewed (printed), because the final
gate is the one that fails closed.
"""
import json
import os
import re

WORDS_PER_SECOND = 2.7      # the narrator's pace: only used to draft the shots before the voice exists
STORYBOARD_TRIES = 2

PROMPT = """You check a true-crime short for TikTok BEFORE it is animated, so that no time is wasted on a video the final reviewer would block. The final reviewer sees the finished video. You see the same words, plus a written list of the planned pictures.
Today's date is {today}; events up to today are in the past.
Channel: {context}

Platform rules: {policy}

Block ONLY for something concrete that would get the finished video blocked:
- story: the script, caption or cards break a platform rule above, contradict each other, or make no sense to someone who hears them once. Always block words that say or hint that a particular person did it when the script does not say a court convicted them ("everyone knew his neighbour did it"), even without a name.
- caption: the caption, opening card or closing card says or assumes something the narration does not say (a caption asking how police missed the body at the farm, when it was never found there), or is lurid about a real death. An open question is fine.
- pictures: a planned picture contradicts its sentence, belongs to a different story, shows a place that could only be in another country than the one the case happened in, puts somebody in the costume of a job that nobody in the narration has (a builder, a nurse or a robed judge standing in the evidence store), changes the main person into somebody else halfway, shows the victim as alive and present at a moment when they are already dead, makes a person who was not convicted look guilty, or uses the same character (same name in the list, such as "man") for two different people when one of them is the culprit. Most of the pictures must follow what is being said.

Do NOT block for: a place that is only close to the real one (the set list is limited), simple or repeated actions, an object shown on its own, style, a violent death that is only stated as a fact, an unsolved case, or accuracy (the facts were checked already).

"problem" is "pictures" whenever different pictures would fix it, "caption" when only the caption or a card is wrong, and "story" only when the narration itself is wrong.
Reply with JSON only: {{"verdict":"PASS" or "BLOCK","problem":"none" or "story" or "caption" or "pictures","reasons":["short reason, with the sentence number"]}}"""


def full_caption(story):
    """The caption exactly as run_cloud_deliver posts it."""
    cap, head = story.get("caption") or "", story.get("tiktok_title")
    return f"{head}\n{cap}" if head and cap else cap


def word_problems(story, ledger=None):
    """The free checks that would also block the finished video."""
    import publish_checks
    import upload_gate
    caption = full_caption(story)
    verdict = (story.get("compliance") or {}).get("verdict") or "unreviewed"
    out = list(publish_checks.run_all(story.get("script", ""), story.get("caption", ""), [], verdict)["blocking"])
    pr = upload_gate.profile_for({"bot": "bcf"})
    fails, _ = upload_gate.check_text(
        "tiktok", caption=caption, recent_texts=upload_gate.recent_heads(ledger, "tiktok") if ledger else [],
        allowed_domains=pr["allowed_domains"], similarity=pr["head_similarity"],
        similarity_max=pr["head_similarity_max"], head_mask=pr["head_mask"], doubled_ok=pr["doubled_ok"])
    return out + list(fails)


def describe(plan):
    """The storyboard in words, one block per sentence."""
    lines = []
    for i, sc in enumerate(plan["scenes"], 1):
        lines.append(f'{i}. "{sc["text"]}"')
        for bt in sc["beats"]:
            if bt["clue"]:
                tag = f' with the tag "{bt["tag"]}"' if bt["tag"] else ""
                lines.append(f"   - close-up: {bt['clue'].replace('_', ' ')}{tag}")
            else:
                who = "; ".join(f"{a['id'].replace('_', ' ')} ({a['action'].replace('_', ' ')}, {a['mood']}"
                                + (f", holding {a['hold'].replace('_', ' ')}" if a.get("hold") else "") + ")" for a in bt["actors"])
                lines.append(f"   - {bt['place'].replace('_', ' ')}: {who}")
    return "\n".join(lines)


def plain_words(story):
    """Replace the caption and closing card with words that cannot claim anything new: the script's
    own first sentence and an open question. A series card ("Part 2 next.") stays."""
    script = story["script"].strip()
    first = re.split(r"(?<=[.!?])\s+", script)[0]
    tags = (story.get("caption") or "").rpartition("\n\n")[2]
    story["caption"] = f"{first} What do you think happened?" + (f"\n\n{tags}" if tags.startswith("#") else "")
    if not re.match(r"Part \d+ next", story.get("cta") or ""):
        story["cta"] = "What do you think happened?"


def _ask(system, user):
    from config import GROQ_API_KEY, GROQ_MODEL
    from groq import Groq
    from story_generator import _groq_call
    resp = _groq_call(Groq(api_key=GROQ_API_KEY), model=GROQ_MODEL, max_tokens=1400,
                      messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    m = re.search(r"\{.*\}", resp.choices[0].message.content or "", re.S)
    return json.loads(m.group(0)) if m else {}


def review(story, pictures, context, log=print):
    """{"ok", "problem": none|story|pictures, "reasons", "reviewed"}."""
    from datetime import datetime, timezone
    import upload_gate
    system = PROMPT.format(today=f"{datetime.now(timezone.utc):%d %B %Y}", context=context,
                           policy=upload_gate.POLICY_BRIEF["tiktok"])
    user = (f"Where it happened: {story.get('location') or 'not given'}\nCaption: {full_caption(story)}\nOpening card: {story.get('hook') or '-'}\n"
            f"Closing card: {story.get('cta') or '-'}\n\nNarration"
            + (f" and planned pictures:\n{pictures}" if pictures else f":\n{story.get('script', '')}"))
    for _ in range(2):
        try:
            out = _ask(system, user)
            verdict = str(out.get("verdict", "")).upper().strip()
            if verdict in ("PASS", "BLOCK"):
                reasons = out.get("reasons")
                reasons = [str(r)[:220] for r in (reasons if isinstance(reasons, list) else [reasons] if reasons else [])]
                problem = out.get("problem")
                problem = problem if problem == "caption" or (pictures and problem == "pictures") else "story"
                return {"ok": verdict == "PASS", "problem": "none" if verdict == "PASS" else problem,
                        "reasons": reasons, "reviewed": True}
            log("[StoryGate] Unreadable review")
        except Exception as e:
            log(f"[StoryGate] Review error ({str(e)[:100]})")
    log("[StoryGate] Could not review this story - going ahead, the final gate still checks the video.")
    return {"ok": True, "problem": "none", "reasons": [], "reviewed": False}


def check(story, style, context, ledger=None, log=print):
    """Would the finished video pass? Fills story["storyboard"] for the renderer.
    Returns {"ok", "problem", "reasons", "reviewed"}."""
    log(f"[StoryGate] Checking '{story.get('case_name') or story.get('title')}' before making anything...")
    story.pop("storyboard", None)
    where = story.get("location") or ""
    board, pictures, feedback, boards, reworded = None, "", "", 0, False
    while True:
        bad = word_problems(story, ledger)
        if bad:
            res = {"ok": False, "problem": "story", "reasons": bad, "reviewed": False}
            break
        if style == "scene3d" and board is None:
            from scene3d import planner
            boards += 1
            board = planner.make_storyboard(story["script"], title=story["title"], feedback=feedback, log=log, where=where)
            seconds = len(story["script"].split()) / WORDS_PER_SECOND
            pictures = describe(planner.plan(story["script"], [], seconds, title=story["title"], storyboard=board, log=log, where=where))
        res = review(story, pictures, context, log)
        why = "; ".join(res["reasons"])[:600]
        if res["problem"] == "pictures" and boards < STORYBOARD_TRIES:
            log(f"[StoryGate] New storyboard needed: {why[:300]}")
            board, feedback = None, why
        elif res["problem"] == "caption" and not reworded:
            log(f"[StoryGate] Plain caption used instead: {why[:300]}")
            plain_words(story)
            reworded = True
        else:
            break
    if res["ok"] and board is not None:
        story["storyboard"] = board
    if res["ok"]:
        log("[StoryGate] PASSED - ready to narrate and animate.")
    else:
        for r in res["reasons"][:4]:
            log(f"[StoryGate]   ! {r[:220]}")
        log(f"[StoryGate] REFUSED ({res['problem']}) - nothing was narrated or animated.")
    return res


def ledger_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "upload_gate_log.json")
