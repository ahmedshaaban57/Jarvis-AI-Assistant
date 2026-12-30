"""/onenote reads notebooks through the OneNote desktop app, read-only (OneNote used to be export only)."""
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("onenote_plugin", os.path.join(HERE, "plugins", "onenote.py"))
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

NS = 'xmlns:one="http://schemas.microsoft.com/office/onenote/2013/onenote"'
HIER = f"""<?xml version="1.0"?>
<one:Notebooks {NS}>
 <one:Notebook name="Uni" nickname="Uni" ID="{{N1}}">
  <one:Section name="CTI" ID="{{S1}}">
   <one:Page ID="{{11111111-2222-3333-4444-555555555555}}{{1}}{{B0}}" name="Lecture 3 - Threat intel" lastModifiedTime="2026-12-01T10:00:00Z"/>
   <one:Page ID="{{11111111-2222-3333-4444-666666666666}}{{1}}{{B0}}" name="Lecture 4" isInRecycleBin="true"/>
  </one:Section>
  <one:SectionGroup name="Year 2" ID="{{G1}}">
   <one:Section name="Networks" ID="{{S2}}">
    <one:Page ID="{{11111111-2222-3333-4444-777777777777}}{{1}}{{B0}}" name="OSI model"/>
   </one:Section>
  </one:SectionGroup>
  <one:SectionGroup name="OneNote_RecycleBin" isRecycleBin="true"><one:Section name="Deleted Pages"/></one:SectionGroup>
  <one:Section name="Empty one" ID="{{S3}}"/>
 </one:Notebook>
</one:Notebooks>"""
PAGE = f"""<one:Page {NS} name="OSI model">
 <one:Title><one:OE><one:T><![CDATA[OSI model]]></one:T></one:OE></one:Title>
 <one:Outline><one:OEChildren>
  <one:OE><one:T><![CDATA[Seven <span style='font-weight:bold'>layers</span>]]></one:T>
   <one:OEChildren><one:OE><one:T><![CDATA[Layer 3 is Network &amp; routing]]></one:T></one:OE></one:OEChildren>
  </one:OE>
  <one:OE><one:Table><one:Row>
   <one:Cell><one:OEChildren><one:OE><one:T><![CDATA[Layer]]></one:T></one:OE></one:OEChildren></one:Cell>
   <one:Cell><one:OEChildren><one:OE><one:T><![CDATA[Name]]></one:T></one:OE></one:OEChildren></one:Cell>
  </one:Row></one:Table></one:OE>
 </one:OEChildren></one:Outline>
</one:Page>"""


class Ctx:
    def __init__(self, workspace, hier=HIER, page=PAGE, code=0):
        self.workspace, self.hier, self.page, self.code, self.commands = workspace, hier, page, code, []

    def run(self, command, timeout=120):
        self.commands.append(command)
        return self.code, (self.hier if "GetHierarchy" in command else self.page)


@unittest.skipUnless(os.name == "nt", "OneNote is Windows only")
class OneNotePlugin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_hierarchy_skips_the_recycle_bin(self):
        pages = P.parse_hierarchy(HIER)
        titles = [p["title"] for p in pages if p["title"]]
        self.assertEqual(titles, ["Lecture 3 - Threat intel", "OSI model"])
        self.assertIn("Year 2 / Networks", {p["section"] for p in pages})
        self.assertIn("Empty one", {p["section"] for p in pages})
        self.assertNotIn("Deleted Pages", {p["section"] for p in pages})

    def test_page_text_keeps_bullets_and_tables_once(self):
        text = P.page_text(PAGE)
        self.assertEqual(text, "OSI model\nSeven layers\n- Layer 3 is Network & routing\nLayer | Name")

    def test_overview_counts_pages(self):
        out = P.run("", Ctx(self.tmp.name))["show"]
        self.assertIn("1 notebook", out)
        self.assertIn("- CTI: 1 page", out)
        self.assertIn("- Empty one: 0 pages", out)

    def test_find_and_read(self):
        ctx = Ctx(self.tmp.name)
        self.assertIn("Lecture 3 - Threat intel", P.run("find lecture", ctx)["show"])
        self.assertIn("No page", P.run("find quantum", ctx)["show"])
        out = P.run("read osi model", ctx)["show"]
        self.assertIn("**OSI model** (Uni > Year 2 / Networks)", out)
        self.assertIn("Layer | Name", out)
        self.assertIn("GetPageContent('{11111111-2222-3333-4444-777777777777}{1}{B0}'", ctx.commands[-1])

    def test_save_writes_only_into_the_workspace(self):
        ctx = Ctx(self.tmp.name)
        out = P.run("save networks", ctx)["show"]
        path = os.path.join(self.tmp.name, "OneNote", "Uni - Year 2 - Networks.md")
        self.assertIn("Saved 1 page", out)
        with open(path, encoding="utf-8") as f:
            self.assertIn("## OSI model", f.read())

    def test_never_calls_a_writing_api(self):
        ctx = Ctx(self.tmp.name)
        for arg in ("", "find osi", "read OSI model", "save CTI"):
            P.run(arg, ctx)
        joined = " ".join(ctx.commands)
        for word in ("UpdatePageContent", "UpdateHierarchy", "DeleteHierarchy", "CreateNewPage", "Publish"):
            self.assertNotIn(word, joined)

    def test_a_strange_page_id_is_never_put_in_a_command(self):
        bad = HIER.replace("{11111111-2222-3333-4444-777777777777}{1}{B0}", "x'; Remove-Item C:\\ -Recurse; '")
        ctx = Ctx(self.tmp.name, hier=bad)
        self.assertIn("didn't give me", P.run("read OSI model", ctx)["show"])
        self.assertFalse(any("Remove-Item" in c for c in ctx.commands))

    def test_no_app_and_no_notebooks_say_so(self):
        self.assertEqual(P.run("", Ctx(self.tmp.name, code=1, hier="error"))["show"], P.NO_APP)
        empty = f"<one:Notebooks {NS}/>"
        self.assertEqual(P.run("", Ctx(self.tmp.name, hier=empty))["show"], P.NOT_OPEN)

    def test_not_windows(self):
        with mock.patch.object(P.os, "name", "posix"):
            self.assertIn("Windows only", P.run("", Ctx(self.tmp.name))["show"])


if __name__ == "__main__":
    unittest.main()
