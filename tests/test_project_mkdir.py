import os
import tempfile
import unittest
from types import SimpleNamespace

from core import agent


class ProjectMkdirTest(unittest.TestCase):
    def test_start_already_created_working_folder(self):
        with tempfile.TemporaryDirectory() as root:
            ctx = SimpleNamespace(folder="", approve=lambda payload: True)
            ctx.cwd = lambda: ctx.folder or root
            ctx.project_folder = lambda: ctx.folder
            ctx.set_project = lambda folder: setattr(ctx, "folder", folder)
            agent.project_tool(ctx, dict(action="start", folder="demo", goal="Test",
                                         steps=["Set up", "Check"]), "start")
            self.assertTrue(os.path.isfile(os.path.join(root, "demo", "PROJECT.md")))
            for cmd in ("New-Item -ItemType Directory -Force -Path demo", 'mkdir "demo"'):
                result = agent._run_tool(ctx, "run_command", {"command": cmd}, "mkdir")
                self.assertIn("Not run", result["text"])
            self.assertFalse(os.path.exists(os.path.join(root, "demo", "demo")))

    def test_other_commands_and_existing_projects_unaffected(self):
        ctx = SimpleNamespace(cwd=lambda: "demo", _just_started_project="demo")
        for cmd in ("mkdir src", "mkdir demo; pwd", "mkdir demo/src", "mkdir ./demo"):
            self.assertFalse(agent._repeats_project_mkdir(ctx, cmd))
        ctx._just_started_project = ""
        self.assertFalse(agent._repeats_project_mkdir(ctx, "mkdir demo"))
