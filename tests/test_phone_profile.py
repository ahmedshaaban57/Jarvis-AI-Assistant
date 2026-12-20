from pathlib import Path
from unittest import TestCase, mock

import server


class PhoneProfileTests(TestCase):
    def test_helper_uses_windows_private_profile(self):
        root = Path(__file__).resolve().parents[1]
        lines = (root / "allow-phone.bat").read_text().splitlines()
        rules = [line for line in lines if line.lower().startswith("netsh advfirewall firewall add rule ")]
        self.assertEqual(len(rules), 1)
        self.assertIn("localport=8765", rules[0])
        self.assertEqual([x for x in rules[0].split() if x.startswith("profile=")], ["profile=private"])
        self.assertTrue(any(line.startswith('netsh advfirewall firewall delete rule name="Jarvis phone access"')
                            for line in lines))

    def test_off_by_default_and_passphrase_required(self):
        self.assertFalse(server.DEFAULTS["remote"])
        self.assertFalse(server.DEFAULTS["remote_pass_hash"])
        handler = mock.Mock()
        handler._is_local.return_value = True
        with mock.patch.object(server, "save_config") as save:
            server.Handler.api_remote(handler, {"action": "enable", "pass": ""})
        save.assert_not_called()
        self.assertIn("passphrase", handler._json.call_args.args[0]["error"])
