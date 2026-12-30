"""/sysinfo - checks the laptop's health and has Jarvis point out anything wrong."""
import os
import re

COMMAND = "sysinfo"
DESCRIPTION = "Check the laptop: Windows version, memory, disk, battery, GPU, top programs"
USAGE = "/sysinfo"

WINDOWS = r"""
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$up = (Get-Date) - $os.LastBootUpTime
"Windows: {0}, version {1}, build {2}" -f $os.Caption, (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').DisplayVersion, $os.BuildNumber
"Uptime: {0} days {1} hours" -f $up.Days, $up.Hours
"CPU: {0}, load {1}%" -f $cpu.Name.Trim(), $cpu.LoadPercentage
"Memory: {0:N1} GB free of {1:N1} GB" -f ($os.FreePhysicalMemory / 1MB), ($os.TotalVisibleMemorySize / 1MB)
Get-Volume | Where-Object DriveLetter | ForEach-Object { "Drive {0}: {1:N0} GB free of {2:N0} GB" -f $_.DriveLetter, ($_.SizeRemaining / 1GB), ($_.Size / 1GB) }
Get-PhysicalDisk | ForEach-Object { "Disk {0}: {1}" -f $_.FriendlyName, $_.HealthStatus }
$b = Get-CimInstance Win32_Battery
if ($b) { "Battery: {0}% ({1})" -f $b.EstimatedChargeRemaining, $(if ($b.BatteryStatus -eq 2) { 'plugged in' } else { 'on battery' }) }
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  # Each number gets its own label: an unlabelled CSV line made the model read "busy 3%" as "memory 3%" (29 Dec).
  $g = (nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,driver_version --format=csv,noheader,nounits) -split ',\s*'
  if ($g.Count -ge 6) {
    "GPU: {0}, driver {1}" -f $g[0], $g[5]
    "GPU temperature: {0} C" -f $g[1]
    "GPU busy: {0}%" -f $g[2]
    "GPU memory: {0:N1} GB used of {1:N1} GB ({2:N0}% full)" -f ([double]$g[3] / 1024), ([double]$g[4] / 1024), (100 * [double]$g[3] / [double]$g[4])
  }
}
"Top memory users:"
Get-Process | Sort-Object WorkingSet -Descending | Select-Object -First 6 | ForEach-Object { "  {0}: {1:N0} MB" -f $_.ProcessName, ($_.WorkingSet / 1MB) }
"""

OTHER = "uptime; free -h; df -h /; ps aux --sort=-%mem | head -7"


def _num(pattern, text):
    m = re.search(pattern, text)
    return [float(x.replace(",", "")) for x in m.groups()] if m else None


def problems(out):
    """Plain-word problems found in the readings, by fixed rules (29 Dec). The model used to write the
    verdict and twice got numbers wrong (it called 92% full "3%" and added "Windows is updated")."""
    found = []
    mem = _num(r"Memory: ([\d.,]+) GB free of ([\d.,]+) GB", out)
    if mem and mem[1] and mem[0] / mem[1] < 0.10:
        found.append(f"Memory is low: {mem[0]:.1f} GB free of {mem[1]:.1f} GB. Close programs you aren't using.")
    for letter, free, size in re.findall(r"Drive (\w): ([\d.,]+) GB free of ([\d.,]+) GB", out):
        free, size = float(free.replace(",", "")), float(size.replace(",", ""))
        if size >= 1 and (free < 10 or free / size < 0.05):
            found.append(f"Drive {letter} is nearly full: {free:.0f} GB free of {size:.0f} GB. "
                         "Empty the Recycle Bin or move big files.")
    for name, health in re.findall(r"Disk (.+?): (\w+)\s*$", out, re.M):
        if health.lower() not in ("healthy",):
            found.append(f"Disk {name.strip()} reports \"{health}\". Back up your files soon.")
    temp = _num(r"GPU temperature: ([\d.]+) C", out)
    if temp and temp[0] >= 87:
        found.append(f"The graphics card is hot ({temp[0]:.0f} C). Check the laptop's air vents aren't blocked.")
    bat = re.search(r"Battery: (\d+)% \(on battery\)", out)
    if bat and int(bat.group(1)) <= 15:
        found.append(f"Battery is at {bat.group(1)}%. Plug the charger in.")
    return found


def run(arg, ctx):
    code, out = ctx.run(WINDOWS if os.name == "nt" else OTHER, timeout=60)
    if not out.strip():
        return {"show": "I couldn't read the system status. Try running Jarvis again."}
    found = problems(out)
    verdict = ("**Needs attention:**\n" + "\n".join("- " + p for p in found)) if found else \
        "**Everything looks fine.** Nothing below is low, full, hot or unhealthy."
    note = ("\n\nJarvis's own AI model normally fills most of the graphics card memory while it is loaded; "
            "that is expected.") if "GPU memory" in out else ""
    return {"show": verdict + note + "\n\nThe readings:\n\n```text\n" + out.strip() + "\n```"}
