"""13 Dec: Jarvis bound 0.0.0.0:8765 while another app held 127.0.0.1:8765, so the browser reached the other app."""
import socket
import unittest


class PortBusyTest(unittest.TestCase):
    def test_a_taken_local_port_is_seen(self):
        import server
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        try:
            self.assertTrue(server.port_busy(port))
        finally:
            s.close()
        self.assertFalse(server.port_busy(port))
        if server.os.name == "nt":
            self.assertFalse(server.JarvisHTTPServer.allow_reuse_address)


if __name__ == "__main__":
    unittest.main()
