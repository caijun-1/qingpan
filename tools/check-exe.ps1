# Read the accessibility tree of only the newly launched executable, then close it.
[CmdletBinding()]
param([string]$Binary = (Join-Path $PSScriptRoot '..\dist\Liubai.exe'))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$full = (Resolve-Path -LiteralPath $Binary).Path
$oldIds = @(Get-Process -Name Liubai -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$process = Start-Process -FilePath $full -WindowStyle Hidden -PassThru
$limit = (Get-Date).AddSeconds(35)
$window = $null
$matched = $false
try {
    do {
        Start-Sleep -Milliseconds 400
        if ($process.HasExited) { throw "App quit early, code $($process.ExitCode)" }
        $window = Get-Process -Name Liubai -ErrorAction SilentlyContinue |
            Where-Object { $_.Id -notin $oldIds -and $_.Path -eq $full -and $_.MainWindowHandle -ne 0 } |
            Where-Object { $_.Id -eq $process.Id -or $_.Parent.Id -eq $process.Id } | Select-Object -First 1
        if ($null -ne $window) {
            $root = [System.Windows.Automation.AutomationElement]::FromHandle($window.MainWindowHandle)
            $ok = $true
            foreach ($name in @('空间概览','全面扫描','AI 专清','重复文件')) {
                $condition = [System.Windows.Automation.PropertyCondition]::new(
                    [System.Windows.Automation.AutomationElement]::NameProperty, $name)
                $element = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)
                if ($null -eq $element) { $ok = $false; break }
            }
            if ($ok) { $matched = $true; break }
        }
    } until ((Get-Date) -gt $limit)
    if (-not $matched) { throw "Application UI unavailable. Title: $($window.MainWindowTitle)" }
    Write-Output "UI ready: $($window.MainWindowTitle)"
} finally {
    if ($window -and !$window.HasExited) { [void]$window.CloseMainWindow() }
    if (-not $process.WaitForExit(7000)) { throw 'Application did not exit normally' }
}
