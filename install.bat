@echo off
setlocal
cd /d "%~dp0"
where cargo >nul 2>&1
if errorlevel 1 (
  echo Cargo unavailable. Keeping the Python implementation.
  exit /b 0
)
if not exist "venv\Scripts\python.exe" (
  echo Jarvis Python unavailable. See RUST_SETUP.md.
  exit /b 0
)
"venv\Scripts\python.exe" -m maturin --version >nul 2>&1
if errorlevel 1 (
  echo Maturin unavailable. Keeping the Python implementation. See RUST_SETUP.md.
  exit /b 0
)
"venv\Scripts\python.exe" -m maturin build --release --offline --manifest-path fast\Cargo.toml
if errorlevel 1 exit /b 1
echo Wheel built offline. Verify it in a disposable environment as described in RUST_SETUP.md.
