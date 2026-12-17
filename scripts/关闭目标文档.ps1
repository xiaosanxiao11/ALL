# Close the InDesign document that occupies -TargetPath, without saving.
# ASCII only (Windows PowerShell 5.1 reads BOM-less UTF-8 as ANSI).
#
# Safety:
#   - Only a document whose FullName exactly equals -TargetPath is considered.
#     Every other open document is left untouched.
#   - If that document has unsaved changes (Modified = true) it is NOT closed;
#     the script exits 3 so the caller can stop instead of discarding edits.
#   - Never saves anything.
#
# Exit codes: 0 = free (nothing open, or closed)  3 = target open with edits
#             4 = COM unavailable                 5 = close failed
param(
    [Parameter(Mandatory = $true)][string]$TargetPath
)
$ErrorActionPreference = "Continue"

try {
    $app = New-Object -ComObject InDesign.Application
} catch {
    Write-Output ("COM_FAIL: " + $_.Exception.Message)
    exit 4
}

$want = $TargetPath.Replace("\", "/").ToLower()
$count = 0
try { $count = $app.Documents.Count } catch { $count = 0 }
Write-Output ("docs = " + $count)

$hitIndex = 0
$hitName = ""
$hitModified = $false
for ($i = 1; $i -le $count; $i++) {
    $d = $app.Documents.Item($i)
    $p = ""
    try { $p = [string]$d.FullName } catch { $p = "" }
    if ($p -eq "") { continue }
    if ($p.Replace("\", "/").ToLower() -ne $want) { continue }
    $hitIndex = $i
    try { $hitName = [string]$d.Name } catch { $hitName = "?" }
    try { $hitModified = [bool]$d.Modified } catch { $hitModified = $false }
    break
}

if ($hitIndex -eq 0) {
    Write-Output "TARGET_NOT_OPEN"
    exit 0
}

if ($hitModified) {
    Write-Output ("TARGET_MODIFIED name='" + $hitName + "'")
    exit 3
}

$idNo = 1852776480   # SaveOptions.NO
try {
    $app.Documents.Item($hitIndex).Close($idNo)
} catch {
    Write-Output ("CLOSE_FAIL: " + $_.Exception.Message)
    exit 5
}
$left = 0
try { $left = $app.Documents.Count } catch { $left = -1 }
Write-Output ("CLOSED_NO_SAVE name='" + $hitName + "' remaining=" + $left)
exit 0
