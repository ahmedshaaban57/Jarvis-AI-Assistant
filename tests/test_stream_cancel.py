from types import SimpleNamespace
from unittest import TestCase, mock

import server


class StreamCancelTests(TestCase):
    def test_standalone_disconnect_does_not_cancel_next_chat(self):
        handler = SimpleNamespace(wfile=mock.Mock())
        handler.wfile.write.side_effect = BrokenPipeError
        with mock.patch.dict(server.S.__dict__, {"_cancel": False}):
            server.Handler._sse(handler, {"t": "done"})
            self.assertTrue(handler.gone)
            self.assertFalse(server.S.cancel)

    def test_chat_and_editor_disconnect_cancel_their_own_work(self):
        handler = SimpleNamespace(wfile=mock.Mock(), gone=False)
        handler.wfile.write.side_effect = BrokenPipeError
        current = SimpleNamespace(cancel=False)
        with mock.patch.dict(server.S.__dict__, {"_cancel": False}):
            with mock.patch.object(server, "turn", return_value=current):
                server.Handler._sse(handler, {"t": "text", "v": "a"})
                self.assertTrue(current.cancel)
            self.assertFalse(server.S.cancel)
            handler.gone = False
            handler._edit_stream = True
            server.Handler._sse(handler, {"t": "text", "v": "b"})
            self.assertTrue(server.S.cancel)
