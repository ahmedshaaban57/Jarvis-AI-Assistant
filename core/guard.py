"""
Protects things that must never be deleted by accident: Windows, installed programs, Ollama's
AI models (Jarvis's own brain) and Jarvis itself.

A 9B model once suggested deleting its own 5 GB model file because it saw an unfamiliar
"sha256-..." name. Any command that deletes, moves or wipes one of these places now needs
Ahmed to type "yes", with a warning that says exactly what would be lost.
"""

import re

CHANGE = re.compile(
    r"(\b(Remove-Item|rmdir|rd|del|erase|Clear-Content|Clear-RecycleBin|Move-Item|Rename-Item|"
    r"Format-Volume|cipher|takeown|icacls)\b|(^|[\s;|&(])rm\s)", re.I)

PROTECTED = [
    (re.compile(r"\.ollama[\\/]+models|sha256-[0-9a-f]{16,}", re.I),
     "Ollama's AI models, including shosho (Jarvis's own brain). To remove a model you don't "
     "use, run: ollama rm NAME"),
    (re.compile(r"\\AppData\\Local\\Programs\\Ollama", re.I), "the Ollama program"),
    (re.compile(r"\b[A-Z]:\\Windows\b|\\System32\b|\\SysWOW64\b|\\WinSxS\b", re.I), "part of Windows"),
    (re.compile(r"pagefile\.sys|hiberfil\.sys|swapfile\.sys|bootmgr|\\Boot\\|\\EFI\\", re.I),
     "a file Windows needs to start or run"),
    (re.compile(r"Program Files", re.I), "installed programs"),
    (re.compile(r"[\\/]jarvis[\\/]+(core|venv|data|ui|voices|models|plugins|skills|tests)\b|"
                r"[\\/]jarvis[\\/]+\w+\.(py|bat|json)\b|JarvisStudio3[\\/]?[\"']?(\s|$)", re.I),
     "Jarvis itself (your own files in its workspace folder are fine)"),
    (re.compile(r"\\Users\\[^\\\"']+\\?[\"']?\s*$|\\Users\\[^\\\"']+\\(Documents|Desktop|Pictures|OneDrive)\b", re.I),
     "your personal files"),
]


# The same places written another way: forward slashes, %VAR%, $env:VAR, ${env:VAR} or ~.
ALIASES = [
    (re.compile(r"%(SystemRoot|windir)%|\$\{?env:(SystemRoot|windir)\}?", re.I), r"C:\\Windows"),
    (re.compile(r"%(ProgramFiles(\(x86\))?|ProgramW6432)%|\$\{?env:(ProgramFiles(\(x86\))?|ProgramW6432)\}?", re.I),
     r"C:\\Program Files"),
    (re.compile(r"%(USERPROFILE|HOMEPATH)%|\$\{?env:(USERPROFILE|HOMEPATH)\}?|\$HOME\b|(?<![\w.])~(?=[\\/\s\"']|$)", re.I),
     r"C:\\Users\\you"),
    (re.compile(r"%LOCALAPPDATA%|\$\{?env:LOCALAPPDATA\}?", re.I), r"C:\\Users\\you\\AppData\\Local"),
    (re.compile(r"%SystemDrive%|\$\{?env:SystemDrive\}?", re.I), "C:"),
]


def normalise(command):
    """Writes the command's paths the one way the patterns below expect."""
    text = command
    for pattern, real in ALIASES:
        text = pattern.sub(real, text)
    return text.replace("/", "\\")


def check(command):
    """None if fine, else {"need": "yes", "warning": "..."}."""
    if not command or not CHANGE.search(command):
        return None
    seen = normalise(command)
    for pattern, what in PROTECTED:
        if pattern.search(command) or pattern.search(seen):
            return {"need": "yes", "warning": f"This would delete or change {what}."}
    return None
