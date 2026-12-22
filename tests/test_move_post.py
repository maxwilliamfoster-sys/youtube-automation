"""move_post.py may only push this account's own waiting posts later."""
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import move_post

NOW = datetime(2026, 12, 22, 21, 0, tzinfo=timezone.utc)
AT = datetime(2026, 12, 23, 12, 30, tzinfo=timezone.utc)
NEW = datetime(2026, 12, 30, 12, 30, tzinfo=timezone.utc)


class MovePost(unittest.TestCase):
    def go(self, pid, when, before, after=()):
        with mock.patch.object(move_post.zernio, "our_posts", side_effect=[before, list(after)]), mock.patch.object(move_post.zernio, "call") as call:
            return move_post.move(pid, when, now=NOW), call

    def test_moves_a_waiting_post_later(self):
        p = {"id": "z:1", "at": AT, "text": "x"}
        moved, call = self.go("z:1", "2026-12-30 12:30", [p], [{**p, "at": NEW}])
        self.assertEqual(moved["at"], NEW)
        call.assert_called_once_with("PUT", "/posts/1", json={"scheduledFor": "2026-12-30T12:30:00", "timezone": "Europe/London"})

    def test_refuses_everything_else(self):
        p = {"id": "z:1", "at": AT, "text": "x"}
        for pid, when, posts in (("z:2", "2026-12-30 12:30", [p]),                 # not this account's
                                 ("z:1", "2026-12-23 09:00", [p]),                 # earlier
                                 ("z:1", "2026-12-30 12:30", [{**p, "at": NOW}])):  # already out
            with self.assertRaises(SystemExit):
                self.go(pid, when, posts)

    def test_says_so_when_the_move_did_not_take(self):
        p = {"id": "z:1", "at": AT, "text": "x"}
        with self.assertRaises(SystemExit):
            self.go("z:1", "2026-12-30 12:30", [p], [p])


if __name__ == "__main__":
    unittest.main()
