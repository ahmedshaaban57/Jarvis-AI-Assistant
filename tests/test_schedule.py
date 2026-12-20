import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import schedule  # noqa: E402

# a Wednesday
WED_0900 = dt.datetime(2026, 11, 25, 9, 0)
WED_0700 = dt.datetime(2026, 11, 25, 7, 0)


class TaskBuildTest(unittest.TestCase):
    def test_new_task_cleans_time_and_caps_fields(self):
        t = schedule.new_task("Study plan", "give me a plan", "daily", "7:5")
        self.assertEqual(t["time"], "07:05")
        self.assertEqual(t["kind"], "daily")
        self.assertTrue(t["enabled"])
        self.assertEqual(t["last_run"], "")

    def test_bad_time_defaults(self):
        self.assertEqual(schedule.new_task("x", "p", "daily", "nonsense")["time"], "08:00")


class DueTest(unittest.TestCase):
    def daily(self, time="08:00", **kw):
        return schedule.new_task("Plan", "give me a study plan", "daily", time, **kw)

    def test_daily_not_due_before_its_time(self):
        self.assertFalse(schedule.is_due(self.daily("08:00"), WED_0700))

    def test_daily_due_after_its_time_once_per_day(self):
        t = self.daily("08:00")
        self.assertTrue(schedule.is_due(t, WED_0900))
        schedule.mark_ran(t, WED_0900)
        self.assertFalse(schedule.is_due(t, WED_0900))          # already ran today
        self.assertEqual(t["last_run"], "2026-11-25")

    def test_weekly_only_on_listed_days(self):
        wed = schedule.new_task("FIBA", "review the rules", "weekly", "08:00", days=[2])   # Wed
        thu = schedule.new_task("FIBA", "review the rules", "weekly", "08:00", days=[3])   # Thu
        self.assertTrue(schedule.is_due(wed, WED_0900))
        self.assertFalse(schedule.is_due(thu, WED_0900))

    def test_once_fires_on_or_after_its_date_then_never(self):
        t = schedule.new_task("Exam check", "countdown", "once", "08:00", date="2026-11-25")
        self.assertFalse(schedule.is_due(t, WED_0700))          # before the time
        self.assertTrue(schedule.is_due(t, WED_0900))
        self.assertTrue(schedule.is_due(t, dt.datetime(2026, 11, 26, 7, 0)))   # missed: catches up next day, any clock time
        schedule.mark_ran(t, WED_0900)
        self.assertFalse(t["enabled"])                          # a one-off is spent
        self.assertFalse(schedule.is_due(t, dt.datetime(2026, 11, 26, 9, 0)))

    def test_disabled_or_empty_never_due(self):
        t = self.daily("08:00")
        t["enabled"] = False
        self.assertFalse(schedule.is_due(t, WED_0900))
        self.assertFalse(schedule.is_due(schedule.new_task("x", "", "daily", "08:00"), WED_0900))

    def test_due_filters_a_list(self):
        a = self.daily("07:00")
        b = self.daily("23:00")
        self.assertEqual([t["id"] for t in schedule.due([a, b], WED_0900)], [a["id"]])


class NextRunTest(unittest.TestCase):
    def test_daily_next_is_today_or_tomorrow(self):
        t = schedule.new_task("Plan", "p", "daily", "08:00")
        self.assertEqual(schedule.next_run(t, WED_0700), dt.datetime(2026, 11, 25, 8, 0))   # later today
        self.assertEqual(schedule.next_run(t, WED_0900), dt.datetime(2026, 11, 26, 8, 0))   # tomorrow

    def test_weekly_next_lands_on_a_listed_day(self):
        t = schedule.new_task("FIBA", "p", "weekly", "08:00", days=[6])      # Sunday
        nxt = schedule.next_run(t, WED_0900)
        self.assertEqual(nxt.weekday(), 6)

    def test_once_in_the_past_has_no_next(self):
        t = schedule.new_task("x", "p", "once", "08:00", date="2020-01-01")
        self.assertIsNone(schedule.next_run(t, WED_0900))

    def test_describe(self):
        self.assertEqual(schedule.describe(schedule.new_task("x", "p", "daily", "07:30")), "Daily at 07:30")
        self.assertIn("Sun", schedule.describe(schedule.new_task("x", "p", "weekly", "20:00", days=[6])))


class SchedulerTickFailureTest(unittest.TestCase):
    def test_failed_run_does_not_consume_a_one_off(self):
        import server
        t = schedule.new_task("x", "p", "once", "09:00", date="2026-12-06")
        saved = []
        orig = (server.load_schedule, server.save_schedule, server.run_scheduled_task)

        def boom(*a, **k):
            return False  # run_scheduled_task reports a failed model request
        server.load_schedule = lambda: [t]
        server.save_schedule = lambda ts: saved.append([dict(item) for item in ts])
        server.run_scheduled_task = boom
        try:
            ran = server.scheduler_tick(now=dt.datetime(2026, 12, 6, 9, 0))
        finally:
            server.load_schedule, server.save_schedule, server.run_scheduled_task = orig
        self.assertEqual(ran, 0)
        self.assertTrue(t["enabled"])
        self.assertEqual(t["last_run"], "")
        self.assertEqual(saved, [[dict(t, fails=1)]])  # persist retry count, leave task due
        self.assertTrue(schedule.due(saved[0], dt.datetime(2026, 12, 6, 9, 1)))


if __name__ == "__main__":
    unittest.main()
