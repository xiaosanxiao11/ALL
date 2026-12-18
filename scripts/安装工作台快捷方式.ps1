# 创建 AutoAtlasLayout 桌面快捷方式，并写入启动快捷键（默认 Ctrl+Alt+Shift+A）。
param(
    [string]$Desktop = [Environment]::GetFolderPath('Desktop'),
    [string]$Hotkey = 'Ctrl+Alt+Shift+A'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pythonw = 'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe'
$launcher = Join-Path $root 'src\aal_ui\启动工作台.py'
$icon = Join-Path $root 'assets\brand\final\AAL.ico'
$localIconDir = Join-Path $env:LOCALAPPDATA 'AAL'
$localIcon = Join-Path $localIconDir 'AAL.ico'
$lnkPath = Join-Path $Desktop 'AutoAtlasLayout.lnk'

foreach ($path in @($pythonw, $launcher, $icon)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "缺少必需文件：$path"
    }
}
if (-not (Test-Path -LiteralPath $Desktop -PathType Container)) {
    throw "桌面目录不存在：$Desktop"
}
New-Item -ItemType Directory -Force -Path $localIconDir | Out-Null
# 资源管理器对 D:\ZHULEIYANG 下的独立 .ico 作为快捷方式图标会回退为空白页；
# 复制到本地应用数据目录后，快捷方式可以正常显示 AAL 图标。
Copy-Item -LiteralPath $icon -Destination $localIcon -Force

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnkPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '-X utf8 "' + $launcher + '"'
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = $localIcon + ',0'
$shortcut.Description = 'AutoAtlasLayout'
$shortcut.Hotkey = $Hotkey
$shortcut.WindowStyle = 1
$shortcut.Save()

$check = $shell.CreateShortcut($lnkPath)
Write-Output ('已创建：' + $lnkPath)
Write-Output ('目标：' + $check.TargetPath + ' ' + $check.Arguments)
Write-Output ('工作目录：' + $check.WorkingDirectory)
Write-Output ('图标：' + $check.IconLocation)
Write-Output ('快捷键：' + $check.Hotkey)
