param()

$ErrorActionPreference = "Stop"
if (-not (Test-Path .\.venv\Scripts\python.exe)) {
    throw "Development environment missing. Run: .\scripts\Setup-Windows.ps1"
}

& .\.venv\Scripts\python.exe -m bmwscan_platform.desktop.app
