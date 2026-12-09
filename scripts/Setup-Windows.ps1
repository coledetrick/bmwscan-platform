param()

$ErrorActionPreference = "Stop"
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Windows Python Launcher (py.exe) was not found. Install Python 3.10+ from python.org."
}

py -3 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e ".[desktop,dev]"
Write-Host "Ready. Start the app with: .\scripts\Run-Windows.ps1"
