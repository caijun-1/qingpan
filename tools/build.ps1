# Run from a Python 3.12 x64 environment with requirements-build.txt installed.
[CmdletBinding()]
param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $Root
try {
    & $Python -m unittest discover -s tests
    if ($LASTEXITCODE) { throw 'Tests failed' }
    & $Python -m PyInstaller --noconfirm --clean --onefile --noconsole --noupx --name Liubai `
        --icon assets/app.ico --version-file tools/version.txt `
        --add-data 'ui;ui' --add-data 'assets/app.ico;assets' --add-data 'assets/icon.svg;assets' `
        --hidden-import win32com.shell.shell --hidden-import win32com.server.policy `
        --exclude-module PIL --exclude-module tkinter --exclude-module pytest main.py
    if ($LASTEXITCODE) { throw 'Packaging failed' }
    $binary = Get-Item -LiteralPath (Join-Path $Root 'dist\Liubai.exe')
    $sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $binary.FullName).Hash.ToLowerInvariant()
    [System.IO.File]::WriteAllText((Join-Path $binary.DirectoryName 'SHA256SUMS.txt'), "$sha256  Liubai.exe`n", [System.Text.Encoding]::ASCII)
    $binary | Select-Object FullName,Length,@{Name='Version';Expression={$_.VersionInfo.ProductVersion}}
    Write-Output "SHA256 $sha256"
} finally {
    Pop-Location
}
