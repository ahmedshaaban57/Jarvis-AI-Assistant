import unittest

import server
from core import agent, file_tools, request_routing


class RefactorCompatibilityTest(unittest.TestCase):
    def test_server_exports_the_existing_routing_functions(self):
        names = ("use_fast_model", "wants_central_learn", "classify_online", "pick_providers",
                 "auto_online_wanted", "_join_names")
        for name in names:
            with self.subTest(name=name):
                self.assertIs(getattr(server, name), getattr(request_routing, name))

    def test_agent_exports_the_existing_file_helpers(self):
        for name in ("_path", "_deny", "_clip", "_landed", "SENSITIVE", "MAX_TOOL_RESULT"):
            with self.subTest(name=name):
                self.assertIs(getattr(agent, name), getattr(file_tools, name))
