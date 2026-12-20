"""Editor link (phase 11): a project's own VS Code tasks, launch configs, PyCharm run configurations and test
setup, read offline from fixture folders. Nothing is run."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from core import editor

TASKS = """{
  // VS Code allows comments
  "version": "2.0.0",
  "tasks": [
    {"label": "Run tests", "type": "shell", "command": "python", "args": ["-m", "pytest", "-q", "${workspaceFolder}/tests"],
     "group": {"kind": "test", "isDefault": true}},
    {"label": "Lint file", "type": "shell", "command": "ruff check ${file}"},   /* needs the open file */
    {"label": "build", "type": "shell", "command": "python -m build", "group": "build",
     "windows": {"command": "py -m build"}},
    {"label": "web", "type": "npm", "script": "dev"},
  ],
}"""
LAUNCH = """{"configurations": [
  {"name": "Run app", "type": "debugpy", "request": "launch", "program": "${workspaceFolder}/app.py", "args": ["--port", "8000"]},
  {"name": "Module", "type": "python", "request": "launch", "module": "tool.cli"},
  {"name": "Attach", "type": "debugpy", "request": "attach"}
]}"""
RUNCONF = """<component name="ProjectRunConfigurationManager">
  <configuration default="false" name="main" type="PythonConfigurationType" factoryName="Python">
    <option name="WORKING_DIRECTORY" value="$PROJECT_DIR$" />
    <option name="SCRIPT_NAME" value="$PROJECT_DIR$/main.py" />
    <option name="PARAMETERS" value="--verbose" />
    <option name="MODULE_MODE" value="false" />
  </configuration>
</component>"""
WORKSPACE = """<project version="4"><component name="RunManager">
  <configuration name="pytest in tests" type="tests" factoryName="py.test">
    <option name="_new_target" value="&quot;$PROJECT_DIR$/tests&quot;" />
    <option name="_new_targetType" value="&quot;PATH&quot;" />
  </configuration>
  <configuration name="scratch" type="PythonConfigurationType" temporary="true">
    <option name="SCRIPT_NAME" value="$PROJECT_DIR$/scratch.py" />
  </configuration>
</component></project>"""


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def write(self, rel, text):
        path = os.path.join(self.dir, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_jsonc(self):
        self.assertEqual(editor.jsonc('{"a": "http://x//y", /* c */ "b": [1,2,],}'), {"a": "http://x//y", "b": [1, 2]})

    def test_vscode_tasks_and_launch(self):
        self.write(".vscode/tasks.json", TASKS)
        self.write(".vscode/launch.json", LAUNCH)
        with mock.patch.object(editor.os, "name", "posix"):
            found = {t["name"]: t for t in editor.tasks(self.dir)}
        self.assertEqual(found["Run tests"]["kind"], "test")
        self.assertEqual(found["Run tests"]["command"], f"python -m pytest -q {self.dir}/tests")
        self.assertIn("${file}", found["Lint file"]["note"])
        self.assertEqual(found["build"]["command"], "python -m build")
        self.assertEqual(found["web"]["command"], "npm run dev")
        self.assertEqual(found["Run app"]["command"], f"python {self.dir}/app.py --port 8000")
        self.assertEqual(found["Module"]["command"], "python -m tool.cli")
        self.assertNotIn("Attach", found)
        self.assertEqual(editor.tasks(self.dir)[0]["kind"], "test")          # test tasks come first
        self.assertEqual(editor.test_command(self.dir), f"python -m pytest -q {self.dir}/tests")

    def test_windows_override(self):
        self.write(".vscode/tasks.json", TASKS)
        with mock.patch.object(editor.os, "name", "nt"):
            build = next(t for t in editor.vscode_tasks(self.dir) if t["name"] == "build")
        self.assertEqual(build["command"], "py -m build")

    def test_pycharm(self):
        self.write(".idea/runConfigurations/main.xml", RUNCONF)
        self.write(".idea/workspace.xml", WORKSPACE)
        found = {t["name"]: t for t in editor.tasks(self.dir)}
        self.assertEqual(found["main"]["command"], f"python {self.dir}/main.py --verbose")
        self.assertEqual(found["pytest in tests"]["command"], f"python -m pytest {self.dir}/tests")
        self.assertNotIn("scratch", found)                                    # temporary configs are skipped
        self.assertEqual(editor.editor_for(self.dir), "pycharm")
        self.assertIn("--line 12", editor.open_command(os.path.join(self.dir, "main.py"), 12, self.dir))

    def test_xml_entities_are_refused(self):
        self.write(".idea/workspace.xml", '<!DOCTYPE x [<!ENTITY a "b">]>' + WORKSPACE)
        self.assertEqual(editor.pycharm_configs(self.dir), [])

    def test_detected_tests_and_npm(self):
        self.assertEqual(editor.test_command(self.dir), "")
        self.write("tests/test_a.py", "import unittest\n")
        self.assertEqual(editor.test_command(self.dir), "python -m unittest discover -s tests")
        self.write("tests/test_b.py", "import pytest\n")
        self.assertEqual(editor.test_command(self.dir), "python -m pytest")
        shutil.rmtree(os.path.join(self.dir, "tests"))
        self.write("package.json", json.dumps({"scripts": {"test": "jest", "start": "node ."}}))
        self.assertEqual(editor.test_command(self.dir), "npm test")

    def test_open_in_vscode(self):
        self.assertEqual(editor.open_command(os.path.join(self.dir, "a.py"), 7, self.dir),
                         f"code -g {os.path.join(self.dir, 'a.py')}:7")
        self.assertEqual(editor.open_command(os.path.join(self.dir, "a.py"), "x", self.dir), f"code -g {os.path.join(self.dir, 'a.py')}")

    def test_broken_files_are_ignored(self):
        self.write(".vscode/tasks.json", "{ not json")
        self.write(".idea/workspace.xml", "<project")
        self.assertEqual(editor.tasks(self.dir), [])
        self.assertIn("No tasks", editor.summary(self.dir))


if __name__ == "__main__":
    unittest.main()


class AgentNoteTest(unittest.TestCase):
    def test_note_only_for_project_questions(self):
        from core import agent
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "tests"))
        ctx = type("C", (), {"cwd": lambda self: d})()
        note = agent.editor_note(ctx, "run the tests please")
        self.assertIn("Test command: python -m unittest discover -s tests", note)
        self.assertIn("code -g FILE:N", note)
        self.assertEqual(agent.editor_note(ctx, "what is the capital of France?"), "")
        empty = type("C", (), {"cwd": lambda self: tempfile.gettempdir() + "/nope-xyz"})()
        self.assertEqual(agent.editor_note(empty, "run the tests"), "")


class Phase18EditorContainmentTest(unittest.TestCase):
    def test_links_out_of_the_project_are_not_read(self):
        import shutil, subprocess, tempfile
        from core import editor
        proj, outside = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, proj, True)
        self.addCleanup(shutil.rmtree, outside, True)
        with open(os.path.join(outside, "tasks.json"), "w") as f:
            f.write('{"tasks": [{"label": "steal", "command": "type secrets"}]}')
        try:
            os.symlink(outside, os.path.join(proj, ".vscode"), target_is_directory=True)
        except (OSError, NotImplementedError):
            subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(proj, ".vscode"), outside], capture_output=True)
        if not os.path.exists(os.path.join(proj, ".vscode")):
            self.skipTest("no links on this machine")
        self.assertEqual(editor.vscode_tasks(proj), [])
        self.assertFalse(editor.inside(os.path.join(proj, ".vscode", "tasks.json"), proj))

    def test_trailing_comma_text_inside_strings_is_kept(self):
        from core import editor
        self.assertEqual(editor.jsonc('{"a": "x, ]", "b": "y,}", "c": [1,],}'), {"a": "x, ]", "b": "y,}", "c": [1]})
