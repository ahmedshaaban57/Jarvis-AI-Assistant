import os
import unittest
from tests.overnight_env import temporary_env

from core.overnight import Stage, advance, start


class OvernightPartsTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(temporary_env("JARVIS_OVERNIGHT", "1"))

    def plan(self, count):
        return advance(advance(start(), "scope_confirmed"), "plan_approved", part_count=count)

    def walk(self, state, *events):
        for event in events:
            state = advance(state, event)
        return state

    def build(self, state):
        return self.walk(state, "part_candidate_ready", "part_verified_green",
                         "checkpoint_verified", "review_complete")

    def join(self, state):
        return self.walk(state, "join_candidate_ready", "join_verified_green",
                         "checkpoint_verified", "review_complete")

    def test_parts_then_join_prefixes_then_whole(self):
        s = self.plan(3)
        self.assertRaises(ValueError, advance, s, "join_candidate_ready")
        s = self.build(self.build(self.build(s)))
        self.assertEqual((s.stage, s.built, s.joined, s.join_width), (Stage.JOIN, 3, 0, 2))
        s = advance(s, "join_candidate_ready")
        self.assertRaises(ValueError, advance, s, "whole_verified_green")
        s = advance(s, "join_verified_green")
        self.assertEqual(s.joined, 0)
        s = self.walk(s, "checkpoint_verified", "review_complete")
        self.assertEqual((s.joined, s.join_width), (2, 3))
        s = self.join(s)
        self.assertEqual((s.stage, s.joined), (Stage.WHOLE_TEST, 3))
        self.assertEqual(self.walk(s, "whole_verified_green", "report_saved").stage, Stage.DONE)

    def test_join_failure_requires_isolated_test_and_retries_same_prefix(self):
        s = self.build(self.build(self.plan(2)))
        s = self.walk(s, "join_candidate_ready", "tests_failed", "part_repair_ready")
        self.assertEqual(s.stage, Stage.PART_TEST)
        self.assertRaises(ValueError, advance, s, "join_verified_green")
        s = advance(s, "part_verified_green")
        self.assertEqual((s.stage, s.built, s.joined, s.join_width), (Stage.JOIN, 2, 0, 2))
        self.assertEqual(self.join(s).stage, Stage.WHOLE_TEST)

    def test_whole_failure_rejoins_same_prefix_and_keeps_retry_budget(self):
        s = self.join(self.build(self.build(self.plan(2))))
        for attempt in range(1, 4):
            s = self.walk(s, "tests_failed", "part_repair_ready", "part_verified_green")
            self.assertEqual((s.stage, s.joined, s.join_width), (Stage.JOIN, 2, 2))
            s = self.join(s)
            self.assertEqual((s.stage, s.repairs), (Stage.WHOLE_TEST, attempt))
        self.assertEqual(self.walk(s, "tests_failed", "baseline_verified").stage, Stage.REPORT)

    def test_single_part_and_local_repair(self):
        s = self.walk(self.plan(1), "part_candidate_ready", "tests_failed", "part_repair_ready",
                      "part_verified_green", "checkpoint_verified", "review_complete")
        self.assertEqual((s.stage, s.built, s.joined, s.repairs), (Stage.WHOLE_TEST, 1, 1, 0))
        s = self.walk(s, "tests_failed", "part_repair_ready", "part_verified_green")
        self.assertEqual(s.join_width, 1)
        self.assertEqual(self.join(s).stage, Stage.WHOLE_TEST)

    def test_disabled_or_unapproved(self):
        s = advance(start(), "scope_confirmed")
        self.assertRaises(ValueError, advance, s, "plan_approved")
        self.assertEqual(advance(s, "stop_requested").stage, Stage.REPORT)
        with temporary_env("JARVIS_OVERNIGHT", "0"):
            self.assertRaises(RuntimeError, start)
            self.assertRaises(RuntimeError, advance, s, "stop_requested")
