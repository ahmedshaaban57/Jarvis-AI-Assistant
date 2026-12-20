"""/sysinfo - checks the laptop's health and has Jarvis point out anything wrong."""
import os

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
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { "GPU: " + (nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,driver_version --format=csv,noheader) }
"Top memory users:"
Get-Process | Sort-Object WorkingSet -Descending | Select-Object -First 6 | ForEach-Object { "  {0}: {1:N0} MB" -f $_.ProcessName, ($_.WorkingSet / 1MB) }
"""

OTHER = "uptime; free -h; df -h /; ps aux --sort=-%mem | head -7"


def run(arg, ctx):
    code, out = ctx.run(WINDOWS if os.name == "nt" else OTHER, timeout=60)
    if not out.strip():
        return {"show": "I couldn't read the system status. Try running Jarvis again."}
    return {
        "ask": "Here is my laptop's current status. In a few short sentences, tell me whether "
               "anything needs attention (low disk, low memory, a hot or busy GPU, a disk that "
               "isn't healthy, a program using a lot of memory) and what to do about it. "
               "If everything is fine, say so.\n\n```\n" + out.strip() + "\n```",
    }
