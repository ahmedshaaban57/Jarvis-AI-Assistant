"""/ports - lists the programs listening on network ports and flags the ones other devices can reach.

The grouping is done by fixed rules, not by the model (29 Dec): in a live test the model gave the right
programs the wrong port numbers (it put llama-server on OneDrive's port and invented GlideX ports)."""
import os
import re

COMMAND = "ports"
DESCRIPTION = "Which programs are listening on network ports, and which ones other devices can reach"
USAGE = "/ports"

WINDOWS = r"""
Get-NetTCPConnection -State Listen | Sort-Object LocalPort, LocalAddress -Unique | ForEach-Object {
  $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
  "{0,-6} {1,-18} {2}" -f $_.LocalPort, $_.LocalAddress, $(if ($p) { $p.ProcessName } else { "pid " + $_.OwningProcess })
}
"""

OTHER = "ss -ltnp 2>/dev/null || netstat -ltnp"

# What a program reachable from other devices usually is. Only well-known names: anything else is "not known".
KNOWN = {
    "svchost": "Windows services (135 is Windows remote management, RPC)",
    "System": "Windows itself (139 and 445 are file and printer sharing, 5357 finds devices on the network)",
    "vmware-authd": "VMware Workstation, so other computers can connect to your virtual machines",
    "steam": "Steam, for game streaming and downloads from other computers at home",
    "GlideXService": "ASUS GlideX, for sharing the screen with a phone or tablet",
    "SpotifyLauncher": "Spotify Connect, so a phone can control music on this laptop",
    "ArmouryCrate.UserSessionHelper": "ASUS Armoury Crate",
    "tailscaled": "Tailscale, your private network between your own devices",
    "python": "a Python program; Jarvis is one of them when phone access is on",
    "pythonw": "a Python program with no window",
}
LOCAL = ("127.0.0.1", "::1")


def listeners(out):
    rows = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\S+)\s+(.+?)\s*$", line)
        if m:
            rows.append((int(m.group(1)), m.group(2), m.group(3)))
    return rows


def report(out):
    rows = listeners(out)
    if not rows:
        return None
    local = [r for r in rows if r[1] in LOCAL]
    windows_high = [r for r in rows if r[1] not in LOCAL and 49664 <= r[0] <= 49690
                    and r[2] in ("lsass", "wininit", "services", "svchost", "spoolsv", "System")]
    shared = [r for r in rows if r[1] not in LOCAL and r not in windows_high]
    lines = [f"**{len(rows)} listening ports.** {len(local)} can only be reached from this laptop, so they are "
             "safe from other devices."]
    if windows_high:
        lines.append(f"{len(windows_high)} are Windows' own background ports (49664 and up), which is normal.")
    if shared:
        lines.append("\n**Reachable from other devices** (on your Wi-Fi, or on Tailscale when the address "
                     "starts with 100. or fd7a):\n")
        lines.append("| Program | Ports | What it usually is |")
        lines.append("|---|---|---|")
        by_prog = {}
        for port, addr, prog in shared:
            by_prog.setdefault(prog, set()).add(port)
        for prog, nums in by_prog.items():
            lines.append(f"| {prog} | {', '.join(str(n) for n in sorted(nums))} | "
                         f"{KNOWN.get(prog, 'not known: look it up before closing it')} |")
        lines.append("\nIf you don't use one of these, close or uninstall that program, or block its port in "
                     "Windows Defender Firewall. Jarvis does not change the firewall by itself.")
    else:
        lines.append("Nothing is reachable from other devices.")
    return "\n".join(lines)


def run(arg, ctx):
    code, out = ctx.run(WINDOWS if os.name == "nt" else OTHER, timeout=60)
    if not out.strip():
        return {"show": "I couldn't list the ports. Some details need an administrator window."}
    text = report(out) if os.name == "nt" else None
    return {"show": (text or "The ports, as the system listed them:") + "\n\nThe full list:\n\n```text\n"
                    + out.strip() + "\n```"}
