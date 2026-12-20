---
name: python-env
description: "Fix Python on Windows: python/pip not recognized (not an internal or external command, PATH), venv and ExecutionPolicy, ModuleNotFoundError, pip SSL"
---

# Python setup errors on Windows

## Quick answer (explain the cause and the fix first; checks are optional extras)
- **ModuleNotFoundError right after `pip install`:** pip installed the package into a different Python than the one that runs the script (two Pythons, or a venv vs the system one). Fix: install with the same interpreter, `python -m pip install requests` (or `py -m pip install`, or the venv's `.\.venv\Scripts\python.exe -m pip install`). Check which Python is which: `where.exe python`, `py -0p`, and `python -c "import sys; print(sys.executable)"`.
- **`python` opens the Microsoft Store / `pip` not recognized:** that is a Windows setting called **App execution aliases**, not a PowerShell alias, so there is nothing to type in PowerShell for it. (1) Try `py --version` and `py -m pip --version`; the launcher needs no PATH. (2) If Python is installed from python.org: Settings → Apps → Advanced app settings → App execution aliases → turn OFF "App Installer python.exe" and "python3.exe", then open a NEW PowerShell window. (3) If Python is not installed: install it from python.org with "Add python.exe to PATH" ticked, then open a new window. Then use `python -m pip install NAME`.
- **Activate.ps1 "running scripts is disabled":** skip activation (`.\.venv\Scripts\python.exe ...` works without it), or `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` for this window only. Never the unrestricted policy or a machine-wide scope.
- Always prefer `python -m pip install NAME` over bare `pip`.

## Looking on his laptop (optional, after the explanation)
run_command is PowerShell 5.1: one command per call, no `&&`. `python --version`, `py -0p` (every installed Python with its path), `where.exe python` (plain `where` is a PowerShell alias for something else). Each call may be a fresh shell, so call the venv's `python.exe` directly instead of activating.

## Not recognized: details
1. `py` says it can't open a file: an old "Python launcher" is installed; uninstall it in Installed apps.
2. The Store stubs live in `%UserProfile%\AppData\Local\Microsoft\WindowsApps`; if `where.exe python` lists that folder first, the aliases are still on.
3. Installer: the add-to-PATH box is off in a custom install. An open window keeps the old PATH. Don't edit PATH with `setx`, which can cut it short.

## venv
- Create `python -m venv .venv`; activate `.\.venv\Scripts\Activate.ps1`; leave `deactivate`.
- `-Scope CurrentUser` makes the policy permanent for his account; ask Ahmed first.
- A venv holds absolute paths: don't move or copy it; recreate it. Add `.venv/` to .gitignore.

## ModuleNotFoundError: other causes
Wrong package name: cv2 is `opencv-python`, PIL is `pillow`, yaml is `pyyaml`, bs4 is `beautifulsoup4`. A file of his named like the module (requests.py) hides the real one. `python -m pip --version` shows which Python pip belongs to.

## pip SSL or proxy errors
- CERTIFICATE_VERIFY_FAILED: usually a company, school or antivirus network inspecting HTTPS. pip 24.2+ also trusts the Windows certificate store, so update Python/pip first; otherwise `--cert PATH` or `PIP_CERT`. Don't use `--trusted-host`.
- Proxy: `--proxy scheme://host:port` or the `https_proxy` variables. Never put a password in a command or file; Ahmed sets it himself.
- Network check: `Test-NetConnection pypi.org -Port 443`.

## requirements.txt
Install `python -m pip install -r requirements.txt`. Create inside a venv: `python -m pip freeze | Out-File -Encoding ascii requirements.txt` (PowerShell 5.1's `>` writes UTF-16, which pip can't read).

SOURCES: docs.python.org/3/using/windows.html, docs.python.org/3/library/venv.html, pip.pypa.io. General knowledge: `where.exe`, `setx`, the UTF-16 point, the import names.
