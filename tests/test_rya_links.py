import json
import subprocess
from unittest import TestCase, mock

import server
from core import agent, llm, outside_text, rya


LINK = "https://bulletin.example/updates"
HELP = "usage: dir3 url-check [--json] url"


class RyaLinkTests(TestCase):
    def test_fake_dir3_reputation_results(self):
        for payload, wording in (
            ({"found": False}, rya.LINK_NO_THREAT),
            ({"verdict": "suspicious", "findings": [{"en": "Known phishing listing."}]}, "Known phishing listing."),
            ({"verdict": "clean", "complete": False}, "could not complete"),
            ({}, "no usable link verdict"),
        ):
            with self.subTest(payload=payload), mock.patch.object(rya, "find", return_value=(["dir3"], None)):
                runner = mock.Mock(side_effect=[
                    subprocess.CompletedProcess([], 0, HELP),
                    subprocess.CompletedProcess([], 0, json.dumps(payload)),
                ])
                result = rya.check_link(LINK, runner=runner)
                self.assertIn(wording, result["text"])
                self.assertTrue(result["text"].endswith(rya.LINK_SECOND_OPINION))
                self.assertEqual([call.args[0] for call in runner.call_args_list],
                                 [["dir3", "url-check", "--help"], ["dir3", "url-check", "--json", LINK]])

    def test_old_and_missing_commands(self):
        old = mock.Mock(return_value=subprocess.CompletedProcess([], 2, "", "invalid choice"))
        with mock.patch.object(rya, "find", return_value=(["dir3"], None)):
            self.assertIn(rya.LINK_UNAVAILABLE, rya.check_link(LINK, runner=old)["text"])
        old.assert_called_once()
        old.reset_mock()
        with mock.patch.object(rya, "find", return_value=(None, None)):
            self.assertIn("can’t check links yet", rya.check_link(LINK, runner=old)["text"])
        old.assert_not_called()

    def test_disabled_and_invalid_links_never_run_dir3(self):
        with mock.patch.object(rya, "find") as find:
            self.assertIn("without login details", rya.check_link("https://user@bulletin.example/")["text"])
            ctx = server.AgentContext(lambda event: None)
            ctx.rya_links = False
            answer, used = agent.run(ctx, [{"role": "user", "content": f"Is {LINK} safe?"}])
            self.assertIn(rya.LINK_DISABLED, answer)
            self.assertEqual(used, [])
            find.assert_not_called()

    def test_email_url_is_checked_without_opening_it(self):
        ctx = server.AgentContext(lambda event: None)
        ctx.rya_links = True
        ctx.account_schemas = lambda make: [make("gmail", "Read mail", {
            "action": {"type": "string"}, "id": {"type": "string"}})]
        ctx.account_tool = mock.Mock(return_value={"text": "Club bulletin: " + LINK, "preview": "read"})
        ctx.approve = mock.Mock()

        def scripted(_base, _model, messages, *, tools, **kwargs):
            self.assertEqual({t["function"]["name"] for t in tools}, {"gmail", "check_link"})
            if messages[-1]["role"] != "tool":
                yield "tool_calls", [{"name": "gmail", "arguments": {"action": "read", "id": "fixture"}}]
                return
            self.assertTrue(messages[-1]["content"].startswith(outside_text.OPEN))
            yield "tool_calls", [{"name": "check_link", "arguments": {"url": LINK}}]

        with mock.patch.object(llm, "chat_stream", side_effect=scripted), \
                mock.patch.object(agent.web, "fetch") as fetch, \
                mock.patch.object(rya, "check_link", return_value=rya.link_result(rya.LINK_NO_THREAT, "checked")) as check:
            answer, used = agent.run(ctx, [{"role": "user", "content": "Check the link in my email."}])
        self.assertIn(rya.LINK_NO_THREAT, answer)
        self.assertEqual([u.name for u in used], ["gmail", "check_link"])
        self.assertTrue(agent._guard(ctx)["outside"])
        ctx.approve.assert_not_called()
        fetch.assert_not_called()
        check.assert_called_once_with(LINK, ctx.rya_folder)

    def test_bilingual_intent(self):
        self.assertTrue(agent.link_check_intent("هل الرابط آمن؟"))
        self.assertTrue(agent.link_check_intent("Is this link suspicious?"))
        self.assertFalse(agent.link_check_intent("Open the course page."))
