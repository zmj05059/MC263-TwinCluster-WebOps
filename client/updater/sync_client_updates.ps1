#Requires -Version 5.1
param(
    [switch]$SilentCheckOnly,
    [string]$OverrideChannelsJson = ""
)
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
# 传输层允许高可用节点IP直连TLS握手，安全性由下方双层2048位RSA非对称数字签名与文件SHA-256强校验保证
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }

$updaterDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientRoot = Split-Path -Parent $updaterDir
$mcDir      = Join-Path $clientRoot "instances\26.3\minecraft"
$keysFile   = Join-Path $updaterDir "client_auth_keys.json"

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "  Minecraft 26.3 客户端高可用签名热更新同步器 (构建基线: 20261221)" -ForegroundColor Cyan
Write-Host "  机制：樱花IPv4 + 家庭原生IPv6 + 阿里云备用三通道 | 主备双公私钥验签" -ForegroundColor DarkCyan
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
    $ts = [int][double]::Parse((Get-Date -UFormat %s))
    # Use UTC epoch seconds accurately
    $ts = [int]([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())
    $nonce = [guid]::NewGuid().ToString("N").Substring(0, 16)
    $kid = $script:keyObj.key_id
    $canonical = "MCUPD-v1|$kid|$ts|$nonce|GET|$apiPath"
    $cBytes = [System.Text.Encoding]::UTF8.GetBytes($canonical)
    $sigB64 = [Convert]::ToBase64String($script:clientRsa.SignData($cBytes, $sha256Oid))

    $req = [System.Net.HttpWebRequest]::Create($baseUrl.TrimEnd('/') + $apiPath)
    $req.Method = "GET"
    $req.Proxy  = $null  # 强制绕过本机系统代理，直连国内樱花/原生IPv6/阿里云BGP
    $req.Timeout = $timeoutSec * 1000
    $req.ReadWriteTimeout = 60000
    $req.UserAgent = "MCEdgeClientUpdater/20261221"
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

# 1. 按三通道优先级探测并拉取服务端签名更新清单
$manifest = $null
$healthyChannels = @()

foreach ($ch in $channels) {
    $effUrl = $ch.base_url
    # 1. 樱花国内多线TCP隧道对明文HTTP/域名SNI有备案网关拦截，优先直查阿里DNS获取真实节点IP（防Clash/Mihomo Fake-IP绕远）并升级为加密TLS通道直通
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
        if ($realIp) {
            $effUrl = "https://${realIp}:$sPort"
        }
    }
    # 2. 若本机开启了 Clash/Mihomo TUN 过滤了纯 IPv6 域名解析，自动向阿里公共 DNS 直查真实 AAAA 地址绕过代理劫持
    if ($effUrl -match "^http://mc\.mjiang\.me:(\d+)") {
        $uPort = $Matches[1]
        try {
            $v6Rec = Resolve-DnsName "mc.example.com" -Type AAAA -Server "223.5.5.5" -ErrorAction Stop | Where-Object { $_.IPAddress } | Select-Object -First 1
            if ($v6Rec -and $v6Rec.IPAddress) {
                $effUrl = "http://[$($v6Rec.IPAddress)]:$uPort"
            }
        } catch {}
    }
    $chEff = [PSCustomObject]@{ id = $ch.id; name = $ch.name; base_url = $effUrl }
    Write-Host ("-> 正在尝试 [{0}] ({1}) ..." -f $chEff.name, $chEff.base_url) -ForegroundColor Gray
    $res = Invoke-SignedUpdaterRequest -baseUrl $chEff.base_url -apiPath "/updater/v1/manifest" -timeoutSec 5
    if ($res.ok) {
        try {
            $mCandidate = $res.body | ConvertFrom-Json
            # 验证服务端发布私钥对清单的防篡改 RSA-SHA256 数字签名（严格按服务端已排序的 JSON 数组原始顺序拼接，避免跨语言大小写排序差异）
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
                Write-Host ("   [连接成功 & 验签通过] 当前认证密钥: {0} | 最新服务端发布版本: {1} ({2})" -f $script:keyObj.key_id, $manifest.release_version, $manifest.published_at) -ForegroundColor Green
            }
        } catch {
            Write-Host ("   [解析失败] {0}" -f $_.Exception.Message) -ForegroundColor DarkYellow
        }
    } else {
        Write-Host ("   [通道暂不可达] 状态={0} 原因={1}" -f $res.status, $res.error) -ForegroundColor DarkGray
    }
}

if (-not $manifest) {
    Write-Host "`n[失败] 三条更新通道（樱花穿透 / 家庭原生IPv6 / 阿里云备用节点）当前均未能拉取到有效签名清单，请检查本机网络连接。" -ForegroundColor Red
    exit 3
}

if ($manifest.release_notes) {
    Write-Host "`n[本次服务端更新说明] $($manifest.release_notes)" -ForegroundColor Cyan
}

# 2. 归档服务端已下线/替换的旧客户端模组（无损移入 disabled_mods/auto_archived）
$archiveDir = Join-Path $mcDir ("disabled_mods\auto_archived_" + (Get-Date -Format "yyyyMMdd"))
$archivedCount = 0
foreach ($rmName in $manifest.removed_mods) {
    if (-not $rmName) { continue }
    $rmPath = Join-Path $mcDir ("mods\" + [System.IO.Path]::GetFileName($rmName))
    if (Test-Path $rmPath) {
        if (-not (Test-Path $archiveDir)) { New-Item -ItemType Directory -Path $archiveDir -Force | Out-Null }
        $dstArc = Join-Path $archiveDir ([System.IO.Path]::GetFileName($rmName))
        Move-Item -Path $rmPath -Destination $dstArc -Force
        Write-Host "  [自动归档旧模组] 已下线旧文件 $rmName -> disabled_mods\" -ForegroundColor Yellow
        $archivedCount++
    }
}

# 3. 逐项比对 SHA-256 增量下载缺失或有变更的模组与关键配置文件
$toDownload = @()
$upToDateCount = 0

foreach ($item in $manifest.files) {
    $rel = $item.rel_path -replace '/', '\'
    if ($rel.Contains("..") -or [System.IO.Path]::IsPathRooted($rel)) { continue }
    $localTarget = Join-Path $clientRoot $rel
    if (Test-Path $localTarget) {
        if ($item.policy -eq "if_missing") {
            $upToDateCount++
            continue
        }
        $localSha = Get-FileSha256Lower $localTarget
        if ($localSha -eq $item.sha256.ToLowerInvariant()) {
            $upToDateCount++
            continue
        }
    }
    $toDownload += $item
}

if ($toDownload.Count -eq 0) {
    Write-Host ("`n=== 核验完毕！你的客户端所有 {0} 项受管模组与配置均已是最新状态 (归档旧项: {1}) ===" -f $upToDateCount, $archivedCount) -ForegroundColor Green
    exit 0
}

if ($SilentCheckOnly) {
    Write-Host ("检测到 {0} 个文件待更新。" -f $toDownload.Count)
    exit 0
}

Write-Host ("`n发现 {0} 项新增/变更文件需要同步（{1} 项本地已一致无需重下）：" -f $toDownload.Count, $upToDateCount) -ForegroundColor Yellow
$dlSuccess = 0

foreach ($item in $toDownload) {
    $rel = $item.rel_path -replace '/', '\'
    $localTarget = Join-Path $clientRoot $rel
    $tmpTarget = $localTarget + ".updating_tmp"
    $sizeKB = [Math]::Max(1, [Math]::Round($item.size / 1024, 1))
    Write-Host ("  -> 正在同步: {0} ({1} KB) ..." -f $item.rel_path, $sizeKB) -NoNewline

    $encodedRel = ($item.rel_path.Split('/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/'
    $apiFileUrl = "/updater/v1/file/" + $encodedRel
    $gotIt = $false

    # 先走最快主通道，若中途网络抖动自动故障切换至剩余备用通道（含阿里云ECS镜像）
    $tryList = $healthyChannels + ($channels | Where-Object { $healthyChannels.id -notcontains $_.id })
    foreach ($ch in $tryList) {
        $dlRes = Invoke-SignedUpdaterRequest -baseUrl $ch.base_url -apiPath $apiFileUrl -outFile $tmpTarget -timeoutSec 45
        if ($dlRes.ok -and (Test-Path $tmpTarget)) {
            $gotSha = Get-FileSha256Lower $tmpTarget
            if ($gotSha -eq $item.sha256.ToLowerInvariant()) {
                Move-Item -Path $tmpTarget -Destination $localTarget -Force
                # 清除 Windows 外部下载安全锁定标记 Zone.Identifier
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
        Write-Host " [失败: 所有通道校验均未通过]" -ForegroundColor Red
        throw "同步文件 $($item.rel_path) 失败，请稍后重试。"
    }
}

# 同步刷新本地 metacache 永不过期标记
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
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllText($mcCacheFile, ($m | ConvertTo-Json -Depth 6), $utf8NoBom)
        }
    } catch {}
}

Write-Host ("`n=== 同步大功告成！成功更新 {0} 个文件，归档下线模组 {1} 个 | 当前版本: {2} ===" -f $dlSuccess, $archivedCount, $manifest.release_version) -ForegroundColor Green
