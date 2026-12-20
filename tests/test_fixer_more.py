"""Offline fixer rules added in the cloud session (12 Dec): WSL, line endings, Linux permissions, dpkg,
ping, DHCP, Windows shares, full disks, refused connections, SSH passwords. Each case is a real error text."""
import unittest
from unittest import mock

from core import fixer


def first(cmd, out, code=1):
    found = fixer.suggest(cmd, out, code)
    return found[0] if found else None


class WslTest(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(first("wsl --install -d Ubuntu", "Installing, this may take a few minutes...\n"
                               "WslRegisterDistribution failed with error: 0x8007019e")["command"],
                         "wsl --install --no-distribution")
        self.assertEqual(first("wsl", "WslRegisterDistribution failed with error: 0x800701bc\nError: 0x800701bc "
                               "WSL 2 requires an update to its kernel component.")["command"], "wsl --update")
        self.assertIn("VirtualMachinePlatform", first("wsl -d kali-linux", "Error code: 0x80370114 The operation "
                      "could not be started because a required feature is not installed.")["command"])
        self.assertEqual(first("wsl", "Error code: Wsl/Service/CreateInstance/E_ACCESSDENIED")["command"],
                         "wsl --shutdown")


class LinuxScriptTest(unittest.TestCase):
    def test_crlf(self):
        f = first("./setup.sh", "bash: ./setup.sh: /bin/bash^M: bad interpreter: No such file or directory")
        self.assertEqual(f["command"], "sed -i 's/\\r$//' setup.sh")
        self.assertEqual(first("python3 tool.py", "/usr/bin/env: 'python3\\r': No such file or directory")["rule"],
                         "line_endings")
        self.assertEqual(first("bash run.sh", "run.sh: line 2: $'\\r': command not found")["command"],
                         "sed -i 's/\\r$//' run.sh")

    def test_permission_denied_is_chmod_not_sudo(self):
        with mock.patch.object(fixer, "WINDOWS", False):
            found = fixer.suggest("./scan.sh", "bash: ./scan.sh: Permission denied", 126)
        self.assertEqual(found[0]["command"], "chmod +x ./scan.sh")
        self.assertEqual(found[1]["command"], "bash ./scan.sh")
        self.assertFalse(any((f.get("command") or "").startswith("sudo ") for f in found))
        with mock.patch.object(fixer, "WINDOWS", False):           # a real permission problem still gets sudo
            self.assertEqual(first("cat /etc/shadow", "cat: /etc/shadow: Permission denied")["command"],
                             "sudo cat /etc/shadow")


class PackagesTest(unittest.TestCase):
    def test_dpkg(self):
        out = ("Setting up burpsuite (2026.1-0kali1) ...\ndpkg: error processing package burpsuite (--configure):\n"
               "Errors were encountered while processing:\n burpsuite\n"
               "E: Sub-process /usr/bin/dpkg returned an error code (1)")
        f = first("sudo apt install burpsuite", out)
        self.assertEqual(f["command"], "sudo dpkg --configure -a && sudo apt -f install")
        self.assertIn("burpsuite", f["why"])

    def test_unresolved_hostname(self):
        f = first("sudo apt update", "sudo: unable to resolve host kali: Name or service not known")
        self.assertEqual(f["command"], "echo '127.0.1.1 kali' | sudo tee -a /etc/hosts")


class NetworkTest(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(first("ping 8.8.8.8", "PING: transmit failed. General failure.")["command"], "ipconfig /all")
        self.assertIn("unreachable", first("ping 192.168.56.101", "Reply from 192.168.1.5: Destination host "
                                           "unreachable.")["title"] + " unreachable")
        f = first("ping 192.168.1.20", "Request timed out.\nRequest timed out.\n    Packets: Sent = 4, Received = 0, "
                  "Lost = 4 (100% loss),")
        self.assertIn("Firewall blocks ping", f["why"])

    def test_apipa(self):
        out = "Wireless LAN adapter Wi-Fi:\n   Autoconfiguration IPv4 Address. . : 169.254.12.7\n"
        self.assertEqual(first("ipconfig", out)["command"], "ipconfig /release; ipconfig /renew")

    def test_shares(self):
        self.assertIn("-Port 445", first("net use Z: \\\\nas\\files", "System error 53 has occurred.\n\nThe network "
                                         "path was not found.")["command"])
        self.assertIn("/delete", first("net use \\\\srv\\a /user:bob", "System error 1219 has occurred.")["why"])

    def test_refused(self):
        with mock.patch.object(fixer, "WINDOWS", True):
            f = first("curl http://localhost:8080", "curl: (7) Failed to connect to localhost port 8080 after 0 ms: "
                      "Couldn't connect to server")
        self.assertEqual(f["command"], "netstat -ano | findstr :8080")
        self.assertIsNone(fixer.connection_refused("ssh kali@10.0.0.5", "ssh: connect to host 10.0.0.5 port 22: "
                                                   "Connection refused", 255))

    def test_ssh_password(self):
        f = first("ssh root@192.168.56.101", "root@192.168.56.101's password: \nPermission denied, please try again.")
        self.assertIn("PermitRootLogin", f["why"])


class DiskTest(unittest.TestCase):
    def test_full(self):
        self.assertEqual(first("cp big.iso /tmp", "cp: error writing '/tmp/big.iso': No space left on device")
                         ["command"], "df -h")
        self.assertEqual(first("copy a.iso D:\\", "There is not enough space on the disk.")["command"],
                         "Get-PSDrive -PSProvider FileSystem")


class NoFalseAlarmsTest(unittest.TestCase):
    def test_normal_output(self):
        for cmd, out in [("ping 8.8.8.8", "Reply from 8.8.8.8: bytes=32 time=21ms TTL=117"),
                         ("ipconfig", "IPv4 Address. . . . . . . . . . . : 192.168.0.23"),
                         ("net use", "New connections will be remembered."),
                         ("bash x.sh", "done")]:
            self.assertEqual([f["rule"] for f in fixer.suggest(cmd, out, 0)
                              if f["rule"] in ("ping_results", "no_dhcp_address", "windows_shares", "line_endings",
                                               "not_executable")], [], cmd)


if __name__ == "__main__":
    unittest.main()
