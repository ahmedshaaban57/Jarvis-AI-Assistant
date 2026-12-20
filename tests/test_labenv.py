"""Detecting the VM lab from what Ahmed shows.  python -m pytest tests/test_labenv.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import labenv  # noqa: E402


class DetectTest(unittest.TestCase):
    def test_vmware_nat_from_ipconfig(self):
        # A plain Windows `ipconfig` on a VMware NAT guest: gateway present, 192.168.x with .2 gw.
        txt = ("Ethernet adapter Ethernet0:\n"
               "   IPv4 Address. . . . . . . . . . . : 192.168.159.130\n"
               "   Subnet Mask . . . . . . . . . . . : 255.255.255.0\n"
               "   Default Gateway . . . . . . . . . : 192.168.159.2\n")
        d = labenv.detect(txt)
        self.assertEqual(d["subnet"], "192.168.159.0/24")
        self.assertEqual(d["target_ip"], "192.168.159.130")
        self.assertEqual(d["gateway"], "192.168.159.2")
        self.assertEqual(d["network"], "NAT or bridged")
        self.assertIn("192.168.159.0/24", labenv.context_note(d))  # the real subnet, not the default

    def test_vmware_mac_pins_the_hypervisor(self):
        txt = ("   Physical Address. . . . . . . . . : 00-0C-29-3B-2A-10\n"
               "   IPv4 Address. . . . . . . . . . . : 192.168.159.130\n"
               "   Default Gateway . . . . . . . . . : 192.168.159.2\n")
        d = labenv.detect(txt)
        self.assertEqual(d["hypervisor"], "vmware")

    def test_virtualbox_hostonly_is_the_old_wrong_default(self):
        txt = ("   IPv4 Address. . . . . . . . . . . : 192.168.56.101\n"
               "   Subnet Mask . . . . . . . . . . . : 255.255.255.0\n")
        d = labenv.detect(txt)
        self.assertEqual((d["hypervisor"], d["network"]), ("virtualbox", "host-only"))
        self.assertEqual(d["subnet"], "192.168.56.0/24")

    def test_virtualbox_nat_subnet(self):
        d = labenv.detect("inet 10.0.2.15/24 ... default via 10.0.2.2")
        self.assertEqual((d["hypervisor"], d["network"], d["subnet"]), ("virtualbox", "NAT", "10.0.2.0/24"))

    def test_linux_ip_a(self):
        txt = ("2: eth0: <BROADCAST> ... link/ether 00:0c:29:aa:bb:cc\n"
               "    inet 172.16.182.128/24 brd 172.16.182.255 scope global eth0")
        d = labenv.detect(txt)
        self.assertEqual(d["hypervisor"], "vmware")
        self.assertEqual(d["subnet"], "172.16.182.0/24")

    def test_bare_mention(self):
        d = labenv.detect("I'm using VMware, both VMs are on NAT")
        self.assertEqual(d["hypervisor"], "vmware")
        self.assertIn("VMware", labenv.context_note(d))

    def test_vboxmanage_command(self):
        self.assertEqual(labenv.detect("VBoxManage list runningvms")["hypervisor"], "virtualbox")

    def test_a_random_ip_in_chat_does_not_trigger(self):
        self.assertIsNone(labenv.detect("the server is at 192.168.1.50, is that right?"))
        self.assertIsNone(labenv.detect("what time is my meeting tomorrow"))

    def test_kali_context_sets_linux_even_without_network_info(self):
        d = labenv.detect("from Kali Linux, run nmap against the target")
        self.assertEqual(d["runs_on"], "linux")
        self.assertIn("bash", labenv.context_note(d))
        self.assertIn("ping -c", labenv.context_note(d))
        # a plain Windows question must NOT be treated as Linux
        self.assertIsNone(labenv.detect("how do I install 7-zip with winget"))
        self.assertFalse(labenv.linux_context("install 7zip on my pc with winget"))

    def test_public_ips_ignored(self):
        self.assertIsNone(labenv.detect("Default gateway 8.8.8.8 ipconfig"))

    def test_note_warns_against_the_default(self):
        note = labenv.context_note({"hypervisor": "vmware", "network": "NAT or bridged",
                                    "subnet": "192.168.159.0/24", "target_ip": "192.168.159.130"})
        self.assertIn("192.168.159", note)
        self.assertIn("do not override", note.lower())
        self.assertIn("VirtualBox host-only default", note)

    def test_screenshot_note_even_without_text(self):
        self.assertIn("screenshot", labenv.context_note({}, has_image=True).lower())
        self.assertEqual(labenv.context_note({}, has_image=False), "")

    def test_merge_keeps_known_fields(self):
        a = labenv.detect("I'm on VMware")                       # hypervisor only
        b = labenv.detect("ipconfig\nIPv4 Address: 192.168.159.130\nDefault Gateway: 192.168.159.2")
        both = labenv.merge(a, b)
        self.assertEqual(both["hypervisor"], "vmware")           # remembered from the mention
        self.assertEqual(both["target_ip"], "192.168.159.130")   # added from the paste

    def test_standing_rule_is_present(self):
        self.assertIn("192.168.56.x", labenv.RULE)
        self.assertIn("never assume", labenv.RULE.lower())


if __name__ == "__main__":
    unittest.main()
