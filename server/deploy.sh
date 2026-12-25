#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# MC Edge Twin-Server Cluster + WebOps v2026.12.21 One-Command Turnkey Installer
# Architecture:
#   - mc-velocity.service  (:25565 TCP Java + Geyser :19132 TCP/UDP Bedrock + McEdgeTwinRouter)
#   - mc-crossplay.service (127.0.0.1:25566, RCON :25576, Voice :24455, 37 Pure-Server Mods, G1GC 2.5G)
#   - mc-fabric.service    (127.0.0.1:25567, RCON :25575, Voice :24454, 59 Industrial Mods, ZGC 6G)
#   - mc-webops.service    (:8443 HTTPS Panel + :18480 Dual-TLS/HTTP RSA-2048 Client Hot-Updater)
# Usage: sudo bash deploy.sh [你的访问域名, 默认 mc.example.com]
# ==============================================================================

DOMAIN_HINT="${1:-mc.example.com}"
WEBOPS_PORT="${WEBOPS_PORT:-8443}"
UPDATER_PORT="${UPDATER_PORT:-18480}"
BUNDLE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MC_USER="mcserver"
MC_ROOT="/home/mcserver"

if [ "$(id -u)" -ne 0 ]; then
  echo "请使用 root 权限运行本脚本: sudo bash deploy.sh ${DOMAIN_HINT}"
  exit 1
fi

chmod 0700 /root 2>/dev/null || true
if [ -d /root/.ssh ]; then
  chmod 0700 /root/.ssh 2>/dev/null || true
  [ -f /root/.ssh/authorized_keys ] && chmod 0600 /root/.ssh/authorized_keys 2>/dev/null || true
fi

echo "=================================================================="
echo " [1/9] 安装基础系统工具、传感器驱动与 320GB 机械盘挂载支持..."
echo "=================================================================="
if command -v dnf >/dev/null 2>&1; then
  dnf install -y tmux tar openssl lm_sensors curl python3 procps-ng util-linux ntfs-3g cronie >/dev/null 2>&1 || true
  systemctl enable --now crond >/dev/null 2>&1 || true
elif command -v apt-get >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq tmux tar openssl lm-sensors curl python3 procps util-linux ntfs-3g cron >/dev/null 2>&1 || true
  systemctl enable --now cron >/dev/null 2>&1 || true
fi
modprobe coretemp 2>/dev/null || true
mkdir -p /etc/modules-load.d
echo "coretemp" > /etc/modules-load.d/coretemp.conf

mkdir -p /mnt/mc_backup
if [ -b /dev/sdb5 ] && ! mountpoint -q /mnt/mc_backup 2>/dev/null; then
  mount -t ntfs-3g -o defaults,umask=000 /dev/sdb5 /mnt/mc_backup 2>/dev/null || mount -t ntfs3 -o defaults,umask=000 /dev/sdb5 /mnt/mc_backup 2>/dev/null || true
  if mountpoint -q /mnt/mc_backup 2>/dev/null; then
    grep -q "/mnt/mc_backup" /etc/fstab || echo "/dev/sdb5 /mnt/mc_backup ntfs-3g defaults,umask=000,nofail 0 0" >> /etc/fstab
  fi
fi

echo "=================================================================="
echo " [2/9] 检查或自动部署 OpenJDK 25 (/usr/local/java25)..."
echo "=================================================================="
if [ ! -x "/usr/local/java25/bin/java" ]; then
  FOUND_J25=""
  for cand in /usr/lib/jvm/*25* /opt/*jdk*25* /usr/java/*25*; do
    if [ -x "${cand}/bin/java" ]; then
      FOUND_J25="${cand}"
      break
    fi
  done
  if [ -n "${FOUND_J25}" ]; then
    ln -sfn "${FOUND_J25}" /usr/local/java25
  else
    echo "正在自动下载 Adoptium OpenJDK 25 (Linux x64)..."
    mkdir -p /opt/jdk-25
    curl -fSL --retry 4 -o /tmp/jdk25.tar.gz "https://api.adoptium.net/v3/binary/latest/25/ga/linux/x64/jdk/hotspot/normal/eclipse"
    tar -xzf /tmp/jdk25.tar.gz -C /opt/jdk-25 --strip-components=1
    rm -f /tmp/jdk25.tar.gz
    ln -sfn /opt/jdk-25 /usr/local/java25
  fi
fi
/usr/local/java25/bin/java -version

echo "=================================================================="
echo " [3/9] 初始化双子服目录拓扑、多地图库 (worlds/) 与 7 天日志仓库..."
echo "=================================================================="
if ! id "${MC_USER}" >/dev/null 2>&1; then
  useradd -m -d "${MC_ROOT}" -s /bin/bash "${MC_USER}"
fi

for svc in mc-fabric.service mc-crossplay.service mc-velocity.service; do
  if systemctl is-active --quiet "${svc}" 2>/dev/null; then
    systemctl stop "${svc}" || true
  fi
done
runuser -u "${MC_USER}" -- tmux kill-session -t mc-fabric 2>/dev/null || true

mkdir -p \
  "${MC_ROOT}/shared" \
  "${MC_ROOT}/worlds/main_world" \
  "${MC_ROOT}/worlds/crossplay_world" \
  "${MC_ROOT}/releases/fabric_26.3/mods" \
  "${MC_ROOT}/releases/fabric_26.3/config" \
  "${MC_ROOT}/releases/crossplay_26.3/mods" \
  "${MC_ROOT}/releases/crossplay_26.3/config" \
  "${MC_ROOT}/crossplay/config/voicechat" \
  "${MC_ROOT}/velocity/plugins/Geyser-Velocity" \
  "${MC_ROOT}/velocity/plugins/floodgate" \
  "${MC_ROOT}/client_updates/staging/files" \
  "${MC_ROOT}/client_updates/releases" \
  "${MC_ROOT}/disabled_mods/fabric_26.3" \
  "${MC_ROOT}/backups" \
  "${MC_ROOT}/scripts" \
  "/root/mc_cold_backups"
chmod 700 /root/mc_cold_backups

if [ ! -e "${MC_ROOT}/shared/world" ]; then
  ln -s "${MC_ROOT}/worlds/main_world" "${MC_ROOT}/shared/world"
fi

echo "eula=true" > "${MC_ROOT}/shared/eula.txt"
echo "eula=true" > "${MC_ROOT}/crossplay/eula.txt"
cat > "${MC_ROOT}/shared/allowed_symlinks.txt" <<EOF
[prefix]${MC_ROOT}/worlds
[prefix]${MC_ROOT}/shared
[prefix]${MC_ROOT}/releases
[prefix]${MC_ROOT}/crossplay
[prefix]${MC_ROOT}/hdd_logs_fallback
[prefix]/mnt/mc_backup
EOF

if mountpoint -q /mnt/mc_backup 2>/dev/null; then
  LOG_TARGET_ROOT="/mnt/mc_backup/mc_logs"
  mkdir -p /mnt/mc_backup/mc_recycle_bin /mnt/mc_backup/mc_cold_backups
else
  LOG_TARGET_ROOT="${MC_ROOT}/hdd_logs_fallback"
fi
mkdir -p "${LOG_TARGET_ROOT}/server_logs" "${LOG_TARGET_ROOT}/crossplay_logs" "${LOG_TARGET_ROOT}/velocity_logs" "${LOG_TARGET_ROOT}/crash_reports" "${LOG_TARGET_ROOT}/webops_logs"
chmod -R 0777 "${LOG_TARGET_ROOT}" 2>/dev/null || chown -R "${MC_USER}:${MC_USER}" "${LOG_TARGET_ROOT}"

ln -sfn "${LOG_TARGET_ROOT}/server_logs" "${MC_ROOT}/shared/logs"
ln -sfn "${LOG_TARGET_ROOT}/crash_reports" "${MC_ROOT}/shared/crash-reports"
for jf in whitelist.json ops.json banned-players.json banned-ips.json; do
  [ -f "${MC_ROOT}/shared/${jf}" ] || echo "[]" > "${MC_ROOT}/shared/${jf}"
  [ -f "${MC_ROOT}/crossplay/${jf}" ] || cp -f "${MC_ROOT}/shared/${jf}" "${MC_ROOT}/crossplay/${jf}"
done

echo "=================================================================="
echo " [4/9] 部署 Velocity 双子服智能兼容网关 (:25565 TCP / :19132 基岩)..."
echo "=================================================================="
VEL_DIR="${MC_ROOT}/velocity"
cp -f "${BUNDLE_DIR}/velocity/velocity.jar" "${VEL_DIR}/velocity.jar"
cp -f "${BUNDLE_DIR}/velocity/plugins/"*.jar "${VEL_DIR}/plugins/"
ln -sfn "${LOG_TARGET_ROOT}/velocity_logs" "${VEL_DIR}/logs"

if [ ! -s "${VEL_DIR}/forwarding.secret" ]; then
  openssl rand -hex 16 > "${VEL_DIR}/forwarding.secret"
fi
FWD_SEC="$(tr -d '\r\n ' < "${VEL_DIR}/forwarding.secret")"

cat > "${VEL_DIR}/velocity.toml" <<'EOF'
config-version = "2.9"
bind = "[::]:25565"
motd = "<aqua>MC 26.3 双子服 [电脑核电工业 + 跨版本/零模组兼容 + 手机基岩同图]</aqua>"
show-max-players = 20
online-mode = false
force-key-authentication = false
prevent-client-proxy-connections = false
player-info-forwarding-mode = "modern"
forwarding-secret-file = "forwarding.secret"
announce-forge = false
kick-existing-players = true
enable-player-address-logging = true
forced-hosts = {}

[servers]
	industrial = "127.0.0.1:25567"
	crossplay = "127.0.0.1:25566"
	try = ["industrial", "crossplay"]

[advanced]
	compression-threshold = 256
	compression-level = -1
	login-ratelimit = 500
	connection-timeout = 5000
	read-timeout = 30000
	haproxy-protocol = false
	tcp-fast-open = true
	bungee-plugin-message-channel = true
	show-ping-requests = false
	failover-on-unexpected-server-disconnect = false
	announce-proxy-commands = true
	log-command-executions = false
	log-player-connections = true
	accepts-transfers = true

[packet-limiter]
	interval = 7
	packets-per-second = -1
	bytes-per-second = -1
	decompressed-bytes-per-second = 8388608

[ping-passthrough]
	version = false
	players = false
	description = false
	favicon = false
	modinfo = false
EOF

if [ ! -f "${VEL_DIR}/plugins/Geyser-Velocity/config.yml" ]; then
  cat > "${VEL_DIR}/plugins/Geyser-Velocity/config.yml" <<EOF
bedrock:
  address: "::"
  port: 19132
  clone-remote-port: false
  motd1: "MC 26.3 家庭熟人双子服"
  motd2: "手机基岩版与电脑Java同图互通"
  server-name: "MC 26.3 Crossplay"
  enable-proxy-protocol: false
  transport: nethernet
  advertise-addresses:
    - "${DOMAIN_HINT}:19132"
java:
  auth-type: floodgate
  forward-hostname: false
floodgate-key-file: ../floodgate/key.pem
command-suggestions: true
passthrough-motd: false
passthrough-player-counts: true
max-players: 20
show-coordinates: true
above-bedrock-nether-building: true
xbox-achievements-enabled: false
log-player-ip-addresses: true
notify-on-new-bedrock-update: false
metrics:
  enabled: false
mtu: 1400
use-direct-connection: true
config-version: 12
EOF
fi
chown -R "${MC_USER}:${MC_USER}" "${VEL_DIR}"

echo "=================================================================="
echo " [5/9] 部署重工业核电主服 (:25567, 59 Mods) 与互通共生服 (:25566, 37 Mods)..."
echo "=================================================================="
RCON_PASS="$(openssl rand -hex 16)"
SP_FILE="${MC_ROOT}/shared/server.properties"
if [ -f "${SP_FILE}" ] && grep -q "^rcon.password=" "${SP_FILE}"; then
  EXISTING_RP="$(grep "^rcon.password=" "${SP_FILE}" | cut -d'=' -f2-)"
  [ -n "${EXISTING_RP}" ] && RCON_PASS="${EXISTING_RP}"
fi

cat > "${SP_FILE}" <<EOF
server-ip=127.0.0.1
server-port=25567
motd=MC 26.3 Industrial Nuclear & Create Server
max-players=20
online-mode=false
enforce-secure-profile=false
white-list=false
allow-flight=true
pause-when-empty-seconds=-1
view-distance=10
simulation-distance=8
network-compression-threshold=256
sync-chunk-writes=false
enable-rcon=true
rcon.ip=127.0.0.1
rcon.port=25575
rcon.password=${RCON_PASS}
broadcast-rcon-to-ops=false
EOF

cat > "${MC_ROOT}/crossplay/server.properties" <<EOF
server-ip=127.0.0.1
server-port=25566
motd=MC 26.3 Crossplay Bedrock & Multi-Version Java Co-op Server
level-name=world
gamemode=survival
difficulty=normal
max-players=20
online-mode=false
white-list=false
enforce-whitelist=false
enforce-secure-profile=false
allow-flight=true
view-distance=10
simulation-distance=8
pause-when-empty-seconds=-1
spawn-protection=0
enable-rcon=true
rcon.ip=127.0.0.1
rcon.port=25576
rcon.password=${RCON_PASS}
broadcast-rcon-to-ops=false
EOF

# 同步 Industrial (59 JARs) 与 Crossplay (37 JARs)
IND_REL="${MC_ROOT}/releases/fabric_26.3"
CROSS_REL="${MC_ROOT}/releases/crossplay_26.3"
cp -f "${BUNDLE_DIR}/releases/fabric_26.3/fabric-server-launch.jar" "${IND_REL}/fabric-server-launch.jar"
cp -f "${BUNDLE_DIR}/releases/crossplay_26.3/fabric-server-launch.jar" "${CROSS_REL}/fabric-server-launch.jar"

rm -f "${IND_REL}/mods/fabric-permissions-api-0.7.2.jar" "${CROSS_REL}/mods/fabric-permissions-api-0.7.2.jar"
if ls "${BUNDLE_DIR}/releases/fabric_26.3/mods/"*.jar >/dev/null 2>&1; then
  rm -f "${IND_REL}/mods/"*.jar
  cp -f "${BUNDLE_DIR}/releases/fabric_26.3/mods/"*.jar "${IND_REL}/mods/"
fi
[ -f "${BUNDLE_DIR}/releases/fabric_26.3/mods/服务端模组清单与中文功能作用说明.md" ] && cp -f "${BUNDLE_DIR}/releases/fabric_26.3/mods/服务端模组清单与中文功能作用说明.md" "${IND_REL}/mods/"

if ls "${BUNDLE_DIR}/releases/crossplay_26.3/mods/"*.jar >/dev/null 2>&1; then
  rm -f "${CROSS_REL}/mods/"*.jar
  cp -f "${BUNDLE_DIR}/releases/crossplay_26.3/mods/"*.jar "${CROSS_REL}/mods/"
fi
[ -f "${BUNDLE_DIR}/releases/crossplay_26.3/mods/服务端模组清单与中文功能作用说明.md" ] && cp -f "${BUNDLE_DIR}/releases/crossplay_26.3/mods/服务端模组清单与中文功能作用说明.md" "${CROSS_REL}/mods/"

for dname in libraries versions server.jar fabric-server-launcher.properties; do
  if [ -e "${IND_REL}/${dname}" ] && [ ! -e "${CROSS_REL}/${dname}" ]; then
    cp -af "${IND_REL}/${dname}" "${CROSS_REL}/${dname}"
  fi
done

for cfg_dir in "${IND_REL}/config" "${CROSS_REL}/config" "${MC_ROOT}/crossplay/config"; do
  mkdir -p "${cfg_dir}"
  cat > "${cfg_dir}/FabricProxy-Lite.toml" <<EOF
hackOnlineMode = false
hackEarlySend = false
hackMessageChain = true
disconnectMessage = "请通过统一网关端口 (:25565) 进入双子服群组！"
secret = "${FWD_SEC}"
EOF
done

# Crossplay Simple Voice Chat 独立 UDP 端口 24455（避免与 Industrial 24454 冲突）
if [ ! -f "${MC_ROOT}/crossplay/config/voicechat/voicechat-server.properties" ]; then
  cat > "${MC_ROOT}/crossplay/config/voicechat/voicechat-server.properties" <<'EOF'
port=24455
bind_address=
max_voice_distance=48.0
crouch_distance_multiplier=1.0
whisper_distance_multiplier=0.5
codec=VOIP
mtu_size=1024
keep_alive=1000
enable_groups=true
voice_host=
allow_recording=true
spectator_interaction=false
spectator_player_possession=false
force_voice_chat=false
login_timeout=10000
broadcast_range=-1.0
allow_pings=true
EOF
fi

for item in world logs crash-reports allowed_symlinks.txt server.properties whitelist.json ops.json banned-players.json banned-ips.json eula.txt; do
  rm -rf "${IND_REL:?}/${item}"
  ln -s "${MC_ROOT}/shared/${item}" "${IND_REL}/${item}"
done
ln -sfn "${IND_REL}" "${MC_ROOT}/current"

ln -sfn "${MC_ROOT}/worlds/crossplay_world" "${MC_ROOT}/crossplay/world"
ln -sfn "${MC_ROOT}/shared/allowed_symlinks.txt" "${MC_ROOT}/crossplay/allowed_symlinks.txt"
ln -sfn "${MC_ROOT}/shared/allowed_symlinks.txt" "${CROSS_REL}/allowed_symlinks.txt"
ln -sfn "${LOG_TARGET_ROOT}/crossplay_logs" "${MC_ROOT}/crossplay/logs"
ln -sfn "${LOG_TARGET_ROOT}/crash_reports" "${MC_ROOT}/crossplay/crash-reports"
for item in fabric-server-launch.jar server.jar fabric-server-launcher.properties libraries versions mods; do
  [ -e "${CROSS_REL}/${item}" ] && ln -sfn "${CROSS_REL}/${item}" "${MC_ROOT}/crossplay/${item}"
done

cat > "${MC_ROOT}/scripts/start.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
cd /home/mcserver/current
exec /usr/local/java25/bin/java \
  -Xms4G -Xmx6G \
  -XX:+UseZGC \
  -XX:+DisableExplicitGC \
  -XX:+AlwaysPreTouch \
  -XX:+PerfDisableSharedMem \
  -Djava.net.preferIPv4Stack=false \
  -Djava.net.preferIPv6Addresses=system \
  -jar fabric-server-launch.jar nogui
EOF

cat > "${MC_ROOT}/scripts/start_crossplay.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
cd /home/mcserver/crossplay
exec /usr/local/java25/bin/java \
  -Xms1536M -Xmx2560M \
  -XX:+UseG1GC \
  -XX:+ParallelRefProcEnabled \
  -XX:MaxGCPauseMillis=50 \
  -XX:+DisableExplicitGC \
  -XX:+PerfDisableSharedMem \
  -Djava.net.preferIPv4Stack=false \
  -Djava.net.preferIPv6Addresses=system \
  -jar fabric-server-launch.jar nogui
EOF

cat > "${MC_ROOT}/scripts/run_supervised.sh" <<'EOF'
#!/usr/bin/env bash
set -uo pipefail
SESSION="mc-fabric"
STATUS_FILE="/tmp/mc-fabric-exit.$$"
CHAN="mc_done_$$"
rm -f "${STATUS_FILE}"
/usr/bin/tmux kill-session -t "${SESSION}" 2>/dev/null || true

/usr/bin/tmux new-session -d -s "${SESSION}" \
  "bash -c '/home/mcserver/scripts/start.sh; ec=\$?; echo \$ec > ${STATUS_FILE}; /usr/bin/tmux wait-for -S ${CHAN}; exit \$ec'"

/usr/bin/tmux wait-for "${CHAN}" 2>/dev/null || true
EC=0
if [ -f "${STATUS_FILE}" ]; then
  EC="$(cat "${STATUS_FILE}" 2>/dev/null || echo 1)"
  rm -f "${STATUS_FILE}"
fi
exit "${EC}"
EOF
chmod 0755 "${MC_ROOT}/scripts/start.sh" "${MC_ROOT}/scripts/start_crossplay.sh" "${MC_ROOT}/scripts/run_supervised.sh"

echo "=================================================================="
echo " [6/9] 安装 CLI 套件与 7 天冷热双备份/回收站/日志自动清理计划..."
echo "=================================================================="
install -m 0755 "${BUNDLE_DIR}/bin/mc-ctl" /usr/local/bin/mc-ctl
install -m 0755 "${BUNDLE_DIR}/bin/mc-dual-backup.sh" /usr/local/bin/mc-dual-backup.sh
install -m 0755 "${BUNDLE_DIR}/bin/mc-setup-https" /usr/local/bin/mc-setup-https
install -m 0755 "${BUNDLE_DIR}/bin/mc-net-heal" /usr/local/bin/mc-net-heal
sed -i 's/\r$//' /usr/local/bin/mc-ctl /usr/local/bin/mc-dual-backup.sh /usr/local/bin/mc-setup-https /usr/local/bin/mc-net-heal "${MC_ROOT}/scripts/"*.sh

cat > /etc/cron.d/mc-dual-backup <<'EOF'
0 4 * * * root /usr/local/bin/mc-dual-backup.sh >> /mnt/mc_backup/mc_logs/webops_logs/mc-backup.log 2>&1
30 4 * * * root find /mnt/mc_backup/mc_recycle_bin /home/mcserver/hdd_recycle_fallback -mindepth 1 -maxdepth 1 -mtime +7 -exec rm -rf {} + >/dev/null 2>&1
35 4 * * * root find /mnt/mc_backup/mc_logs /home/mcserver/hdd_logs_fallback -type f ! -name 'latest.log' -mtime +7 -delete >/dev/null 2>&1; journalctl --vacuum-time=7d >/dev/null 2>&1
EOF
chmod 0644 /etc/cron.d/mc-dual-backup

echo "=================================================================="
echo " [7/9] 部署 WebOps v2026.12.21 (:8443) + 客户端双密钥热更新台 (:18480)..."
echo "=================================================================="
mkdir -p /opt/mc-webops/static /etc/mc-webops/tls
install -m 0755 "${BUNDLE_DIR}/webops/mc_webops.py" /opt/mc-webops/mc_webops.py
install -m 0755 "${BUNDLE_DIR}/webops/mc_webops_ext_20261221.py" /opt/mc-webops/mc_webops_ext_20261221.py
install -m 0755 "${BUNDLE_DIR}/webops/mc_webops_passwd.py" /usr/local/bin/mc-webops-passwd
install -m 0644 "${BUNDLE_DIR}/webops/static/index.html" /opt/mc-webops/static/index.html
sed -i 's/\r$//' /opt/mc-webops/mc_webops.py /opt/mc-webops/mc_webops_ext_20261221.py /usr/local/bin/mc-webops-passwd

if [ -f "${BUNDLE_DIR}/webops/updater_keys_server.json" ] && [ ! -f /etc/mc-webops/updater_keys_server.json ]; then
  install -m 0600 "${BUNDLE_DIR}/webops/updater_keys_server.json" /etc/mc-webops/updater_keys_server.json
fi

if [ ! -f /etc/mc-webops/tls/fullchain.pem ] || [ ! -f /etc/mc-webops/tls/privkey.pem ]; then
  openssl req -x509 -nodes -newkey rsa:2048 -days 3650 \
    -keyout /etc/mc-webops/tls/privkey.pem \
    -out /etc/mc-webops/tls/fullchain.pem \
    -subj "/CN=${DOMAIN_HINT}/O=MCEdgeWebOps" \
    -addext "subjectAltName=DNS:${DOMAIN_HINT},DNS:localhost,DNS:$(hostname),IP:127.0.0.1" >/dev/null 2>&1
  chmod 600 /etc/mc-webops/tls/privkey.pem
fi

GENERATED_ADMIN_PASS=""
if [ ! -f /etc/mc-webops/config.json ]; then
  GENERATED_ADMIN_PASS="$(openssl rand -base64 15 | tr -dc 'A-Za-z0-9' | head -c 16)"
  SALT_HEX="$(openssl rand -hex 16)"
  SESS_SEC="$(openssl rand -hex 32)"
  PW_HASH="$(python3 -c "import hashlib; print(hashlib.pbkdf2_hmac('sha256', '${GENERATED_ADMIN_PASS}'.encode(), bytes.fromhex('${SALT_HEX}'), 200000).hex())")"
  cat > /etc/mc-webops/config.json <<EOF
{
  "bind_host": "::",
  "bind_port": ${WEBOPS_PORT},
  "use_tls": true,
  "tls_cert": "/etc/mc-webops/tls/fullchain.pem",
  "tls_key": "/etc/mc-webops/tls/privkey.pem",
  "admin_user": "admin",
  "password_salt": "${SALT_HEX}",
  "password_hash": "${PW_HASH}",
  "session_secret": "${SESS_SEC}",
  "session_ttl_seconds": 43200,
  "mc_user": "${MC_USER}",
  "mc_root": "${MC_ROOT}",
  "cold_backup_dir": "/root/mc_cold_backups",
  "hdd_backup_dir": "/mnt/mc_backup",
  "recycle_retention_days": 7,
  "log_retention_days": 7,
  "telemetry_sample_seconds": 20,
  "route_sample_seconds": 60,
  "hot_retention_count": 10,
  "cold_retention_count": 5,
  "systemd_unit": "mc-fabric.service",
  "tmux_session": "mc-fabric",
  "rcon_host": "127.0.0.1",
  "rcon_port": 25575,
  "rcon_password": "${RCON_PASS}",
  "velocity_unit": "mc-velocity.service",
  "velocity_port": 25565,
  "bedrock_udp_port": 19132,
  "crossplay_unit": "mc-crossplay.service",
  "crossplay_port": 25566,
  "crossplay_rcon_port": 25576,
  "crossplay_root": "${MC_ROOT}/crossplay",
  "industrial_port": 25567,
  "updater_port": ${UPDATER_PORT},
  "updater_keys_file": "/etc/mc-webops/updater_keys_server.json",
  "audit_log": "${LOG_TARGET_ROOT}/webops_logs/mc-webops-audit.log"
}
EOF
  chmod 600 /etc/mc-webops/config.json
else
  python3 - <<PY
import json
p = "/etc/mc-webops/config.json"
d = json.load(open(p, "r", encoding="utf-8"))
d.update({
    "rcon_password": "${RCON_PASS}",
    "velocity_unit": "mc-velocity.service",
    "velocity_port": 25565,
    "bedrock_udp_port": 19132,
    "crossplay_unit": "mc-crossplay.service",
    "crossplay_port": 25566,
    "crossplay_rcon_port": 25576,
    "crossplay_root": "${MC_ROOT}/crossplay",
    "industrial_port": 25567,
    "updater_port": ${UPDATER_PORT},
    "updater_keys_file": "/etc/mc-webops/updater_keys_server.json",
    "log_retention_days": 7,
})
json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PY
fi

echo "=================================================================="
echo " [8/9] 注册高可用自愈 systemd 服务簇并自动同步 Floodgate 公钥..."
echo "=================================================================="
cat > /etc/systemd/system/mc-velocity.service <<EOF
[Unit]
Description=MC 26.3 Velocity Twin-Server Proxy + Geyser Bedrock Gateway (:25565 TCP / :19132 TCP+UDP)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${MC_USER}
Group=${MC_USER}
WorkingDirectory=${MC_ROOT}/velocity
ExecStart=/usr/local/java25/bin/java -Xms256M -Xmx512M -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=50 -Djava.net.preferIPv4Stack=false -jar velocity.jar
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mc-crossplay.service <<EOF
[Unit]
Description=MC 26.3 Crossplay Twin Server (Bedrock + Multi-Version Java Same-Map Co-op :25566)
After=network-online.target mc-velocity.service
Wants=network-online.target

[Service]
Type=simple
User=${MC_USER}
Group=${MC_USER}
WorkingDirectory=${MC_ROOT}/crossplay
ExecStart=${MC_ROOT}/scripts/start_crossplay.sh
Restart=always
RestartSec=6
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mc-fabric.service <<EOF
[Unit]
Description=Minecraft 26.3 Industrial Main Server (Supervised HA + tmux :25567)
After=network-online.target mc-velocity.service
Wants=network-online.target
StartLimitIntervalSec=120
StartLimitBurst=10

[Service]
Type=simple
User=${MC_USER}
Group=${MC_USER}
WorkingDirectory=${MC_ROOT}/current
ExecStartPre=+/usr/local/bin/mc-net-heal --on-mc-start
ExecStart=${MC_ROOT}/scripts/run_supervised.sh
ExecStartPost=+/usr/local/bin/mc-net-heal --on-mc-start
ExecStop=/bin/sh -c 'if /usr/bin/tmux has-session -t mc-fabric 2>/dev/null; then /usr/bin/tmux send-keys -t mc-fabric -l -- "save-all flush"; /usr/bin/tmux send-keys -t mc-fabric Enter; sleep 3; /usr/bin/tmux send-keys -t mc-fabric -l -- "stop"; /usr/bin/tmux send-keys -t mc-fabric Enter; for i in \$(seq 1 25); do /usr/bin/tmux has-session -t mc-fabric 2>/dev/null || exit 0; sleep 1; done; fi'
Restart=always
RestartSec=6
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mc-webops.service <<EOF
[Unit]
Description=MC Edge WebOps v2026.12.21 HA HTTPS Center & Client Hot-Updater
After=network-online.target

[Service]
Type=simple
User=root
Environment=MC_WEBOPS_CONFIG=/etc/mc-webops/config.json
ExecStart=/usr/bin/python3 /opt/mc-webops/mc_webops.py
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/mc-ha-watchdog.service <<EOF
[Unit]
Description=MC Edge High-Availability Health & Network Mapping Self-Healer

[Service]
Type=oneshot
ExecStart=/usr/local/bin/mc-net-heal --watchdog
EOF

cat > /etc/systemd/system/mc-ha-watchdog.timer <<EOF
[Unit]
Description=Run MC Edge HA Self-Healer every 45 seconds

[Timer]
OnBootSec=30s
OnUnitActiveSec=45s
AccuracySec=5s

[Install]
WantedBy=timers.target
EOF

chown -R "${MC_USER}:${MC_USER}" "${MC_ROOT}"
systemctl daemon-reload
systemctl enable --now mc-velocity.service
for i in $(seq 1 15); do
  [ -s "${VEL_DIR}/plugins/floodgate/key.pem" ] && break
  sleep 1
done
if [ -s "${VEL_DIR}/plugins/floodgate/key.pem" ]; then
  for cfg_dir in "${IND_REL}/config" "${CROSS_REL}/config" "${MC_ROOT}/crossplay/config"; do
    mkdir -p "${cfg_dir}/floodgate"
    cp -f "${VEL_DIR}/plugins/floodgate/key.pem" "${cfg_dir}/floodgate/key.pem"
    chown -R "${MC_USER}:${MC_USER}" "${cfg_dir}/floodgate"
  done
fi

systemctl enable mc-webops.service mc-crossplay.service mc-fabric.service mc-ha-watchdog.timer
systemctl restart mc-webops.service mc-ha-watchdog.timer mc-crossplay.service mc-fabric.service

echo "=================================================================="
echo " [9/9] 配置防火墙放行双栈游戏、基岩 NetherNet、3D 语音与热更新端口..."
echo "=================================================================="
if systemctl is-active --quiet firewalld 2>/dev/null; then
  if ip link show tailscale0 >/dev/null 2>&1; then
    firewall-cmd --zone=trusted --add-interface=tailscale0 >/dev/null 2>&1 || true
    firewall-cmd --permanent --zone=trusted --add-interface=tailscale0 >/dev/null 2>&1 || true
  fi
  for p in 25565/tcp 19132/tcp 19132/udp 24454/udp 24455/udp ${WEBOPS_PORT}/tcp ${UPDATER_PORT}/tcp; do
    firewall-cmd --add-port="${p}" >/dev/null 2>&1 || true
    firewall-cmd --permanent --add-port="${p}" >/dev/null 2>&1 || true
  done
fi

echo ""
echo "=================================================================="
echo " ✅ MC Edge v2026.12.21 双子服群组 + WebOps 控制中心 + 热更新台部署完成！"
echo "=================================================================="
echo " 🌐 WebOps 运维中心: https://${DOMAIN_HINT}:${WEBOPS_PORT}/"
echo " 🔄 客户端签名热更新网关: http(s)://${DOMAIN_HINT}:${UPDATER_PORT}/"
echo " 🎮 PC Java 统一联机端口: ${DOMAIN_HINT}:25565 (支持 26.3 完整模组 + 跨版本/零模组自动容错)"
echo " 📱 手机基岩版直连端口: ${DOMAIN_HINT}:19132 (TCP+UDP NetherNet 同图互通)"
if [ -n "${GENERATED_ADMIN_PASS}" ]; then
  echo " 👤 管理员账号: admin  |  初始密码: ${GENERATED_ADMIN_PASS}"
else
  echo " 👤 管理员账号: admin  |  密码沿用原配置 (重置命令: mc-webops-passwd)"
fi
echo "=================================================================="
