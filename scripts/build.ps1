# Build dist\NoxPDF\NoxPDF.exe from source.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
if (-not (Test-Path .venv)) {
    py -3 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt "pyinstaller~=6.22.3" pillow
}
.venv\Scripts\python scripts\make_icon.py
.venv\Scripts\pyinstaller noxpdf.spec --noconfirm --log-level WARN
Write-Host "Built: dist\NoxPDF\NoxPDF.exe"
