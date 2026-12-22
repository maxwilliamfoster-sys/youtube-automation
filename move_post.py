"""Move one waiting TikTok post to a later time. Run by hand from .github/workflows/move_post.yml.

    python move_post.py list
    python move_post.py z:<id> "2026-12-30 12:30"        UK time

Only posts of this bot's own TikTok account that have not gone out can be moved, and only to
a later time. Nothing is ever deleted or published here.
"""
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import zernio

UK = ZoneInfo("Europe/London")


def show(p):
    return f"{p['id']}  {p['at'].astimezone(UK):%a %d %b %H:%M} UK  {p['text'][:70]!r}"


def move(pid, when_uk, now=None):
    now = now or datetime.now(timezone.utc)
    due = datetime.strptime(when_uk, "%Y-%m-%d %H:%M").replace(tzinfo=UK)
    post = next((p for p in zernio.our_posts() if p["id"] == pid), None)      # our_posts: this account's only
    if post is None or post["at"] <= now:
        raise SystemExit(f"{pid} is not a waiting post of @{zernio.USERNAME}")
    if due <= post["at"]:
        raise SystemExit("the new time must be later than the current one")
    zernio.call("PUT", f"/posts/{pid[len(zernio.PREFIX):]}", json={"scheduledFor": due.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": "Europe/London"})
    after = next((p for p in zernio.our_posts() if p["id"] == pid), None)
    if after is None or abs((after["at"] - due).total_seconds()) > 60:
        raise SystemExit(f"the move did not take: {after and show(after)}")
    return after


if __name__ == "__main__":
    if sys.argv[1:] != ["list"]:
        print("moved:", show(move(sys.argv[1], sys.argv[2])))
    for p in sorted(zernio.our_posts(), key=lambda p: p["at"]):
        print(show(p))
