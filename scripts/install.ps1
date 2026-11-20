<#
Installs the built app for the current user (no admin needed):
  - copies dist\NoxPDF to %LOCALAPPDATA%\Programs\NoxPDF
  - adds a Start menu shortcut (and a desktop one with -Desktop)
  - with -RegisterOpenWith, lists Nox PDF under "Open with" for .pdf files (per-user, HKCU)
Windows does not let programs pin themselves: launch Nox PDF, right-click its taskbar icon, "Pin to taskbar".
#>
param([switch]$Desktop, [switch]$RegisterOpenWith)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$src = Join-Path $root "dist\NoxPDF"
$dst = Join-Path $env:LOCALAPPDATA "Programs\NoxPDF"
if (-not (Test-Path "$src\NoxPDF.exe")) { throw "Build first: scripts\build.ps1" }
Get-Process NoxPDF -ErrorAction SilentlyContinue | Stop-Process -Force
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
Copy-Item $src $dst -Recurse
$exe = Join-Path $dst "NoxPDF.exe"

$shell = New-Object -ComObject WScript.Shell
$links = @(Join-Path ([Environment]::GetFolderPath("Programs")) "Nox PDF.lnk")
if ($Desktop) { $links += Join-Path ([Environment]::GetFolderPath("Desktop")) "Nox PDF.lnk" }
foreach ($l in $links) {
    $s = $shell.CreateShortcut($l); $s.TargetPath = $exe; $s.WorkingDirectory = $dst
    $s.IconLocation = "$exe,0"; $s.Description = "Nox PDF editor"; $s.Save()
}

if ($RegisterOpenWith) {
    $cls = "HKCU:\Software\Classes"
    New-Item "$cls\NoxPDF.Document\shell\open\command" -Force | Out-Null
    Set-ItemProperty "$cls\NoxPDF.Document" -Name "(default)" -Value "PDF Document"
    New-Item "$cls\NoxPDF.Document\DefaultIcon" -Force | Out-Null
    Set-ItemProperty "$cls\NoxPDF.Document\DefaultIcon" -Name "(default)" -Value "`"$exe`",0"
    Set-ItemProperty "$cls\NoxPDF.Document\shell\open\command" -Name "(default)" -Value "`"$exe`" `"%1`""
    New-Item "$cls\.pdf\OpenWithProgids" -Force | Out-Null
    New-ItemProperty "$cls\.pdf\OpenWithProgids" -Name "NoxPDF.Document" -Value "" -PropertyType String -Force | Out-Null
    New-Item "$cls\Applications\NoxPDF.exe\shell\open\command" -Force | Out-Null
    Set-ItemProperty "$cls\Applications\NoxPDF.exe" -Name "FriendlyAppName" -Value "Nox PDF"
    Set-ItemProperty "$cls\Applications\NoxPDF.exe\shell\open\command" -Name "(default)" -Value "`"$exe`" `"%1`""
    Write-Host "Registered under 'Open with'. To make it the default: right-click a PDF > Open with > Choose another app > Nox PDF > Always."
}
Write-Host "Installed to $dst"
Write-Host "Pin it: open Nox PDF from Start, right-click its taskbar icon, choose 'Pin to taskbar'."
