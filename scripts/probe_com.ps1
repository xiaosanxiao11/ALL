# InDesign 2019 COM minimal probe (ASCII only on purpose: Windows PowerShell 5.1
# reads BOM-less UTF-8 files as ANSI and chokes on multibyte characters).
# Creates a NEW document, reads properties, closes without saving.
# Never opens an existing file.

param(
    [string]$Jsx = "D:\ZHULEIYANG\AAL\scripts\probe_indesign2019.jsx",
    [string]$Log = "D:\ZHULEIYANG\AAL\outputs\实测\com_probe.log"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Log) | Out-Null
Set-Content -LiteralPath $Log -Value ("== " + (Get-Date -Format "s") + " ==") -Encoding UTF8
function W($m) { Add-Content -LiteralPath $Log -Value $m -Encoding UTF8; Write-Output $m }

$running = Get-Process -Name InDesign -ErrorAction SilentlyContinue
if ($running) {
    W "ABORT: InDesign already running; not starting automation."
    exit 3
}

$jsx = Get-Content -LiteralPath $Jsx -Raw -Encoding UTF8
W ("jsx chars = " + $jsx.Length)

$app = $null
try {
    $app = New-Object -ComObject InDesign.Application
} catch {
    W ("COM_FAIL: " + $_.Exception.Message)
    exit 4
}

W ("app.name = " + $app.Name)
W ("app.version = " + $app.Version)

$idJavascript = 1246973031
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    $ret = $app.DoScript($jsx, $idJavascript)
    W ("DoScript return: " + ($ret | Out-String).Trim())
} catch {
    W ("DoScript_FAIL: " + $_.Exception.Message)
}
$sw.Stop()
W ("DoScript ms = " + $sw.ElapsedMilliseconds)

try { W ("docs left = " + $app.Documents.Count) } catch { W "docs count unavailable" }
try { $app.Quit() } catch { W ("Quit_FAIL: " + $_.Exception.Message) }
Start-Sleep -Seconds 3
W ("InDesign still running = " + [bool](Get-Process -Name InDesign -ErrorAction SilentlyContinue))
W "DONE"
