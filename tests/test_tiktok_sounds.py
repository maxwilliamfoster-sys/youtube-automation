"""Posts with a TikTok sound (tiktok_sounds.py, zernio.py, tiktok_buffer.post_with_sound): which sounds fit, and that a
problem at any point means exactly one post, never none and never two."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np

import tiktok_buffer as tb
import tiktok_sounds as ts
import upload_gate
import zernio
from video_composer import FFMPEG

NOW = datetime(2026, 12, 22, 14, tzinfo=timezone.utc)
REF = json.load(open(ts.REFERENCE, encoding="utf-8"))


def sound(i="1", name="Quiet piano", genres=("EASY_LISTENING",), env=None, seen=NOW, dur=60.0, **m):
    base = {k: v["mid"] for k, v in REF.items()}
    return {"id": i, "name": name, "artist": "Someone", "genres": list(genres), "seen": seen.isoformat(), "url": "http://x/" + i,
            "m": {**base, "dur": dur, "loud": -16.0, "env": env or [0.5] * int(dur * 2), **m}}


def fits(s, length=35):
    return bool(ts.ranked({s["id"]: s}, length, REF, now=NOW))


class Choice(unittest.TestCase):
    def test_a_calm_instrumental_fits(self):
        self.assertTrue(fits(sound()))

    def test_wrong_mood_never_fits(self):
        for name in ("Unmatched Joy", "Playful & Quirky", "Suspense horror", "Christmas piano", "Beautiful Day", "Murder ballad",
                     "Worship piano", "Love Story"):
            self.assertFalse(fits(sound(name=name)), name)
        self.assertFalse(fits(sound(genres=("HIP_HOP/RAP",))))

    def test_sharp_short_stale_or_swelling_sounds_never_fit(self):
        self.assertFalse(fits(sound(sharp=-2.0)))
        self.assertFalse(fits(sound(dur=30.0)))
        self.assertFalse(fits(sound(seen=NOW - timedelta(days=4))))
        self.assertFalse(fits(sound(env=([0.1] * 9 + [1.0]) * 12)))

    def test_the_higher_charting_sound_wins_but_only_if_it_fits(self):
        S = {"1": {**sound("1"), "trend": 0.1}, "2": {**sound("2"), "trend": 0.9}, "3": {**sound("3", sharp=-1.0), "trend": 1.0}}
        self.assertEqual([x[2]["id"] for x in ts.ranked(S, 35, REF, now=NOW)], ["2", "1"])

    def test_the_even_part_is_chosen(self):
        start, _ = ts.best_start(sound(env=[0.2, 1.0] * 20 + [0.5] * 80)["m"], 35)
        self.assertGreaterEqual(start, 20)

    def test_singing_is_refused_and_a_misheard_word_is_not(self):
        self.assertIsNone(ts.word_problem("Thank you."))
        self.assertIn("singing", ts.word_problem("I will wait for you by the river tonight"))

    def test_volume_sits_well_under_the_narrator(self):
        v = ts.volume(-16, -15)
        self.assertAlmostEqual(-15 + 20 * np.log10(v / 100) - -16, ts.UNDER_DB, delta=1)
        self.assertEqual(ts.volume(-16, 20), ts.VOLUME[0])


class Video(unittest.TestCase):
    def test_the_copy_keeps_pictures_and_length_and_loses_the_music(self):
        with tempfile.TemporaryDirectory() as d:
            v = os.path.join(d, "v.mp4")
            run = lambda *a: subprocess.run([FFMPEG, "-y", "-loglevel", "error", *a], check=True)
            run("-f", "lavfi", "-i", "color=s=90x160:d=4", "-f", "lavfi", "-i", "sine=f=900:d=4", "-shortest", v)
            nar = os.path.join(d, "n.wav")
            run("-f", "lavfi", "-i", "sine=f=200:d=3.5", nar)
            import documentary_composer as dc
            with mock.patch.dict(os.environ, {"ZERNIO_API_KEY": ""}):
                self.assertEqual(dc.keep_voice(nar, 3.5, v), "")
            with mock.patch.dict(os.environ, {"ZERNIO_API_KEY": "k"}):
                self.assertEqual(dc.keep_voice(nar, 3.5, v), ts.voice_file(v))
            pick = {"id": "7", "name": "n", "start": 2.5, "loud": -16.0}
            with mock.patch.object(ts, "pick", return_value=pick):
                out, st, _ = ts.prepare(v, "s", d, FFMPEG, {"posts": {}, "bad": {}})
            self.assertAlmostEqual(ts.seconds(out, FFMPEG), 4.0, delta=0.1)
            raw = subprocess.run([FFMPEG, "-v", "error", "-i", out, "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout
            x = np.abs(np.fft.rfft(np.frombuffer(raw, np.float32)[:24000]))
            self.assertAlmostEqual(np.argmax(x) / 3, 200, delta=3)        # the narration, not the mix
            self.assertEqual(st["musicSoundInfo"]["musicSoundStart"], 2500)
            self.assertEqual(st["videoOriginalSoundVolume"], 100)


SETTINGS = {"musicSoundInfo": {"musicSoundId": "7", "musicSoundVolume": 8}}


class Posting(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.scheduled = []
        self.account, self.schedule_error, self.exists, self.ended = "acc", None, [], {"status": "sent", "externalLink": "https://t/video/9"}
        self.prepare = mock.Mock(return_value=("copy", SETTINGS, {"id": "7", "name": "Calm"}))

        def schedule(acc, url, text, due, st, ai):
            self.scheduled.append((acc, due, ai))
            if self.schedule_error:
                raise self.schedule_error
            return "z:1"
        for p in (mock.patch.dict(os.environ, {"ZERNIO_API_KEY": "k"}), mock.patch.object(ts, "STATE", os.path.join(d.name, "s.json")),
                  mock.patch.object(ts, "prepare", self.prepare), mock.patch.object(zernio, "target_account", lambda: self.account),
                  mock.patch.object(zernio, "upload", lambda p: "url"), mock.patch.object(zernio, "schedule", schedule),
                  mock.patch.object(zernio, "our_posts", lambda: self._exists()), mock.patch.object(tb.time, "sleep"),
                  mock.patch.object(zernio, "get_post", lambda pid: {"id": pid, "error": {"message": "no"}, **self.ended}),
                  mock.patch.object(upload_gate, "require")):
            p.start()
            self.addCleanup(p.stop)

    def _exists(self):
        if isinstance(self.exists, Exception):
            raise self.exists
        return self.exists

    def go(self, due=None):
        return tb.post_with_sound("v.mp4", "caption", due, False)

    def test_posts_now_and_returns_the_link(self):
        self.assertEqual(self.go(), (True, "https://t/video/9"))
        self.assertEqual(tb.last_sound, "Calm")
        self.assertEqual(ts.load_state()["posts"]["z:1"]["result"], "sent")

    def test_a_waiting_post_keeps_its_slot(self):
        due = NOW + timedelta(hours=5)
        ok, detail = self.go(due)
        self.assertTrue(ok and detail.startswith("Scheduled for"))
        self.assertEqual(self.scheduled[0][1], due)

    def test_no_key_no_account_or_no_sound_means_buffer(self):
        with mock.patch.dict(os.environ, {"ZERNIO_API_KEY": ""}):
            self.assertIsNone(self.go())
        self.account = None
        self.assertIsNone(self.go())
        self.account = "acc"
        self.prepare.side_effect = ts.NoSound("none")
        self.assertIsNone(self.go())
        self.assertEqual(self.scheduled, [])

    def test_an_unapproved_video_is_never_sent(self):
        upload_gate.require.side_effect = upload_gate.GateBlocked("no")
        self.assertIsNone(self.go())
        self.assertEqual(self.scheduled, [])

    def test_refused_means_buffer_and_the_sound_is_not_used_again(self):
        self.schedule_error = zernio.ZernioError("400")
        self.assertIsNone(self.go())
        self.schedule_error, self.ended = None, {"status": "error"}
        self.assertIsNone(self.go())
        self.assertIn("7", ts.load_state()["bad"])

    def test_unsure_looks_first_and_never_posts_twice(self):
        self.schedule_error = zernio.Unsure("timeout")
        self.exists = [{"id": "z:5", "text": "caption", "at": NOW}]
        self.assertTrue(self.go(NOW + timedelta(hours=5))[0])
        self.exists = []
        self.assertIsNone(self.go())
        self.exists = zernio.Unsure("down")
        ok, detail = self.go()
        self.assertFalse(ok)
        self.assertIn("timed out", detail)                # main_documentary: pending, so nothing else is posted for it

    def test_two_failures_switch_sounds_off(self):
        ts.save_state({"posts": {"z:8": {"sound": "a", "name": "a", "result": "error"}, "z:9": {"sound": "b", "name": "b", "result": "error"}}, "bad": {}})
        self.assertIsNone(self.go())
        self.assertEqual(self.scheduled, [])

    def test_sound_posts_count_for_the_spacing(self):
        self.exists = [{"id": "z:5", "text": "x", "at": NOW}]
        with mock.patch.object(tb, "_gql", side_effect=tb.PublishError("down")):
            self.assertEqual(tb.busy_times({"org": "o", "id": "c"}), [NOW])


class OnlyThisAccount(unittest.TestCase):
    def test_other_accounts_on_the_same_zernio_are_ignored(self):
        def acc(i, name):
            return {"_id": i, "platform": "tiktok", "username": name, "isActive": True}

        def call(method, path, **kw):
            if path == "/accounts":
                return {"accounts": [acc("a", "someoneelse"), acc("b", "BuriedCaseFiles")]}
            return {"posts": [{"_id": n, "status": "scheduled", "scheduledFor": "2026-12-22T17:00:00Z", "content": n,
                               "platforms": [{"accountId": {"username": n}}]} for n in ("someoneelse", "buriedcasefiles")]}
        with mock.patch.object(zernio, "call", call):
            self.assertEqual(zernio.target_account(), "b")
            self.assertEqual([p["id"] for p in zernio.our_posts()], ["z:buriedcasefiles"])


if __name__ == "__main__":
    unittest.main()
