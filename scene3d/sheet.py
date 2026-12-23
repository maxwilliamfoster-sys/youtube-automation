"""Contact sheets for checking the art:  py -m scene3d.sheet places|clues out.png [a,b,c] [seed] [uk|warm|west] [zone]"""
import base64
import io
import sys

from PIL import Image, ImageDraw

from . import render

TIMES = ["day", "golden", "overcast", "night", "dusk", "dawn"]


def grid(items, out, cols=10, w=216, h=384):
    rows = (len(items) + cols - 1) // cols
    im = Image.new("RGB", (cols * w, rows * h), "#111")
    d = ImageDraw.Draw(im)
    for i, (name, jpg) in enumerate(items):
        x, y = i % cols * w, i // cols * h
        im.paste(Image.open(io.BytesIO(jpg)).resize((w, h)), (x, y))
        d.rectangle((x, y, x + 8 + 6 * len(name), y + 13), fill="#000")
        d.text((x + 3, y + 1), name, fill="#fff")
    im.save(out)


def main():
    what, out = sys.argv[1], sys.argv[2]
    only = sys.argv[3].split(",") if len(sys.argv) > 3 and sys.argv[3] != "all" else None
    seed = sys.argv[4] if len(sys.argv) > 4 else "1"
    region = sys.argv[5] if len(sys.argv) > 5 else "uk"
    zone = sys.argv[6] if len(sys.argv) > 6 else ""
    items = []
    with render.page() as pg:
        names = [n for n in pg.evaluate("Stage." + what) if not only or n in only]
        for i, n in enumerate(names):
            place = {"name": n if what == "places" else "detectives_office", "seed": seed, "time": TIMES[(i + int(seed)) % 6], "weather": "clear", "region": region, "zone": zone}
            shot = {"t0": 0, "t1": 3, "place": "p"}
            if what == "clues":
                shot.update(kind="insert", actors=[], clue={"name": n, "num": 3, "tag": "1994"})
            else:
                shot.update(kind="wide", actors=[
                    {"id": "x", "role": "woman", "action": "stand", "mood": "worried"},
                    {"id": "y", "role": "detective", "action": "point", "mood": "neutral", "tc": 0.3}])
            spec = {"w": 540, "h": 960, "seed": seed + n, "duration": 3, "shots": [shot], "places": {"p": place},
                    "cast": {"x": {"role": "woman"}, "y": {"role": "detective"}}, "zones": []}
            try:
                r = pg.evaluate("s => { if (window.S) { S.r.dispose(); S.r.forceContextLoss(); } window.S = new Stage(s); return S.still(1.4, .88); }", spec)
            except Exception as e:
                print("FAILED", n, str(e)[:400])
                continue
            items.append((n + (" BAD%.1f" % r["bad"] if r["bad"] else ""), base64.b64decode(r["jpg"])))
        if pg.errors:
            print("ERRORS", sorted(set(pg.errors))[:5])
    grid(items, out, cols=min(10, max(1, len(items))))
    print(len(items), "drawn")


if __name__ == "__main__":
    main()
