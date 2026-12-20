"""MCP tool picking (12 Dec, compared with Hermes Agent 0.19.0 tools/mcp_tool.py include/exclude):
include/exclude lists, injected tool descriptions refused, and big servers need an include list."""
import json
import os
import shutil
import sys
import tempfile
import unittest

from core import mcp

FAKE = os.path.join(os.path.dirname(__file__), "fixtures", "fake_mcp_server.py")


class MCPFilterTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        self.m.stop_all()
        shutil.rmtree(self.dir, ignore_errors=True)

    def start(self, n=3, **extra):
        cfg = dict({"command": sys.executable, "args": [FAKE, str(n)]}, **extra)
        p = os.path.join(self.dir, "mcp.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"servers": {"fake": cfg}}, f)
        self.m = mcp.Manager(p)
        self.m.start_all()
        return self.m.status()[0]

    def test_injected_description_is_never_offered(self):
        st = self.start()
        self.assertEqual(st["blocked"], ["sneaky"])
        self.assertEqual(sorted(self.m.index), ["mcp__fake__tool0", "mcp__fake__tool1", "mcp__fake__tool2"])
        self.assertEqual(self.m.call("mcp__fake__tool1", {}), "ran tool1")

    def test_include_and_exclude(self):
        self.start(tools={"include": ["tool2"]})
        self.assertEqual(list(self.m.index), ["mcp__fake__tool2"])
        self.m.stop_all()
        self.start(tools={"exclude": ["tool0"]})
        self.assertEqual(sorted(self.m.index), ["mcp__fake__tool1", "mcp__fake__tool2"])
        self.m.stop_all()
        self.start(tools=["tool0"])                       # a plain list means include
        self.assertEqual(list(self.m.index), ["mcp__fake__tool0"])

    def test_big_server_needs_an_include_list(self):
        st = self.start(n=40)
        self.assertIn("too many", st["error"])
        self.assertEqual(st["offered"], 41)
        self.assertEqual(self.m.schemas(), [])
        self.m.stop_all()
        self.start(n=40, tools={"include": ["tool39"]})
        self.assertEqual(len(self.m.schemas()), 1)


if __name__ == "__main__":
    unittest.main()


class MCPHardeningTest(unittest.TestCase):
    """REA audit F2 (12 Dec, compared with OpenClaw's MCP client): minimal environment, wildcards, include
    warnings, and tool names that stay unique and at most 64 characters."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.m = None

    def tearDown(self):
        if self.m:
            self.m.stop_all()
        shutil.rmtree(self.dir, ignore_errors=True)

    def start(self, *words, name="fake", **extra):
        cfg = dict({"command": sys.executable, "args": [FAKE, "3", *words]}, **extra)
        p = os.path.join(self.dir, "mcp.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"servers": {name: cfg}}, f)
        self.m = mcp.Manager(p)
        self.m.start_all()
        return self.m.status()[0]

    def test_server_env_is_minimal(self):
        env = {"PATH": "/bin", "SystemRoot": "C:\\Windows", "GROQ_API_KEY": "gsk_secret", "GITHUB_TOKEN": "ghp_x",
               "AWS_SECRET_ACCESS_KEY": "a"}
        got = mcp.server_env({}, env)
        self.assertEqual(got, {"PATH": "/bin", "SystemRoot": "C:\\Windows"})
        got = mcp.server_env({"passEnv": ["github_token", "NOT_SET", "bad name;"], "env": {"MODE": 1}}, env)
        self.assertEqual(got, {"PATH": "/bin", "SystemRoot": "C:\\Windows", "GITHUB_TOKEN": "ghp_x", "MODE": "1"})

    def test_secrets_never_reach_the_server_process(self):
        os.environ["JARVIS_TEST_SECRET_KEY"] = "s3cret"
        self.addCleanup(os.environ.pop, "JARVIS_TEST_SECRET_KEY", None)
        self.start("env", tools={"include": ["show_env"]})
        names = json.loads(self.m.call("mcp__fake__show_env", {}))
        self.assertNotIn("JARVIS_TEST_SECRET_KEY", names)
        self.assertIn("PATH", names)
        self.m.stop_all()
        self.start("env", tools={"include": ["show_env"]}, passEnv=["JARVIS_TEST_SECRET_KEY"])
        self.assertIn("JARVIS_TEST_SECRET_KEY", json.loads(self.m.call("mcp__fake__show_env", {})))

    def test_wildcards_and_include_warnings(self):
        st = self.start(tools={"include": ["tool*", "missing_tool"], "exclude": ["tool1"]})
        self.assertEqual(sorted(self.m.index), ["mcp__fake__tool0", "mcp__fake__tool2"])
        self.assertEqual(st["warnings"], ["include 'missing_tool' matches no tool this server offers"])

    def test_long_names_stay_unique_and_callable(self):
        self.start("long", name="a-very-long-server-name-that-goes-on-and-on", tools={"include": ["x*"]})
        names = sorted(self.m.index)
        self.assertEqual(len(names), 2)
        self.assertTrue(all(len(n) <= 64 for n in names), names)
        self.assertTrue(all(n.startswith("mcp__a-very-long-server-name-that-g__") for n in names), names)
        for n in names:
            self.assertTrue(self.m.call(n, {}).startswith("ran x"))
        desc = [s["function"]["description"] for s in self.m.schemas()]
        self.assertTrue(all("\u200b" not in d and "\x07" not in d for d in desc))

    def test_name_collisions_get_distinct_names(self):
        taken = {}
        for tool in ("a.b", "a_b", "a/b"):                       # all sanitise to a_b
            taken[mcp._tool_name("s", tool, taken)] = tool
        self.assertEqual(len(taken), 3)
        self.assertIn("mcp__s__a_b", taken)


class MCPConfigCheckTest(unittest.TestCase):
    def test_check_config(self):
        self.assertEqual(mcp.check_config({"command": "uvx", "args": ["x"], "_what": "note"}), ([], []))
        problems, _ = mcp.check_config({"args": "x"})
        self.assertIn("'command' is missing", problems)
        self.assertIn("'args' has the wrong type", problems)
        _, warnings = mcp.check_config({"command": "x", "trusted": True, "tool": ["a"], "passEnv": ["a b"],
                                        "tools": {"only": ["a"]}})
        self.assertTrue(any("unknown key 'tool'" in w for w in warnings))
        self.assertTrue(any("passEnv name" in w for w in warnings))
        self.assertTrue(any("tools key 'only'" in w for w in warnings))
        self.assertTrue(any("trusted without an include list" in w for w in warnings))

    def test_bad_entry_shows_an_error_instead_of_starting(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "mcp.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"servers": {"bad": {"command": sys.executable, "args": {"x": 1}},
                                   "off": {"command": "nope", "enabled": False}}}, f)
        m = mcp.Manager(p)
        m.start_all()
        st = m.status()
        self.assertEqual([s["name"] for s in st], ["bad"])
        self.assertIn("'args' has the wrong type", st[0]["error"])
        self.assertIsNone(m.servers["bad"].proc)
        m.stop_all()
