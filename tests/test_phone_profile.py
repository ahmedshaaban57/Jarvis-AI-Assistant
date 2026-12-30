from pathlib import Path
from unittest import TestCase, mock

import server


class PhoneProfileTests(TestCase):
    def test_helper_allows_only_tailscale_on_the_jarvis_port(self):
        root = Path(__file__).resolve().parents[1]
        lines = (root / "allow-phone.bat").read_text().splitlines()
        rules = [line for line in lines if line.lower().startswith("netsh advfirewall firewall add rule ")]
        self.assertEqual(len(rules), 1)
        self.assertIn(f"localport={server.DEFAULT_PORT}", rules[0])
        # Only Tailscale devices (23 Dec): the rule names the Tailscale address range, on any network profile.
        self.assertIn("remoteip=100.64.0.0/10", rules[0])
        self.assertEqual([x for x in rules[0].split() if x.startswith("profile=")], ["profile=any"])
        self.assertTrue(any(line.startswith('netsh advfirewall firewall delete rule name="Jarvis phone access"')
                            for line in lines))

    def test_default_port_avoids_rya_and_the_incident_recorder(self):
        self.assertNotIn(8765, server.DEFAULT_PORTS)   # Rya's dashboard
        self.assertNotIn(8766, server.DEFAULT_PORTS)   # Network Incident Recorder
        self.assertEqual(server.DEFAULT_PORTS[0], server.DEFAULT_PORT)
        root = Path(__file__).resolve().parents[1]
        self.assertIn(str(server.DEFAULT_PORT), (root / "SIDEBAR_GUIDE.md").read_text(encoding="utf-8"))

    def test_off_by_default_and_passphrase_required(self):
        self.assertFalse(server.DEFAULTS["remote"])
        self.assertFalse(server.DEFAULTS["remote_pass_hash"])
        handler = mock.Mock()
        handler._is_local.return_value = True
        with mock.patch.object(server, "save_config") as save:
            server.Handler.api_remote(handler, {"action": "enable", "pass": ""})
        save.assert_not_called()
        self.assertIn("passphrase", handler._json.call_args.args[0]["error"])
