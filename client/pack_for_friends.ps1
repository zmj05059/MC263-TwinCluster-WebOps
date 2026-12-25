#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$srcRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$parentDir = Split-Path -Parent $srcRoot
$dateTag = Get-Date -Format "yyyyMMdd"
$stagingDir = Join-Path $parentDir "_MC26.3_Share_Staging"
$outZip = Join-Path $parentDir "MC26.3-PrismLauncher12-Portable-$dateTag.zip"

Write-Host "=== 开始构建 Prism Launcher 12.0 纯净无代理极速便携整合包 ===" -ForegroundColor Cyan
Write-Host "源目录: $srcRoot"
Write-Host "输出包: $outZip"

if (Test-Path $stagingDir) { Remove-Item $stagingDir -Recurse -Force }
if (Test-Path $outZip) { Remove-Item $outZip -Force }

# 使用 robocopy 复制并自动剔除个人账号凭据、日志、个人存档、更新暂存与冗余备份目录
$excludeDirs = @(
    (Join-Path $srcRoot "logs"),
    (Join-Path $srcRoot "mods"),
    (Join-Path $srcRoot "prism_launcher_update_release"),
    (Join-Path $srcRoot "updater\ephemeral_blob_cache"),
    (Join-Path $srcRoot "updater\archived_mods"),
    (Join-Path $srcRoot "instances\26.3\ephemeral_parked"),
    (Join-Path $srcRoot "instances\26.3\minecraft\logs"),
    (Join-Path $srcRoot "instances\26.3\minecraft\saves"),
    (Join-Path $srcRoot "instances\26.3\minecraft\screenshots"),
    (Join-Path $srcRoot "instances\26.3\minecraft\xaero"),
    (Join-Path $srcRoot "instances\26.3\minecraft\XaeroWaypoints_BACKUP240807"),
    (Join-Path $srcRoot "instances\26.3\minecraft\disabled_mods"),
    (Join-Path $srcRoot "instances\26.3\minecraft\crash-reports")
)

$excludeFiles = @(
    "accounts.json",
    "last_player_name.txt",
    "usercache.json",
    "realms_persistence.json",
    "command_history.txt",
    "sync_history.log",
    "pack_for_friends.ps1",
    "【打包给朋友前点我】生成纯净分发压缩包.bat"
)

$roboArgs = @(
    $srcRoot, $stagingDir,
    "/E", "/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS",
    "/XD"
) + $excludeDirs + @("/XF") + $excludeFiles

& robocopy @roboArgs | Out-Null
if ($LASTEXITCODE -ge 8) {
    throw "robocopy 复制失败，退出码: $LASTEXITCODE"
}

if (Test-Path (Join-Path $stagingDir "accounts.json")) {
    Remove-Item (Join-Path $stagingDir "accounts.json") -Force
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

# 1. 强制将分发包中的全局与实例 JavaPath 归一化为便携相对路径、禁用自动更新重连阻塞
foreach ($cfgRel in @("prismlauncher.cfg", "instances\26.3\instance.cfg")) {
    $cfgFile = Join-Path $stagingDir $cfgRel
    if (Test-Path $cfgFile) {
        $txt = [System.IO.File]::ReadAllText($cfgFile, [System.Text.Encoding]::UTF8)
        $txt = [regex]::Replace($txt, "(?m)^JavaPath=.*$", "JavaPath=java/java-runtime-epsilon/bin/javaw.exe")
        $txt = [regex]::Replace($txt, "(?m)^LastHostname=.*$", "LastHostname=")
        $txt = [regex]::Replace($txt, "(?m)^LastOfflinePlayerName=.*$", "LastOfflinePlayerName=Player")
        $txt = [regex]::Replace($txt, "(?m)^AutoUpdate=.*$", "AutoUpdate=false")
        $txt = [regex]::Replace($txt, "(?m)^AutomaticJavaSwitch=.*$", "AutomaticJavaSwitch=false")
        [System.IO.File]::WriteAllText($cfgFile, $txt, $utf8NoBom)
    }
}
[System.IO.File]::WriteAllText((Join-Path $stagingDir "instances\26.3\ephemeral_runtime_mods.txt"), "", $utf8NoBom)

# 2. 锁定分发包 metacache 全部条目为 eternal=true，确保朋友无代理启动时绝不因缓存满 10 分钟过期而卡在海外元数据重拉
$mcCacheFile = Join-Path $stagingDir "metacache"
if (Test-Path $mcCacheFile) {
    $mcObj = [System.IO.File]::ReadAllText($mcCacheFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    foreach ($ent in $mcObj.entries) {
        $ent | Add-Member -NotePropertyName eternal -NotePropertyValue $true -Force
        $ent.PSObject.Properties.Remove("max_age")
        $ent.PSObject.Properties.Remove("current_age")
    }
    $mcJson = $mcObj | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText($mcCacheFile, $mcJson, $utf8NoBom)
}

Write-Host "正在压缩生成 $outZip（内置 JDK 25 + 全量永不过期缓存 + 5 条联机专线，请稍候约 30~60 秒）..." -ForegroundColor Yellow
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($stagingDir, $outZip, [System.IO.Compression.CompressionLevel]::Fastest, $false)

Remove-Item $stagingDir -Recurse -Force
$sizeMB = [Math]::Round((Get-Item $outZip).Length / 1MB, 1)
Write-Host "=== 打包完成！输出文件: $outZip ($sizeMB MB) ===" -ForegroundColor Green
Write-Host "已自动排除: accounts.json (个人账号凭据)、个人存档、日志；已自动固化永不过期离线元数据与 5 条多网联机入口。"
