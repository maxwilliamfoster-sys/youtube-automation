"""3D toon scenes for BuriedCasefiles (visual style "scene3d"): real 3D places, about 25
camera shots a video, characters who act out the sentence, and a rule that no location
comes back until at least six other posts have gone by.

    from scene3d import make_background, qc, catalogue
    bg, plan = make_background(script, word_timings, duration, out_path, title=..., ...)
    verdict = qc.check(plan, final_video)
    catalogue.remember(plan, title)          # only after it has really been posted

catalogue.py  the locations, their story words and the no-repeat memory
setting.py    which country it happened in, and what does not belong there
planner.py    script -> storyboard -> timed shot list
render.py     shot list -> video (three.js in headless Chrome)
web/          core.js drawing kit, people.js, props.js, places.js, stage.js (the director)
"""
import os

from . import catalogue, planner, qc, render, setting  # noqa: F401

CAPTION_POSITION = 0.70     # captions sit under the action, like the 3D shorts viewers know
CAPTION_SIZE = 74
END_CARD_TOP = 0.15


def composer_layout():
    """video_composer.TEXT_LAYOUT for this style."""
    return {"caption_pos": CAPTION_POSITION, "caption_size": CAPTION_SIZE, "end_top": END_CARD_TOP}


def text_zones(duration, hook_text="", cta_text="", case_tag=""):
    from cartoon import layout
    return layout.text_zones(duration, hook_text=hook_text, cta_text=cta_text, case_tag=case_tag,
                             caption_pos=CAPTION_POSITION, caption_size=CAPTION_SIZE, end_top=END_CARD_TOP)


def spec(plan, zones):
    """What web/stage.js needs, and nothing else."""
    return {"w": render.W, "h": render.H, "seed": plan["seed"], "duration": plan["duration"] + 0.6, "zones": zones,
            "shots": plan["shots"], "places": plan["places"], "cast": plan["cast"]}


def make_background(script, word_timings, duration, out_path, title="", use_llm=True, log=print,
                    hook_text="", cta_text="", case_tag="", posts=None, storyboard=None, where=""):
    """Plan + render. Returns (bg_path, plan). storyboard: the one story_gate.py approved."""
    pl = planner.plan(script, word_timings, duration, title=title, use_llm=use_llm, log=log, posts=posts, storyboard=storyboard, where=where or "")
    pl["zones"] = text_zones(duration, hook_text, cta_text, case_tag)
    fps = int(os.environ.get("SCENE3D_FPS", render.FPS))
    pl["held"], pl["wrong"], pl["fps"] = [], [], fps
    pl["boxes"] = render.render(spec(pl, pl["zones"]), out_path, fps=fps, log=log, held=pl["held"], wrong=pl["wrong"])
    return out_path, pl
