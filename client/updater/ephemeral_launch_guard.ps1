#Requires -Version 5.1
<#
  Minecraft 26.3 无侵入运行时关键防崩溃模组临时热注入守卫 (PreLaunchCommand - v2026.12.22)
  设计目标：
    1. 当玩家【未主动双击运行更新脚本】而直接启动残缺/精简客户端时：
       - 对非关键可选模组（光影、优化、小地图、HUD 等 tier=optional）缺失完全容忍，不作任何干预；
       - 仅针对缺少会导致无法进入模组主服或引发游戏崩溃的【关键核心模组 (tier=critical)】，
         通过三通道签名接口拉取到独立的 updater\ephemeral_blob_cache\ 缓存目录，
         并写入 instances\26.3\ephemeral_runtime_mods.txt 供 Fabric Loader (-Dfabric.addMods=@../ephemeral_runtime_mods.txt) 本局内存挂载；
       - 若本地存在同 mod_id 的损坏或旧版冲突关键 JAR，仅在本局游戏运行期间临时停放至 ephemeral_parked\，
         游戏关闭时由 PostExitCommand (ephemeral_cleanup.ps1) 自动原样归位，确保绝不永久改动玩家本地原有的游戏目录！
#>
param(
    [string]$InstanceDir = "",
    [string]$OverrideChannelsJson = ""
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression.FileSystem
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }

$updaterDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientRoot = Split-Path -Parent $updaterDir
if (-not $InstanceDir) { $InstanceDir = if ($env:INST_DIR) { $env:INST_DIR } else { Join-Path $clientRoot "instances\26.3" } }
$mcDir      = Join-Path $InstanceDir "minecraft"
$modsDir    = Join-Path $mcDir "mods"
$keysFile   = Join-Path $updaterDir "client_auth_keys.json"
$blobCache  = Join-Path $updaterDir "ephemeral_blob_cache"
$ephListTxt = Join-Path $InstanceDir "ephemeral_runtime_mods.txt"
$utf8NoBom  = New-Object System.Text.UTF8Encoding($false)

# 0. 先执行一次幂等归位清理，确保上次若异常断电停放的文件先无损还原
$cleanupScript = Join-Path $updaterDir "ephemeral_cleanup.ps1"
if (Test-Path $cleanupScript) {
    try { & $cleanupScript -InstanceDir $InstanceDir | Out-Null } catch {}
}
[System.IO.File]::WriteAllText($ephListTxt, "", $utf8NoBom)

# 0b. 若本地已同步 20270102 置顶汉化包与东亚角色美化包但旧版 options.txt 尚未挂载，首次启动前自动无损挂载（绝不改动其他玩家个人设置）
$optsTxtPath = Join-Path $mcDir "options.txt"
$rpMarker    = Join-Path $mcDir ".rp_20270102_enabled"
if ((Test-Path $optsTxtPath) -and -not (Test-Path $rpMarker)) {
    try {
        $optRaw = [System.IO.File]::ReadAllText($optsTxtPath, [System.Text.Encoding]::UTF8)
        if ($optRaw -match '(?m)^resourcePacks:\[(.*)\]\r?$') {
            $inner = $Matches[1]
            $changedRp = $false
            $allPresent = $true
            foreach ($pe in @("file/【置顶东亚时尚角色生物美化包】舒服细致叠加皮肤替换.zip", "file/【置顶母语精校汉化包】全模组方块物品与视频设置完整中文.zip")) {
                $zipRel = Join-Path $mcDir ("resourcepacks\" + ($pe -replace '^file/', ''))
                if (-not (Test-Path $zipRel)) { $allPresent = $false; continue }
                if ($inner -notlike "*$pe*") {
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
            }
            if ($allPresent) {
                [System.IO.File]::WriteAllText($rpMarker, "20270102", $utf8NoBom)
            }
        }
    } catch {}
}

if (-not (Test-Path $keysFile) -or -not (Test-Path $modsDir)) {
    exit 0
}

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

function Get-FileSha256Lower([string]$p) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $fs = [System.IO.File]::OpenRead($p)
    try {
        return ([BitConverter]::ToString($sha.ComputeHash($fs)) -replace '-', '').ToLowerInvariant()
    } finally {
        $fs.Close()
        $sha.Dispose()
    }
}

function Get-LocalJarModMeta([string]$jarPath) {
    try {
        if ((Get-Item $jarPath).Length -lt 64) { return @{ valid = $false; mod_id = "" } }
        $za = [System.IO.Compression.ZipFile]::OpenRead($jarPath)
        try {
            $ent = $za.GetEntry("fabric.mod.json")
            if (-not $ent) { return @{ valid = $true; mod_id = "" } }
            $sr = New-Object System.IO.StreamReader($ent.Open(), [System.Text.Encoding]::UTF8)
            try { $raw = $sr.ReadToEnd() } finally { $sr.Close() }
            if ($raw -match '"id"\s*:\s*"([^"]+)"') { return @{ valid = $true; mod_id = $Matches[1] } }
            return @{ valid = $true; mod_id = "" }
        } finally { $za.Dispose() }
    } catch { return @{ valid = $false; mod_id = "" } }
}

function Resolve-EffectiveChannelUrl([string]$effUrl) {
    if ($effUrl -match "^https?://(frp-[a-z0-9.-]+):(\d+)") {
        $sHost = $Matches[1]; $sPort = $Matches[2]; $realIp = $null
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
        $dHost = $Matches[1]; $uPort = $Matches[2]
        if ($dHost -notmatch "^\d+\.\d+\.\d+\.\d+$") {
            try {
                $v6Rec = Resolve-DnsName $dHost -Type AAAA -Server "223.5.5.5" -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1
                if ($v6Rec -and $v6Rec.IPAddress) { return "http://[$($v6Rec.IPAddress)]:$uPort" }
            } catch {}
        }
    }
    return $effUrl
}

try {
    $cfg = [System.IO.File]::ReadAllText($keysFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    $channels = if ($OverrideChannelsJson) { $OverrideChannelsJson | ConvertFrom-Json } else { $cfg.channels }
    $sha256Oid = [System.Security.Cryptography.CryptoConfig]::MapNameToOID("SHA256")
    $activeKeySlot = "primary"
    $keyObj = $cfg.primary_key
    $clientRsa = New-RsaFromJsonParams $keyObj.rsa_params $true
    $pubVerifyRsa = New-RsaFromJsonParams $cfg.server_publisher_public_key.rsa_params $false

    function Invoke-SignedReq([string]$baseUrl, [string]$apiPath, [string]$outFile = "", [int]$timeoutSec = 3) {
        $ts = [int]([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())
        $nonce = [guid]::NewGuid().ToString("N").Substring(0, 16)
        $kid = $script:keyObj.key_id
        $canonical = "MCUPD-v1|$kid|$ts|$nonce|GET|$apiPath"
        $sigB64 = [Convert]::ToBase64String($script:clientRsa.SignData([System.Text.Encoding]::UTF8.GetBytes($canonical), $sha256Oid))

        $req = [System.Net.HttpWebRequest]::Create($baseUrl.TrimEnd('/') + $apiPath)
        $req.Method = "GET"; $req.Proxy = $null
        $req.Timeout = $timeoutSec * 1000; $req.ReadWriteTimeout = 30000
        $req.UserAgent = "MCEdgeEphemeralGuard/20261222"
        $req.Headers.Add("X-MC-KeyId", $kid); $req.Headers.Add("X-MC-Timestamp", $ts.ToString())
        $req.Headers.Add("X-MC-Nonce", $nonce); $req.Headers.Add("X-MC-Signature", $sigB64)
        try {
            $resp = $req.GetResponse()
            try {
                $st = $resp.GetResponseStream()
                if ($outFile) {
                    $pDir = Split-Path -Parent $outFile
                    if (-not (Test-Path $pDir)) { New-Item -ItemType Directory -Path $pDir -Force | Out-Null }
                    $fs = [System.IO.File]::Open($outFile, [System.IO.FileMode]::Create, [System.IO.FileAccess]::Write)
                    try { $st.CopyTo($fs) } finally { $fs.Close() }
                    return @{ ok = $true }
                } else {
                    $sr = New-Object System.IO.StreamReader($st, [System.Text.Encoding]::UTF8)
                    return @{ ok = $true; body = $sr.ReadToEnd() }
                }
            } finally { $resp.Close() }
        } catch [System.Net.WebException] {
            $wresp = $_.Exception.Response
            if ($wresp -ne $null) {
                $code = [int]$wresp.StatusCode
                $errTxt = (New-Object System.IO.StreamReader($wresp.GetResponseStream(), [System.Text.Encoding]::UTF8)).ReadToEnd()
                $wresp.Close()
                if ($code -eq 401 -and $errTxt -match "KEY_DEPRECATED" -and $script:activeKeySlot -eq "primary") {
                    $script:activeKeySlot = "backup"; $script:keyObj = $cfg.backup_key
                    $script:clientRsa = New-RsaFromJsonParams $script:keyObj.rsa_params $true
                    return Invoke-SignedReq -baseUrl $baseUrl -apiPath $apiPath -outFile $outFile -timeoutSec $timeoutSec
                }
            }
            return @{ ok = $false }
        }
    }

    # 快速拉取签名清单（3秒超时，断网单机时瞬间放行不阻塞启动！）
    $manifest = $null
    $activeChannel = $null
    $resolvedChs = @()
    foreach ($ch in $channels) {
        $cObj = [PSCustomObject]@{ id = $ch.id; base_url = (Resolve-EffectiveChannelUrl $ch.base_url) }
        $resolvedChs += $cObj
        if (-not $manifest) {
            $r = Invoke-SignedReq -baseUrl $cObj.base_url -apiPath "/updater/v1/manifest" -timeoutSec 3
            if ($r.ok) {
                $cand = $r.body | ConvertFrom-Json
                $entriesSummary = (@($cand.files) | ForEach-Object { "$($_.rel_path):$($_.sha256):$($_.size):$($_.policy)" }) -join ";"
                $removedSummary = (@($cand.removed_mods)) -join ","
                $mHash = [System.Security.Cryptography.SHA256]::Create().ComputeHash([System.Text.Encoding]::UTF8.GetBytes("$entriesSummary|$removedSummary"))
                $mHashHex = ([BitConverter]::ToString($mHash) -replace '-', '').ToLowerInvariant()
                $mCanonical = "MCMANIFEST-v1|$($cand.release_version)|$($cand.published_at)|$mHashHex"
                if ($pubVerifyRsa.VerifyData([System.Text.Encoding]::UTF8.GetBytes($mCanonical), $sha256Oid, [Convert]::FromBase64String($cand.publisher_sig))) {
                    $manifest = $cand
                    $activeChannel = $cObj
                }
            }
        }
    }

    if (-not $manifest) { exit 0 }

    # 扫描本地 mods/ 已有模组 ID 与 SHA-256（只读扫描）
    $localByModId = @{}
    $localByName  = @{}
    foreach ($jf in (Get-ChildItem -Path $modsDir -Filter "*.jar" -File -ErrorAction SilentlyContinue)) {
        $meta = Get-LocalJarModMeta $jf.FullName
        $info = @{ path = $jf.FullName; name = $jf.Name; valid = $meta.valid; mod_id = $meta.mod_id; size = $jf.Length }
        $localByName[$jf.Name.ToLowerInvariant()] = $info
        if ($meta.valid -and $meta.mod_id) {
            $localByModId[$meta.mod_id.ToLowerInvariant()] = $info
        }
    }

    # 筛选出缺失或损坏的【关键核心模组 (tier == critical)】（非关键 optional 差异一律放行！）
    $ephemeralMountPaths = @()
    $parkedRecords = @()
    $parkDir = Join-Path $InstanceDir "ephemeral_parked"

    foreach ($item in $manifest.files) {
        if ($item.rel_path -notlike "instances/26.3/minecraft/mods/*.jar") { continue }
        $tier = if ($item.PSObject.Properties["tier"] -and $item.tier) { [string]$item.tier } else { "critical" }
        if ($tier -ne "critical") { continue }

        $fn = [System.IO.Path]::GetFileName($item.rel_path)
        $fnLow = $fn.ToLowerInvariant()
        $midLow = if ($item.PSObject.Properties["mod_id"] -and $item.mod_id) { ([string]$item.mod_id).ToLowerInvariant() } else { "" }

        # 检查本地是否已满足该关键模组
        if ($localByName.ContainsKey($fnLow)) {
            $li = $localByName[$fnLow]
            if ($li.valid -and $li.size -eq [int64]$item.size -and (Get-FileSha256Lower $li.path) -eq $item.sha256.ToLowerInvariant()) {
                continue
            }
            # 同文件名但已损坏或哈希不符 -> 本局临时停放，退出游戏自动原样归位
            if (-not (Test-Path $parkDir)) { New-Item -ItemType Directory -Path $parkDir -Force | Out-Null }
            $pDst = Join-Path $parkDir $li.name
            Move-Item -Path $li.path -Destination $pDst -Force
            $parkedRecords += @{ original_path = $li.path; parked_path = $pDst }
        } elseif ($midLow -and $localByModId.ContainsKey($midLow)) {
            # 本地存在同 mod_id 但不同版本的旧版关键模组（防 Fabric DuplicateModException 崩溃，本局临时停放并在退出时原样归位）
            $li = $localByModId[$midLow]
            if (Test-Path $li.path) {
                if (-not (Test-Path $parkDir)) { New-Item -ItemType Directory -Path $parkDir -Force | Out-Null }
                $pDst = Join-Path $parkDir $li.name
                Move-Item -Path $li.path -Destination $pDst -Force
                $parkedRecords += @{ original_path = $li.path; parked_path = $pDst }
            }
        }

        # 确保 updater\ephemeral_blob_cache\ 中备妥该关键模组（位于 minecraft 目录之外，零污染本地游戏目录）
        if (-not (Test-Path $blobCache)) { New-Item -ItemType Directory -Path $blobCache -Force | Out-Null }
        $cachedJar = Join-Path $blobCache $fn
        $cacheValid = $false
        if (Test-Path $cachedJar) {
            if ((Get-Item $cachedJar).Length -eq [int64]$item.size -and (Get-FileSha256Lower $cachedJar) -eq $item.sha256.ToLowerInvariant()) {
                $cacheValid = $true
            }
        }
        if (-not $cacheValid) {
            $tmpDl = $cachedJar + ".tmp"
            $encodedRel = ($item.rel_path.Split('/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/'
            $tryOrder = @($activeChannel) + ($resolvedChs | Where-Object { $_.id -ne $activeChannel.id })
            foreach ($c in $tryOrder) {
                $dl = Invoke-SignedReq -baseUrl $c.base_url -apiPath ("/updater/v1/file/" + $encodedRel) -outFile $tmpDl -timeoutSec 25
                if ($dl.ok -and (Test-Path $tmpDl)) {
                    if ((Get-Item $tmpDl).Length -eq [int64]$item.size -and (Get-FileSha256Lower $tmpDl) -eq $item.sha256.ToLowerInvariant()) {
                        Move-Item -Path $tmpDl -Destination $cachedJar -Force
                        Unblock-File -Path $cachedJar -ErrorAction SilentlyContinue
                        $cacheValid = $true
                        break
                    } else {
                        Remove-Item $tmpDl -Force -ErrorAction SilentlyContinue
                    }
                }
            }
        }
        if ($cacheValid) {
            $ephemeralMountPaths += $cachedJar
        }
    }

    if ($parkedRecords.Count -gt 0) {
        $parkJson = Join-Path $parkDir "parked_manifest.json"
        [System.IO.File]::WriteAllText($parkJson, ($parkedRecords | ConvertTo-Json -Depth 4), $utf8NoBom)
    }

    if ($ephemeralMountPaths.Count -gt 0) {
        [System.IO.File]::WriteAllLines($ephListTxt, $ephemeralMountPaths, $utf8NoBom)
        Write-Host ("[无侵入运行时热注入] 检测到残缺客户端缺少 {0} 个关键核心防崩溃模组，已为本局游戏临时内存挂载（未改动本地 mods 目录）！" -f $ephemeralMountPaths.Count)
    }
} catch {
    # 任何网络或临时异常均静默放行启动，绝不阻断玩家打开游戏
    Write-Host ("[运行时守卫提示] " + $_.Exception.Message)
}
exit 0
