import threading
import unittest
from unittest import mock

import server


class StopRaceTest(unittest.TestCase):
    def setUp(self):
        self.handler = server.Handler.__new__(server.Handler)
        self.handler._json = mock.Mock()
        self.edit_lock = threading.Lock()
        self.enterContext(mock.patch.dict(server.S.__dict__, {
            "_cancel": False, "_proc": None, "turns": {}, "approvals": {}, "chat_lock": self.edit_lock,
        }))
        self.kill = self.enterContext(mock.patch.object(server, "kill_tree"))

    def test_late_stop_after_disconnect_leaves_idle_state_clear(self):
        self.handler.api_stop({})
        self.assertFalse(server.S.cancel)

    def test_stop_still_reaches_an_active_standalone_command(self):
        process = mock.Mock()
        process.poll.return_value = None
        server.S.proc = process
        self.handler.api_stop({})
        self.assertTrue(server.S.cancel)
        self.kill.assert_called_once_with(process)

    def test_stop_still_reaches_an_active_edit(self):
        with self.edit_lock:
            self.handler.api_stop({})
        self.assertTrue(server.S.cancel)


if __name__ == "__main__":
    unittest.main()
