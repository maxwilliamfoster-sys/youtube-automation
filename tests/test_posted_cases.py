"""A case that was ever posted is never picked again, even after it falls off the
60-entry recent_cases.json list (Murder of William Plommer: posted 15 Nov, dropped off
the list on 25 Nov because blocked cases fill it too, re-picked on 27 Nov and only
stopped by the upload gate's repeat check)."""
import csv
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import story_generator as sg  # noqa: E402


class PostedCases(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile("w", delete=False, suffix=".csv", encoding="utf-8", newline="")
        w = csv.writer(self.tmp)
        w.writerow(["posted_utc", "case", "hook"])
        w.writerow(["2026-11-15T17:22", "Murder of William Plommer", "The gang vanished."])
        w.writerow(["2026-11-16T17:22", "", "A row with no case name."])
        w.writerow(["2026-11-17T17:22", "Murder of William Plommer", "Part two."])
        w.writerow(["2026-11-18T17:22", "Disappearance of Jane Roe", "She left at nine."])
        self.tmp.close()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def test_lists_every_posted_case_once_and_skips_blanks(self):
        self.assertEqual(sg._posted_cases(self.tmp.name),
                         ["Murder of William Plommer", "Disappearance of Jane Roe"])

    def test_missing_log_means_no_cases_not_a_crash(self):
        self.assertEqual(sg._posted_cases(os.path.join(ROOT, "no_such_dir", "x.csv")), [])

    def test_posted_case_counts_as_a_duplicate_after_leaving_recent_list(self):
        with mock.patch.object(sg, "POSTS_LOG", self.tmp.name), \
             mock.patch.object(sg, "_load_recent_cases", return_value=[]), \
             mock.patch.object(sg, "_USED_CASES", []):
            used = sg._seed_used_cases()
            self.assertTrue(sg._is_duplicate("Murder of William Plommer", used))
            self.assertTrue(sg._is_duplicate("The Murder of William Plommer", used))
            self.assertFalse(sg._is_duplicate("Murder of Someone Else Entirely", used))


if __name__ == "__main__":
    unittest.main()
