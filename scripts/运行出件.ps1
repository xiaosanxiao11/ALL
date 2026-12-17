# Run an InDesign JSX file through COM. Paths must be absolute.
# Usage: pwsh -NoProfile -ExecutionPolicy Bypass -File 运行出件.ps1 -Jsx <path> [-Log <path>]
param(
    [Parameter(Mandatory = $true)][string]$Jsx,
    [string]$Log = ""
)
$ErrorActionPreference = "Stop"
if ([string]::IsNullOrEmpty($Log)) {
    $Log = [System.IO.Path]::ChangeExtension($Jsx, ".ps.log")
}
function W($m) {
    Add-Content -LiteralPath $Log -Value $m -Encoding utf8
    Write-Output $m
}
W ("== run-jsx " + (Get-Date -Format s) + " ==")
if (-not (Test-Path -LiteralPath $Jsx)) { W "ABORT: jsx not found"; exit 2 }
$running = Get-Process -Name InDesign -ErrorAction SilentlyContinue
if (-not $running) { W "ABORT: InDesign not running (start it first)"; exit 3 }
$code = Get-Content -LiteralPath $Jsx -Raw -Encoding utf8
try { $app = New-Object -ComObject InDesign.Application } catch { W ("COM_FAIL: " + $_.Exception.Message); exit 4 }
W ("app.version = " + $app.Version)
W ("docs before = " + $app.Documents.Count)
try { $app.DoScript($code, 1246973031) } catch { W ("DoScript_FAIL: " + $_.Exception.Message); exit 5 }
Start-Sleep -Seconds 4
W ("docs after = " + $app.Documents.Count)
W "DONE"
exit 0
