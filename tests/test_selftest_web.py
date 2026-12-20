import unittest
from unittest import mock

import selftest


class WebSelftest(unittest.TestCase):
    def test_records_sources_from_the_matching_search_call(self):
        rec = selftest.Recorder()
        rec.emit({"t": "tool", "v": {"id": "r1", "name": "research"}})
        rec.emit({"t": "tool", "v": {"id": "f1", "name": "read_file"}})
        rec.emit({"t": "tool_done", "v": {"id": "f1", "links": [{"url": "https://example.org/unrelated"}]}})
        rec.emit({"t": "tool_done", "v": {"id": "r1", "links": [{"url": "https://example.org/source/"}]}})
        self.assertEqual(rec.web_sources, {"https://example.org/source"})

    def test_accepts_both_tools_and_requires_a_returned_citation(self):
        for tool in ("web_search", "research"):
            with self.subTest(tool=tool), mock.patch.object(selftest, "really_offline", return_value=False):
                result = {"tools": [tool], "web_sources": ["https://example.org/source"],
                          "answer": "Version 1.2. [Source](https://example.org/source/)"}
                with mock.patch.object(selftest, "ask", return_value=result):
                    self.assertTrue(all(ok for ok, _ in selftest.t_web({})[1]))
                    result["answer"] = "Version 1.2. https://example.org/unrelated"
                    self.assertEqual([ok for ok, _ in selftest.t_web({})[1]], [True, True, False, True])


if __name__ == "__main__":
    unittest.main()
