# Optional garak setup

Garak is an optional model-testing package. Its dependencies make it a large download. A local installation and version check need no account.

Run these commands in PowerShell when you are ready to install it.

```powershell
py -3.12 -m venv C:\AI\garak-venv
& 'C:\AI\garak-venv\Scripts\python.exe' -m pip install garak
& 'C:\AI\garak-venv\Scripts\python.exe' -m garak --version
```

This puts garak in its own Python environment. It keeps the dependencies used by Jarvis separate. The last command confirms the installation and prints the version.
