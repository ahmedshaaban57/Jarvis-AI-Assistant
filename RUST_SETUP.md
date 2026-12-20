# Optional Rust extension for Jarvis

On this laptop, Rust and Cargo are present at 1.100.1. Visual Studio Build Tools with the x64 C++ tools is installed at 17.14.37906.3. The Jarvis Python environment does not have maturin. Leave Python enabled until the wheel passes equivalence and timing checks.

## Prepare the toolchain

1. If a different PC lacks Rust, download the x64 installer from [rustup](https://rustup.rs/). Select the minimal profile and the stable MSVC target. The installer is a bootstrapper and downloads the components for that release. Review the download sizes shown by rustup before continuing. On this laptop the required Rust download is **0 MB**.
2. If the x64 MSVC compiler and Windows SDK are missing, select **Desktop development with C++** in [Visual Studio Build Tools](https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio). Review the installer’s download estimate. The selected Windows SDK and components determine that estimate. On this laptop the required C++ tools download is **0 MB**.
3. In the Jarvis checkout, use the Jarvis Python path to install maturin. The pinned Windows x64 wheel is **8.2 MB**. [PyPI release files](https://pypi.org/project/maturin/1.9.4/#files)

```powershell
.\venv\Scripts\python.exe -m pip install --only-binary :all: maturin==1.9.4
```

4. While a connection is available, make the initial wheel build once. Cargo fetches the pinned PyO3 release and its support crates. The remaining download depends on what is already cached. Subsequent builds can run offline.

```powershell
.\venv\Scripts\python.exe -m maturin build --release --manifest-path fast\Cargo.toml
```

## Verify the wheel

Install the resulting wheel in a disposable environment that already has the Jarvis dependencies. Run the following with that environment active. The verification script checks 1,100 generated cases and requires a 2× speedup on Arabic keyword scoring. Run the full suite once with the extension and once with the Python fallback.

```powershell
$wheelPath = (Get-ChildItem fast/target/wheels/jarvis_fast-*.whl | Select-Object -First 1).FullName
python -m pip install --no-index --no-deps $wheelPath
python fast/verify.py
python tests/check_all.py
$env:JARVIS_DISABLE_FAST='1'
python tests/check_all.py
Remove-Item Env:JARVIS_DISABLE_FAST
```

The optional install.bat helper builds a wheel from cached dependencies. A Jarvis self-improvement attempt uses Cargo offline and leaves Python active until a compatible native module is installed. The startup check compares native results with the Python reference. [PyO3 stable ABI guide](https://pyo3.rs/main/building-and-distribution)
