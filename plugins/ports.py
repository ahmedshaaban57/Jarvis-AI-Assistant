"""/ports - lists the programs listening on network ports and flags anything unusual."""
import os

COMMAND = "ports"
DESCRIPTION = "Which programs are listening on network ports, and is any of it risky"
USAGE = "/ports"

WINDOWS = r"""
Get-NetTCPConnection -State Listen | Sort-Object LocalPort, LocalAddress -Unique | ForEach-Object {
  $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
  "{0,-6} {1,-18} {2}" -f $_.LocalPort, $_.LocalAddress, $(if ($p) { $p.ProcessName } else { "pid " + $_.OwningProcess })
}
"""

OTHER = "ss -ltnp 2>/dev/null || netstat -ltnp"


def run(arg, ctx):
    code, out = ctx.run(WINDOWS if os.name == "nt" else OTHER, timeout=60)
    if not out.strip():
        return {"show": "I couldn't list the ports. Some details need an administrator window."}
    return {
        "ask": "These are the TCP ports listening on my Windows laptop (port, address, program). "
               "Group them: normal Windows services, apps I installed, and anything unusual. "
               "Flag ports open to the network (0.0.0.0 or ::) that probably don't need to be, "
               "and say how I'd check or close them. Keep it short.\n\n```\n" + out.strip() + "\n```",
    }
