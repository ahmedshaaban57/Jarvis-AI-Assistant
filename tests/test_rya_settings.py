import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server


class RyaSettingsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({"help": "keep", "rya_scan": True}), encoding="utf-8")
        self.state = {"rya_scan": True}
        self.handler = server.Handler.__new__(server.Handler)
        self.handler._is_local = mock.Mock(return_value=True)
        self.handler.headers = {}
        self.handler._json = mock.Mock()
        self.find = self.enterContext(mock.patch.object(server.rya, "find", return_value=(None, None)))
        self.enterContext(mock.patch.object(server, "CONFIG_FILE", str(self.config)))
        self.enterContext(mock.patch.object(server.S, "cfg", self.state))

    def test_saves_both_settings_and_reports_detection(self):
        folder = self.root / "Rya with spaces"
        folder.mkdir()
        self.find.return_value = (["dir3"], str(folder))
        self.handler.api_rya({"rya_folder": str(folder), "rya_scan": False})
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {
            "help": "keep", "rya_scan": False, "rya_folder": str(folder),
        })
        self.find.assert_called_once_with(str(folder))
        self.handler._json.assert_called_once_with({
            "rya_scan": False, "rya_links": False, "rya_folder": str(folder), "rya_found": True,
        })

    def test_empty_folder_restores_auto_detection(self):
        self.state["rya_folder"] = str(self.root)
        self.handler.api_rya({"rya_folder": "  "})
        self.find.assert_called_once_with("")
        self.assertEqual(self.state["rya_folder"], "")
        self.handler._json.assert_called_once_with({
            "rya_scan": True, "rya_links": False, "rya_folder": "", "rya_found": False,
        })

    def test_invalid_requests_leave_settings_unchanged(self):
        before = self.config.read_bytes()
        for body in ({"rya_folder": str(self.root / "missing"), "rya_scan": False},
                     {"rya_scan": "false"}, {"rya_folder": 1}, {"remote": True}, []):
            with self.subTest(body=body):
                self.handler.api_rya(body)
                self.assertEqual(self.handler._json.call_args.args[1], 400)
                self.assertEqual(self.config.read_bytes(), before)
                self.assertEqual(self.state, {"rya_scan": True})
        self.find.assert_not_called()

    def test_remote_and_proxied_clients_cannot_change_settings(self):
        self.handler._is_local.return_value = False
        self.handler.api_rya({"rya_scan": False})
        self.assertEqual(self.handler._json.call_args.args[1], 403)
        self.handler._is_local.return_value = True
        self.handler.headers["X-Forwarded-For"] = ""
        self.handler.api_rya({"rya_scan": False})
        self.assertEqual(self.handler._json.call_args.args[1], 403)
        self.assertTrue(self.state["rya_scan"])
        self.find.assert_not_called()

    def test_status_keeps_folder_out_of_remote_response(self):
        self.handler.path = "/api/status"
        self.handler.client_address = ("127.0.0.1", 12345)
        self.handler._host_ok = self.handler._token_ok = mock.Mock(return_value=True)
        self.state["rya_folder"] = str(self.root)
        with mock.patch.object(server, "status", return_value={"version": "test"}):
            self.handler._is_local.return_value = False
            self.handler.do_GET()
        self.handler._json.assert_called_once_with({"version": "test"})
        self.find.assert_not_called()

    def test_failed_replace_keeps_previous_file_and_current_state(self):
        before = self.config.read_bytes()
        with mock.patch.object(server.os, "replace", side_effect=PermissionError("fixture")):
            with self.assertRaises(PermissionError):
                server.save_config(rya_scan=False)
        self.assertEqual(self.config.read_bytes(), before)
        self.assertEqual(self.state, {"rya_scan": True})
        self.assertEqual(list(self.root.iterdir()), [self.config])


if __name__ == "__main__":
    unittest.main()
