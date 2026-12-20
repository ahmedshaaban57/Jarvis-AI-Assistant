import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SidebarGuideTest(unittest.TestCase):
    def test_every_control_has_help_and_an_example(self):
        html = (ROOT / "ui/index.html").read_text(encoding="utf-8")
        guide = (ROOT / "SIDEBAR_GUIDE.md").read_text(encoding="utf-8")
        sidebar = html.split("<aside", 1)[1].split("</aside>", 1)[0]
        self.assertEqual(sidebar.count('class="blk nav-group"'), 5)
        topics = json.loads(html.split("const sidebarTopics = ", 1)[1].split(";\nfunction explainSidebar", 1)[0])
        for key in re.findall(r'<(?:button|input|textarea)\b[^>]*?\b(?:id|data-effect)="([^"]+)"', sidebar):
            self.assertIn(key, topics)
        for title, meaning, example in topics.values():
            self.assertIn(f"| {title} | {meaning} | {example} |", guide)
        self.assertIn("Connected accounts", guide)
        self.assertIn("MCP servers", guide)
