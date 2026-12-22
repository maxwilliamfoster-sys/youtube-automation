"""The closing card asks a question about the case and never asks for comments: the upload gate blocks that (21 Dec 2026)."""
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import story_generator as sg


def card(reply):
    out = NS(choices=[NS(message=NS(content=reply))])
    with mock.patch.object(sg, "_groq_call", return_value=out):
        return sg._write_engagement_cta(None, {"case_name": "X"}, "script")


class ClosingQuestion(unittest.TestCase):
    def test_a_case_question_is_used(self):
        self.assertEqual(card("Why was the car never found?"), "Why was the car never found?")

    def test_asking_for_comments_or_follows_is_never_shown(self):
        for bad in ("What do you think? Comment below.", "Can you comment on this case?", "Will you follow for part two?", "A statement."):
            self.assertEqual(card(bad), "Do you remember this case?")

    def test_a_failed_call_falls_back_to_a_plain_question(self):
        with mock.patch.object(sg, "_groq_call", side_effect=RuntimeError("down")):
            self.assertFalse(sg.ENGAGEMENT_BAIT.search(sg._write_engagement_cta(None, {}, "s")))


if __name__ == "__main__":
    unittest.main()
