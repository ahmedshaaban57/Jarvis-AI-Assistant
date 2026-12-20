"""Detect the VM lab environment from what Ahmed shows or says — never from a hardcoded default.

The model used to assume VirtualBox and the 192.168.56.x subnet. That is the VirtualBox host-only
default; on VMware with NAT it is wrong. So instead of baking in one answer, we read the real
environment from the text he pastes (an `ipconfig` / `ip a` dump, a `VBoxManage` or `vmrun` line,
or just "I'm on VMware"), work out the hypervisor, the network mode and the real subnet, and hand
the model a short note telling it what is actually true. Nothing is written to disk — if Jarvis
restarts it detects again from the next thing he shows.

A screenshot is handled a little differently: we can't read the picture here, so when one is
attached we tell the model to read the hypervisor / network / IP off it and, again, not to assume.
"""
import re

# ---- what each hypervisor leaves in plain text -----------------------------------------------
VMWARE = re.compile(r"\bvmware\b|\bvmnet\s?\d?\b|\.vmx\b|vmware_desktop|\bvmrun\b|vmxnet|\bvmnetcfg\b", re.I)
VBOX = re.compile(r"\bvirtual\s?box\b|\bvboxmanage\b|\bvboxnet\d?\b|oracle vm|\bvbox\b", re.I)
MAC_VMWARE = re.compile(r"\b00[:\-]0[cC][:\-]29\b|\b00[:\-]50[:\-]56\b|\b00[:\-]05[:\-]69\b|\b00[:\-]1[cC][:\-]14\b")
MAC_VBOX = re.compile(r"\b08[:\-]00[:\-]27\b")

# ---- signs that a block of text is network output worth reading IPs out of -------------------
NET_HINT = re.compile(r"ipconfig|ifconfig|\bip a\b|default gateway|subnet mask|physical address|"
                      r"\binet\b|link/ether|getmac|arp\b", re.I)
# Signs the user is typing commands into a Linux attack host (Kali), not this Windows PC.
LINUX_HOST = re.compile(r"\bkali\b|kali@kali|┌──\(|\bmsfconsole\b|meterpreter\b|/usr/share/|\bsudo\s+apt\b|"
                        r"\bip a\b|link/ether|\bzsh\b|\bon linux\b|from kali|in kali|my kali", re.I)
WINDOWS_HOST = re.compile(r"\bpowershell\b|\bwinget\b|\bcmd\.exe\b|C:\\|on windows\b|on my (pc|laptop|host)\b", re.I)
IPV4 = re.compile(r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?![\d.])")
GATEWAY = re.compile(r"(?:default\s+gateway|gateway|\bvia\b)\D{0,24}?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", re.I)

HV_NAMES = {"vmware": "VMware", "virtualbox": "VirtualBox"}


def _private(ip):
    try:
        a, b, _, _ = (int(x) for x in ip.split("."))
    except ValueError:
        return False
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def _usable(ip):
    if not _private(ip):
        return False
    last = ip.rsplit(".", 1)[-1]
    return ip not in ("0.0.0.0",) and not ip.startswith(("127.", "169.254.", "255.")) and last not in ("0", "255")


def detect(text):
    """Return what the text reveals about the lab, or None. Keys: hypervisor, network, subnet,
    target_ip, gateway, evidence. Any of them may be missing when the text only shows some of it."""
    if not text:
        return None
    hv = None
    if VMWARE.search(text) or MAC_VMWARE.search(text):
        hv = "vmware"
    if VBOX.search(text) or MAC_VBOX.search(text):
        hv = "virtualbox" if hv is None else hv     # a clash keeps the first; rare in one paste

    runs_on = "linux" if LINUX_HOST.search(text) and not WINDOWS_HOST.search(text) else None

    gw = None
    m = GATEWAY.search(text)
    if m and _private(m.group(1)):
        gw = m.group(1)
    ips = [ip for ip in IPV4.findall(text) if _usable(ip) and ip != gw]
    primary = ips[0] if ips else None
    subnet = (primary or gw or "").rsplit(".", 1)[0]
    subnet = subnet + ".0/24" if subnet else None

    # Without a hypervisor word, network-looking text, or a Linux-host sign, a bare IP isn't enough to act on.
    indicative = subnet in ("10.0.2.0/24", "192.168.56.0/24")
    if hv is None and not NET_HINT.search(text) and not indicative and not runs_on:
        return None
    if hv is None and subnet is None and not runs_on:
        return None

    network = None
    if subnet == "10.0.2.0/24":
        hv, network = hv or "virtualbox", "NAT"           # VirtualBox NAT default
    elif subnet == "192.168.56.0/24":
        hv, network = hv or "virtualbox", "host-only"     # VirtualBox host-only default
    elif gw:
        network = "NAT or bridged"                        # a gateway means it can route out
    elif primary:
        network = "host-only"                             # an address but no way out

    ev = []
    if VMWARE.search(text) or MAC_VMWARE.search(text):
        ev.append("VMware signature")
    if VBOX.search(text) or MAC_VBOX.search(text):
        ev.append("VirtualBox signature")
    if primary:
        ev.append(f"address {primary}")
    if gw:
        ev.append(f"gateway {gw}")

    out = {"hypervisor": hv, "network": network, "subnet": subnet, "target_ip": primary,
           "gateway": gw, "runs_on": runs_on, "evidence": ev}
    return out if any(out[k] for k in ("hypervisor", "network", "subnet", "target_ip", "runs_on")) else None


def linux_context(text):
    """True when the user is clearly operating a Linux host (e.g. a Kali pentest), so commands should
    be Linux syntax even before any output is shown."""
    return bool(text) and LINUX_HOST.search(text) is not None and WINDOWS_HOST.search(text) is None


def merge(old, new):
    """Keep what's known across turns; a newer detection overwrites a field only when it has one."""
    out = dict(old or {})
    for k, v in (new or {}).items():
        if v:
            out[k] = v
    return out


def context_note(env, has_image=False):
    """The line(s) handed to the model. Empty when there's nothing solid and no screenshot."""
    lines = []
    env = env or {}
    if env.get("hypervisor") or env.get("subnet") or env.get("target_ip"):
        bits = []
        if env.get("hypervisor"):
            bits.append(HV_NAMES.get(env["hypervisor"], env["hypervisor"]))
        if env.get("network"):
            bits.append(env["network"] + " network")
        if env.get("subnet"):
            bits.append("subnet " + env["subnet"])
        if env.get("target_ip"):
            bits.append("a host at " + env["target_ip"])
        lines.append("[Lab environment, read from what Ahmed showed — use these, do not override them "
                     "with defaults: " + ", ".join(bits) + ". "
                     "192.168.56.x is only the VirtualBox host-only default; use it only if it appears above.]")
    if env.get("runs_on") == "linux":
        lines.append("[These commands run on the user's Kali/Linux machine, NOT this Windows PC. Use Linux/bash "
                     "syntax — `ping -c` (never `-n`), `ip a`, `apt`, `chmod`, `./file`, forward slashes — and "
                     "label command blocks ```bash, not ```powershell. The Windows/PowerShell command rules above "
                     "do not apply to anything the user runs on Kali.]")
    if has_image:
        lines.append("[A screenshot is attached. If it shows VM or network details, read the hypervisor "
                     "(VMware or VirtualBox), the network mode (NAT, host-only or bridged) and any IP/subnet "
                     "off it, and use those. Do not assume.]")
    return "\n".join(lines)


# A standing rule, always in the prompt, so the model stops guessing even before Ahmed shows anything.
RULE = ("\n\nVM lab networking: never assume the hypervisor (VMware vs VirtualBox), the network mode "
        "(NAT, host-only or bridged) or the subnet. 192.168.56.x is ONLY the VirtualBox host-only "
        "default — never use it unless you have actually seen it in the user's own output. To get a "
        "target's IP, have the user run `ipconfig` on a Windows VM or `ip a` on Linux (or show a "
        "screenshot) and read the real address; on NAT, find the subnet from that address. When the "
        "network details aren't known yet, ask for that output first instead of inventing an IP such as "
        "192.168.56.10. Also: a command runs on whichever machine the user types it into. For a Kali/Linux "
        "pentest the commands run on Kali, so use Linux syntax (`ping -c`, `ip a`, `apt`) and ```bash blocks, "
        "not PowerShell — the Windows command rules are only for commands run on this Windows PC.")
