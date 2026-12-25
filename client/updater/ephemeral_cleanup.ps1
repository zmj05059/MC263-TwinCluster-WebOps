#Requires -Version 5.1
<#
  Minecraft 26.3 无侵入运行时热注入退出清理与原样归位脚本 (PostExitCommand - v2026.12.22)
#>
param(
    [string]$InstanceDir = ""
)
$ErrorActionPreference = "SilentlyContinue"
$updaterDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientRoot = Split-Path -Parent $updaterDir
if (-not $InstanceDir) { $InstanceDir = if ($env:INST_DIR) { $env:INST_DIR } else { Join-Path $clientRoot "instances\26.3" } }

$utf8NoBom  = New-Object System.Text.UTF8Encoding($false)
$ephListTxt = Join-Path $InstanceDir "ephemeral_runtime_mods.txt"
if (Test-Path $ephListTxt) {
    [System.IO.File]::WriteAllText($ephListTxt, "", $utf8NoBom)
}

$parkDir  = Join-Path $InstanceDir "ephemeral_parked"
$parkJson = Join-Path $parkDir "parked_manifest.json"
if (Test-Path $parkJson) {
    $records = [System.IO.File]::ReadAllText($parkJson, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    foreach ($rec in @($records)) {
        if ($rec -and $rec.parked_path -and (Test-Path $rec.parked_path)) {
            Move-Item -Path $rec.parked_path -Destination $rec.original_path -Force
        }
    }
    Remove-Item $parkJson -Force
}
if (Test-Path $parkDir) {
    Remove-Item $parkDir -Recurse -Force
}
exit 0
