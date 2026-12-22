"""Draw a shot list with three.js in headless Chrome and pipe the frames to FFmpeg.

Free and self-contained: Chrome is already on GitHub's Ubuntu runners (and on the PC), and
three.js is vendored in web/vendor (MIT). With no graphics card Chrome draws in software
(SwiftShader): roughly 0.1-0.3 s a frame at 1080x1920.
"""
import base64
import os
import shutil
import subprocess
import time
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
FONT = os.path.join(os.path.dirname(HERE), "assets", "MontserratBold.ttf")
ORIGIN = "http://scene3d.local/"
TYPES = {".html": "text/html", ".js": "text/javascript", ".ttf": "font/ttf"}
W, H, FPS = 1080, 1920, 30
BATCH = 6


def _ffmpeg():
    from video_composer import _find_ffmpeg
    return shutil.which("ffmpeg") or _find_ffmpeg("ffmpeg")


def _serve(route):
    """Only files from scene3d/web (and the caption font) exist for the page; no network."""
    url = route.request.url.split("?")[0]
    name = url[len(ORIGIN):] if url.startswith(ORIGIN) else ""
    path = FONT if name == "CaseFont.ttf" else os.path.normpath(os.path.join(WEB, name))
    if name and (path == FONT or path.startswith(WEB + os.sep)) and os.path.isfile(path):
        with open(path, "rb") as fh:
            route.fulfill(body=fh.read(), content_type=TYPES.get(os.path.splitext(path)[1], "application/octet-stream"))
    else:
        route.fulfill(status=404, body="")


@contextmanager
def page(gpu=None):
    """A headless Chrome page with the engine loaded. gpu=None: use a graphics card on the PC."""
    from playwright.sync_api import sync_playwright
    gpu = (os.name == "nt") if gpu is None else gpu
    args = ["--use-angle=d3d11"] if gpu else ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=args)
        try:
            pg, errors = browser.new_page(), []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "404" not in m.text else None)
            pg.route("**/*", _serve)
            pg.goto(ORIGIN + "index.html")
            try:
                pg.wait_for_function("window.ready", timeout=60000)
            except Exception as e:
                raise RuntimeError(f"scene3d engine did not load: {errors[:3] or e}") from None
            pg.errors = errors
            yield pg
        finally:
            browser.close()


def render(spec, out_path, fps=FPS, gpu=None, log=print, held=None, wrong=None):
    """Render spec to a silent MP4. Returns face/tag boxes every 0.1 s: [(t, [[what, box]])].

    held: a list that gets every frame's held objects, (t, [[what, metres inside the body, metres from the hand]]).
    wrong: a list that gets what web/inspect.js found wrong with every frame, (t, [[what, how much]])."""
    n = int(round(spec["duration"] * fps))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    t0, boxes, every = time.time(), [], max(1, round(fps / 10))
    cmd = [_ffmpeg(), "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "-",
           "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(fps),
           "-vf", f"scale={W}:{H}:flags=lanczos", out_path]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with page(gpu) as pg:
            pg.evaluate("s => { window.S = new Stage(s); }", spec)
            for i in range(0, n, BATCH):
                for f in pg.evaluate("([a, n, fps]) => S.frames(a, n, fps, .93)", [i, min(BATCH, n - i), fps]):
                    ff.stdin.write(base64.b64decode(f["jpg"]))
                    if held is not None:
                        held.append((round(f["t"], 3), f["held"]))
                    if wrong is not None:
                        wrong.append((round(f["t"], 3), f["wrong"]))
                    if f["i"] % every == 0:
                        boxes.append((round(f["t"], 3), f["boxes"]))
                if i and i % 300 == 0:
                    log(f"[Scene3D] {i}/{n} frames, {time.time() - t0:.0f} s")
            for what in pg.evaluate("S.restaged"):
                log(f"[Scene3D] staged again: {what}")
            for what in pg.evaluate("S.left"):
                log(f"[Scene3D] still wrong after every try: {what}")
            for what in pg.evaluate("S.putDown"):
                log(f"[Scene3D] left out, it would not sit clear in the hand: {what}")
        ff.stdin.close()
        err = ff.stderr.read().decode("utf-8", "replace")
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg failed: " + err[-300:])
    except BaseException:
        ff.kill()
        raise
    log(f"[Scene3D] {n} frames in {time.time() - t0:.0f} s -> {out_path}")
    return boxes


def stills(spec, times, gpu=None):
    """JPEG bytes at each time (for previews and tests)."""
    with page(gpu) as pg:
        pg.evaluate("s => { window.S = new Stage(s); }", spec)
        return [base64.b64decode(pg.evaluate("t => S.still(t, .9)", t)["jpg"]) for t in times]
