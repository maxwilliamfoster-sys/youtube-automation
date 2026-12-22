"""
Auto-post BuriedCasefiles videos to TikTok through Buffer, with the PC off.

Buffer is an approved TikTok partner, so posts go out PUBLIC through TikTok's
official API: no browser automation, no cookies (the stealth browser poster is
what got this account shadowbanned in June). Same route Escape Cup has used
since 2026-09-29 with 99% For You traffic.

1. host_video(): Buffer only takes a public, direct (no-redirect) HTTPS URL. The
   MP4 is force-pushed to this repo's orphan `media` branch, which GitHub Pages
   serves at https://<owner>.github.io/<repo>/v/<file>.mp4. Only the last KEEP
   videos are kept, so the branch never grows.
2. post_video(): Buffer GraphQL createPost (shareNow), then waits for TikTok to
   accept it. With ZERNIO_API_KEY set and the account connected there, the video goes
   out through Zernio with a fitting TikTok sound instead (post_with_sound, Dec 2026);
   any problem before that post exists and it takes this Buffer route with its own music.

The Buffer account holds more than one TikTok channel (Escape Cup is there too),
so the channel is picked by handle and NEVER by "first TikTok channel": posting a
true-crime video to the wrong account is the one mistake this must not make.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

BUFFER_API = "https://api.buffer.com"
HANDLE = "buriedcasefiles"
KEEP = 6                     # ~40 MB each; Pages sites cap at 1 GB
MAX_HOST_MB = 95             # GitHub refuses files over 100 MB

# Posts only go live while the (91% UK) audience is awake. The crons aim well inside
# this, but GitHub can start a scheduled run hours late; a video finished outside the
# window is queued in Buffer for the next morning instead of going out at 2am.
UK = ZoneInfo("Europe/London")
WINDOW = (11, 22)            # UK local hours: earliest post 11:00, latest 21:59
# 2026-12-21: every out-of-window video used to land at 08:30, so 2-3 went out in the same minute (25 posts since 2 Nov:
# 671 views and 9 likes against 723 and 13 for posts on their own, p=0.004). Now a waiting video takes the next free slot
# and no post goes out within MIN_GAP of another.
SLOTS_UK = ((12, 30), (17, 0), (20, 0))
MIN_GAP = timedelta(hours=2, minutes=30)


class PublishError(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(os.environ.get("BUFFER_API_KEY"))


# ---------------------------------------------------------------- hosting --

# git commands that talk to GitHub. GitHub sometimes refuses one for a few seconds
# ("fatal error in commit_refs_rules" lost Escape two runs on 2026-11-06), so these
# are retried. They are safe to repeat: the media branch is a throwaway orphan.
GIT_NETWORK = ("push", "fetch", "ls-remote", "clone")
GIT_RETRY_WAITS = (10, 30, 60)


def _git(args, cwd):
    network = any(a in GIT_NETWORK for a in args[:4])
    waits = GIT_RETRY_WAITS if network else ()
    for attempt in range(len(waits) + 1):
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        err = r.stderr.strip()
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            err = err.replace(token, "***")     # the remote URL carries the token
        if attempt < len(waits):
            print(f"[git] {' '.join(args[:2])} failed (try {attempt + 1}): {err[:160]} - retrying in {waits[attempt]}s")
            time.sleep(waits[attempt])
    raise PublishError(f"git {' '.join(args[:2])} failed: {err[:300]}")


def _pages_base():
    owner, name = os.environ["GITHUB_REPOSITORY"].split("/")
    return f"https://{owner.lower()}.github.io/{name}"


def prune_plan(present, order, filename, keep=None):
    """(files to delete, new upload order ending with filename). Oldest uploads go
    first; files missing from the manifest (pre-manifest uploads) count as oldest."""
    keep = keep or KEEP
    order = sorted(set(present) - set(order) - {filename}) + \
        [f for f in order if f in present and f != filename]
    delete = []
    while len(order) > keep - 1:
        delete.append(order.pop(0))
    return delete, order + [filename]


def raw_fallback(pages_url, filename, path, head=None):
    """The same file straight from the media branch, for when Pages will not serve it.
    On 2026-11-10 GitHub's Pages deploys timed out for hours and Escape, Space and
    Buried Case Files each lost a run with a finished video in hand. The file is
    already pushed by then, and raw.githubusercontent.com serves a public repo's
    branch with no build step. Used only after Pages failed, and only when the file
    there is complete; otherwise the old error is raised."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    raw = f"https://raw.githubusercontent.com/{repo}/media/v/{filename}"
    try:
        r = (head or requests.head)(raw, timeout=20, allow_redirects=False)
        if repo and r.status_code == 200 and int(r.headers.get("content-length", 0)) == os.path.getsize(path):
            print(f"[host] Pages never served the video - using the branch copy instead: {raw}")
            return raw
    except (requests.RequestException, ValueError, OSError):
        pass
    raise PublishError(f"Pages never served {pages_url} (is Pages enabled on the media branch?)")


def host_video(path, filename):
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        raise PublishError("GITHUB_TOKEN / GITHUB_REPOSITORY not set (hosting only runs in CI)")
    remote = f"https://x-access-token:{token}@github.com/{repo}.git"
    tmp = tempfile.mkdtemp()
    try:
        _git(["init", "-q"], tmp)
        _git(["checkout", "-q", "--orphan", "media"], tmp)
        os.makedirs(os.path.join(tmp, "v"), exist_ok=True)
        # carry over the most recent videos (an in-flight Buffer post may still need one)
        if subprocess.run(["git", "fetch", "-q", "--depth", "1", remote, "media"], cwd=tmp,
                          capture_output=True).returncode == 0:
            subprocess.run(["git", "checkout", "-q", "FETCH_HEAD", "--", "."], cwd=tmp,
                           capture_output=True)
        # Prune by UPLOAD ORDER (v/order.txt), not by name: names start with the
        # title, so sorting deleted e.g. a video still queued for 08:30 next morning.
        vdir = os.path.join(tmp, "v")
        manifest = os.path.join(vdir, "order.txt")
        order = []
        if os.path.exists(manifest):
            with open(manifest, encoding="utf-8") as fh:
                order = [ln.strip() for ln in fh if ln.strip()]
        present = {f for f in os.listdir(vdir) if f.endswith(".mp4")}
        delete, order = prune_plan(present, order, filename)
        for f in delete:
            os.remove(os.path.join(vdir, f))
        shutil.copy(path, os.path.join(vdir, filename))
        with open(manifest, "w", encoding="utf-8") as fh:
            fh.write("\n".join(order) + "\n")
        open(os.path.join(tmp, ".nojekyll"), "w").close()
        with open(os.path.join(tmp, "index.html"), "w") as fh:
            fh.write("<!doctype html><title>BuriedCasefiles media</title>")
        _git(["add", "-A"], tmp)
        _git(["-c", "user.name=github-actions[bot]",
              "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
              "commit", "-q", "-m", f"media: {filename}"], tmp)
        _git(["push", "-q", "-f", remote, "media"], tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    url = f"{_pages_base()}/v/{filename}"
    size = os.path.getsize(path)
    deadline = time.time() + 600
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=20, allow_redirects=False)
            if r.status_code == 200 and int(r.headers.get("content-length", 0)) == size:
                print(f"[host] live: {url}")
                return url
        except requests.RequestException:
            pass
        time.sleep(15)
    return raw_fallback(url, filename, path)


# ----------------------------------------------------------------- buffer --

# Every Buffer call goes through growth-lab buffer_client (S7, MASTER_PLAN #4): Free is
# 100 calls / 15 min, 250 / 24 h and 3,000 / 30 days PER API KEY, shared with Escape Cup
# and space. The client logs the RateLimit headers on every reply and turns a 429 into
# BufferRateLimited, which is never mistaken for "no posts".
_client = None


def client():
    """The run's BufferClient (key read from BUFFER_API_KEY when first used)."""
    global _client
    import buffer_client
    if _client is None or _client.api_key != os.environ.get("BUFFER_API_KEY", ""):
        _client = buffer_client.BufferClient()
    return _client


def reset_client():
    global _client
    _client = None


def _gql(query, variables=None):
    import buffer_client
    if not os.environ.get("BUFFER_API_KEY"):
        raise PublishError("BUFFER_API_KEY not set")
    try:
        return client().gql(query, variables)
    except buffer_client.BufferRateLimited:
        raise                           # its own type: callers must not read it as "missing"
    except buffer_client.BufferError as e:
        raise PublishError(str(e)) from e


def sent_posts(chan, first=100):
    """Sent posts on this channel, newest first, with metrics, in ONE query (one page of 100).
    Raises BufferRateLimited on a 429."""
    import buffer_client
    if not os.environ.get("BUFFER_API_KEY"):
        raise PublishError("BUFFER_API_KEY not set")
    try:
        return client().sent_posts(chan["org"], chan["id"], first=first, max_pages=1)
    except buffer_client.BufferRateLimited:
        raise
    except buffer_client.BufferError as e:
        raise PublishError(str(e)) from e


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def tiktok_channels():
    """Every TikTok channel on the Buffer account, as dicts."""
    out = []
    orgs = _gql("query { account { organizations { id name } } }")["account"]["organizations"]
    for org in orgs:
        chans = _gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) "
                     "{ id name displayName externalLink service isQueuePaused isDisconnected } }",
                     {"o": org["id"]})["channels"]
        out += [dict(c, org=org["id"]) for c in chans if c["service"] == "tiktok"]
    return out


def find_channel():
    """The BuriedCasefiles TikTok channel. Raises unless exactly one matches."""
    want = os.environ.get("BUFFER_CHANNEL_ID")
    chans = tiktok_channels()
    if want:
        hits = [c for c in chans if c["id"] == want]
    else:
        hits = [c for c in chans
                if HANDLE in _norm(c["name"]) + "|" + _norm(c["displayName"])
                + "|" + _norm(c["externalLink"])]
    if len(hits) != 1:
        seen = ", ".join(f"{c['name']} ({c['id']})" for c in chans) or "none"
        raise PublishError(f"expected 1 @{HANDLE} TikTok channel in Buffer, found "
                           f"{len(hits)}. TikTok channels: {seen}")
    c = hits[0]
    if c.get("isDisconnected"):
        raise PublishError(f"Buffer channel {c['name']} is disconnected - reconnect it in Buffer")
    if c.get("isQueuePaused"):
        raise PublishError(f"Buffer queue for {c['name']} is paused")
    return c


def _get_post(post_id):
    return _gql("""query($i: PostInput!) { post(input: $i) {
        id status externalLink error { message } } }""", {"i": {"id": post_id}})["post"]


# Seconds between status checks after a shareNow. TikTok usually takes it in 1-3 min; the
# old fixed 20 s poll spent up to 45 calls of the shared Buffer quota on one stuck post.
POLL_SCHEDULE = (30, 30, 45, 60, 90, 120, 120, 120, 120, 120)


def wait_for_post(post_id, timeout=900):
    """Poll a just-shared post until it leaves scheduled/sending or `timeout` s pass."""
    deadline = time.time() + timeout
    post = _get_post(post_id)
    step = 0
    while time.time() < deadline and post["status"] in ("scheduled", "sending"):
        wait = POLL_SCHEDULE[min(step, len(POLL_SCHEDULE) - 1)]
        step += 1
        time.sleep(max(1, min(wait, deadline - time.time())))
        post = _get_post(post_id)
        print(f"[buffer] {post_id}: {post['status']}")
    return post


def busy_times(chan):
    """UTC times of this channel's latest and waiting posts. [] when Buffer can't say (a late post beats none)."""
    try:
        times = []
        for statuses in (["scheduled"], ["sent"]):      # the query shape escape-cup/publish.py runs every day
            data = _gql("""query($o: OrganizationId!, $c: [ChannelId!], $s: [PostStatus!]) {
                posts(first: 20, input: {organizationId: $o, filter: {status: $s, channelIds: $c}}) {
                  edges { node { id dueAt } } } }""",
                        {"o": chan["org"], "c": [chan["id"]], "s": statuses})
            times += [e["node"].get("dueAt") for e in data["posts"]["edges"]]
        times = [datetime.fromisoformat(t.replace("Z", "+00:00")) for t in times if t]
    except Exception as e:
        print(f"[buffer] could not read the other posts' times ({str(e)[:120]}) - spacing not checked")
        times = []
    import zernio
    if zernio.on():
        try:
            times += [p["at"] for p in zernio.our_posts()]
        except Exception as e:
            print(f"[zernio] could not read the sound posts' times ({str(e)[:120]})")
    return times


def post_time(now=None, busy=()):
    """None = post now (inside the UK window, no post within MIN_GAP), else the UTC datetime of the next free slot."""
    now = (now or datetime.now(timezone.utc)).astimezone(UK)

    def free(t):
        return all(abs(t - b) >= MIN_GAP for b in busy)
    if WINDOW[0] <= now.hour < WINDOW[1] and free(now):
        return None
    for days in range(8):
        day = now.date() + timedelta(days=days)
        for h, m in SLOTS_UK:
            due = datetime(day.year, day.month, day.day, h, m, tzinfo=UK)
            if due >= now + timedelta(minutes=10) and free(due):
                return due.astimezone(timezone.utc)
    return None


# Buffer fetches the video URL when the post is created. Right after a Pages deploy
# the CDN can still answer oddly for a moment ("Video could not be read from its
# URL" lost Space a run on 2026-11-09). Nothing was created, so asking again is safe.
CREATE_RETRY_WAITS = (30, 60, 120)
CREATE_RETRY_MARKS = ("could not be read", "could not be fetched", "try again", "timed out", "timeout")


def _create_post(query, variables):
    """createPost, asked again when Buffer could not read the video yet."""
    for attempt in range(len(CREATE_RETRY_WAITS) + 1):
        res = _gql(query, variables)["createPost"]
        msg = str(res.get("message") or "")
        if "post" in res or attempt == len(CREATE_RETRY_WAITS) \
                or not any(m in msg.lower() for m in CREATE_RETRY_MARKS):
            return res
        print(f"[buffer] createPost refused (try {attempt + 1}): {msg[:160]} - retrying in {CREATE_RETRY_WAITS[attempt]}s")
        time.sleep(CREATE_RETRY_WAITS[attempt])


last_sound = ""          # the TikTok sound of the last post_video() call, for the post log
SOUND_LEAD = timedelta(minutes=3)       # a "now" post still needs a time on Zernio


def _settle_sounds(st):
    """How the earlier sound posts ended, so a refused sound is not used again and repeated failures switch sounds off."""
    import tiktok_sounds
    import zernio
    for pid in [k for k, p in st["posts"].items() if not p.get("result")]:
        post = zernio.get_post(pid)
        if post:
            tiktok_sounds.note_result(pid, post["status"], post["error"]["message"])
    return tiktok_sounds.load_state()


def post_with_sound(video_path, caption, due, ai_label, timeout=900):
    """Post a gate-approved video with a fitting TikTok sound, through Zernio. Returns post_video's (ok, detail), or None
    when the video should go through Buffer with its own music: nothing exists on Zernio then, or TikTok refused it."""
    global last_sound
    import tiktok_sounds
    import upload_gate
    import zernio
    if not zernio.on():
        return None
    st = tiktok_sounds.load_state()
    work = tempfile.mkdtemp(prefix="sound_")
    try:
        from video_composer import FFMPEG
        upload_gate.require(video_path, "tiktok")       # the copy has the same pictures and narration, minus the music
        account = zernio.target_account()
        if not account:
            print("[sound] this TikTok account is not connected on Zernio")
            return None
        st = _settle_sounds(st)
        why = tiktok_sounds.switched_off(st)
        if why:
            print(f"[sound] off: {why}")
            return None
        copy, sound_settings, sound = tiktok_sounds.prepare(video_path, os.path.basename(video_path), work, FFMPEG, st)
        url = zernio.upload(copy)
    except Exception as e:                              # nothing was created yet, so Buffer can take it
        print(f"[sound] keeping its own music ({type(e).__name__}: {str(e)[:200]})")
        tiktok_sounds.save_state(st)                    # sounds with singing in them stay out
        return None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        pid = zernio.schedule(account, url, caption, due or datetime.now(timezone.utc) + SOUND_LEAD, sound_settings, ai_label)
    except zernio.Unsure as e:
        try:                                            # it may exist: look before this video is posted anywhere else
            pid = next((p["id"] for p in zernio.our_posts() if p["text"].strip() == caption.strip()), None)
        except zernio.ZernioError:
            return False, f"Zernio post timed out ({str(e)[:120]}) - it may still publish"
        if not pid:
            print(f"[sound] Zernio did not take it ({str(e)[:160]}): keeping its own music")
            return None
    except zernio.ZernioError as e:
        print(f"[sound] Zernio refused it ({str(e)[:200]}): keeping its own music")
        return None
    st["posts"][pid] = {"sound": sound["id"], "name": sound["name"]}
    tiktok_sounds.save_state(st)
    last_sound = sound["name"]
    print(f"[sound] scheduled on Zernio {pid}: {sound['name']} at {sound_settings['musicSoundInfo']['musicSoundVolume']}%")
    if due:
        return True, f"Scheduled for {due.astimezone(UK).strftime('%a %d %b %H:%M')} UK (the next free slot)"

    deadline, step, post = time.time() + SOUND_LEAD.total_seconds() + timeout, 0, None
    while time.time() < deadline:
        time.sleep(POLL_SCHEDULE[min(step, len(POLL_SCHEDULE) - 1)])
        step += 1
        try:
            post = zernio.get_post(pid)
        except zernio.ZernioError as e:
            print(f"[sound] could not check {pid}: {str(e)[:120]}")
            continue
        if post and post["status"] in ("sent", "error"):
            break
    if post and post["status"] == "sent":
        tiktok_sounds.note_result(pid, "sent")
        return True, post.get("externalLink") or f"Zernio post {pid}"
    if post and post["status"] == "error":
        tiktok_sounds.note_result(pid, "error", post["error"]["message"])
        print(f"[sound] TikTok refused it ({post['error']['message'][:160]}): keeping its own music")
        last_sound = ""
        return None
    return False, f"Zernio post {pid} timed out - it may still publish"


def post_video(video_path, caption, timeout=900, ai_label=True):
    """
    Host the MP4 and share it to TikTok: now if it's a sensible UK hour (then wait for
    TikTok to take it), otherwise scheduled in Buffer for the next morning.
    Returns (ok, detail). Never raises.
    """
    global last_sound
    last_sound = ""
    try:
        import upload_gate
        try:
            upload_gate.require(video_path, "tiktok")     # only gate-approved files go out
        except upload_gate.GateBlocked as e:
            return False, f"BLOCKED by upload gate: {e}"
        chan = find_channel()
        if os.path.getsize(video_path) / 1048576 > MAX_HOST_MB:
            raise PublishError(f"video is over {MAX_HOST_MB} MB - too big to host on Pages")
        due = post_time(busy=busy_times(chan))
        with_sound = post_with_sound(video_path, caption, due, ai_label, timeout)
        if with_sound is not None:
            return with_sound
        filename = os.path.basename(video_path)
        url = host_video(video_path, filename)
        inp = {
            "text": caption,
            "channelId": chan["id"],
            "schedulingType": "automatic",
            "mode": "customScheduled" if due else "shareNow",
            "needsApproval": False,
            "assets": [{"video": {"url": url, "metadata": {"thumbnailOffset": 1500}}}],
            # TikTok's AIGC label is for REALISTIC AI images, audio or video. The cartoon
            # videos (drawn by code) with a generic text-to-speech narrator aren't that, so
            # they go out unlabelled (Max, 2026-11-24: the label was costing views). Callers
            # pass ai_label=True whenever AI-generated pictures are in the video.
            "metadata": {"tiktok": {"isAiGenerated": bool(ai_label)}},
        }
        if due:
            inp["dueAt"] = due.isoformat().replace("+00:00", "Z")
        res = _create_post("""mutation($i: CreatePostInput!) { createPost(input: $i) {
            ... on PostActionSuccess { post { id status } }
            ... on MutationError { message } } }""", {"i": inp})
        if "post" not in res:
            raise PublishError(f"Buffer rejected the post: {res.get('message')}")
        post_id = res["post"]["id"]
        if due:
            when = due.astimezone(UK).strftime("%a %d %b %H:%M")
            print(f"[buffer] scheduled {when} UK (outside posting hours, or too close to another post) -> {chan['name']}: {post_id}")
            return True, f"Scheduled for {when} UK (the next free slot)"
        print(f"[buffer] shareNow -> {chan['name']}: {post_id}")

        post = wait_for_post(post_id, timeout)
        print(f"[buffer] calls this run: {client().calls}")
        if post["status"] == "sent":
            return True, post.get("externalLink") or f"Buffer post {post_id}"
        if post["status"] in ("scheduled", "sending"):
            # Still in flight: it may yet publish, so the caller must NOT say "post it
            # by hand" (that double-posted risk). The analytics run picks it up later.
            return False, f"Buffer post {post_id} timed out while {post['status']} - it may still publish"
        err = (post.get("error") or {}).get("message") or post["status"]
        return False, f"Buffer post {post_id} ended {post['status']}: {err}"
    except Exception as e:
        return False, str(e)


if __name__ == "__main__":
    # `python tiktok_buffer.py` - list the TikTok channels Buffer can see (safe, read-only).
    for c in tiktok_channels():
        print(c["id"], c["name"], c["displayName"], c["externalLink"],
              "DISCONNECTED" if c["isDisconnected"] else "")
    print("BuriedCasefiles channel ->", find_channel()["id"])
