"""
analytics/compare.load_videos joins TikTok videos to posts_log rows (autopilot 2026-12-18).

A post scheduled for the next morning (08:30) is logged hours earlier without a TikTok id,
so the join falls back to the case name. Captions start in 7 different ways ("The X case,
explained.", "X: the full story.", "Inside the X case." ...) and the old key only read the
text before " case.", so 17 of ~30 length-test videos since 30 Nov lost their arm.
"""
import csv
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "analytics"))
import compare  # noqa: E402

SNAP = ["snapshot_utc", "video_id", "posted_utc", "age_hours", "duration_s", "views", "likes",
        "comments", "shares", "saves", "desc"]
LOG = ["posted_utc", "video_id", "format", "case", "series_part", "loop"]

CASES = [  # (logged, tiktok posted, case, part, caption)
    ("2026-12-08T03:06", "2026-12-08T08:30", "Disappearance of Toni Sharpless", "",
     "The Toni Sharpless case, explained. She vanished after a midnight show"),
    ("2026-12-09T02:35", "2026-12-09T08:30", "Disappearance of Leonard Dirickson", "",
     "Inside the Leonard Dirickson case. A stranger in a white pickup"),
    ("2026-12-08T22:44", "2026-12-09T08:30", "Kidnapping of Michelle Marie Newton", "",
     "True crime: the Kidnapping of Michelle Marie Newton case. Three-year-old"),
    ("2026-12-10T07:10", "2026-12-10T08:30", "Disappearance of Joshua Guimond", "",
     "Joshua Guimond: the full story. A night on Stumpf Lake"),
    ("2026-12-14T03:16", "2026-12-14T08:30", "Parker–Hulme murder case", "",
     "The Parker–Hulme murder case, explained. Two teens, a diary"),
    ("2026-12-14T06:46", "2026-12-14T08:30", "Death of David Glenn Lewis", "1/2",
     "True crime: the David Glenn Lewis case. Part 1/2 He left his wedding ring"),
    ("2026-12-15T07:06", "2026-12-15T08:30", "Death of David Glenn Lewis", "2/2",
     "True crime: the David Glenn Lewis case. Part 2/2 How did he vanish"),
    ("2026-12-10T00:26", "2026-12-10T08:30", "Death of Wilma Montesi", "",
     "Wilma Montesi case. | True crime story. A young Roman vanished"),
]


class JoinByCaseName(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        mock.patch.object(compare, "HERE", self.tmp).start()

    def tearDown(self):
        mock.patch.stopall()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, fields, rows):
        with open(os.path.join(self.tmp, name), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    def test_every_caption_style_finds_its_logged_arm(self):
        snaps, log = [], []
        for i, (logged, posted, case, part, desc) in enumerate(CASES):
            snaps.append({"snapshot_utc": "2026-12-16T01:00", "video_id": f"v{i}", "posted_utc": posted,
                          "age_hours": "80", "duration_s": "35", "views": "600", "likes": "10",
                          "comments": "0", "shares": "0", "saves": "0", "desc": desc})
            log.append({"posted_utc": logged, "video_id": "", "format": "v6-cartoon", "case": case,
                        "series_part": part, "loop": '{"len": "arm%d"}' % i})
        self.write("snapshots.csv", SNAP, snaps)
        self.write("posts_log.csv", LOG, log)
        vids = compare.load_videos()
        for i, c in enumerate(CASES):
            self.assertEqual(vids[f"v{i}"]["loop"], {"len": f"arm{i}"}, c[2])

    def test_a_case_logged_days_later_is_not_matched(self):
        self.write("snapshots.csv", SNAP, [{
            "snapshot_utc": "2026-12-16T01:00", "video_id": "v0", "posted_utc": "2026-12-08T08:30",
            "age_hours": "80", "duration_s": "35", "views": "600", "likes": "10", "comments": "0",
            "shares": "0", "saves": "0", "desc": "Inside the Leonard Dirickson case. A stranger"}])
        self.write("posts_log.csv", LOG, [{
            "posted_utc": "2026-12-12T02:35", "video_id": "", "format": "v6-cartoon",
            "case": "Disappearance of Leonard Dirickson", "series_part": "", "loop": '{"len": "x"}'}])
        self.assertEqual(compare.load_videos()["v0"]["loop"], {})


if __name__ == "__main__":
    unittest.main()
