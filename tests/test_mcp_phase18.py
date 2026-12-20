import unittest



class Phase18ToolFilterTest(unittest.TestCase):
    def test_tool_filters_must_be_lists(self):
        from core import mcp
        for tools in [{"include": "read_file"}, {"exclude": 5}, {"include": ["", "x"]}, ["ok", 3]]:
            problems, _ = mcp.check_config({"command": "x", "tools": tools})
            self.assertTrue(problems, tools)
        self.assertEqual(mcp.check_config({"command": "x", "tools": {"include": ["read_*"]}})[0], [])
