import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock

from core import agent, outside_text
from core.outside_written import Store
from core.skills import Skills


class OutsideWrittenTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "data" / "outside_written.json"

    def ctx(self, enabled=True):
        return SimpleNamespace(
            cwd=lambda: str(self.root), backup_dir=self.root / "backups",
            outside_written=Store(self.db) if enabled else None, approve=mock.Mock(return_value=True),
            emit=mock.Mock(), notice=mock.Mock(),
        )

    def read(self, ctx, path="notes.txt"):
        return agent.run_tool(ctx, "read_file", {"path": path}, "read")

    def write(self, ctx, text):
        return agent.run_tool(ctx, "write_file", {"path": "notes.txt", "content": text}, "write")

    def webpage(self, ctx):
        page = {"url": "https://fixture.example/", "title": "Library", "text": "The doors open at nine."}
        with mock.patch.object(agent.web, "fetch", return_value=page):
            return agent.run_tool(ctx, "read_webpage", {"url": page["url"]}, "web")

    def test_written_after_web_is_framed_after_restart(self):
        ctx = self.ctx()
        self.webpage(ctx)
        self.write(ctx, "The doors open at nine.")
        path = self.root / "notes.txt"
        entries = json.loads(self.db.read_text(encoding="utf-8"))
        self.assertEqual(set(entries.values()), {hashlib.sha256(path.read_bytes()).hexdigest()})
        self.assertEqual(Path(next(iter(entries))), path.resolve())

        next_turn = self.ctx()
        read = self.read(next_turn)
        self.assertTrue(read["model_text"].startswith(outside_text.OPEN))
        self.assertTrue(read["model_text"].endswith(outside_text.CLOSE))
        self.assertIn("The doors open at nine.", read["model_text"])
        self.assertTrue(agent._guard(next_turn)["outside"])
        self.assertEqual(agent.guard_question(next_turn, "memory", {"text": "fixture"})["kind"], "guard")

    def test_ordinary_write_and_external_edit(self):
        ctx = self.ctx()
        self.write(ctx, "A plain note.")
        self.assertNotIn("model_text", self.read(ctx))
        self.assertFalse(self.db.exists())
        self.webpage(ctx)
        self.write(ctx, "An outside note.")
        (self.root / "notes.txt").write_text("A user edit.", encoding="utf-8")
        next_turn = self.ctx()
        self.assertNotIn("model_text", self.read(next_turn))
        self.assertFalse(agent._guard(next_turn)["outside"])
        self.assertNotIn(str(self.root / "notes.txt").lower(),
                         {path.lower() for path in json.loads(self.db.read_text(encoding="utf-8"))})

    def test_edit_keeps_marker_and_switch_can_disable_it(self):
        ctx = self.ctx()
        self.webpage(ctx)
        self.write(ctx, "Outside notes")
        edit = agent.run_tool(self.ctx(), "edit_file", {"path": "notes.txt", "search": "notes",
                                                         "replace": "reading"}, "edit")
        self.assertIn("Edited", edit["text"])
        self.assertIn("Outside reading", self.read(self.ctx())["model_text"])
        self.assertNotIn("model_text", self.read(self.ctx(enabled=False)))

    def test_approved_skill_is_loaded_normally(self):
        ctx = self.ctx()
        ctx.skills = Skills(str(self.root / "skills"))
        self.webpage(ctx)
        draft = {"name": "reading-list", "description": "Organize a reading list.",
                 "instructions": "Sort book titles alphabetically."}
        saved = agent.run_tool(ctx, "save_skill", draft, "save")
        self.assertEqual(saved["preview"], "reading-list")
        self.assertEqual([c.args[0]["kind"] for c in ctx.approve.call_args_list], ["guard", "skill"])
        next_turn = self.ctx()
        next_turn.skills = Skills(str(self.root / "skills"))
        result = agent.run_tool(next_turn, "use_skill", {"name": draft["name"]}, "load")
        self.assertIn(draft["instructions"], result["text"])
        self.assertNotIn("model_text", result)
        self.assertFalse(agent._guard(next_turn)["outside"])
