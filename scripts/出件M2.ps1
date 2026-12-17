# M2 出件（PowerShell 7）：注入全局 AAL 路径 → COM DoScript → 读回读文件
# 只新建文档，不打开任何已有文件；保存到 outputs\M2实测 内。
param(
    [string]$Data = "D:\ZHULEIYANG\AAL\outputs\M2实测\出件数据.json",
    [string]$Jsx  = "D:\ZHULEIYANG\AAL\scripts\出件M2.jsx",
    [string]$Indd = "D:\ZHULEIYANG\AAL\outputs\M2实测\中试基地_M2.indd",
    [string]$Back = "D:\ZHULEIYANG\AAL\outputs\M2实测\回读.json",
    [string]$Log  = "D:\ZHULEIYANG\AAL\outputs\M2实测\m2_build.log"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Log) | Out-Null
function W($m){ Add-Content -LiteralPath $Log -Value $m -Encoding utf8; Write-Output $m }
W ("== M2 build " + (Get-Date -Format s) + " ==")
$running = Get-Process -Name InDesign -ErrorAction SilentlyContinue
if (-not $running) { W "ABORT: InDesign not running (launch it first)"; exit 3 }

$jsx = Get-Content -LiteralPath $Jsx -Raw -Encoding utf8
$global = @"
global.AAL = {
  data: new File("$($Data -replace '\\','/')"),
  indd: new File("$($Indd -replace '\\','/')"),
  back: new File("$($Back -replace '\\','/')"),
  log:  new File("$($Log -replace '\\','/')")
};
"@
try { $app = New-Object -ComObject InDesign.Application } catch { W ("COM_FAIL: " + $_.Exception.Message); exit 4 }
W ("app.version = " + $app.Version)
W ("docs before = " + $app.Documents.Count)
try { $app.DoScript($global + $jsx, 1246973031) } catch { W ("DoScript_FAIL: " + $_.Exception.Message) }
Start-Sleep -Seconds 3
W ("docs after = " + $app.Documents.Count)
W ("indd exists = " + (Test-Path -LiteralPath $Indd))
if (Test-Path -LiteralPath $Back) { W ("readback bytes = " + (Get-Item -LiteralPath $Back).Length) }
W "DONE"
