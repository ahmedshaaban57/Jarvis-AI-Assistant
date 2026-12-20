"""Scheduled tasks (Dec 13 2026 review).

Before: a scheduled task was answered with no tools, so "my morning brief" came back made up;
a run that failed (Ollama still starting when Windows woke Jarvis) was marked done and silently
lost; and a task he removed while another one ran came back, because the old list was saved."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from core import schedule  # noqa: E402


class SchedulerTest(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "schedule.json")
        self.p = mock.patch.object(server, "SCHEDULE", self.path)
        self.p.start()
        self.addCleanup(self.p.stop)
        self.now = dt.datetime(2026, 12, 14, 9, 0)
        self.a = schedule.new_task("Brief", "morning brief", "daily", "07:30")
        self.b = schedule.new_task("Other", "something", "daily", "08:00")
        server.save_schedule([self.a, self.b])
        self.pushed = []
        for name, fn in (("broadcast", lambda ev: None), ("push_phone", lambda t, b: self.pushed.append(t))):
            q = mock.patch.object(server, name, fn)
            q.start()
            self.addCleanup(q.stop)

    def test_task_removed_during_a_run_stays_removed(self):
        def run(task):
            if task["id"] == self.a["id"]:     # he removes the other task while this one runs
                server.save_schedule([t for t in server.load_schedule() if t["id"] != self.b["id"]])
            return True
        with mock.patch.object(server, "run_scheduled_task", run):
            server.scheduler_tick(self.now)
        ids = [t["id"] for t in server.load_schedule()]
        self.assertEqual(ids, [self.a["id"]])

    def test_task_added_during_a_run_is_kept(self):
        c = schedule.new_task("New", "new one", "daily", "23:00")

        def run(task):
            server.save_schedule(server.load_schedule() + [c])
            return True
        with mock.patch.object(server, "run_scheduled_task", run):
            server.scheduler_tick(self.now)
        self.assertIn(c["id"], [t["id"] for t in server.load_schedule()])

    def test_failed_run_is_retried_then_reported(self):
        with mock.patch.object(server, "run_scheduled_task", lambda t: False):
            server.scheduler_tick(self.now)
            self.assertEqual(server.load_schedule()[0]["last_run"], "")      # not marked done: try again
            server.scheduler_tick(self.now)
            server.scheduler_tick(self.now)
        self.assertEqual(server.load_schedule()[0]["last_run"], "2026-12-14")
        self.assertTrue(any("didn't run" in t for t in self.pushed))


class ScheduledContextTest(unittest.TestCase):
    def test_every_approval_is_declined_and_listed(self):
        ctx = server.ScheduledContext()
        self.assertFalse(ctx.approve({"kind": "command", "command": "del notes.txt"}))
        self.assertFalse(ctx.cancelled())
        self.assertEqual(ctx.declined, ["del notes.txt"])


if __name__ == "__main__":
    unittest.main()
