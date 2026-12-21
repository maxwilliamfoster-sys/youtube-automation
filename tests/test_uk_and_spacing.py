"""UK-first case picks, openings that don't name the victim, and spaced posts (2026-12-21)."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import case_source
import story_generator as sg
import tiktok_buffer as tb


def uk(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=tb.UK)


class Spacing(unittest.TestCase):
    def test_free_afternoon_posts_now(self):
        self.assertIsNone(tb.post_time(uk(2026, 12, 22, 14), busy=[]))

    def test_morning_and_night_go_to_the_lunch_slot(self):
        self.assertEqual(tb.post_time(uk(2026, 12, 22, 9, 20)), uk(2026, 12, 22, 12, 30))
        self.assertEqual(tb.post_time(uk(2026, 12, 22, 23)), uk(2026, 12, 23, 12, 30))

    def test_a_backlog_is_spread_not_stacked(self):
        now, busy = uk(2026, 12, 22, 2), []
        for _ in range(5):
            busy.append(tb.post_time(now, busy=busy))
        self.assertEqual(len(set(busy)), 5)
        busy.sort()
        self.assertTrue(all(b - a >= tb.MIN_GAP for a, b in zip(busy, busy[1:])))
        self.assertEqual(busy[3], uk(2026, 12, 23, 12, 30))

    def test_too_close_to_a_recent_post_waits(self):
        busy = [uk(2026, 12, 22, 12, 30)]
        self.assertEqual(tb.post_time(uk(2026, 12, 22, 13), busy=busy), uk(2026, 12, 22, 17))

    def test_summer_time(self):
        self.assertEqual(tb.post_time(uk(2027, 7, 1, 7)), datetime(2027, 7, 1, 11, 30, tzinfo=timezone.utc))

    def test_unreadable_queue_still_posts(self):
        with mock.patch.object(tb, "_gql", side_effect=tb.PublishError("down")):
            self.assertEqual(tb.busy_times({"org": "o", "id": "c"}), [])

    def test_busy_times_reads_sent_and_waiting(self):
        def reply(query, v):
            due = "2026-12-22T12:30:00.000Z" if v["s"] == ["scheduled"] else "2026-12-21T20:00:09Z"
            return {"posts": {"edges": [{"node": {"id": "p", "dueAt": due}}, {"node": {"id": "q", "dueAt": None}}]}}
        with mock.patch.object(tb, "_gql", side_effect=reply):
            got = tb.busy_times({"org": "o", "id": "c"})
        self.assertEqual(got[0], datetime(2026, 12, 22, 12, 30, tzinfo=timezone.utc))
        self.assertEqual(got[1].second, 9)


class UkFirst(unittest.TestCase):
    def test_labels_uk_from_the_description_and_follows_redirects(self):
        reply = {"query": {"redirects": [{"from": "Murder of A", "to": "Killing of A"}],
                           "pages": {"1": {"title": "Killing of A", "description": "1993 murder in London, England"},
                                     "2": {"title": "Murder of B", "description": "Murders in New South Wales, Australia"}}}}
        with mock.patch.object(case_source, "_get", return_value=reply):
            self.assertEqual(case_source.uk_titles(["Murder of A", "Murder of B"]), ["Murder of A"])

    def test_disappearances_no_longer_outrank_everything(self):
        a = case_source.intrigue_score({"title": "Disappearance of X", "extract": "A case in Leeds. " * 40})
        b = case_source.intrigue_score({"title": "Something of X", "extract": "A case in Leeds. " * 40})
        self.assertAlmostEqual(a - b, 1.0)


class NamedOpenings(unittest.TestCase):
    CASE = {"case_name": "Murder of Lyn Bryant"}

    def test_spots_a_name_from_the_title(self):
        self.assertTrue(sg._names_someone("Lyn's watch stopped at 11:54.", self.CASE))
        self.assertFalse(sg._names_someone("Her watch stopped at 11:54 that night.", self.CASE))
        self.assertFalse(sg._names_someone("The murder of a chef in 1998.", self.CASE))


if __name__ == "__main__":
    unittest.main()
