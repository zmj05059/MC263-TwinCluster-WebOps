#Requires -Version 5.1
<#
  Minecraft 26.3 客户端关键文件强校验与残缺包精准修复热更新器 (v2026.12.22)
  核心特性：
    1. 三通道高可用择优拉取（樱花穿透 IPv4 IP-TLS -> 家庭原生 IPv6 -> 阿里云 ECS 备用镜像）
    2. 主备双 RSA-2048 非对称密钥鉴权（默认主密钥弃用时自动零配置切换备用密钥）
    3. 关键文件分级强校验与残缺/陈旧整合包精准收敛修复：
       - 自动恢复损坏的 JAR、清理半截临时文件、归档同 mod_id 旧版本冲突模组与未受管残留模组（支持 keep_custom_mods.txt 白名单）
       - 自动修复实例核心基线（mmc-pack.json、instance.cfg 无侵入运行时钩子、国内皮肤站配置、五线 servers.dat）
       - 同步完成后对所有 critical 关键核心文件执行 100% 二次字节大小与 SHA-256 完整性终检门禁！
#>
param(
    [switch]$SilentCheckOnly,
    [switch]$NonInteractive,
    [string]$OverrideChannelsJson = ""
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }

$updaterDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientRoot = Split-Path -Parent $updaterDir
$instDir    = Join-Path $clientRoot "instances\26.3"
$mcDir      = Join-Path $instDir "minecraft"
$modsDir    = Join-Path $mcDir "mods"
$keysFile   = Join-Path $updaterDir "client_auth_keys.json"
$keepFile   = Join-Path $updaterDir "keep_custom_mods.txt"

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "  Minecraft 26.3 客户端关键文件强校验与精准修复同步器 (v2026.12.22)" -ForegroundColor Cyan
Write-Host "  机制：三通道高可用 | 主备双RSA-2048验签 | 残缺/旧版整合包全量基线校准" -ForegroundColor DarkCyan
Write-Host "=================================================================="

if (-not (Test-Path $keysFile)) {
    Write-Host "[错误] 未找到本机专属更新密钥凭证文件: $keysFile" -ForegroundColor Red
    Write-Host "       必须在完整解压的整合包目录内运行本脚本才可触发安全同步！" -ForegroundColor Yellow
    exit 1
}

if (Get-Process -Name "javaw","java" -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*$clientRoot*" }) {
    Write-Host "[提示] 检测到当前整合包的 Minecraft 游戏窗口正在运行中！" -ForegroundColor Yellow
    Write-Host "       为防止 Windows 文件占用锁导致模组替换不完整，请先关闭游戏窗口后再运行一键更新。" -ForegroundColor Yellow
    exit 2
}

# 若上次存在异常断电遗留的临时停放文件，先无损归位后再做完整校准
$cleanupScript = Join-Path $updaterDir "ephemeral_cleanup.ps1"
if (Test-Path $cleanupScript) {
    try { & $cleanupScript | Out-Null } catch {}
}

$cfg = [System.IO.File]::ReadAllText($keysFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
$channels = if ($OverrideChannelsJson) { $OverrideChannelsJson | ConvertFrom-Json } else { $cfg.channels }

function New-RsaFromJsonParams($pObj, [bool]$includePrivate) {
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider
    $rp  = New-Object System.Security.Cryptography.RSAParameters
    $rp.Modulus  = [Convert]::FromBase64String($pObj.Modulus)
    $rp.Exponent = [Convert]::FromBase64String($pObj.Exponent)
    if ($includePrivate) {
        $rp.D        = [Convert]::FromBase64String($pObj.D)
        $rp.P        = [Convert]::FromBase64String($pObj.P)
        $rp.Q        = [Convert]::FromBase64String($pObj.Q)
        $rp.DP       = [Convert]::FromBase64String($pObj.DP)
        $rp.DQ       = [Convert]::FromBase64String($pObj.DQ)
        $rp.InverseQ = [Convert]::FromBase64String($pObj.InverseQ)
    }
    $rsa.ImportParameters($rp)
    return $rsa
}

$sha256Oid = [System.Security.Cryptography.CryptoConfig]::MapNameToOID("SHA256")
$activeKeySlot = "primary"
$keyObj = $cfg.primary_key
$clientRsa = New-RsaFromJsonParams $keyObj.rsa_params $true
$pubVerifyRsa = New-RsaFromJsonParams $cfg.server_publisher_public_key.rsa_params $false

function Invoke-SignedUpdaterRequest([string]$baseUrl, [string]$apiPath, [string]$outFile = "", [int]$timeoutSec = 15) {
    $ts = [int]([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())
    $nonce = [guid]::NewGuid().ToString("N").Substring(0, 16)
    $kid = $script:keyObj.key_id
    $canonical = "MCUPD-v1|$kid|$ts|$nonce|GET|$apiPath"
    $cBytes = [System.Text.Encoding]::UTF8.GetBytes($canonical)
    $sigB64 = [Convert]::ToBase64String($script:clientRsa.SignData($cBytes, $sha256Oid))

    $req = [System.Net.HttpWebRequest]::Create($baseUrl.TrimEnd('/') + $apiPath)
    $req.Method = "GET"
    $req.Proxy  = $null
    $req.Timeout = $timeoutSec * 1000
    $req.ReadWriteTimeout = 60000
    $req.UserAgent = "MCEdgeClientUpdater/20261222"
    $req.Headers.Add("X-MC-KeyId", $kid)
    $req.Headers.Add("X-MC-Timestamp", $ts.ToString())
    $req.Headers.Add("X-MC-Nonce", $nonce)
    $req.Headers.Add("X-MC-Signature", $sigB64)

    try {
        $resp = $req.GetResponse()
        try {
            $st = $resp.GetResponseStream()
            if ($outFile) {
                $parent = Split-Path -Parent $outFile
                if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
                $fs = [System.IO.File]::Open($outFile, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
                try { $st.CopyTo($fs) } finally { $fs.Close() }
                return @{ ok = $true; status = 200 }
            } else {
                $sr = New-Object System.IO.StreamReader($st, [System.Text.Encoding]::UTF8)
                $body = $sr.ReadToEnd()
                return @{ ok = $true; status = 200; body = $body }
            }
        } finally {
            $resp.Close()
        }
    } catch [System.Net.WebException] {
        $wresp = $_.Exception.Response
        if ($wresp -ne $null) {
            $code = [int]$wresp.StatusCode
            $errSr = New-Object System.IO.StreamReader($wresp.GetResponseStream(), [System.Text.Encoding]::UTF8)
            $errTxt = $errSr.ReadToEnd()
            $wresp.Close()
            if ($code -eq 401 -and $errTxt -match "KEY_DEPRECATED" -and $script:activeKeySlot -eq "primary") {
                Write-Host "  [密钥无缝切换] 服务端已将默认主公私钥标记为弃用，正在自动启用内置【备用公私钥 (backup)】重新签名握手..." -ForegroundColor Yellow
                $script:activeKeySlot = "backup"
                $script:keyObj = $cfg.backup_key
                $script:clientRsa = New-RsaFromJsonParams $script:keyObj.rsa_params $true
                return Invoke-SignedUpdaterRequest -baseUrl $baseUrl -apiPath $apiPath -outFile $outFile -timeoutSec $timeoutSec
            }
            return @{ ok = $false; status = $code; error = $errTxt }
        }
        return @{ ok = $false; status = 0; error = $_.Exception.Message }
    }
}

function Get-FileSha256Lower([string]$p) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $fs = [System.IO.File]::OpenRead($p)
    try {
        $h = $sha.ComputeHash($fs)
        return ([BitConverter]::ToString($h) -replace '-', '').ToLowerInvariant()
    } finally {
        $fs.Close()
        $sha.Dispose()
    }
}

function Get-LocalJarModMeta([string]$jarPath) {
    try {
        $len = (Get-Item $jarPath).Length
        if ($len -lt 64) { return @{ valid = $false; mod_id = "" } }
        $za = [System.IO.Compression.ZipFile]::OpenRead($jarPath)
        try {
            $ent = $za.GetEntry("fabric.mod.json")
            if (-not $ent) { return @{ valid = $true; mod_id = "" } }
            $sr = New-Object System.IO.StreamReader($ent.Open(), [System.Text.Encoding]::UTF8)
            try { $raw = $sr.ReadToEnd() } finally { $sr.Close() }
            if ($raw -match '"id"\s*:\s*"([^"]+)"') {
                return @{ valid = $true; mod_id = $Matches[1] }
            }
            return @{ valid = $true; mod_id = "" }
        } finally {
            $za.Dispose()
        }
    } catch {
        return @{ valid = $false; mod_id = "" }
    }
}

function Resolve-EffectiveChannelUrl([string]$effUrl) {
    if ($effUrl -match "^https?://(frp-[a-z0-9.-]+):(\d+)") {
        $sHost = $Matches[1]
        $sPort = $Matches[2]
        $realIp = $null
        try {
            $aRec = Resolve-DnsName $sHost -Type A -Server "223.5.5.5" -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1
            if ($aRec -and $aRec.IPAddress) { $realIp = $aRec.IPAddress }
        } catch {}
        if (-not $realIp) {
            try {
                $ip4 = [System.Net.Dns]::GetHostAddresses($sHost) | Where-Object { $_.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork } | Select-Object -First 1
                if ($ip4) { $realIp = $ip4.IPAddressToString }
            } catch {}
        }
        if ($realIp) { return "https://${realIp}:$sPort" }
    }
    if ($effUrl -match "^http://([a-z0-9.-]+\.[a-z]{2,}):(\d+)") {
        $dHost = $Matches[1]
        $uPort = $Matches[2]
        if ($dHost -notmatch "^\d+\.\d+\.\d+\.\d+$") {
            try {
                $v6Rec = Resolve-DnsName $dHost -Type AAAA -Server "223.5.5.5" -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1
                if ($v6Rec -and $v6Rec.IPAddress) { return "http://[$($v6Rec.IPAddress)]:$uPort" }
            } catch {}
        }
    }
    return $effUrl
}

# 1. 按三通道优先级探测并拉取服务端签名更新清单
$manifest = $null
$healthyChannels = @()

foreach ($ch in $channels) {
    $effUrl = Resolve-EffectiveChannelUrl $ch.base_url
    $chEff = [PSCustomObject]@{ id = $ch.id; name = $ch.name; base_url = $effUrl }
    Write-Host ("-> 正在尝试 [{0}] ({1}) ..." -f $chEff.name, $chEff.base_url) -ForegroundColor Gray
    $res = Invoke-SignedUpdaterRequest -baseUrl $chEff.base_url -apiPath "/updater/v1/manifest" -timeoutSec 5
    if ($res.ok) {
        try {
            $mCandidate = $res.body | ConvertFrom-Json
            $entriesSummary = (@($mCandidate.files) | ForEach-Object { "$($_.rel_path):$($_.sha256):$($_.size):$($_.policy)" }) -join ";"
            $removedSummary = (@($mCandidate.removed_mods)) -join ","
            $mHash = [System.Security.Cryptography.SHA256]::Create().ComputeHash([System.Text.Encoding]::UTF8.GetBytes("$entriesSummary|$removedSummary"))
            $mHashHex = ([BitConverter]::ToString($mHash) -replace '-', '').ToLowerInvariant()
            $mCanonical = "MCMANIFEST-v1|$($mCandidate.release_version)|$($mCandidate.published_at)|$mHashHex"
            $mSigBytes = [Convert]::FromBase64String($mCandidate.publisher_sig)
            $sigValid = $pubVerifyRsa.VerifyData([System.Text.Encoding]::UTF8.GetBytes($mCanonical), $sha256Oid, $mSigBytes)
            if (-not $sigValid) {
                Write-Host "   [安全拦截] 该通道返回的清单未通过服务端发布公钥验签，已拒绝采用！" -ForegroundColor Red
                continue
            }
            $healthyChannels += $chEff
            if (-not $manifest) {
                $manifest = $mCandidate
                Write-Host ("   [连接成功 & 验签通过] 认证密钥: {0} | 服务端最新发行版: {1} ({2})" -f $script:keyObj.key_id, $manifest.release_version, $manifest.published_at) -ForegroundColor Green
            }
        } catch {
            Write-Host ("   [解析失败] {0}" -f $_.Exception.Message) -ForegroundColor DarkYellow
        }
    } else {
        Write-Host ("   [通道暂不可达] 状态={0} 原因={1}" -f $res.status, $res.error) -ForegroundColor DarkGray
    }
}

if (-not $manifest) {
    Write-Host "`n[失败] 三条更新通道（樱花穿透 / 家庭原生IPv6 / 阿里云备用节点）当前均未能拉取到有效签名清单，请检查网络连接。" -ForegroundColor Red
    exit 3
}

if ($manifest.release_notes) {
    Write-Host "`n[本次发行说明] $($manifest.release_notes)" -ForegroundColor Cyan
}

if (-not (Test-Path $modsDir)) { New-Item -ItemType Directory -Path $modsDir -Force | Out-Null }

# 2. 深度扫描本地 mods/ 目录：清理半截残留文件、损坏 JAR、同 mod_id 历史版本冲突及旧整合包废弃模组
$customKeepSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
if (Test-Path $keepFile) {
    Get-Content $keepFile -Encoding UTF8 | ForEach-Object {
        $ln = $_.Trim()
        if ($ln -and -not $ln.StartsWith("#")) { [void]$customKeepSet.Add($ln) }
    }
}

$expectedModByFile = @{}
$expectedModIds    = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
foreach ($f in $manifest.files) {
    if ($f.rel_path -like "instances/26.3/minecraft/mods/*.jar") {
        $fn = [System.IO.Path]::GetFileName($f.rel_path)
        $expectedModByFile[$fn.ToLowerInvariant()] = $f
        if ($f.PSObject.Properties["mod_id"] -and $f.mod_id) {
            [void]$expectedModIds.Add([string]$f.mod_id)
        }
    }
}

$archiveDir = Join-Path $mcDir ("disabled_mods\reconciled_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
$archivedCount = 0

function Move-ToReconcileArchive([string]$srcFile, [string]$reasonTag) {
    if (-not (Test-Path $archiveDir)) { New-Item -ItemType Directory -Path $archiveDir -Force | Out-Null }
    $baseName = [System.IO.Path]::GetFileName($srcFile)
    $dst = Join-Path $archiveDir $baseName
    if (Test-Path $dst) { $dst = Join-Path $archiveDir ("dup_" + [guid]::NewGuid().ToString("N").Substring(0,6) + "_" + $baseName) }
    Move-Item -Path $srcFile -Destination $dst -Force
    Write-Host ("  [旧包清理/{0}] {1} -> disabled_mods\" -f $reasonTag, $baseName) -ForegroundColor Yellow
    $script:archivedCount++
}

# 清理曾中断下载留下的 *.updating_tmp
Get-ChildItem -Path $instDir -Filter "*.updating_tmp" -Recurse -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

# 检查显式下线列表 + 全目录未受管/损坏/同 mod_id 旧版本模组
$removedExplicit = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
foreach ($r in $manifest.removed_mods) { if ($r) { [void]$removedExplicit.Add([System.IO.Path]::GetFileName($r)) } }

if (-not $SilentCheckOnly) {
    foreach ($jf in (Get-ChildItem -Path $modsDir -Filter "*.jar" -File -ErrorAction SilentlyContinue)) {
        $fnLower = $jf.Name.ToLowerInvariant()
        if ($customKeepSet.Contains($jf.Name)) { continue }

        $meta = Get-LocalJarModMeta $jf.FullName
        if (-not $meta.valid) {
            Move-ToReconcileArchive $jf.FullName "损坏JAR隔离"
            continue
        }
        if ($removedExplicit.Contains($jf.Name)) {
            Move-ToReconcileArchive $jf.FullName "服务端已下线"
            continue
        }
        if (-not $expectedModByFile.ContainsKey($fnLower)) {
            if ($meta.mod_id -and $expectedModIds.Contains($meta.mod_id)) {
                Move-ToReconcileArchive $jf.FullName ("旧版同ID冲突:" + $meta.mod_id)
            } else {
                Move-ToReconcileArchive $jf.FullName "旧版未受管残留"
            }
        }
    }
}

# 3. 按【关键核心文件 (critical) 优先 -> 可选体验文件 (optional) 次之】校验字节长度与 SHA-256
$critMissing = @()
$optMissing  = @()
$upToDateCount = 0

foreach ($item in $manifest.files) {
    $rel = $item.rel_path -replace '/', '\'
    if ($rel.Contains("..") -or [System.IO.Path]::IsPathRooted($rel)) { continue }
    $tier = if ($item.PSObject.Properties["tier"] -and $item.tier) { [string]$item.tier } else { "critical" }
    $localTarget = Join-Path $clientRoot $rel

    if (Test-Path $localTarget) {
        if ($item.policy -eq "if_missing" -and (Get-Item $localTarget).Length -gt 0) {
            $upToDateCount++
            continue
        }
        $localLen = (Get-Item $localTarget).Length
        if ($localLen -eq [int64]$item.size) {
            $localSha = Get-FileSha256Lower $localTarget
            if ($localSha -eq $item.sha256.ToLowerInvariant()) {
                $upToDateCount++
                continue
            }
        }
    }
    if ($tier -eq "critical") { $critMissing += $item } else { $optMissing += $item }
}

$toDownload = @($critMissing) + @($optMissing)

if ($SilentCheckOnly) {
    Write-Host ("检测结果：关键核心待修复 {0} 项，可选体验待更新 {1} 项。" -f $critMissing.Count, $optMissing.Count)
    exit 0
}

$dlSuccess = 0
if ($toDownload.Count -gt 0) {
    Write-Host ("`n发现 {0} 项文件待精准修复/同步（其中关键核心文件 {1} 项，可选体验文件 {2} 项；本地已一致 {3} 项）：" -f $toDownload.Count, $critMissing.Count, $optMissing.Count, $upToDateCount) -ForegroundColor Yellow

    foreach ($item in $toDownload) {
        $rel = $item.rel_path -replace '/', '\'
        $tier = if ($item.PSObject.Properties["tier"] -and $item.tier) { [string]$item.tier } else { "critical" }
        $badge = if ($tier -eq "critical") { "[关键核心]" } else { "[体验增强]" }
        $localTarget = Join-Path $clientRoot $rel
        $tmpTarget = $localTarget + ".updating_tmp"
        $sizeKB = [Math]::Max(1, [Math]::Round($item.size / 1024, 1))
        Write-Host ("  -> {0} 同步: {1} ({2} KB) ..." -f $badge, $item.rel_path, $sizeKB) -NoNewline

        $encodedRel = ($item.rel_path.Split('/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/'
        $apiFileUrl = "/updater/v1/file/" + $encodedRel
        $gotIt = $false

        $tryList = $healthyChannels + ($channels | Where-Object { $healthyChannels.id -notcontains $_.id } | ForEach-Object {
            [PSCustomObject]@{ id = $_.id; name = $_.name; base_url = (Resolve-EffectiveChannelUrl $_.base_url) }
        })
        foreach ($ch in $tryList) {
            $dlRes = Invoke-SignedUpdaterRequest -baseUrl $ch.base_url -apiPath $apiFileUrl -outFile $tmpTarget -timeoutSec 45
            if ($dlRes.ok -and (Test-Path $tmpTarget)) {
                $gotLen = (Get-Item $tmpTarget).Length
                $gotSha = Get-FileSha256Lower $tmpTarget
                if ($gotLen -eq [int64]$item.size -and $gotSha -eq $item.sha256.ToLowerInvariant()) {
                    $parentDir = Split-Path -Parent $localTarget
                    if (-not (Test-Path $parentDir)) { New-Item -ItemType Directory -Path $parentDir -Force | Out-Null }
                    Move-Item -Path $tmpTarget -Destination $localTarget -Force
                    Unblock-File -Path $localTarget -ErrorAction SilentlyContinue
                    Write-Host (" [完成 via {0}]" -f $ch.id) -ForegroundColor Green
                    $gotIt = $true
                    $dlSuccess++
                    break
                } else {
                    Remove-Item $tmpTarget -Force -ErrorAction SilentlyContinue
                }
            }
        }
        if (-not $gotIt) {
            Write-Host " [失败: 三通道哈希校验均未通过]" -ForegroundColor Red
            throw "同步文件 $($item.rel_path) 失败，请稍后重试。"
        }
    }
}

# 4. 自动校准旧整合包的 instance.cfg 便携路径与无侵入运行时关键防崩溃钩子 + metacache 永不过期标记
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$instCfgPath = Join-Path $instDir "instance.cfg"
if (Test-Path $instCfgPath) {
    $ic = [System.IO.File]::ReadAllText($instCfgPath, [System.Text.Encoding]::UTF8)
    $ic = [regex]::Replace($ic, "(?m)^JavaPath=.*$", "JavaPath=java/java-runtime-epsilon/bin/javaw.exe")
    $ic = [regex]::Replace($ic, "(?m)^OverrideCommands=.*$", "OverrideCommands=true")
    $preCmd  = 'PreLaunchCommand="powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"$INST_DIR/../../updater/ephemeral_launch_guard.ps1\""'
    $postCmd = 'PostExitCommand="powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"$INST_DIR/../../updater/ephemeral_cleanup.ps1\""'
    $ic = [regex]::Replace($ic, "(?m)^PreLaunchCommand=.*$", $preCmd)
    $ic = [regex]::Replace($ic, "(?m)^PostExitCommand=.*$", $postCmd)
    if ($ic -notmatch "ephemeral_runtime_mods\.txt") {
        $ic = [regex]::Replace($ic, '(?m)^JvmArgs="(.*)"$', 'JvmArgs="$1 -Dfabric.addMods=@../ephemeral_runtime_mods.txt"')
    }
    [System.IO.File]::WriteAllText($instCfgPath, $ic, $utf8NoBom)
}
$ephListFile = Join-Path $instDir "ephemeral_runtime_mods.txt"
[System.IO.File]::WriteAllText($ephListFile, "", $utf8NoBom)

# 4b. 无损自动启用 20270102 新增置顶东亚时尚角色美化包与全模组母语精校汉化包（保留玩家原有按键/画质/FOV设置，且仅首次自动挂载）
$optsTxtPath = Join-Path $mcDir "options.txt"
$rpMarker    = Join-Path $mcDir ".rp_20270102_enabled"
$newOverlayPacks = @(
    "file/【置顶东亚时尚角色生物美化包】舒服细致叠加皮肤替换.zip",
    "file/【置顶母语精校汉化包】全模组方块物品与视频设置完整中文.zip"
)
if ((Test-Path $optsTxtPath) -and -not (Test-Path $rpMarker)) {
    try {
        $optRaw = [System.IO.File]::ReadAllText($optsTxtPath, [System.Text.Encoding]::UTF8)
        if ($optRaw -match '(?m)^resourcePacks:\[(.*)\]\r?$') {
            $inner = $Matches[1]
            $changedRp = $false
            foreach ($pe in $newOverlayPacks) {
                $zipRel = Join-Path $mcDir ("resourcepacks\" + ($pe -replace '^file/', ''))
                if ((Test-Path $zipRel) -and ($inner -notlike "*$pe*")) {
                    $quoted = '"' + $pe + '"'
                    if ($inner -match '"file/【置顶护眼字体包】[^"]+"') {
                        $fontTag = $Matches[0]
                        $inner = $inner.Replace($fontTag, "$quoted,$fontTag")
                    } elseif ([string]::IsNullOrWhiteSpace($inner)) {
                        $inner = $quoted
                    } else {
                        $inner = "$inner,$quoted"
                    }
                    $changedRp = $true
                }
            }
            if ($changedRp) {
                $optRaw = [regex]::Replace($optRaw, '(?m)^resourcePacks:\[.*\](\r?)$', ('resourcePacks:[' + $inner + ']$1'))
                [System.IO.File]::WriteAllText($optsTxtPath, $optRaw, $utf8NoBom)
                Write-Host "  [体验增强] 已无损在 options.txt 中置顶启用【全模组母语汉化包】与【东亚时尚角色美化包】！" -ForegroundColor Cyan
            }
            [System.IO.File]::WriteAllText($rpMarker, "20270102", $utf8NoBom)
        }
    } catch {}
}

$mcCacheFile = Join-Path $clientRoot "metacache"
if (Test-Path $mcCacheFile) {
    try {
        $m = [System.IO.File]::ReadAllText($mcCacheFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        $chg = $false
        foreach ($e in $m.entries) {
            if (-not $e.eternal) {
                $e | Add-Member -NotePropertyName eternal -NotePropertyValue $true -Force
                $e.PSObject.Properties.Remove("max_age")
                $e.PSObject.Properties.Remove("current_age")
                $chg = $true
            }
        }
        if ($chg) {
            [System.IO.File]::WriteAllText($mcCacheFile, ($m | ConvertTo-Json -Depth 6), $utf8NoBom)
        }
    } catch {}
}

# 5. 关键核心文件 (critical) 二次全量 SHA-256 终检门禁（确保再陈旧/残缺的整合包也 100% 精准收敛到最新基线）
$critTotal = 0
$critPassed = 0
$critFailedList = @()

foreach ($item in $manifest.files) {
    $tier = if ($item.PSObject.Properties["tier"] -and $item.tier) { [string]$item.tier } else { "critical" }
    if ($tier -ne "critical") { continue }
    $critTotal++
    $localTarget = Join-Path $clientRoot ($item.rel_path -replace '/', '\')
    if (-not (Test-Path $localTarget)) {
        $critFailedList += $item.rel_path
        continue
    }
    if ($item.policy -eq "if_missing") {
        if ((Get-Item $localTarget).Length -gt 0) { $critPassed++ } else { $critFailedList += $item.rel_path }
        continue
    }
    if ((Get-Item $localTarget).Length -eq [int64]$item.size -and (Get-FileSha256Lower $localTarget) -eq $item.sha256.ToLowerInvariant()) {
        $critPassed++
    } else {
        $critFailedList += $item.rel_path
    }
}

if ($critFailedList.Count -gt 0) {
    Write-Host ("[关键文件校验未通过] 以下关键核心文件缺失或哈希不符: " + ($critFailedList -join ", ")) -ForegroundColor Red
    exit 4
}

# 既然本地已全量更新到最新发行版，顺带清空不再需要的运行时临时缓存包以节省磁盘空间
$runtimeBlobCache = Join-Path $updaterDir "ephemeral_blob_cache"
if (Test-Path $runtimeBlobCache) { Remove-Item $runtimeBlobCache -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host ("`n=== 关键基线校验 {0}/{0} (100%) 通过！本次修复/更新 {1} 项，清理旧残留 {2} 项 | 当前发行版: {3} ===" -f $critPassed, $dlSuccess, $archivedCount, $manifest.release_version) -ForegroundColor Green
if (-not $NonInteractive) {
    Write-Host "现在可以直接打开启动器畅玩重工业核电主服与跨端互通服了！" -ForegroundColor Cyan
}
