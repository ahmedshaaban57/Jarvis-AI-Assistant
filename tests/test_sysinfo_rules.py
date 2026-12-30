"""/sysinfo decides "fine" or "needs attention" by fixed rules, not by the model (29 Dec)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from plugins import sysinfo  # noqa: E402

HEALTHY = """Windows: Microsoft Windows 11 Home, version 25H2, build 26300
CPU: Some CPU, load 8%
Memory: 4.2 GB free of 15.7 GB
Drive C: 359 GB free of 924 GB
Disk NVMe drive: Healthy
Battery: 100% (plugged in)
GPU: NVIDIA GeForce RTX 5050 Laptop GPU, driver 621.24
GPU temperature: 43 C
GPU busy: 0%
GPU memory: 7.3 GB used of 8.0 GB (92% full)"""


class Ctx:
    def __init__(self, out):
        self.out = out

    def run(self, script, timeout=60):
        return 0, self.out


class SysinfoRules(unittest.TestCase):
    def test_healthy_laptop_is_fine_and_shows_the_real_numbers(self):
        shown = sysinfo.run("", Ctx(HEALTHY))["show"]
        self.assertIn("Everything looks fine", shown)
        self.assertIn("GPU memory: 7.3 GB used of 8.0 GB (92% full)", shown)   # the readings, unchanged
        self.assertIn("expected", shown)                                       # a full card is normal

    def test_each_problem_is_named(self):
        bad = (HEALTHY.replace("Memory: 4.2 GB free", "Memory: 0.9 GB free")
               .replace("Drive C: 359 GB free", "Drive C: 6 GB free")
               .replace("Disk NVMe drive: Healthy", "Disk NVMe drive: Warning")
               .replace("GPU temperature: 43 C", "GPU temperature: 91 C")
               .replace("Battery: 100% (plugged in)", "Battery: 9% (on battery)"))
        found = " ".join(sysinfo.problems(bad))
        for words in ("Memory is low", "Drive C is nearly full", "\"Warning\"", "hot (91 C)", "Battery is at 9%"):
            self.assertIn(words, found)
        self.assertIn("Needs attention", sysinfo.run("", Ctx(bad))["show"])

    def test_limits(self):
        self.assertEqual(sysinfo.problems(HEALTHY.replace("43 C", "86 C")), [])
        self.assertTrue(sysinfo.problems(HEALTHY.replace("43 C", "87 C")))
        self.assertEqual(sysinfo.problems(HEALTHY.replace("100% (plugged in)", "15% (plugged in)")), [])
        self.assertTrue(sysinfo.problems(HEALTHY.replace("100% (plugged in)", "15% (on battery)")))
        self.assertEqual(sysinfo.problems(HEALTHY.replace("Memory: 4.2 GB free", "Memory: 1.6 GB free")), [])
        self.assertTrue(sysinfo.problems(HEALTHY.replace("Memory: 4.2 GB free", "Memory: 1.5 GB free")))

    def test_nothing_read_is_said_plainly(self):
        self.assertIn("couldn't read", sysinfo.run("", Ctx("  "))["show"])


if __name__ == "__main__":
    unittest.main()
