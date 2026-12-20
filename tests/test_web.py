"""Web research composition.  python -m pytest tests/test_web.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import web as W  # noqa: E402


class ResearchTest(unittest.TestCase):
    def setUp(self):
        self._search, self._fetch = W.search, W.fetch
        W.search = lambda q, n=6, searxng=None: [
            {"title": "A", "url": "https://a.test/1", "snippet": "snipA"},
            {"title": "B", "url": "https://b.test/2", "snippet": "snipB"},
            {"title": "C", "url": "https://c.test/3", "snippet": "snipC"},
            {"title": "D", "url": "https://d.test/4", "snippet": "snipD"},
        ]

        def fake_fetch(url, max_chars=4500):
            if "c.test" in url:
                raise ValueError("dead link")
            return {"title": url, "url": url, "text": "FULLTEXT " + url}
        W.fetch = fake_fetch

    def tearDown(self):
        W.search, W.fetch = self._search, self._fetch

    def test_reads_top_pages_and_counts(self):
        out = W.research("x", pages=3)
        self.assertEqual(out["read"], 2)                  # 3 attempted, 1 dead
        self.assertEqual(len(out["sources"]), 4)
        self.assertIn("text", out["sources"][0])
        self.assertGreater(out["bytes"], 0)

    def test_failed_page_keeps_its_snippet(self):
        out = W.research("x", pages=3)
        c = out["sources"][2]
        self.assertNotIn("text", c)
        self.assertEqual(c["snippet"], "snipC")

    def test_unread_pages_stay_snippet_only(self):
        out = W.research("x", pages=2)
        self.assertNotIn("text", out["sources"][3])
        self.assertEqual(out["read"], 2)

    def test_no_results_is_empty(self):
        W.search = lambda q, n=6, searxng=None: []
        out = W.research("x", pages=3)
        self.assertEqual(out, {"sources": [], "read": 0, "bytes": 0})

    def test_pages_zero_reads_nothing(self):
        out = W.research("x", pages=0)
        self.assertEqual(out["read"], 0)
        self.assertTrue(all("text" not in s for s in out["sources"]))


class RepoAndDownloadTest(unittest.TestCase):
    def test_normalize_repo_forms(self):
        for r in ("owner/name", "https://github.com/owner/name",
                  "https://github.com/owner/name.git", "git@github.com:owner/name.git",
                  "github.com/owner/name/"):
            self.assertEqual(W.normalize_repo(r), ("owner", "name"))

    def test_normalize_repo_rejects_junk(self):
        with self.assertRaises(ValueError):
            W.normalize_repo("not a repo at all!!")

    def test_human_sizes(self):
        self.assertEqual(W._human(0), "0 B")
        self.assertEqual(W._human(1536), "1.5 KB")
        self.assertEqual(W._human(5 * 1024 * 1024), "5.0 MB")

    def test_download_rejects_private_and_bad_scheme(self):
        with self.assertRaises(ValueError):
            W.download("ftp://example.com/x", "/tmp/x")
        with self.assertRaises(ValueError):
            W.download("http://localhost/x", "/tmp/x")      # private-host guard

    def test_get_repo_extracts_and_renames_top_folder(self):
        import io as _io
        import os
        import tempfile
        import zipfile
        # GitHub zips wrap everything in a single <name>-<branch>/ folder
        buf = _io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("name-main/README.md", "# hi\n")
            z.writestr("name-main/src/app.py", "print(1)\n")
        payload = buf.getvalue()

        W.repo_info = lambda o, n, timeout=15: {"default_branch": "main", "size_kb": 1,
                                                "private": False, "description": ""}

        def fake_download(url, dest, max_bytes=0, timeout=0):
            open(dest, "wb").write(payload)
            return {"path": dest, "bytes": len(payload)}
        W.download = fake_download

        d = tempfile.mkdtemp()
        got = W.get_repo("owner", "name", d)
        self.assertTrue(os.path.isdir(got["path"]))
        self.assertTrue(got["path"].endswith(os.sep + "name"))          # top folder renamed to repo name
        self.assertIn("README.md", got["files"])
        self.assertTrue(any(f.replace("\\", "/") == "src/app.py" for f in got["files"]))


if __name__ == "__main__":
    unittest.main()
