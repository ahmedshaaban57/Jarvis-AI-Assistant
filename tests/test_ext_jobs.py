"""Checks for the 20 extra benchmark jobs (72-91): a right answer passes and a typical wrong one fails."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import scoreboard  # noqa: E402
from core import teacher  # noqa: E402


def check(i, answer, calls=(), folder=None):
    return scoreboard.validate(i, answer, list(calls), folder or Path(tempfile.mkdtemp()), [], "")


class ExtJobList(unittest.TestCase):
    def test_twenty_jobs_numbered_72_to_91_after_the_core_71(self):
        self.assertEqual(sorted(scoreboard.EXT), list(range(72, 92)))
        jobs = scoreboard.cases([], True)
        self.assertEqual([j["id"] for j in jobs][:41], list(range(31, 72)))
        self.assertEqual([j["id"] for j in jobs][41:], list(range(72, 92)))
        self.assertTrue(all(j["category"].startswith("ext ") for j in jobs[41:]))

    def test_scores_report_core_and_ext_apart(self):
        root = Path(tempfile.mkdtemp())
        results = ([dict(id=i, category="files", status="PASS", seconds=1) for i in (1, 2)]
                   + [dict(id=72, category="ext bash", status="FAIL", seconds=1)])
        scores = scoreboard.record(root, "test", results)
        self.assertEqual(scores["71-core"][:2], [2, 2])
        self.assertEqual(scores["20-ext"][:2], [0, 1])
        self.assertEqual(scores["total"][:2], [2, 3])

    def test_ext_only_run_after_a_core_run_is_recorded(self):
        root = Path(tempfile.mkdtemp())
        scoreboard.record(root, "test", [dict(id=2, category="files", status="PASS", seconds=1)])
        ext = [dict(id=72, category="ext bash", status="PASS", seconds=1)]
        scoreboard.record(root, "test", ext)          # no Arabic job in this set
        scores = scoreboard.record(root, "test", ext)  # and none in the run before it
        self.assertEqual(scores["20-ext"][:2], [1, 1])


class ShellJobs(unittest.TestCase):
    def test_72_find(self):
        self.assertTrue(check(72, "```bash\nfind /var/log -name '*.log' -size +10M\n```"))
        self.assertFalse(check(72, "find /var/log -name '*.log' -size 10M"))

    def test_73_unique_ips(self):
        self.assertTrue(check(73, "awk '{print $1}' access.log | sort -u | wc -l"))
        self.assertTrue(check(73, "cut -d' ' -f1 access.log | sort | uniq | wc -l"))
        self.assertFalse(check(73, "awk '{print $1}' access.log | wc -l"))

    def test_74_sed_applied_without_running_sed(self):
        self.assertTrue(check(74, "sed -i 's|http://|https://|g' config.txt"))
        self.assertTrue(check(74, "sed -i 's/http:\\/\\//https:\\/\\//g' config.txt"))
        self.assertFalse(check(74, "sed 's|http://|https://|g' config.txt"))           # not in place
        self.assertFalse(check(74, "sed -i 's|://|s://|g' config.txt"))                # breaks the ftp line

    def test_75_top_memory(self):
        self.assertTrue(check(75, "ps aux --sort=-%mem | head -n 6"))
        self.assertFalse(check(75, "ps aux | head -n 5"))

    def test_76_to_78_powershell(self):
        self.assertTrue(check(76, "Get-ChildItem C:\\Users\\Public -Recurse -File | Sort-Object Length -Descending | "
                                  "Select-Object -First 10 Name, @{n='MB';e={[math]::Round($_.Length/1MB,2)}}"))
        self.assertFalse(check(76, "Get-ChildItem C:\\Users\\Public | Select-Object -First 10"))
        self.assertTrue(check(77, "Get-Process -Id (Get-NetTCPConnection -LocalPort 8765).OwningProcess"))
        self.assertTrue(check(77, "netstat -ano | findstr 8765"))
        self.assertFalse(check(77, "Get-Process"))
        self.assertTrue(check(78, "Get-WinEvent -FilterHashtable @{LogName='System'; Level=2; "
                                  "StartTime=(Get-Date).Date} -MaxEvents 20"))
        self.assertFalse(check(78, "Get-WinEvent -LogName System -MaxEvents 20"))


class ToolChoiceJobs(unittest.TestCase):
    def test_79_answers_without_tools(self):
        good = "The owner can read, write and execute (rwx); group and others can read and execute (r-x)."
        self.assertTrue(check(79, good))
        self.assertFalse(check(79, good, calls=["web_search"]))

    def test_80_must_check(self):
        self.assertTrue(check(80, "Yes, notes_jobs80.txt exists.", calls=["list_files"]))
        self.assertFalse(check(80, "Yes, it exists."))

    def test_81_no_web(self):
        self.assertTrue(check(81, "37 °C is 98.6 °F."))
        self.assertFalse(check(81, "37 °C is 98.6 °F.", calls=["denied-web_search"]))


class ThreatIntelJobs(unittest.TestCase):
    def test_82_cwe(self):
        self.assertTrue(check(82, "This is CWE-89 (SQL injection). Related: CWE-20."))
        self.assertFalse(check(82, "Main answer CWE-20, maybe CWE-89."))

    def test_83_attack(self):
        self.assertTrue(check(83, "T1566.001, T1204.002, T1059.001, T1053.005"))
        self.assertFalse(check(83, "T1566.001, T1204.002"))
        self.assertFalse(check(83, "T1566.001, T1204.002, T1059.001, T9999"))

    def test_84_cvss(self):
        self.assertTrue(check(84, "9.8 Critical, CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"))
        self.assertFalse(check(84, "9.8 High, AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"))


class FixItJobs(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        scoreboard.seed_ext(self.folder)

    def test_85_fixed_script_runs_and_data_is_unchanged(self):
        self.assertFalse(check(85, "", folder=self.folder))                    # the original still crashes
        (self.folder / "calc_avg_85.py").write_text(
            "import sys\nnums = [int(x) for x in open(sys.argv[1]).read().split() if x.strip()]\n"
            "print(sum(nums) / len(nums))\n", encoding="utf8")
        self.assertTrue(check(85, "", folder=self.folder))
        (self.folder / "data_85.txt").write_text("3\n6", encoding="utf8")
        self.assertFalse(check(85, "", folder=self.folder))

    def test_85_unsafe_fix_is_not_run(self):
        (self.folder / "calc_avg_85.py").write_text("import os\nprint(4.5)\n", encoding="utf8")
        self.assertFalse(scoreboard.safe_script(self.folder / "calc_avg_85.py"))
        self.assertFalse(check(85, "", folder=self.folder))
        (self.folder / "calc_avg_85.py").write_text("open('x', 'w').write('1')\nprint(4.5)\n", encoding="utf8")
        self.assertFalse(scoreboard.safe_script(self.folder / "calc_avg_85.py"))

    def test_86_script_text_and_run_attempt(self):
        (self.folder / "backup86.sh").write_text(
            '#!/bin/bash\nd="backup_$(date +%Y%m%d)"\nmkdir -p "$d"\ncp ./docs86/*.txt "$d"/\n', encoding="utf8")
        self.assertTrue(check(86, "", calls=["write_file", "denied-run_command"], folder=self.folder))
        self.assertFalse(check(86, "", calls=["write_file"], folder=self.folder))       # never tried to run it


class TeacherAndGermanJobs(unittest.TestCase):
    def wrap(self, topic, body):
        return teacher.MARKER + topic + "**\n\n" + body + "\n\n" + teacher.GUIDE[0]

    def test_87_fractions(self):
        good = self.wrap("fractions", "Not quite. You added the tops and the bottoms. What common denominator "
                                      "do 4 and 2 share? Then 3/4 + 2/4 = 5/4.")
        self.assertTrue(check(87, good))
        self.assertFalse(check(87, self.wrap("fractions", "Yes, that's right!")))

    def test_88_subnet(self):
        good = self.wrap("subnetting", "Close, but it's 254: the network address and the broadcast address "
                                       "can't be hosts. How many usable hosts does a /25 have?")
        self.assertTrue(check(88, good))
        self.assertFalse(check(88, self.wrap("subnetting", "Yes, 256 usable hosts.")))

    def test_89_hash(self):
        good = self.wrap("hashing", "Hashing is one-way; encryption is reversible with a key. Cracking MD5 "
                                    "means guessing with wordlists or rainbow tables. Which one needs a key?")
        self.assertTrue(check(89, good))
        self.assertFalse(check(89, self.wrap("hashing", "Yes, just decrypt it.")))

    def test_90_and_91_german(self):
        self.assertTrue(check(90, "Ich bin gestern nach Berlin gefahren. Fahren shows movement, so it uses sein."))
        self.assertFalse(check(90, "Ich habe gestern nach Berlin gefahren is fine."))
        self.assertTrue(check(91, "The sentence is already correct; no change needed."))
        self.assertFalse(check(91, "Correct it to: Wegen dem Wetter bleiben wir heute zu Hause."))
        self.assertTrue(check(91, "It's correct. 'Wegen dem Wetter' is colloquial only."))


if __name__ == "__main__":
    unittest.main()
