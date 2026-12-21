#!/usr/bin/env bash
set -euo pipefail

# /usr/local/bin/mc-dual-backup.sh
# Daily / On-demand Hot + Cold Dual-Layer Backup for MC Edge Server

MC_ROOT="/home/mcserver"
SHARED="${MC_ROOT}/shared"
HOT_DIR="${MC_ROOT}/backups"
COLD_DIR="/root/mc_cold_backups"
HDD_DIR="/mnt/mc_backup/mc_cold_backups"
TMUX_SESS="mc-fabric"
TS="$(date +%Y%m%d_%H%M%S)"
CUR_REL="$(basename "$(readlink -f "${MC_ROOT}/current" 2>/dev/null || echo unknown)")"
HOT_FILE="${HOT_DIR}/mc_hot_${TS}_${CUR_REL}_cron.tar.gz"
COLD_FILE="${COLD_DIR}/mc_cold_${TS}_${CUR_REL}_cron.tar.gz"

mkdir -p "${HOT_DIR}" "${COLD_DIR}"
chmod 700 "${COLD_DIR}"
chown mcserver:mcserver "${HOT_DIR}"

SVC_UP=0
if systemctl is-active --quiet mc-fabric.service; then
  SVC_UP=1
  runuser -u mcserver -- tmux send-keys -t "${TMUX_SESS}" "save-off" C-m || true
  runuser -u mcserver -- tmux send-keys -t "${TMUX_SESS}" "save-all flush" C-m || true
  sleep 4
fi

cleanup() {
  if [ "${SVC_UP}" -eq 1 ]; then
    runuser -u mcserver -- tmux send-keys -t "${TMUX_SESS}" "save-on" C-m || true
  fi
}
trap cleanup EXIT

tar -czf "${HOT_FILE}" -C "${SHARED}" \
  $( [ -d "${SHARED}/world" ] && echo "world" ) \
  $( [ -f "${SHARED}/server.properties" ] && echo "server.properties" ) \
  $( [ -f "${SHARED}/whitelist.json" ] && echo "whitelist.json" ) \
  $( [ -f "${SHARED}/ops.json" ] && echo "ops.json" )

chown mcserver:mcserver "${HOT_FILE}"

# Copy to Root isolated cold backup pool (keep latest 5)
cp -p "${HOT_FILE}" "${COLD_FILE}"
chmod 600 "${COLD_FILE}"

# Optional sync to secondary 320GB HDD if mounted at /mnt/mc_backup
if mountpoint -q /mnt/mc_backup 2>/dev/null; then
  mkdir -p "${HDD_DIR}"
  cp -p "${HOT_FILE}" "${HDD_DIR}/$(basename "${COLD_FILE}")"
  ls -1t "${HDD_DIR}"/mc_cold_*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f
fi

# Prune hot (>7 days) & cold (keep latest 5)
find "${HOT_DIR}" -maxdepth 1 -name "mc_hot_*.tar.gz" -mtime +7 -delete
ls -1t "${COLD_DIR}"/mc_cold_*.tar.gz 2>/dev/null | tail -n +6 | xargs -r rm -f

echo "[$(date '+%F %T')] Dual backup complete: ${HOT_FILE} -> ${COLD_FILE}"
