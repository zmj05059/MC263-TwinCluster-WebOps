#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MC Edge WebOps Center v2.0 (openEuler 24.03 SP3 / Linux Systemd Edition)
Zero-external-dependency HTTPS Web Operations Backend for Minecraft Fabric 26.x Server.
Upgrades in v2.0:
  - Low-frequency Chinese hardware telemetry with Current / Average / Historical Peak (+ timestamp) for CPU temps, CPU load, RAM, and JVM RSS, plus NIC RX/TX throughput
  - Multi-world manager: streaming browser upload (.zip / .tar.gz up to 2GB), smart level.dat normalization, active world switching, and batch checkbox delete (active world locked) -> moves to 320GB HDD (/mnt/mc_backup/mc_recycle_bin) with 7-day auto-purge & 1-click restore
  - Config editor bottom reference dictionary: comprehensive Chinese descriptions for server.properties, start.sh JVM flags, whitelist/ops JSON, and inline mod config comments
  - RCON + literal tmux (-l) + automatic log-capture fallback & pause-when-empty-seconds=-1 health check
  - TLS certificate status inspector (issuer, CN, expiry, self-signed vs Let's Encrypt)
"""

import datetime
import gzip
import hashlib
import hmac
import http.cookies
import http.server
import io
import json
import os
try:
    import pwd
    import grp
except ImportError:
    pwd = None
    grp = None
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
import mc_webops_ext_20261221 as ext2026

CONFIG_PATH = os.environ.get("MC_WEBOPS_CONFIG", "/etc/mc-webops/config.json")

DEFAULT_CONFIG = {
    "bind_host": "::",
    "bind_port": 8443,
    "use_tls": True,
    "tls_cert": "/etc/mc-webops/tls/fullchain.pem",
    "tls_key": "/etc/mc-webops/tls/privkey.pem",
    "admin_user": "admin",
    "password_salt": "",
    "password_hash": "",
    "session_secret": "",
    "session_ttl_seconds": 43200,
    "mc_user": "mcserver",
    "mc_root": "/home/mcserver",
    "cold_backup_dir": "/root/mc_cold_backups",
    "hdd_backup_dir": "/mnt/mc_backup",
    "recycle_retention_days": 7,
    "log_retention_days": 7,
    "telemetry_sample_seconds": 20,
    "route_sample_seconds": 20,
    "hot_retention_count": 10,
    "cold_retention_count": 5,
    "systemd_unit": "mc-fabric.service",
    "tmux_session": "mc-fabric",
    "velocity_unit": "mc-velocity.service",
    "velocity_port": 25565,
    "bedrock_udp_port": 19132,
    "crossplay_unit": "mc-crossplay.service",
    "crossplay_port": 25566,
    "crossplay_rcon_port": 25576,
    "crossplay_root": "/home/mcserver/crossplay",
    "industrial_port": 25567,
    "updater_port": 18480,
    "updater_keys_file": "/etc/mc-webops/updater_keys_server.json",
    "ecs_mirror_url": "http://203.0.113.10:18480",
    "rcon_host": "127.0.0.1",
    "rcon_port": 25575,
    "rcon_password": "",
    "audit_log": "/mnt/mc_backup/mc_logs/webops_logs/mc-webops-audit.log",
}

STATE_LOCK = threading.Lock()
OP_LOCK = threading.Lock()


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    if not cfg.get("session_secret"):
        cfg["session_secret"] = secrets.token_hex(32)
    return cfg


CONFIG = load_config()


def resolve_audit_log_path() -> str:
    hdd_base = Path(CONFIG.get("hdd_backup_dir", "/mnt/mc_backup"))
    on_hdd = hdd_base.exists() and (os.name != "posix" or os.path.ismount(str(hdd_base)) or str(hdd_base).startswith(tempfile.gettempdir()))
    if on_hdd:
        return str(hdd_base / "mc_logs" / "webops_logs" / "mc-webops-audit.log")
    cfg_p = CONFIG.get("audit_log", "")
    if cfg_p and not cfg_p.startswith("/mnt/mc_backup"):
        return cfg_p
    return str(Path(CONFIG["mc_root"]) / "hdd_logs_fallback" / "webops_logs" / "mc-webops-audit.log")


def audit(actor, ip, action, detail=""):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] actor={actor} ip={ip} action={action} detail={detail}\n"
    sys.stderr.write(line)
    try:
        log_path = resolve_audit_log_path()
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def chown_mc(path_obj):
    if os.name != "posix" or pwd is None:
        return
    try:
        uid = pwd.getpwnam(CONFIG["mc_user"]).pw_uid
        gid = grp.getgrnam(CONFIG["mc_user"]).gr_gid
        p = str(path_obj)
        if os.path.islink(p):
            os.lchown(p, uid, gid)
            return
        os.chown(p, uid, gid)
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                os.chown(root, uid, gid)
                for d in dirs:
                    dp = os.path.join(root, d)
                    if os.path.islink(dp):
                        os.lchown(dp, uid, gid)
                    else:
                        os.chown(dp, uid, gid)
                for fn in files:
                    fp = os.path.join(root, fn)
                    if os.path.islink(fp):
                        os.lchown(fp, uid, gid)
                    else:
                        os.chown(fp, uid, gid)
    except Exception:
        pass


# ---------------- Security: Auth & Rate Limiting ----------------

FAILED_LOGINS = {}
SESSIONS = {}


def hash_password(password: str, salt_hex: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 200_000)
    return dk.hex()


def verify_login(ip: str, username: str, password: str):
    now = time.time()
    with STATE_LOCK:
        rec = FAILED_LOGINS.get(ip)
        if rec and rec[1] > now:
            return None, f"登录失败次数过多，请等待 {int(rec[1] - now)} 秒后重试"

    salt = CONFIG.get("password_salt", "")
    expected = CONFIG.get("password_hash", "")
    if not salt or not expected:
        return None, "服务端尚未初始化管理员密码"

    calc = hash_password(password, salt)
    if hmac.compare_digest(username.strip(), CONFIG.get("admin_user", "admin")) and hmac.compare_digest(calc, expected):
        with STATE_LOCK:
            FAILED_LOGINS.pop(ip, None)
            tok = secrets.token_urlsafe(36)
            csrf = secrets.token_hex(24)
            SESSIONS[tok] = {
                "user": CONFIG["admin_user"],
                "csrf": csrf,
                "exp": now + int(CONFIG.get("session_ttl_seconds", 43200)),
            }
            for k in [k for k, v in SESSIONS.items() if v["exp"] < now]:
                SESSIONS.pop(k, None)
        return {"token": tok, "csrf": csrf, "user": CONFIG["admin_user"]}, None

    with STATE_LOCK:
        cnt = (FAILED_LOGINS.get(ip, [0, 0])[0]) + 1
        FAILED_LOGINS[ip] = [cnt, (now + 900) if cnt >= 5 else 0]
    return None, "用户名或密码错误"


# ---------------- Zero-Noise MC Status Ping + Persistent Keep-Alive RCON ----------------

class RconError(Exception):
    pass


_RCON_NOISE_RE = re.compile(r"(Thread RCON Client /127\.0\.0\.1|\[RCON Listener #\d+/INFO\]: Thread RCON Client)")
_RCON_LOCK = threading.Lock()
_PERSISTENT_RCON_SOCK = None
_PERSISTENT_RCON_CFG = None


def is_local_tcp_port_listening(port: int) -> bool:
    """Checks /proc/net/tcp & tcp6 in 0.1ms without opening any socket (zero RCON log spam!)."""
    if os.name != "posix":
        return False
    hex_port = f":{port:04X}"
    for net_file in ("/proc/net/tcp", "/proc/net/tcp6"):
        if not os.path.exists(net_file):
            continue
        try:
            with open(net_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f.readlines()[1:]:
                    cols = line.split()
                    if len(cols) >= 4 and cols[3] == "0A" and cols[1].upper().endswith(hex_port):
                        return True
        except Exception:
            pass
    return False


def _encode_varint(val: int) -> bytes:
    out = bytearray()
    val &= 0xFFFFFFFF
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _read_varint(sock: socket.socket) -> int:
    num = 0
    for shift in range(0, 35, 7):
        b = sock.recv(1)
        if not b:
            raise EOFError("EOF reading VarInt")
        val = b[0]
        num |= (val & 0x7F) << shift
        if not (val & 0x80):
            return num
    raise ValueError("VarInt too big")


def mc_local_status_ping(host: str = "127.0.0.1", port: int = 25565, timeout: float = 1.2):
    """Queries online player count & names via native MC 0x00 Status Ping (100% silent in server logs!)."""
    try:
        host_b = host.encode("utf-8")
        hs_payload = b"\x00" + _encode_varint(770) + _encode_varint(len(host_b)) + host_b + struct.pack(">H", port) + b"\x01"
        hs_pkt = _encode_varint(len(hs_payload)) + hs_payload
        req_pkt = b"\x01\x00"
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall(hs_pkt + req_pkt)
            _ = _read_varint(s)
            pkt_id = _read_varint(s)
            if pkt_id != 0:
                return None
            str_len = _read_varint(s)
            if str_len <= 0 or str_len > 524288:
                return None
            buf = bytearray()
            while len(buf) < str_len:
                chunk = s.recv(min(16384, str_len - len(buf)))
                if not chunk:
                    break
                buf.extend(chunk)
        data = json.loads(buf.decode("utf-8", errors="replace"))
        p = data.get("players", {})
        names = [str(x.get("name", "")).strip() for x in (p.get("sample") or []) if x.get("name")]
        return {
            "online": int(p.get("online", 0)),
            "max": int(p.get("max", 10)),
            "names": names,
        }
    except Exception:
        return None


def _close_persistent_rcon():
    global _PERSISTENT_RCON_SOCK, _PERSISTENT_RCON_CFG
    if _PERSISTENT_RCON_SOCK is not None:
        try:
            _PERSISTENT_RCON_SOCK.close()
        except Exception:
            pass
    _PERSISTENT_RCON_SOCK = None
    _PERSISTENT_RCON_CFG = None


def rcon_command(cmd: str, timeout: float = 3.5) -> str:
    global _PERSISTENT_RCON_SOCK, _PERSISTENT_RCON_CFG
    host = CONFIG.get("rcon_host", "127.0.0.1")
    port = int(CONFIG.get("rcon_port", 25575))
    password = ""
    sp = Path(CONFIG["mc_root"]) / "shared" / "server.properties"
    if sp.exists():
        for line in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("rcon.password="):
                password = line.split("=", 1)[1].strip()
            elif line.startswith("rcon.port="):
                try:
                    port = int(line.split("=", 1)[1].strip())
                except ValueError:
                    pass
    if not password:
        password = CONFIG.get("rcon_password", "")
    if not password:
        raise RconError("RCON 密码未配置")

    def _pack(req_id: int, pkt_type: int, payload: str) -> bytes:
        body = struct.pack("<ii", req_id, pkt_type) + payload.encode("utf-8") + b"\x00\x00"
        return struct.pack("<i", len(body)) + body

    def _recv_pkt(sock: socket.socket):
        raw_len = b""
        while len(raw_len) < 4:
            chunk = sock.recv(4 - len(raw_len))
            if not chunk:
                raise RconError("RCON 连接被服务端关闭")
            raw_len += chunk
        (pkt_len,) = struct.unpack("<i", raw_len)
        if pkt_len < 10 or pkt_len > 1048576:
            raise RconError(f"RCON 包长度异常: {pkt_len}")
        data = b""
        while len(data) < pkt_len:
            chunk = sock.recv(pkt_len - len(data))
            if not chunk:
                raise RconError("RCON 数据包不完整")
            data += chunk
        req_id, pkt_type = struct.unpack("<ii", data[:8])
        text = data[8:-2].decode("utf-8", errors="replace")
        return req_id, pkt_type, text

    cfg_tuple = (host, port, password)
    with _RCON_LOCK:
        for attempt in range(2):
            try:
                if _PERSISTENT_RCON_SOCK is None or _PERSISTENT_RCON_CFG != cfg_tuple:
                    _close_persistent_rcon()
                    s = socket.create_connection((host, port), timeout=timeout)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    s.settimeout(timeout)
                    s.sendall(_pack(1, 3, password))
                    rid, _, _ = _recv_pkt(s)
                    if rid == -1:
                        s.close()
                        raise RconError("RCON 密码认证失败")
                    _PERSISTENT_RCON_SOCK = s
                    _PERSISTENT_RCON_CFG = cfg_tuple

                _PERSISTENT_RCON_SOCK.settimeout(timeout)
                _PERSISTENT_RCON_SOCK.sendall(_pack(2, 2, cmd))
                _, _, resp = _recv_pkt(_PERSISTENT_RCON_SOCK)
                return resp
            except RconError as re_err:
                _close_persistent_rcon()
                if "密码认证失败" in str(re_err) or attempt == 1:
                    raise
            except Exception as ex:
                _close_persistent_rcon()
                if attempt == 1:
                    raise RconError(str(ex))


COMMON_TYPOS = {
    "lsit": "list",
    "whitelit": "whitelist",
    "stopp": "stop",
}


def get_last_crash_hint() -> str:
    log_file = Path(CONFIG["mc_root"]) / "current" / "logs" / "latest.log"
    if not log_file.exists():
        return ""
    try:
        tail_lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-45:]
        errs = [ln.strip() for ln in tail_lines if ("ERROR" in ln or "Exception:" in ln or "Failed to" in ln)]
        return errs[-1][:220] if errs else ""
    except Exception:
        return ""


def send_mc_command(cmd: str) -> dict:
    cmd = cmd.strip().lstrip("/")
    if not cmd:
        return {"ok": False, "via": "none", "error": "不能发送空指令", "output": "不能发送空指令"}
    parts = cmd.split()
    first_word = parts[0].lower()
    typo_note = ""
    if first_word in COMMON_TYPOS:
        fixed = COMMON_TYPOS[first_word]
        parts[0] = fixed
        cmd = " ".join(parts)
        typo_note = f"(已自动纠正拼写: {first_word} → {fixed})\n"

    log_file = Path(CONFIG["mc_root"]) / "current" / "logs" / "latest.log"
    pre_off = log_file.stat().st_size if log_file.exists() else 0

    try:
        out = rcon_command(cmd)
        clean = re.sub(r"§[0-9a-fk-orA-FK-OR]", "", out).strip()
        if not clean and log_file.exists():
            # Some mods (e.g. spark tps / spark health / chunky) emit async replies to server log after RCON returns empty
            time.sleep(0.6)
            if log_file.stat().st_size > pre_off:
                with open(log_file, "rb") as lf:
                    lf.seek(pre_off)
                    raw_log = lf.read(32768).decode("utf-8", errors="replace")
                clean_lines = [
                    ln for ln in re.sub(r"§[0-9a-fk-orA-FK-OR]", "", raw_log).splitlines()
                    if "Thread RCON Client" not in ln and ln.strip()
                ]
                clean = "\n".join(clean_lines).strip()
        return {"ok": True, "via": "rcon", "output": typo_note + (clean or "(指令已通过 RCON 同步执行完毕)")}
    except Exception as e_rcon:
        if os.name == "posix":
            sess = CONFIG.get("tmux_session", "mc-fabric")
            mc_user = CONFIG.get("mc_user", "mcserver")
            try:
                r1 = subprocess.run(
                    ["runuser", "-u", mc_user, "--", "tmux", "send-keys", "-t", sess, "-l", "--", cmd],
                    capture_output=True, text=True, timeout=6,
                )
                r2 = subprocess.run(
                    ["runuser", "-u", mc_user, "--", "tmux", "send-keys", "-t", sess, "Enter"],
                    capture_output=True, text=True, timeout=6,
                )
                if r1.returncode == 0 and r2.returncode == 0:
                    time.sleep(0.85)
                    captured = ""
                    if log_file.exists() and log_file.stat().st_size > pre_off:
                        with open(log_file, "rb") as lf:
                            lf.seek(pre_off)
                            captured = lf.read(32768).decode("utf-8", errors="replace").strip()
                    msg = captured if captured else f"(游戏正在初始化或 RCON 尚未就绪，已通过 tmux 投递完整指令: {cmd})"
                    return {"ok": True, "via": "tmux", "output": typo_note + msg}
            except Exception:
                pass
        hint = get_last_crash_hint()
        hint_str = f" | 最近日志异常: {hint}" if hint else ""
        err_msg = f"指令未送达：Minecraft 服务端当前未运行或正在启动中 ({e_rcon}){hint_str}"
        return {"ok": False, "via": "error", "error": err_msg, "output": err_msg}


# ---------------- Chinese Sensor Naming & Low-Frequency Avg/Peak Telemetry ----------------

def translate_sensor_name(chip: str, label: str) -> str:
    c = chip.lower()
    l = label.strip()
    ll = l.lower()
    if "package id" in ll:
        num = re.sub(r"[^0-9]", "", l) or "0"
        return f"CPU 封装总温度 (插槽 {num})"
    if ll.startswith("core "):
        num = re.sub(r"[^0-9]", "", l) or "0"
        return f"CPU 物理核心 {num} 温度"
    if "coretemp" in c and ll.startswith("temp"):
        num = re.sub(r"[^0-9]", "", l) or "1"
        return f"CPU 传感器 #{num} 温度"
    if "acpitz" in c or "acpitz" in ll:
        return "主板 ACPI 热区温度"
    if "pch" in c or "pch" in ll:
        return "主板 B85 芯片组温度"
    if "nvme" in c or "drivetemp" in c:
        return f"硬盘温度 ({l})"
    return f"硬件传感器 ({chip} - {l})"


def read_raw_temperatures():
    temps = []
    hwmon_root = Path("/sys/class/hwmon")
    if hwmon_root.exists():
        for hw in sorted(hwmon_root.iterdir()):
            chip = (hw / "name").read_text().strip() if (hw / "name").exists() else hw.name
            for tin in sorted(hw.glob("temp*_input")):
                try:
                    val_c = round(int(tin.read_text().strip()) / 1000.0, 1)
                    if -20 < val_c < 130:
                        lbl_file = hw / tin.name.replace("_input", "_label")
                        lbl = lbl_file.read_text().strip() if lbl_file.exists() else tin.stem
                        key = f"{chip}:{lbl}"
                        temps.append({"key": key, "name_cn": translate_sensor_name(chip, lbl), "celsius": val_c})
                except Exception:
                    pass
    if not temps:
        tz_root = Path("/sys/class/thermal")
        if tz_root.exists():
            for tz in sorted(tz_root.glob("thermal_zone*")):
                try:
                    val_c = round(int((tz / "temp").read_text().strip()) / 1000.0, 1)
                    ttype = (tz / "type").read_text().strip() if (tz / "type").exists() else tz.name
                    if -20 < val_c < 130:
                        key = f"tz:{tz.name}"
                        temps.append({"key": key, "name_cn": translate_sensor_name(ttype, tz.name), "celsius": val_c})
                except Exception:
                    pass
    return temps


def read_cpu_model_and_freq():
    model = "未知处理器"
    mhz = 0
    cores = os.cpu_count() or 1
    if os.path.exists("/proc/cpuinfo"):
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("model name") and ":" in line and model == "未知处理器":
                    model = line.split(":", 1)[1].strip()
                elif line.startswith("cpu MHz") and ":" in line and mhz == 0:
                    mhz = round(float(line.split(":", 1)[1].strip()))
        except Exception:
            pass
    return {"model": model, "mhz": mhz, "logical_cores": cores}


def read_memory_and_mc_proc():
    mem = {
        "total_mb": 0, "used_mb": 0, "avail_mb": 0, "cached_mb": 0,
        "pct": 0.0, "swap_total_mb": 0, "swap_used_mb": 0,
    }
    if os.path.exists("/proc/meminfo"):
        info = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if ":" in line:
                    k, v = line.split(":", 1)
                    info[k.strip()] = int(v.strip().split()[0])
        tot = info.get("MemTotal", 0) // 1024
        avail = info.get("MemAvailable", info.get("MemFree", 0)) // 1024
        used = max(0, tot - avail)
        cached = (info.get("Buffers", 0) + info.get("Cached", 0)) // 1024
        st = info.get("SwapTotal", 0) // 1024
        sf = info.get("SwapFree", 0) // 1024
        mem = {
            "total_mb": tot, "used_mb": used, "avail_mb": avail, "cached_mb": cached,
            "pct": round((used / tot * 100.0), 1) if tot else 0.0,
            "swap_total_mb": st, "swap_used_mb": max(0, st - sf),
        }

    mc_proc = {"pid": None, "rss_mb": 0, "threads": 0}
    proc_root = Path("/proc")
    if proc_root.exists():
        for p in proc_root.iterdir():
            if not p.name.isdigit():
                continue
            try:
                cmd = (p / "cmdline").read_bytes().decode("utf-8", errors="ignore")
                if "fabric-server-launch.jar" in cmd or ("nogui" in cmd and "java" in cmd):
                    status_txt = (p / "status").read_text(encoding="utf-8", errors="ignore")
                    m_rss = re.search(r"VmRSS:\s+(\d+)\s+kB", status_txt)
                    m_thr = re.search(r"Threads:\s+(\d+)", status_txt)
                    mc_proc = {
                        "pid": int(p.name),
                        "rss_mb": (int(m_rss.group(1)) // 1024) if m_rss else 0,
                        "threads": int(m_thr.group(1)) if m_thr else 0,
                    }
                    break
            except Exception:
                continue
    return mem, mc_proc


def read_net_bytes():
    rx_total, tx_total = 0, 0
    if os.path.exists("/proc/net/dev"):
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            if ":" not in line:
                continue
            iface, rest = line.split(":", 1)
            iface = iface.strip()
            if iface == "lo":
                continue
            cols = rest.split()
            if len(cols) >= 9:
                rx_total += int(cols[0])
                tx_total += int(cols[8])
    return rx_total, tx_total


class TelemetryTracker:
    """Low-frequency background hardware statistics accumulator (Current / Average / Peak)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.prev_idle = 0
        self.prev_total = 0
        self.prev_net_rx, self.prev_net_tx = read_net_bytes()
        self.prev_net_ts = time.time()
        self.net_rx_kbps = 0.0
        self.net_tx_kbps = 0.0
        self.started_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.reset_stats_unlocked()
        self._sample_cpu_pct()

    def reset_stats_unlocked(self):
        self.started_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.samples = 0
        self.temp_stats = {}  # key -> {name_cn, current, sum, count, min, peak, peak_time}
        self.cpu_stats = {"current": 0.0, "sum": 0.0, "peak": 0.0, "peak_time": "-"}
        self.mem_stats = {"current_pct": 0.0, "sum_pct": 0.0, "peak_pct": 0.0, "peak_mb": 0}
        self.jvm_stats = {"current_mb": 0, "peak_mb": 0, "peak_time": "-"}

    def reset(self):
        with self.lock:
            self.reset_stats_unlocked()
        self.record_sample()

    def _sample_cpu_pct(self) -> float:
        if not os.path.exists("/proc/stat"):
            return 0.0
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                nums = [int(x) for x in f.readline().split()[1:]]
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            total = sum(nums)
            dt = total - self.prev_total
            di = idle - self.prev_idle
            self.prev_total, self.prev_idle = total, idle
            if dt > 0:
                return round(max(0.0, min(100.0, (1.0 - di / dt) * 100.0)), 1)
        except Exception:
            pass
        return self.cpu_stats["current"]

    def record_sample(self):
        now_str = datetime.datetime.now().strftime("%H:%M:%S")
        cpu_pct = self._sample_cpu_pct()
        raw_temps = read_raw_temperatures()
        mem, mc_proc = read_memory_and_mc_proc()
        rx, tx = read_net_bytes()
        now_ts = time.time()

        with self.lock:
            self.samples += 1
            dt_net = max(0.5, now_ts - self.prev_net_ts)
            if rx >= self.prev_net_rx and tx >= self.prev_net_tx:
                self.net_rx_kbps = round((rx - self.prev_net_rx) / 1024.0 / dt_net, 1)
                self.net_tx_kbps = round((tx - self.prev_net_tx) / 1024.0 / dt_net, 1)
            self.prev_net_rx, self.prev_net_tx, self.prev_net_ts = rx, tx, now_ts

            self.cpu_stats["current"] = cpu_pct
            self.cpu_stats["sum"] += cpu_pct
            if cpu_pct >= self.cpu_stats["peak"]:
                self.cpu_stats["peak"] = cpu_pct
                self.cpu_stats["peak_time"] = now_str

            self.mem_stats["current_pct"] = mem["pct"]
            self.mem_stats["sum_pct"] += mem["pct"]
            if mem["pct"] >= self.mem_stats["peak_pct"]:
                self.mem_stats["peak_pct"] = mem["pct"]
                self.mem_stats["peak_mb"] = mem["used_mb"]

            rss = mc_proc["rss_mb"]
            self.jvm_stats["current_mb"] = rss
            if rss >= self.jvm_stats["peak_mb"]:
                self.jvm_stats["peak_mb"] = rss
                if rss > 0:
                    self.jvm_stats["peak_time"] = now_str

            for t in raw_temps:
                k = t["key"]
                v = t["celsius"]
                rec = self.temp_stats.get(k)
                if not rec:
                    self.temp_stats[k] = {
                        "name_cn": t["name_cn"],
                        "current": v,
                        "sum": v,
                        "count": 1,
                        "min": v,
                        "peak": v,
                        "peak_time": now_str,
                    }
                else:
                    rec["name_cn"] = t["name_cn"]
                    rec["current"] = v
                    rec["sum"] += v
                    rec["count"] += 1
                    if v < rec["min"]:
                        rec["min"] = v
                    if v >= rec["peak"]:
                        rec["peak"] = v
                        rec["peak_time"] = now_str
        return mem, mc_proc, rx, tx

    def snapshot(self):
        mem, mc_proc, rx, tx = self.record_sample()
        with self.lock:
            n = max(1, self.samples)
            temps_out = []
            for rec in self.temp_stats.values():
                temps_out.append({
                    "sensor": rec["name_cn"],
                    "current": rec["current"],
                    "avg": round(rec["sum"] / max(1, rec["count"]), 1),
                    "min": rec["min"],
                    "peak": rec["peak"],
                    "peak_time": rec["peak_time"],
                })
            # Overall CPU primary temp summary (first sensor, typically Package id 0)
            temp_summary = temps_out[0] if temps_out else None
            return {
                "stats_since": self.started_at,
                "samples": self.samples,
                "cpu": {
                    "current_pct": self.cpu_stats["current"],
                    "avg_pct": round(self.cpu_stats["sum"] / n, 1),
                    "peak_pct": self.cpu_stats["peak"],
                    "peak_time": self.cpu_stats["peak_time"],
                    **read_cpu_model_and_freq(),
                },
                "temp_summary": temp_summary,
                "temperatures": temps_out,
                "memory": {
                    **mem,
                    "avg_pct": round(self.mem_stats["sum_pct"] / n, 1),
                    "peak_pct": self.mem_stats["peak_pct"],
                    "peak_mb": self.mem_stats["peak_mb"],
                },
                "mc_process": {
                    **mc_proc,
                    "peak_rss_mb": self.jvm_stats["peak_mb"],
                    "peak_time": self.jvm_stats["peak_time"],
                },
                "network": {
                    "rx_total_mb": round(rx / (1024 * 1024), 1),
                    "tx_total_mb": round(tx / (1024 * 1024), 1),
                    "rx_kbps": self.net_rx_kbps,
                    "tx_kbps": self.net_tx_kbps,
                },
            }


TRACKER = TelemetryTracker()


def get_service_state(server: str = "industrial") -> str:
    if os.name != "posix":
        return "inactive"
    unit = CONFIG.get("crossplay_unit", "mc-crossplay.service") if server == "crossplay" else CONFIG.get("systemd_unit", "mc-fabric.service")
    try:
        r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() or "inactive"
    except Exception:
        return "unknown"


class RouteLatencyTracker:
    """Synchronized multi-route availability, RTT & twin-server player occupancy sampler."""
    def __init__(self):
        self.lock = threading.Lock()
        self.stats = {}  # route_id -> {sum_ms, count, current_ms, up, tunnel_up, addr, name}
        self.players_snapshot = None
        self.last_sampled_at = "-"

    def reset(self):
        with self.lock:
            self.stats = {}
        self.sample_routes_async()

    def sample_routes_async(self):
        threading.Thread(target=self.sample_routes, daemon=True).start()

    @staticmethod
    def _unit_up(u: str) -> bool:
        if os.name != "posix":
            return False
        try:
            r = subprocess.run(["systemctl", "is-active", u], capture_output=True, text=True, timeout=3)
            return r.stdout.strip() == "active"
        except Exception:
            return False

    @staticmethod
    def _has_global_ipv6() -> bool:
        if os.name != "posix" or not os.path.exists("/proc/net/if_inet6"):
            return False
        try:
            for ln in Path("/proc/net/if_inet6").read_text(encoding="utf-8", errors="ignore").splitlines():
                cols = ln.split()
                if len(cols) >= 6 and cols[5] not in ("lo", "tailscale0", "docker0"):
                    # Scope 00 is global unicast
                    if cols[3] == "00" and not cols[0].startswith("fe80") and not cols[0].startswith("fd"):
                        return True
        except Exception:
            pass
        return False

    @staticmethod
    def _tcp_rtt_ms(host: str, port: int, timeout: float = 1.6):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return max(1, int(round((time.perf_counter() - t0) * 1000.0)))
        except Exception:
            return None

    def sample_routes(self):
        pub_port = int(CONFIG.get("velocity_port", 25565) or 25565)
        ind_port = int(read_server_prop("server-port", str(CONFIG.get("industrial_port", 25567)), server="industrial") or "25567")
        mc_up = (is_local_tcp_port_listening(pub_port) or is_local_tcp_port_listening(ind_port)) if os.name == "posix" else False
        ecs_unit = self._unit_up("mc-ecs-frpc.service")
        sakura_unit = self._unit_up("natfrp.service")
        ts_unit = self._unit_up("tailscaled.service")
        v6_ok = self._has_global_ipv6()

        sakura_targets = [
            ("sakura_2", "★樱花枣庄(首选)", "frp-node1.example.com", 24738, "frp-node1.example.com:24738"),
            ("sakura_1", "樱花宁波", "frp-node2.example.com", 13261, "frp-node2.example.com:13261"),
        ]

        specs = [
            (sakura_targets[0][0], sakura_targets[0][1], sakura_targets[0][2], sakura_targets[0][3], sakura_targets[0][4], sakura_unit),
            ("ecs_bgp", "阿里云BGP(次选)", "203.0.113.10", 25565 if mc_up else 7000, f"203.0.113.10:{pub_port}", ecs_unit),
            (sakura_targets[1][0], sakura_targets[1][1], sakura_targets[1][2], sakura_targets[1][3], sakura_targets[1][4], sakura_unit),
            ("ipv6", "IPv6直连", "::1", pub_port if is_local_tcp_port_listening(pub_port) else ind_port, f"mc.example.com:{pub_port}", v6_ok),
            ("tailscale", "Tailscale", "100.64.0.10", pub_port if is_local_tcp_port_listening(pub_port) else ind_port, f"100.64.0.10:{pub_port}", ts_unit),
        ]

        rtt_map = {}
        threads = []

        def _probe_one(rid_, rhost_, rport_, tun_ok_):
            rtt_val = None
            if os.name == "posix" and tun_ok_ and (mc_up or rid_ == "ecs_bgp"):
                rtt_val = self._tcp_rtt_ms(rhost_, rport_, timeout=1.4)
            rtt_map[rid_] = rtt_val

        for rid, rname, rhost, rport, raddr, tun_ok in specs:
            th = threading.Thread(target=_probe_one, args=(rid, rhost, rport, tun_ok), daemon=True)
            threads.append(th)
            th.start()

        now_s = datetime.datetime.now().strftime("%H:%M:%S")
        twin_players = sample_twin_players(now_s)

        for th in threads:
            th.join(timeout=1.8)

        sampled_results = []
        for rid, rname, rhost, rport, raddr, tun_ok in specs:
            rtt = rtt_map.get(rid)
            route_ready = bool(tun_ok and mc_up and (rtt is not None))
            sampled_results.append((rid, rname, raddr, tun_ok, route_ready, rtt))

        with self.lock:
            self.last_sampled_at = now_s
            self.players_snapshot = twin_players
            for rid, rname, raddr, tun_ok, route_ready, rtt in sampled_results:
                rec = self.stats.get(rid)
                if not rec:
                    rec = {"id": rid, "name": rname, "addr": raddr, "sum_ms": 0, "count": 0, "current_ms": None, "up": False, "tunnel_up": False}
                    self.stats[rid] = rec
                rec["name"] = rname
                rec["addr"] = raddr
                rec["tunnel_up"] = tun_ok
                rec["up"] = route_ready
                rec["current_ms"] = rtt
                if rtt is not None:
                    rec["sum_ms"] += rtt
                    rec["count"] += 1

    def snapshot(self) -> dict:
        with self.lock:
            if not self.stats:
                routes = [
                    {"id": "sakura_2", "name": "★樱花枣庄(首选)", "addr": "frp-node1.example.com:24738", "up": False, "tunnel_up": False, "current_ms": None, "avg_ms": None, "samples": 0},
                    {"id": "ecs_bgp", "name": "阿里云BGP(次选)", "addr": "203.0.113.10:25565", "up": False, "tunnel_up": False, "current_ms": None, "avg_ms": None, "samples": 0},
                    {"id": "sakura_1", "name": "樱花宁波", "addr": "frp-node2.example.com:13261", "up": False, "tunnel_up": False, "current_ms": None, "avg_ms": None, "samples": 0},
                    {"id": "ipv6", "name": "IPv6直连", "addr": "mc.example.com:25565", "up": False, "tunnel_up": False, "current_ms": None, "avg_ms": None, "samples": 0},
                    {"id": "tailscale", "name": "Tailscale", "addr": "100.64.0.10:25565", "up": False, "tunnel_up": False, "current_ms": None, "avg_ms": None, "samples": 0},
                ]
            else:
                routes = []
                for rec in self.stats.values():
                    avg_v = int(round(rec["sum_ms"] / rec["count"])) if rec["count"] > 0 else None
                    routes.append({
                        "id": rec["id"],
                        "name": rec["name"],
                        "addr": rec["addr"],
                        "up": rec["up"],
                        "tunnel_up": rec["tunnel_up"],
                        "current_ms": rec["current_ms"],
                        "avg_ms": avg_v,
                        "samples": rec["count"],
                    })
            p_snap = dict(self.players_snapshot) if self.players_snapshot else None
            ecs_r = next((x for x in routes if x["id"] == "ecs_bgp"), {})
            sak_rs = [x for x in routes if x["id"].startswith("sakura_")]
            ts_r = next((x for x in routes if x["id"] == "tailscale"), {})
            return {
                "sampled_at": self.last_sampled_at,
                "routes": routes,
                "players": p_snap,
                "ecs_bgp_up": bool(ecs_r.get("up")),
                "ecs_bgp_addr": "203.0.113.10:25565 (含UDP语音24454 / 基岩19132)",
                "sakura_up": any(x.get("up") for x in sak_rs),
                "sakura_endpoints": [f"{x['name']}: {x['addr']}" for x in sak_rs],
                "tailscale_up": bool(ts_r.get("up")),
                "tailscale_addr": "100.64.0.10:25565",
                "ipv6_addr": "mc.example.com:25565",
            }


def sample_twin_players(sampled_at: str = "") -> dict:
    """Samples live online player counts, occupancy ratios & per-subserver rosters synchronously with latency probes."""
    if not sampled_at:
        sampled_at = datetime.datetime.now().strftime("%H:%M:%S")
    ind_rcon_port = int(read_server_prop("rcon.port", str(CONFIG.get("rcon_port", 25575)), server="industrial") or "25575")
    ind_port = int(read_server_prop("server-port", str(CONFIG.get("industrial_port", 25567)), server="industrial") or "25567")
    ind_max = max(1, int(read_server_prop("max-players", "10", server="industrial") or "10"))
    crs_port = int(CONFIG.get("crossplay_port", 25566) or 25566)
    crs_max = max(1, int(read_server_prop("max-players", "10", server="crossplay") or "10"))

    ind_state = get_service_state("industrial")
    crs_state = get_service_state("crossplay")
    rcon_up = is_local_tcp_port_listening(ind_rcon_port) if os.name == "posix" else False

    ind_online, ind_names = 0, []
    if os.name == "posix" and is_local_tcp_port_listening(ind_port):
        p_ind = mc_local_status_ping("127.0.0.1", ind_port, timeout=0.9)
        if p_ind is not None:
            ind_online = int(p_ind["online"])
            ind_max = max(1, int(p_ind["max"] or ind_max))
            ind_names = list(p_ind["names"])

    crs_online, crs_names = 0, []
    if os.name == "posix" and crs_port != ind_port and is_local_tcp_port_listening(crs_port):
        p_crs = mc_local_status_ping("127.0.0.1", crs_port, timeout=0.8)
        if p_crs is not None:
            crs_online = int(p_crs["online"])
            crs_max = max(1, int(p_crs["max"] or crs_max))
            crs_names = list(p_crs["names"])

    total_online = ind_online + crs_online
    total_max = ind_max + crs_max
    total_pct = round(total_online / max(1, total_max) * 100.0, 1)
    ind_pct = round(ind_online / max(1, ind_max) * 100.0, 1)
    crs_pct = round(crs_online / max(1, crs_max) * 100.0, 1)

    combined_names = list(ind_names)
    for cn in crs_names:
        tag = f"{cn}(互通服)"
        if cn not in combined_names and tag not in combined_names:
            combined_names.append(tag)

    return {
        "online": total_online,
        "max": total_max,
        "pct": total_pct,
        "names": combined_names,
        "rcon_up": rcon_up,
        "sampled_at": sampled_at,
        "industrial": {
            "server": "industrial",
            "label": "工业核电主服",
            "state": ind_state,
            "port": ind_port,
            "online": ind_online,
            "max": ind_max,
            "pct": ind_pct,
            "names": ind_names,
        },
        "crossplay": {
            "server": "crossplay",
            "label": "互通共生服",
            "state": crs_state,
            "port": crs_port,
            "online": crs_online,
            "max": crs_max,
            "pct": crs_pct,
            "names": crs_names,
        },
    }


ROUTE_TRACKER = RouteLatencyTracker()


def get_tunnel_matrix() -> dict:
    return ROUTE_TRACKER.snapshot()


def get_tls_cert_status() -> dict:
    cert = CONFIG.get("tls_cert", "")
    if not CONFIG.get("use_tls", True):
        return {"mode": "http", "trusted": False, "label": "HTTP 未加密模式", "expires": "-"}
    if not os.path.exists(cert):
        return {"mode": "missing", "trusted": False, "label": "未找到证书", "expires": "-"}
    try:
        r = subprocess.run(
            ["openssl", "x509", "-in", cert, "-noout", "-issuer", "-subject", "-enddate"],
            capture_output=True, text=True, timeout=3
        )
        txt = r.stdout
        issuer = re.search(r"issuer=(.*)", txt)
        subj = re.search(r"subject=(.*)", txt)
        end = re.search(r"notAfter=(.*)", txt)
        iss_s = issuer.group(1).strip() if issuer else ""
        sub_s = subj.group(1).strip() if subj else ""
        end_s = end.group(1).strip() if end else "-"
        self_signed = ("MCEdgeWebOps" in iss_s) or (iss_s == sub_s)
        return {
            "mode": "self_signed" if self_signed else "ca_trusted",
            "trusted": not self_signed,
            "label": "自签名临时证书 (可执行 mc-setup-https 升级免费受信任锁标)" if self_signed else f"受信任 CA 证书 ({iss_s[:36]})",
            "expires": end_s,
        }
    except Exception:
        return {"mode": "unknown", "trusted": False, "label": "TLS 已启用", "expires": "-"}


def collect_telemetry():
    snap = TRACKER.snapshot()
    load_avg = [0.0, 0.0, 0.0]
    uptime_hours = 0.0
    if os.path.exists("/proc/loadavg"):
        parts = Path("/proc/loadavg").read_text().split()
        load_avg = [float(parts[0]), float(parts[1]), float(parts[2])]
    if os.path.exists("/proc/uptime"):
        uptime_hours = round(float(Path("/proc/uptime").read_text().split()[0]) / 3600.0, 1)

    disks = []
    seen_devs = set()
    for label, path in [
        ("系统根分区 (/)", "/"),
        ("MC 固态数据区 (/home/mcserver)", CONFIG["mc_root"]),
        ("Root 隔离冷备区 (/root/mc_cold_backups)", CONFIG["cold_backup_dir"]),
        ("320GB 机械硬盘备份与回收区 (/mnt/mc_backup)", CONFIG["hdd_backup_dir"]),
    ]:
        if os.path.exists(path):
            try:
                st = os.stat(path)
                if st.st_dev in seen_devs and path not in ("/", CONFIG["mc_root"], CONFIG["hdd_backup_dir"]):
                    continue
                seen_devs.add(st.st_dev)
                u = shutil.disk_usage(path)
                disks.append({
                    "label": label,
                    "path": path,
                    "total_gb": round(u.total / (1024**3), 1),
                    "used_gb": round(u.used / (1024**3), 1),
                    "free_gb": round(u.free / (1024**3), 1),
                    "pct": round(u.used / u.total * 100.0, 1) if u.total else 0.0,
                })
            except Exception:
                pass

    svc_state = get_service_state("industrial")
    crossplay_state = get_service_state("crossplay")
    cur_link = Path(CONFIG["mc_root"]) / "current"
    active_release = Path(os.path.realpath(str(cur_link))).name if (cur_link.exists() or cur_link.is_symlink()) else "未设置"
    active_world = get_active_world_name("industrial")
    crossplay_world = get_active_world_name("crossplay")

    tunnels = get_tunnel_matrix()
    players = tunnels.get("players") or sample_twin_players()
    tunnels["players"] = players

    return {
        "hostname": socket.gethostname(),
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "uptime_hours": uptime_hours,
        "load_avg": load_avg,
        "disks": disks,
        "log_storage": get_log_storage_info(),
        "service_state": svc_state,
        "crossplay_state": crossplay_state,
        "active_release": active_release,
        "active_world": active_world,
        "crossplay_world": crossplay_world,
        "players": players,
        "tls": get_tls_cert_status(),
        "tunnels": tunnels,
        **snap,
    }


# ---------------- Multi-World Manager + Upload + 320GB HDD 7-Day Recycle Bin ----------------

def _is_link_or_junction(p: Path) -> bool:
    return p.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(str(p))


def ensure_allowed_symlinks():
    """Ensures MC 1.20+/26.3 PathAllowList (allowed_symlinks.txt) permits multi-world, shared & 320GB HDD log symlinks."""
    mc_root = Path(CONFIG["mc_root"])
    hdd_base = Path(CONFIG.get("hdd_backup_dir", "/mnt/mc_backup"))
    shared = mc_root / "shared"
    shared.mkdir(parents=True, exist_ok=True)
    allow_file = shared / "allowed_symlinks.txt"
    expected = (
        f"[prefix]{mc_root.as_posix()}/worlds\n"
        f"[prefix]{mc_root.as_posix()}/shared\n"
        f"[prefix]{mc_root.as_posix()}/releases\n"
        f"[prefix]{mc_root.as_posix()}/crossplay\n"
        f"[prefix]{mc_root.as_posix()}/hdd_logs_fallback\n"
        f"[prefix]{hdd_base.as_posix()}\n"
    )
    if not allow_file.exists() or allow_file.read_text(encoding="utf-8", errors="ignore") != expected:
        allow_file.write_text(expected, encoding="utf-8")
        chown_mc(allow_file)
    crs_root = Path(CONFIG.get("crossplay_root", str(mc_root / "crossplay")))
    if crs_root.exists() and crs_root.is_dir():
        crs_allow = crs_root / "allowed_symlinks.txt"
        if not crs_allow.is_symlink() and (not crs_allow.exists() or crs_allow.read_text(encoding="utf-8", errors="ignore") != expected):
            crs_allow.write_text(expected, encoding="utf-8")
            chown_mc(crs_allow)
    rel_root = mc_root / "releases"
    if rel_root.exists():
        for rel in rel_root.iterdir():
            if rel.is_dir():
                dst = rel / "allowed_symlinks.txt"
                if not dst.exists() and not dst.is_symlink():
                    try:
                        if os.name == "posix":
                            os.symlink(str(allow_file), str(dst))
                            chown_mc(dst)
                        else:
                            shutil.copy2(allow_file, dst)
                    except Exception:
                        pass


def ensure_worlds_layout() -> Path:
    """Ensures /home/mcserver/worlds/<name> layout with both shared/world (industrial) and crossplay/world symlinked cleanly."""
    ensure_allowed_symlinks()
    mc_root = Path(CONFIG["mc_root"])
    worlds_dir = mc_root / "worlds"
    shared_world = mc_root / "shared" / "world"
    worlds_dir.mkdir(parents=True, exist_ok=True)
    (mc_root / "shared").mkdir(parents=True, exist_ok=True)

    if shared_world.exists() and not _is_link_or_junction(shared_world):
        target = worlds_dir / "main_world"
        if target.exists():
            target = worlds_dir / f"main_world_{int(time.time())}"
        shutil.move(str(shared_world), str(target))
        _create_dir_link(target, shared_world)
    elif not shared_world.exists() and not _is_link_or_junction(shared_world):
        target = worlds_dir / "main_world"
        target.mkdir(parents=True, exist_ok=True)
        _create_dir_link(target, shared_world)

    crs_root = Path(CONFIG.get("crossplay_root", str(mc_root / "crossplay")))
    if crs_root.exists() and crs_root.is_dir():
        crs_world = crs_root / "world"
        if crs_world.exists() and not _is_link_or_junction(crs_world):
            target_crs = worlds_dir / "crossplay_world"
            if target_crs.exists():
                target_crs = worlds_dir / f"crossplay_world_{int(time.time())}"
            shutil.move(str(crs_world), str(target_crs))
            _create_dir_link(target_crs, crs_world)
        elif not crs_world.exists() and not _is_link_or_junction(crs_world):
            target_crs = worlds_dir / "crossplay_world"
            target_crs.mkdir(parents=True, exist_ok=True)
            _create_dir_link(target_crs, crs_world)

    chown_mc(worlds_dir)
    return worlds_dir


def _create_dir_link(target: Path, link_path: Path):
    if link_path.is_symlink() or link_path.is_file():
        link_path.unlink()
    elif getattr(os.path, "isjunction", lambda _: False)(str(link_path)):
        os.rmdir(str(link_path))
    elif link_path.exists():
        shutil.rmtree(link_path)
    if os.name == "posix":
        os.symlink(str(target), str(link_path))
        chown_mc(link_path)
    else:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link_path), str(target)], check=True, capture_output=True)


def get_server_world_link(server: str = "industrial") -> Path:
    mc_root = Path(CONFIG["mc_root"])
    if server == "crossplay":
        return Path(CONFIG.get("crossplay_root", str(mc_root / "crossplay"))) / "world"
    return mc_root / "shared" / "world"


def get_active_world_name(server: str = "industrial") -> str:
    wlink = get_server_world_link(server)
    if wlink.exists() or wlink.is_symlink():
        try:
            return Path(os.path.realpath(str(wlink))).name
        except Exception:
            return wlink.name
    return "crossplay_world" if server == "crossplay" else "main_world"


def get_hdd_recycle_dir() -> tuple:
    hdd_base = Path(CONFIG.get("hdd_backup_dir", "/mnt/mc_backup"))
    on_hdd = hdd_base.exists() and (os.name != "posix" or os.path.ismount(str(hdd_base)) or str(hdd_base).startswith(tempfile.gettempdir()))
    if on_hdd:
        rec = hdd_base / "mc_recycle_bin"
    else:
        rec = Path(CONFIG["mc_root"]) / "hdd_recycle_fallback"
    rec.mkdir(parents=True, exist_ok=True)
    return rec, on_hdd


def get_hdd_logs_dir() -> tuple:
    hdd_base = Path(CONFIG.get("hdd_backup_dir", "/mnt/mc_backup"))
    on_hdd = hdd_base.exists() and (os.name != "posix" or os.path.ismount(str(hdd_base)) or str(hdd_base).startswith(tempfile.gettempdir()))
    logs_root = (hdd_base / "mc_logs") if on_hdd else (Path(CONFIG["mc_root"]) / "hdd_logs_fallback")
    for sub in ("server_logs", "crash_reports", "webops_logs"):
        (logs_root / sub).mkdir(parents=True, exist_ok=True)
    if not on_hdd:
        chown_mc(logs_root)
    return logs_root, on_hdd


def ensure_logs_layout() -> Path:
    """Migrates & links server logs and crash-reports onto 320GB HDD (/mnt/mc_backup/mc_logs) adjacent to map backups."""
    ensure_allowed_symlinks()
    logs_root, _ = get_hdd_logs_dir()
    srv_logs = logs_root / "server_logs"
    crash_dir = logs_root / "crash_reports"
    mc_root = Path(CONFIG["mc_root"])
    shared = mc_root / "shared"
    shared.mkdir(parents=True, exist_ok=True)

    for link_name, target_dir in [("logs", srv_logs), ("crash-reports", crash_dir)]:
        shared_link = shared / link_name
        if shared_link.exists() and not _is_link_or_junction(shared_link):
            for f in list(shared_link.iterdir()):
                if f.is_file() and not (target_dir / f.name).exists():
                    shutil.copy2(f, target_dir / f.name)
            shutil.rmtree(shared_link, ignore_errors=True)
        if not _is_link_or_junction(shared_link) or (os.name == "posix" and os.path.realpath(str(shared_link)) != os.path.realpath(str(target_dir))):
            _create_dir_link(target_dir, shared_link)

    rel_root = mc_root / "releases"
    if rel_root.exists():
        for rel in rel_root.iterdir():
            if not rel.is_dir():
                continue
            for link_name, target_dir in [("logs", srv_logs), ("crash-reports", crash_dir)]:
                rel_item = rel / link_name
                if rel_item.exists() and not _is_link_or_junction(rel_item):
                    for f in list(rel_item.iterdir()):
                        if f.is_file():
                            dst_f = target_dir / f.name
                            if not dst_f.exists() or f.name == "latest.log":
                                shutil.copy2(f, dst_f)
                    shutil.rmtree(rel_item, ignore_errors=True)
                if not _is_link_or_junction(rel_item):
                    _create_dir_link(shared / link_name, rel_item)
    return logs_root


def purge_expired_logs():
    """Enforces strict 7-day maximum retention on all Minecraft, crash, and WebOps logs on 320GB HDD."""
    logs_root, _ = get_hdd_logs_dir()
    retention_days = max(1, int(CONFIG.get("log_retention_days", 7)))
    retention_sec = retention_days * 86400
    now = time.time()
    cutoff_date = (datetime.datetime.now() - datetime.timedelta(days=retention_days)).strftime("%Y-%m-%d")
    purged_files = []

    for sub in ("server_logs", "crash_reports", "webops_logs"):
        sdir = logs_root / sub
        if not sdir.exists():
            continue
        for item in list(sdir.iterdir()):
            if not item.is_file():
                continue
            try:
                # Cap runaway single-session latest.log at 64MB while keeping recent 16MB
                if item.name == "latest.log":
                    if item.stat().st_size > 64 * 1024 * 1024:
                        with open(item, "rb") as rf:
                            rf.seek(-16 * 1024 * 1024, os.SEEK_END)
                            tail_b = rf.read()
                        nl = tail_b.find(b"\n")
                        if nl > 0:
                            tail_b = tail_b[nl + 1:]
                        item.write_bytes(tail_b)
                    continue
                # Prune dated audit/backup logs by line timestamp if active, or delete rotated files older than 7 days
                if item.name in ("mc-webops-audit.log", "mc-backup.log"):
                    if (now - item.stat().st_mtime) >= retention_sec and item.stat().st_size == 0:
                        item.unlink()
                    elif item.stat().st_size > 256 * 1024:
                        lines = item.read_text(encoding="utf-8", errors="replace").splitlines()
                        kept = [ln for ln in lines if not (ln.startswith("[20") and len(ln) >= 11 and ln[1:11] < cutoff_date)]
                        if len(kept) != len(lines):
                            item.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
                    continue
                if (now - item.stat().st_mtime) >= retention_sec:
                    item.unlink()
                    purged_files.append(item.name)
            except Exception:
                pass
    return purged_files


def get_log_storage_info() -> dict:
    logs_root, on_hdd = get_hdd_logs_dir()
    file_cnt = 0
    total_b = 0
    for root, _, files in os.walk(logs_root):
        for fn in files:
            file_cnt += 1
            try:
                total_b += os.path.getsize(os.path.join(root, fn))
            except Exception:
                pass
    return {
        "path": logs_root.as_posix(),
        "on_hdd": on_hdd,
        "retention_days": int(CONFIG.get("log_retention_days", 7)),
        "size_mb": round(total_b / (1024 * 1024), 2),
        "file_count": file_cnt,
    }


def purge_expired_recycle_items():
    rec_dir, _ = get_hdd_recycle_dir()
    retention_sec = int(CONFIG.get("recycle_retention_days", 7)) * 86400
    now = time.time()
    purged = []
    if not rec_dir.exists():
        return purged
    for item in list(rec_dir.iterdir()):
        try:
            deleted_ts = item.stat().st_mtime
            meta_f = item / ".recycle_meta.json" if item.is_dir() else None
            if meta_f and meta_f.exists():
                deleted_ts = float(json.loads(meta_f.read_text(encoding="utf-8")).get("deleted_at", deleted_ts))
            if (now - deleted_ts) >= retention_sec:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink()
                purged.append(item.name)
        except Exception:
            pass
    return purged


def dir_size_mb(p: Path) -> float:
    total = 0
    for root, _, files in os.walk(p):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except Exception:
                pass
    return round(total / (1024 * 1024), 2)


CURATED_SEED_PRESETS = [
    {
        "seed": "7215514390165603213",
        "suggested_name": "高山河谷工业城",
        "tag": "工业与核电首选",
        "title": "【工业基建首选】群山环抱河谷盆地与高山湖 (7215514390165603213)",
        "desc": "出生点紧邻巨型环形山脉围绕的开阔平坦河谷与深水湖泊：充沛水源直供 Ala 沸水核反应堆与机械动力蒸汽锅炉，平坦谷底易铺设现代工厂流水线，四周山体富矿适合架设 BC 采石场。",
    },
    {
        "seed": "5776234811659955444",
        "suggested_name": "火山天池光影服",
        "tag": "光影山水+平原工厂",
        "title": "【光影湖景+重工】火山口翡翠天池与连绵草甸 (5776234811659955444)",
        "desc": "中央为巨型火山口深水天池，一侧接巍峨雪峰、另一侧接辽阔平坦草甸。平地可建超级核电与铁路编组站，湖畔开启水面反射与晨光霞光光影极具电影感。",
    },
    {
        "seed": "-7314086078923408326",
        "suggested_name": "峡谷蒸汽铁路服",
        "tag": "窄轨火车高架桥",
        "title": "【蒸汽铁路奇观】史诗峭壁峡谷与蜿蜒大江 (-7314086078923408326)",
        "desc": "Terralith 标志性高耸岩壁与深邃江流峡谷，极适合使用 Steam 'n' Rails 架设跨江钢铁桁架火车大桥、悬崖吊厢链条传动与大坝水力基地。",
    },
    {
        "seed": "8624896",
        "suggested_name": "樱花雪山画境",
        "tag": "光影截图绝美",
        "title": "【光影山水大片】樱花林、雪山与澄澈内陆湖 (8624896)",
        "desc": "粉白樱花山坡环抱清澈湖湾，背后雪山耸立；搭配落叶纷飞模组与晨光霞光/1.4G电影档光影，日出丁达尔光束与水面云影堪称壁纸级。",
    },
    {
        "seed": "-4530634556500121041",
        "suggested_name": "峡湾海港重工",
        "tag": "沿海核电与港口",
        "title": "【海湾港口重工】壮阔北欧峡湾半岛与深海 (-4530634556500121041)",
        "desc": "天然深水峡湾与平坦半岛交错，无限海水冷却资源适合规划沿海沸水核反应堆群、跨海铁路栈桥与大型物流管道港。",
    },
    {
        "seed": "2026263888",
        "suggested_name": "四季均衡开荒服",
        "tag": "林业养蜂+科技均衡",
        "title": "【全模组均衡开荒】温带森林河湾与富矿山麓 (2026263888)",
        "desc": "多样森林群系（富含蜂巢与橡胶树资源，完美契合林业养蜂杂交与 TechReborn 前期橡胶提取）、宽阔河湾与缓坡山麓兼具，多人开荒最省心。",
    },
]


def _server_props_path(server: str = "industrial") -> Path:
    mc_root = Path(CONFIG["mc_root"])
    if server == "crossplay":
        return Path(CONFIG.get("crossplay_root", str(mc_root / "crossplay"))) / "server.properties"
    return mc_root / "shared" / "server.properties"


def read_server_prop(key: str, default: str = "", server: str = "industrial") -> str:
    sp = _server_props_path(server)
    if sp.exists():
        for ln in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith(f"{key}="):
                return ln.split("=", 1)[1].strip()
    return default


def update_server_props(updates: dict, server: str = "industrial"):
    sp = _server_props_path(server)
    sp.parent.mkdir(parents=True, exist_ok=True)
    lines = sp.read_text(encoding="utf-8", errors="ignore").splitlines() if sp.exists() else []
    done = set()
    new_lines = []
    for ln in lines:
        if "=" in ln and not ln.lstrip().startswith("#"):
            k = ln.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f"{k}={updates[k]}")
                done.add(k)
                continue
        new_lines.append(ln)
    for k, v in updates.items():
        if k not in done:
            new_lines.append(f"{k}={v}")
    sp.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    chown_mc(sp)


_LEVEL_DAT_CACHE = {}


def extract_level_dat_info(level_dat: Path) -> dict:
    """Zero-dependency pure-Python gzipped NBT reader extracting real seed, LevelName & GameType from level.dat."""
    if not level_dat.exists() or not level_dat.is_file():
        return {}
    try:
        st = level_dat.stat()
        ckey = str(level_dat)
        cached = _LEVEL_DAT_CACHE.get(ckey)
        if cached and cached[0] == st.st_mtime:
            return cached[1]

        raw = level_dat.read_bytes()
        buf = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        n = len(buf)
        pos = 0

        def _read_u16():
            nonlocal pos
            v = struct.unpack_from(">H", buf, pos)[0]
            pos += 2
            return v

        def _read_i32():
            nonlocal pos
            v = struct.unpack_from(">i", buf, pos)[0]
            pos += 4
            return v

        def _read_str():
            nonlocal pos
            ln = _read_u16()
            s = buf[pos:pos + ln].decode("utf-8", "replace")
            pos += ln
            return s

        def _parse_payload(tag_type: int):
            nonlocal pos
            if tag_type == 1:
                v = struct.unpack_from(">b", buf, pos)[0]
                pos += 1
                return v
            if tag_type == 2:
                v = struct.unpack_from(">h", buf, pos)[0]
                pos += 2
                return v
            if tag_type == 3:
                return _read_i32()
            if tag_type == 4:
                v = struct.unpack_from(">q", buf, pos)[0]
                pos += 8
                return v
            if tag_type == 5:
                v = struct.unpack_from(">f", buf, pos)[0]
                pos += 4
                return v
            if tag_type == 6:
                v = struct.unpack_from(">d", buf, pos)[0]
                pos += 8
                return v
            if tag_type == 7:
                ln = _read_i32()
                pos += max(0, ln)
                return None
            if tag_type == 8:
                return _read_str()
            if tag_type == 9:
                elem_type = buf[pos]
                pos += 1
                cnt = _read_i32()
                for _ in range(max(0, cnt)):
                    _parse_payload(elem_type)
                return None
            if tag_type == 10:
                comp = {}
                while pos < n:
                    t = buf[pos]
                    pos += 1
                    if t == 0:
                        break
                    k = _read_str()
                    comp[k] = _parse_payload(t)
                return comp
            if tag_type == 11:
                cnt = _read_i32()
                pos += max(0, cnt) * 4
                return None
            if tag_type == 12:
                cnt = _read_i32()
                pos += max(0, cnt) * 8
                return None
            raise ValueError(f"Unknown NBT tag {tag_type}")

        if pos >= n or buf[pos] != 10:
            return {}
        pos += 1
        _ = _read_str()
        root_comp = _parse_payload(10) or {}
        data_comp = root_comp.get("Data") if isinstance(root_comp.get("Data"), dict) else root_comp

        seed_val = ""
        wgs = data_comp.get("WorldGenSettings")
        if isinstance(wgs, dict) and "seed" in wgs and wgs["seed"] is not None:
            seed_val = str(wgs["seed"])
        elif "RandomSeed" in data_comp and data_comp["RandomSeed"] is not None:
            seed_val = str(data_comp["RandomSeed"])
        elif isinstance(root_comp.get("data"), dict) and root_comp["data"].get("seed") is not None:
            seed_val = str(root_comp["data"]["seed"])

        # MC 26.x splits WorldGenSettings out of level.dat into data/minecraft/world_gen_settings.dat
        if not seed_val and level_dat.name == "level.dat":
            wgs_dat = level_dat.parent / "data" / "minecraft" / "world_gen_settings.dat"
            if wgs_dat.exists() and wgs_dat.is_file():
                wgs_info = extract_level_dat_info(wgs_dat)
                if wgs_info.get("seed"):
                    seed_val = str(wgs_info["seed"])

        gm_map = {0: "survival", 1: "creative", 2: "adventure", 3: "spectator"}
        info = {
            "seed": seed_val,
            "level_name": str(data_comp.get("LevelName", "")),
            "gamemode": gm_map.get(data_comp.get("GameType"), ""),
        }
        _LEVEL_DAT_CACHE[ckey] = (st.st_mtime, info)
        return info
    except Exception:
        return {}


def read_world_meta(wdir: Path) -> dict:
    mf = wdir / ".world_meta.json"
    if mf.exists():
        try:
            return json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def write_world_meta(wdir: Path, updates: dict) -> dict:
    meta = read_world_meta(wdir)
    meta.update(updates)
    mf = wdir / ".world_meta.json"
    mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    chown_mc(mf)
    return meta


def infer_world_family(dir_name: str, meta: dict = None) -> str:
    if meta and meta.get("family"):
        return str(meta["family"]).strip()
    base = re.sub(r"(__clean_[a-z]+_\d+.*|__v\d+.*|_snap_\d+.*|_restored_\d+.*|_\d{6})$", "", dir_name)
    return base or dir_name


def resolve_world_seed(wdir: Path, meta: dict = None, active_on: str = "") -> str:
    if meta is None:
        meta = read_world_meta(wdir)
    s = str(meta.get("seed", "")).strip()
    if s:
        return s
    nbt = extract_level_dat_info(wdir / "level.dat")
    if nbt.get("seed"):
        return str(nbt["seed"])
    if active_on in ("industrial", "crossplay"):
        return read_server_prop("level-seed", "", server=active_on)
    return ""


def send_target_server_command(server: str, cmd: str) -> dict:
    if server == "crossplay":
        rcon_pw = read_server_prop("rcon.password", CONFIG.get("rcon_password", ""), server="crossplay") or CONFIG.get("rcon_password", "")
        crs_rcon = int(read_server_prop("rcon.port", str(CONFIG.get("crossplay_rcon_port", 25576)), server="crossplay") or "25576")
        return ext2026.direct_rcon_exec("127.0.0.1", crs_rcon, rcon_pw, cmd)
    return send_mc_command(cmd)


def list_worlds_and_recycle():
    worlds_dir = ensure_worlds_layout()
    purge_expired_recycle_items()
    ind_active = get_active_world_name("industrial")
    crs_active = get_active_world_name("crossplay")
    ind_running = (get_service_state("industrial") == "active")
    crs_running = (get_service_state("crossplay") == "active")
    twin_p = (ROUTE_TRACKER.snapshot().get("players")) or sample_twin_players()

    worlds = []
    family_dirs = {}
    world_by_name = {}

    for d in sorted(worlds_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not d.is_dir():
            continue
        active_servers = []
        if d.name == ind_active:
            active_servers.append("industrial")
        if d.name == crs_active:
            active_servers.append("crossplay")
        is_act = len(active_servers) > 0
        primary_act = active_servers[0] if active_servers else ""
        has_level = (d / "level.dat").exists()
        meta = read_world_meta(d)
        nbt_info = extract_level_dat_info(d / "level.dat") if has_level else {}
        fam = infer_world_family(d.name, meta)
        seed_val = resolve_world_seed(d, meta, primary_act)
        owner_srv = primary_act or str(meta.get("owner_server", "pool"))
        if primary_act and meta.get("owner_server") != primary_act:
            try:
                meta = write_world_meta(d, {"owner_server": primary_act, **({"seed": seed_val} if seed_val and not meta.get("seed") else {})})
            except Exception:
                pass
        elif seed_val and not meta.get("seed") and (d / ".world_meta.json").exists():
            try:
                meta = write_world_meta(d, {"seed": seed_val})
            except Exception:
                pass

        ver_lbl = meta.get("version_label") or ("初始版" if d.name == fam else d.name.replace(fam, "").lstrip("_"))
        lock_msg = ""
        if "industrial" in active_servers and "crossplay" in active_servers:
            lock_msg = "当前工业主服与互通服正在承载此地图，禁止删除"
        elif "industrial" in active_servers:
            lock_msg = "当前工业核电主服正在承载此地图，禁止删除"
        elif "crossplay" in active_servers:
            lock_msg = "当前手机电脑互通服正在承载此地图，禁止删除"

        w_obj = {
            "name": d.name,
            "family": fam,
            "version_label": ver_lbl,
            "seed": seed_val,
            "note": meta.get("note", ""),
            "gamemode": meta.get("gamemode") or nbt_info.get("gamemode", ""),
            "owner_server": owner_srv,
            "active_on": primary_act,
            "active_servers": active_servers,
            "active": is_act,
            "can_delete": not is_act,
            "lock_reason": lock_msg,
            "has_level_dat": has_level,
            "size_mb": dir_size_mb(d),
            "mtime": datetime.datetime.fromtimestamp(d.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "mtime_ts": d.stat().st_mtime,
        }
        worlds.append(w_obj)
        world_by_name[d.name] = w_obj
        family_dirs.setdefault(fam, []).append(w_obj)

    # Match hot & cold backups to their owning map family
    active_meta = read_world_meta(worlds_dir / ind_active) if (worlds_dir / ind_active).exists() else {}
    active_fam = infer_world_family(ind_active, active_meta)
    default_fam = "main_world" if "main_world" in family_dirs else active_fam

    family_backups = {}
    for tier, bdir in [("hot", Path(CONFIG["mc_root"]) / "backups"), ("cold", Path(CONFIG["cold_backup_dir"]))]:
        if not bdir.exists():
            continue
        for f in sorted(bdir.glob("*.tar.gz"), key=lambda x: x.stat().st_mtime, reverse=True):
            b_fam = default_fam
            b_srv = "industrial"
            meta_sidecar = Path(str(f) + ".meta.json")
            if meta_sidecar.exists():
                try:
                    bm = json.loads(meta_sidecar.read_text(encoding="utf-8"))
                    if bm.get("world_family"):
                        b_fam = bm["world_family"]
                    if bm.get("server"):
                        b_srv = bm["server"]
                except Exception:
                    pass
            else:
                if "_crossplay_" in f.name:
                    b_srv = "crossplay"
                    b_fam = infer_world_family(crs_active, read_world_meta(worlds_dir / crs_active) if (worlds_dir / crs_active).exists() else {})
                m_wf = re.search(r"__wfam-([A-Za-z0-9_\-\u4e00-\u9fa5]+)__", f.name)
                if m_wf:
                    b_fam = m_wf.group(1)
            family_backups.setdefault(b_fam, []).append({
                "kind": "backup",
                "tier": tier,
                "server": b_srv,
                "tier_cn": "热备快照" if tier == "hot" else "隔离冷备",
                "filename": f.name,
                "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                "mtime": datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "mtime_ts": f.stat().st_mtime,
            })

    # Build indented World Family -> Latest Version + Expandable Historical Versions tree
    families = []
    for fam, dirs in family_dirs.items():
        act_hits = [x for x in dirs if x["active"]]
        latest = act_hits[0] if act_hits else dirs[0]
        older_dirs = [
            {
                "kind": "world_dir",
                "tier_cn": ("承载中" if x["active"] else "历史地图分支"),
                **x,
            }
            for x in dirs if x["name"] != latest["name"]
        ]
        baks = family_backups.get(fam, [])
        history = sorted(older_dirs + baks, key=lambda x: x.get("mtime_ts", 0), reverse=True)
        active_servers_in_fam = sorted({s for x in dirs for s in x.get("active_servers", [])})
        families.append({
            "family": fam,
            "active": any(x["active"] for x in dirs),
            "active_servers": active_servers_in_fam,
            "latest": latest,
            "branch_count": len(dirs),
            "history_count": len(history),
            "history": history,
        })
    families.sort(key=lambda f: (0 if f["active"] else 1, -f["latest"].get("mtime_ts", 0)))

    rec_dir, on_hdd = get_hdd_recycle_dir()
    retention_sec = int(CONFIG.get("recycle_retention_days", 7)) * 86400
    now = time.time()
    recycled = []
    for item in sorted(rec_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        meta = {}
        if item.is_dir() and (item / ".recycle_meta.json").exists():
            try:
                meta = json.loads((item / ".recycle_meta.json").read_text(encoding="utf-8"))
            except Exception:
                pass
        del_ts = float(meta.get("deleted_at", item.stat().st_mtime))
        rem_days = round(max(0.0, (del_ts + retention_sec - now) / 86400.0), 1)
        recycled.append({
            "recycle_id": item.name,
            "original_name": meta.get("original_name", item.name),
            "deleted_time": datetime.datetime.fromtimestamp(del_ts).strftime("%Y-%m-%d %H:%M:%S"),
            "remaining_days": rem_days,
            "size_mb": dir_size_mb(item) if item.is_dir() else round(item.stat().st_size / (1024 * 1024), 2),
        })

    ind_w_obj = world_by_name.get(ind_active, {})
    crs_w_obj = world_by_name.get(crs_active, {})
    servers_worlds = {
        "industrial": {
            "server": "industrial",
            "label": "工业核电主服 (industrial)",
            "unit": CONFIG.get("systemd_unit", "mc-fabric.service"),
            "state": "active" if ind_running else get_service_state("industrial"),
            "active_world": ind_active,
            "family": ind_w_obj.get("family", ind_active),
            "seed": ind_w_obj.get("seed") or read_server_prop("level-seed", "", server="industrial"),
            "size_mb": ind_w_obj.get("size_mb", 0),
            "mtime": ind_w_obj.get("mtime", "-"),
            "online": twin_p.get("industrial", {}).get("online", 0),
            "max": twin_p.get("industrial", {}).get("max", 10),
            "names": twin_p.get("industrial", {}).get("names", []),
        },
        "crossplay": {
            "server": "crossplay",
            "label": "手机电脑互通共生服 (crossplay)",
            "unit": CONFIG.get("crossplay_unit", "mc-crossplay.service"),
            "state": "active" if crs_running else get_service_state("crossplay"),
            "active_world": crs_active,
            "family": crs_w_obj.get("family", crs_active),
            "seed": crs_w_obj.get("seed") or read_server_prop("level-seed", "", server="crossplay"),
            "size_mb": crs_w_obj.get("size_mb", 0),
            "mtime": crs_w_obj.get("mtime", "-"),
            "online": twin_p.get("crossplay", {}).get("online", 0),
            "max": twin_p.get("crossplay", {}).get("max", 10),
            "names": twin_p.get("crossplay", {}).get("names", []),
        },
    }

    return {
        "active_world": ind_active,
        "crossplay_active_world": crs_active,
        "servers_worlds": servers_worlds,
        "service_running": ind_running,
        "crossplay_running": crs_running,
        "hdd_mounted": on_hdd,
        "recycle_path": str(rec_dir),
        "worlds": worlds,
        "families": families,
        "seed_presets": CURATED_SEED_PRESETS,
        "recycled": recycled,
    }


def import_uploaded_world_archive(temp_archive: Path, orig_filename: str, desired_name: str, target_server: str = "pool") -> dict:
    worlds_dir = ensure_worlds_layout()
    clean_name = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fa5]", "_", desired_name.strip())[:40]
    if not clean_name:
        clean_name = f"world_{datetime.datetime.now().strftime('%m%d_%H%M%S')}"
    target_dir = worlds_dir / clean_name
    if target_dir.exists():
        clean_name = f"{clean_name}_{datetime.datetime.now().strftime('%H%M%S')}"
        target_dir = worlds_dir / clean_name

    stage_dir = Path(tempfile.mkdtemp(prefix="mc_world_import_", dir=str(worlds_dir)))
    detected_seed = ""
    try:
        fn_low = orig_filename.lower()
        if fn_low.endswith(".zip"):
            with zipfile.ZipFile(temp_archive, "r") as zf:
                for m in zf.namelist():
                    dest_p = os.path.realpath(os.path.join(str(stage_dir), m))
                    if not dest_p.startswith(os.path.realpath(str(stage_dir))):
                        raise ValueError(f"压缩包内存在越界路径: {m}")
                zf.extractall(str(stage_dir))
        elif fn_low.endswith(".tar.gz") or fn_low.endswith(".tgz"):
            with tarfile.open(temp_archive, "r:gz") as tf:
                for m in tf.getmembers():
                    dest_p = os.path.realpath(os.path.join(str(stage_dir), m.name))
                    if not dest_p.startswith(os.path.realpath(str(stage_dir))):
                        raise ValueError(f"压缩包内存在越界路径: {m.name}")
                tf.extractall(str(stage_dir))
        else:
            raise ValueError("仅支持上传 .zip 或 .tar.gz / .tgz 格式的地图压缩包")

        level_files = list(stage_dir.rglob("level.dat"))
        if not level_files:
            raise ValueError("压缩包内未找到 Minecraft 存档核心文件 level.dat，请确认打包的是有效地图目录")
        level_files.sort(key=lambda p: len(p.parts))
        world_root = level_files[0].parent
        shutil.move(str(world_root), str(target_dir))
        nbt_info = extract_level_dat_info(target_dir / "level.dat")
        detected_seed = str(nbt_info.get("seed", ""))
        meta = {
            "family": re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fa5]", "_", desired_name.strip())[:36] or clean_name,
            "version_label": "本地上传版",
            "seed": detected_seed,
            "gamemode": nbt_info.get("gamemode", ""),
            "owner_server": "pool",
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note": f"由本地压缩包 {orig_filename} 上传导入入库" + (f" (自动提取种子: {detected_seed})" if detected_seed else ""),
        }
        (target_dir / ".world_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        chown_mc(target_dir)
    finally:
        shutil.rmtree(stage_dir, ignore_errors=True)

    assign_res = None
    if target_server in ("industrial", "crossplay"):
        assign_res = assign_world_to_server(clean_name, target_server)

    return {
        "world_name": clean_name,
        "seed": detected_seed,
        "size_mb": dir_size_mb(target_dir),
        "assigned": assign_res,
    }


def create_seeded_world(desired_family: str, seed: str, gamemode: str = "survival", difficulty: str = "normal", note: str = "", activate: bool = False, target_server: str = "pool") -> dict:
    worlds_dir = ensure_worlds_layout()
    family = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fa5]", "_", desired_family.strip())[:32]
    if not family:
        family = f"seed_world_{datetime.datetime.now().strftime('%m%d')}"
    clean_seed = re.sub(r"[\r\n]", "", str(seed).strip())[:80]
    gm = gamemode if gamemode in ("survival", "creative", "adventure", "spectator") else "survival"
    diff = difficulty if difficulty in ("peaceful", "easy", "normal", "hard") else "normal"

    if target_server not in ("pool", "industrial", "crossplay"):
        target_server = "industrial" if activate else "pool"
    elif target_server == "pool" and activate:
        target_server = "industrial"

    existing_in_fam = [
        d for d in worlds_dir.iterdir()
        if d.is_dir() and infer_world_family(d.name, read_world_meta(d)) == family
    ]
    ver_num = len(existing_in_fam) + 1
    ts_short = datetime.datetime.now().strftime("%m%d_%H%M%S")
    if not (worlds_dir / family).exists() and ver_num == 1:
        dir_name = family
    else:
        dir_name = f"{family}__v{ver_num}_{ts_short}"

    target = worlds_dir / dir_name
    target.mkdir(parents=True, exist_ok=True)
    meta = {
        "family": family,
        "version_label": f"v{ver_num} (种子生图)",
        "seed": clean_seed,
        "gamemode": gm,
        "difficulty": diff,
        "owner_server": "pool",
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "note": str(note).strip()[:120] or (f"种子 {clean_seed}" if clean_seed else "随机种子生成"),
    }
    (target / ".world_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    chown_mc(target)

    assign_res = None
    if target_server in ("industrial", "crossplay"):
        assign_res = assign_world_to_server(dir_name, target_server)

    return {
        "world_name": assign_res["assigned_world"] if assign_res else dir_name,
        "pool_world_name": dir_name,
        "family": family,
        "version_label": meta["version_label"],
        "seed": clean_seed,
        "target_server": target_server,
        "activated": bool(assign_res),
        "restarted": bool(assign_res and assign_res.get("restarted")),
        "assign_detail": assign_res,
    }


def save_world_version_snapshot(family_or_dir: str, note: str = "") -> dict:
    """Saves a point-in-time historical version branch or hot snapshot under the specified map family."""
    worlds_dir = ensure_worlds_layout()
    ind_active = get_active_world_name("industrial")
    crs_active = get_active_world_name("crossplay")
    safe = Path(family_or_dir).name
    src = worlds_dir / safe
    if not src.exists():
        candidates = [
            d for d in sorted(worlds_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)
            if d.is_dir() and infer_world_family(d.name, read_world_meta(d)) == safe
        ]
        if not candidates:
            raise FileNotFoundError(f"未找到地图或归属族: {safe}")
        src = candidates[0]

    src_meta = read_world_meta(src)
    fam = infer_world_family(src.name, src_meta)

    if src.name == ind_active:
        info = create_hot_backup(reason=note or "save_ver", server="industrial")
        return {"type": "hot_backup", "server": "industrial", "family": fam, "saved": info["filename"], "size_mb": info["size_mb"]}
    if src.name == crs_active:
        info = create_hot_backup(reason=note or "save_ver", server="crossplay")
        return {"type": "hot_backup", "server": "crossplay", "family": fam, "saved": info["filename"], "size_mb": info["size_mb"]}

    bdir = Path(CONFIG["mc_root"]) / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    owner_srv = src_meta.get("owner_server") if src_meta.get("owner_server") in ("industrial", "crossplay") else "pool"
    arc_name = f"mc_hot_{ts}_{owner_srv}_ver.tar.gz"
    arc_path = bdir / arc_name
    with tarfile.open(arc_path, "w:gz") as tar:
        tar.add(str(src), arcname="world")
    sidecar = Path(str(arc_path) + ".meta.json")
    sidecar.write_text(json.dumps({"server": owner_srv, "world_family": fam, "world_dir": src.name, "reason": note or "save_ver"}, ensure_ascii=False), encoding="utf-8")
    chown_mc(arc_path)
    chown_mc(sidecar)
    return {"type": "hot_backup", "server": owner_srv, "family": fam, "saved": arc_name, "size_mb": round(arc_path.stat().st_size / (1024 * 1024), 2)}


def _switch_server_world_link_and_restart(target_server: str, target_dir: Path, props_updates: dict = None, start_if_stopped: bool = True) -> bool:
    if props_updates:
        update_server_props(props_updates, server=target_server)

    unit = CONFIG.get("crossplay_unit", "mc-crossplay.service") if target_server == "crossplay" else CONFIG.get("systemd_unit", "mc-fabric.service")
    srv_cn = "手机电脑互通共生服" if target_server == "crossplay" else "工业核电主服"
    was_active = (get_service_state(target_server) == "active")
    if was_active and os.name == "posix":
        send_target_server_command(target_server, f"say [运维中心] {srv_cn}正在切换至地图 {target_dir.name}，正在落盘保存当前世界...")
        send_target_server_command(target_server, "save-all flush")
        time.sleep(2.0)
        if target_server == "industrial":
            _close_persistent_rcon()
        subprocess.run(["systemctl", "stop", unit], check=False, timeout=30)
        time.sleep(1.5)

    wlink = get_server_world_link(target_server)
    wlink.parent.mkdir(parents=True, exist_ok=True)
    _create_dir_link(target_dir, wlink)
    chown_mc(target_dir)

    should_start = was_active or (start_if_stopped and os.name == "posix")
    if should_start and os.name == "posix":
        subprocess.run(["systemctl", "start", unit], check=False, timeout=30)
    return should_start


def assign_world_to_server(world_name: str, target_server: str = "industrial", force_clean_regen: bool = False) -> dict:
    """
    Assigns a map from the Map Ownership Pool (游戏地图归属) to either `industrial` or `crossplay`:
      - Always hot-backups the target server's previous active map if it has level.dat.
      - If the map shares the SAME SEED with the other server OR is CROSS-USED across servers (or force_clean_regen=True),
        automatically hot-backups the original map first and regenerates a 100% clean isolated map directory with that seed!
    """
    if target_server not in ("industrial", "crossplay"):
        raise ValueError("目标归属服务器仅支持 industrial (工业主服) 或 crossplay (互通共生服)")
    other_server = "crossplay" if target_server == "industrial" else "industrial"
    srv_cn = "工业核电主服" if target_server == "industrial" else "手机电脑互通共生服"

    worlds_dir = ensure_worlds_layout()
    safe = Path(world_name).name
    src_dir = worlds_dir / safe
    if not src_dir.exists() or (not (src_dir / "level.dat").exists() and not (src_dir / ".world_meta.json").exists()):
        raise ValueError(f"游戏地图归属库中不存在该地图: {safe}")

    cur_target_active = get_active_world_name(target_server)
    other_active = get_active_world_name(other_server)

    src_meta = read_world_meta(src_dir)
    src_fam = infer_world_family(src_dir.name, src_meta)
    src_has_level = (src_dir / "level.dat").exists()
    effective_seed = resolve_world_seed(src_dir, src_meta, other_server if safe == other_active else (target_server if safe == cur_target_active else ""))

    other_dir = worlds_dir / other_active
    other_seed = resolve_world_seed(other_dir, read_world_meta(other_dir) if other_dir.exists() else {}, other_server) if other_dir.exists() else read_server_prop("level-seed", "", server=other_server)

    is_live_cross_use = (safe == other_active)
    is_hist_cross_use = bool(src_has_level and src_meta.get("owner_server") == other_server)
    is_cross_use = is_live_cross_use or is_hist_cross_use
    is_same_seed = bool(effective_seed and other_seed and str(effective_seed) == str(other_seed))

    # 1. Safety hot backup of target_server's current running world before changing maps
    pre_switch_backup = ""
    cur_target_dir = worlds_dir / cur_target_active
    if cur_target_dir.exists() and (cur_target_dir / "level.dat").exists() and (cur_target_active != safe or is_cross_use or is_same_seed or force_clean_regen):
        try:
            b_res = create_hot_backup(reason=f"pre_assign_{target_server[:3]}", server=target_server)
            pre_switch_backup = b_res.get("filename", "")
        except Exception:
            pass

    # 2. Same-Seed or Cross-Use Protection: Hot-backup original map & regenerate a clean isolated map!
    if is_cross_use or is_same_seed or force_clean_regen:
        reasons = []
        if is_cross_use:
            reasons.append("跨服交叉使用保护")
        if is_same_seed:
            reasons.append(f"双服相同种子隔离 ({effective_seed})")
        if force_clean_regen and not reasons:
            reasons.append("手动指定同种纯净重生")
        reason_str = " + ".join(reasons)

        original_hot_backup = ""
        if is_live_cross_use and (other_dir / "level.dat").exists():
            ob = create_hot_backup(reason=f"cross_orig_{other_server[:3]}", server=other_server)
            original_hot_backup = ob.get("filename", "")
        elif src_has_level:
            ob = save_world_version_snapshot(safe, note=f"orig_before_{target_server[:3]}_clean")
            original_hot_backup = ob.get("saved", "")

        ts_short = datetime.datetime.now().strftime("%m%d_%H%M%S")
        clean_dir_name = f"{src_fam}__clean_{target_server}_{ts_short}"
        clean_dir = worlds_dir / clean_dir_name
        clean_dir.mkdir(parents=True, exist_ok=True)
        gm = src_meta.get("gamemode") or "survival"
        diff = src_meta.get("difficulty") or "normal"
        clean_meta = {
            "family": src_fam,
            "version_label": f"{srv_cn}纯净生图 ({ts_short})",
            "seed": str(effective_seed),
            "gamemode": gm,
            "difficulty": diff,
            "owner_server": target_server,
            "clean_regenerated_from": safe,
            "trigger_reason": reason_str,
            "original_hot_backup": original_hot_backup,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note": f"[{reason_str}] 原地图已热备份 ({original_hot_backup or '无旧区块'})，按种子 {effective_seed or '随机'} 为{srv_cn}全新生成干净地图",
        }
        (clean_dir / ".world_meta.json").write_text(json.dumps(clean_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        chown_mc(clean_dir)

        restarted = _switch_server_world_link_and_restart(
            target_server,
            clean_dir,
            props_updates={"level-seed": str(effective_seed), "gamemode": gm, "difficulty": diff},
            start_if_stopped=True,
        )
        return {
            "assigned_world": clean_dir_name,
            "source_world": safe,
            "family": src_fam,
            "target_server": target_server,
            "seed": str(effective_seed),
            "clean_regenerated": True,
            "trigger_reason": reason_str,
            "original_hot_backup": original_hot_backup,
            "pre_switch_backup": pre_switch_backup,
            "restarted": restarted,
        }

    # 3. Direct safe assignment to target_server
    props_upd = {}
    if not src_has_level:
        props_upd["level-seed"] = str(effective_seed)
        if src_meta.get("gamemode"):
            props_upd["gamemode"] = src_meta["gamemode"]
        if src_meta.get("difficulty"):
            props_upd["difficulty"] = src_meta["difficulty"]

    write_world_meta(src_dir, {
        "family": src_fam,
        "owner_server": target_server,
        **({"seed": str(effective_seed)} if effective_seed else {}),
    })
    restarted = _switch_server_world_link_and_restart(
        target_server,
        src_dir,
        props_updates=props_upd if props_upd else None,
        start_if_stopped=True,
    )
    return {
        "assigned_world": safe,
        "source_world": safe,
        "family": src_fam,
        "target_server": target_server,
        "seed": str(effective_seed),
        "clean_regenerated": False,
        "trigger_reason": "direct_assign",
        "original_hot_backup": "",
        "pre_switch_backup": pre_switch_backup,
        "restarted": restarted,
    }


def activate_world(world_name: str, start_if_stopped: bool = False, target_server: str = "industrial") -> dict:
    res = assign_world_to_server(world_name, target_server=target_server, force_clean_regen=False)
    return {
        "active_world": res["assigned_world"],
        "target_server": target_server,
        "restarted": res["restarted"],
        "assign_detail": res,
    }


def batch_recycle_worlds(names: list) -> dict:
    if not names:
        raise ValueError("请至少勾选一个要删除的非运行中地图")
    worlds_dir = ensure_worlds_layout()
    ind_active = get_active_world_name("industrial")
    crs_active = get_active_world_name("crossplay")
    rec_dir, on_hdd = get_hdd_recycle_dir()

    for raw_n in names:
        n = Path(str(raw_n)).name
        if n in (ind_active, crs_active):
            srv_lbl = "工业核电主服" if n == ind_active else "手机电脑互通共生服"
            raise ValueError(f"安全拦截：地图【{n}】当前正由【{srv_lbl}】开启承载中，严禁删除！请先将该子服切换到其他地图后再操作。")

    moved = []
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    for raw_n in names:
        n = Path(str(raw_n)).name
        src = worlds_dir / n
        if not src.exists():
            continue
        rec_id = f"{ts}__{n}"
        dst = rec_dir / rec_id
        shutil.move(str(src), str(dst))
        meta = {
            "original_name": n,
            "deleted_at": time.time(),
            "expire_days": int(CONFIG.get("recycle_retention_days", 7)),
        }
        (dst / ".recycle_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        moved.append(n)
    return {"moved": moved, "recycle_path": str(rec_dir), "on_hdd": on_hdd}


def restore_recycled_world(recycle_id: str) -> dict:
    worlds_dir = ensure_worlds_layout()
    rec_dir, _ = get_hdd_recycle_dir()
    src = rec_dir / Path(recycle_id).name
    if not src.exists():
        raise FileNotFoundError(f"回收站中找不到该地图: {recycle_id}")
    orig_name = src.name.split("__", 1)[-1]
    meta_f = src / ".recycle_meta.json"
    if meta_f.exists():
        try:
            orig_name = json.loads(meta_f.read_text(encoding="utf-8")).get("original_name", orig_name)
            meta_f.unlink()
        except Exception:
            pass
    dst = worlds_dir / orig_name
    if dst.exists():
        orig_name = f"{orig_name}_restored_{datetime.datetime.now().strftime('%H%M%S')}"
        dst = worlds_dir / orig_name
    shutil.move(str(src), str(dst))
    chown_mc(dst)
    return {"restored_world": orig_name}


# ---------------- Mod, Version, Backup & Config Descriptions ----------------

def inspect_jar_metadata(jar_path: Path) -> dict:
    info = {
        "filename": jar_path.name,
        "size_kb": round(jar_path.stat().st_size / 1024.0, 1),
        "mtime": datetime.datetime.fromtimestamp(jar_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
        "id": jar_path.stem, "name": jar_path.stem, "version": "-", "environment": "*",
    }
    try:
        with zipfile.ZipFile(jar_path, "r") as zf:
            if "fabric.mod.json" in zf.namelist():
                j = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="replace"), strict=False)
                info["id"] = j.get("id", info["id"])
                info["name"] = j.get("name", info["id"])
                info["version"] = str(j.get("version", "-"))
                info["environment"] = j.get("environment") or "*"
    except Exception:
        pass
    return info


def get_release_disabled_dir(release_name: str) -> Path:
    d = Path(CONFIG["mc_root"]) / "disabled_mods" / release_name
    d.mkdir(parents=True, exist_ok=True)
    chown_mc(d.parent)
    chown_mc(d)
    return d


def list_mods_for_current():
    cur = Path(os.path.realpath(str(Path(CONFIG["mc_root"]) / "current")))
    rel_name = cur.name
    mods_dir = cur / "mods"
    dis_dir = get_release_disabled_dir(rel_name)
    legacy_dis = Path(CONFIG["mc_root"]) / "disabled_mods"

    enabled = []
    if mods_dir.exists():
        for f in sorted(mods_dir.glob("*.jar"), key=lambda x: x.name.lower()):
            it = inspect_jar_metadata(f)
            it["enabled"] = True
            enabled.append(it)

    disabled, seen = [], set()
    for folder in (dis_dir, legacy_dis):
        if folder.exists():
            for f in sorted(folder.glob("*.jar"), key=lambda x: x.name.lower()):
                if f.name in seen:
                    continue
                seen.add(f.name)
                it = inspect_jar_metadata(f)
                it["enabled"] = False
                disabled.append(it)
    return {"release": rel_name, "enabled": enabled, "disabled": disabled}


def create_hot_backup(reason: str = "manual", server: str = "industrial") -> dict:
    ensure_worlds_layout()
    mc_root = Path(CONFIG["mc_root"])
    srv = "crossplay" if server == "crossplay" else "industrial"
    cfg_dir = Path(CONFIG.get("crossplay_root", str(mc_root / "crossplay"))) if srv == "crossplay" else (mc_root / "shared")
    bdir = mc_root / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    if srv == "crossplay":
        cur_rel = "crossplay_26.3"
    else:
        cur_rel = Path(os.path.realpath(str(mc_root / "current"))).name if (mc_root / "current").exists() else "fabric_26.3"
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_reason = re.sub(r"[^a-zA-Z0-9_-]", "", reason)[:20] or "manual"
    archive_name = f"mc_hot_{ts}_{cur_rel}_{safe_reason}.tar.gz"
    archive_path = bdir / archive_name

    svc_up = (get_service_state(srv) == "active")
    if svc_up:
        send_target_server_command(srv, "save-off")
        send_target_server_command(srv, "save-all flush")
        time.sleep(2.2)
    try:
        wlink = get_server_world_link(srv)
        real_world = Path(os.path.realpath(str(wlink)))
        w_meta = read_world_meta(real_world) if real_world.exists() else {}
        w_fam = infer_world_family(real_world.name, w_meta) if real_world.exists() else ("crossplay_world" if srv == "crossplay" else "main_world")
        with tarfile.open(archive_path, "w:gz") as tar:
            if real_world.exists():
                tar.add(str(real_world), arcname="world")
            for item_name in ["server.properties", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json"]:
                p = cfg_dir / item_name
                if p.exists():
                    tar.add(str(p), arcname=item_name)
        sidecar = Path(str(archive_path) + ".meta.json")
        sidecar.write_text(json.dumps({"server": srv, "world_family": w_fam, "world_dir": real_world.name, "reason": safe_reason}, ensure_ascii=False), encoding="utf-8")
        chown_mc(archive_path)
        chown_mc(sidecar)
    finally:
        if svc_up:
            send_target_server_command(srv, "save-on")

    keep = int(CONFIG.get("hot_retention_count", 10))
    for old in sorted(bdir.glob("mc_hot_*.tar.gz"), key=lambda x: x.stat().st_mtime, reverse=True)[keep:]:
        try:
            old.unlink()
            old_sc = Path(str(old) + ".meta.json")
            if old_sc.exists():
                old_sc.unlink()
        except Exception:
            pass

    return {"filename": archive_name, "server": srv, "path": str(archive_path), "size_mb": round(archive_path.stat().st_size / (1024 * 1024), 2)}


def promote_to_cold_backup(hot_filename: str) -> dict:
    safe_name = Path(hot_filename).name
    src = Path(CONFIG["mc_root"]) / "backups" / safe_name
    if not src.exists():
        raise FileNotFoundError(f"找不到热备份文件: {safe_name}")

    cold_dir = Path(CONFIG["cold_backup_dir"])
    cold_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(cold_dir, 0o700)
    cold_name = safe_name.replace("mc_hot_", "mc_cold_", 1)
    if not cold_name.startswith("mc_cold_"):
        cold_name = "mc_cold_" + safe_name
    dst = cold_dir / cold_name
    shutil.copy2(src, dst)
    src_sidecar = Path(str(src) + ".meta.json")
    if src_sidecar.exists():
        shutil.copy2(src_sidecar, Path(str(dst) + ".meta.json"))
    if os.name == "posix":
        os.chmod(dst, 0o600)

    copied_hdd = False
    hdd_dir = Path(CONFIG.get("hdd_backup_dir", "/mnt/mc_backup"))
    if hdd_dir.exists() and (os.name != "posix" or os.path.ismount(str(hdd_dir))):
        hdd_sub = hdd_dir / "mc_cold_backups"
        hdd_sub.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, hdd_sub / cold_name)
        copied_hdd = True

    keep_cold = int(CONFIG.get("cold_retention_count", 5))
    for old in sorted(cold_dir.glob("*.tar.gz"), key=lambda x: x.stat().st_mtime, reverse=True)[keep_cold:]:
        try:
            old.unlink()
        except Exception:
            pass
    return {"cold_file": cold_name, "copied_to_hdd": copied_hdd}


def list_all_backups():
    res = {"hot": [], "cold": []}
    for tier, bdir in [("hot", Path(CONFIG["mc_root"]) / "backups"), ("cold", Path(CONFIG["cold_backup_dir"]))]:
        if bdir.exists():
            for f in sorted(bdir.glob("*.tar.gz"), key=lambda x: x.stat().st_mtime, reverse=True):
                b_srv = "crossplay" if "_crossplay_" in f.name else "industrial"
                b_fam = "crossplay_world" if b_srv == "crossplay" else "main_world"
                b_dir = ""
                b_reason = ""
                sc = Path(str(f) + ".meta.json")
                if sc.exists():
                    try:
                        bm = json.loads(sc.read_text(encoding="utf-8"))
                        b_srv = bm.get("server") or b_srv
                        b_fam = bm.get("world_family") or b_fam
                        b_dir = bm.get("world_dir", "")
                        b_reason = bm.get("reason") or bm.get("note", "")
                    except Exception:
                        pass
                res[tier].append({
                    "filename": f.name,
                    "tier": tier,
                    "server": b_srv,
                    "world_family": b_fam,
                    "world_dir": b_dir,
                    "reason": b_reason,
                    "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                    "mtime": datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                })
    return res


def restore_backup_archive(tier: str, filename: str) -> dict:
    ensure_worlds_layout()
    safe_name = Path(filename).name
    base_dir = Path(CONFIG["cold_backup_dir"]) if tier == "cold" else (Path(CONFIG["mc_root"]) / "backups")
    archive = base_dir / safe_name
    if not archive.exists():
        raise FileNotFoundError(f"备份包不存在: {safe_name}")

    unit = CONFIG.get("systemd_unit", "mc-fabric.service")
    was_active = (get_service_state() == "active")
    if was_active and os.name == "posix":
        send_mc_command('title @a title {"text":"服务器即将回档维护","color":"gold"}')
        send_mc_command("save-all flush")
        time.sleep(2)
        subprocess.run(["systemctl", "stop", unit], check=False)
        time.sleep(2)

    mc_root = Path(CONFIG["mc_root"])
    shared = mc_root / "shared"
    bdir = mc_root / "backups"
    bdir.mkdir(parents=True, exist_ok=True)

    active_world_dir = Path(os.path.realpath(str(shared / "world")))
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    pre_arc = bdir / f"pre_restore_{ts}.tar.gz"
    if active_world_dir.exists():
        with tarfile.open(pre_arc, "w:gz") as tar:
            tar.add(str(active_world_dir), arcname="world")
        chown_mc(pre_arc)
        for child in list(active_world_dir.iterdir()):
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()

    stage = Path(tempfile.mkdtemp(prefix="mc_restore_", dir=str(mc_root)))
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                target_p = os.path.realpath(os.path.join(str(stage), member.name))
                if not target_p.startswith(os.path.realpath(str(stage))):
                    raise ValueError(f"非法压缩包路径: {member.name}")
            tar.extractall(path=str(stage))

        if (stage / "world").exists():
            active_world_dir.mkdir(parents=True, exist_ok=True)
            for item in (stage / "world").iterdir():
                shutil.move(str(item), str(active_world_dir / item.name))
        for cfg_name in ["server.properties", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json"]:
            if (stage / cfg_name).exists():
                shutil.copy2(stage / cfg_name, shared / cfg_name)
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    chown_mc(active_world_dir)
    chown_mc(shared)
    if was_active and os.name == "posix":
        subprocess.run(["systemctl", "start", unit], check=False)
    return {"restored": safe_name, "safety_snapshot": pre_arc.name, "restarted": was_active}


def link_shared_into_release(rel_dir: Path):
    ensure_allowed_symlinks()
    ensure_logs_layout()
    shared = Path(CONFIG["mc_root"]) / "shared"
    for name in ["world", "logs", "crash-reports", "allowed_symlinks.txt", "server.properties", "whitelist.json", "ops.json", "banned-players.json", "banned-ips.json", "eula.txt"]:
        dst = rel_dir / name
        src = shared / name
        if dst.is_symlink() or dst.is_file():
            dst.unlink()
        elif _is_link_or_junction(dst):
            os.rmdir(str(dst))
        elif dst.is_dir():
            shutil.rmtree(dst)
        if os.name == "posix":
            os.symlink(str(src), str(dst))
            chown_mc(dst)
        elif src.is_dir():
            _create_dir_link(src, dst)
        elif src.exists():
            shutil.copy2(src, dst)


def list_releases():
    mc_root = Path(CONFIG["mc_root"])
    rel_root = mc_root / "releases"
    cur_real = os.path.realpath(str(mc_root / "current")) if (mc_root / "current").exists() else ""
    items = []
    if rel_root.exists():
        for d in sorted(rel_root.iterdir()):
            if d.is_dir():
                mods_cnt = len(list((d / "mods").glob("*.jar"))) if (d / "mods").exists() else 0
                items.append({
                    "name": d.name,
                    "active": (os.path.realpath(str(d)) == cur_real),
                    "mods_count": mods_cnt,
                    "has_launcher": (d / "fabric-server-launch.jar").exists(),
                    "mtime": datetime.datetime.fromtimestamp(d.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                })
    return items


def clone_or_create_release(new_name: str, base_release: str = "", mc_version: str = "", loader_version: str = "0.20.1") -> dict:
    if not re.match(r"^[a-zA-Z0-9._-]{2,48}$", new_name):
        raise ValueError("版本目录名仅允许字母、数字、点、下划线和连字符 (2~48字符)")
    mc_root = Path(CONFIG["mc_root"])
    target = mc_root / "releases" / new_name
    if target.exists():
        raise ValueError(f"版本目录已存在: {new_name}")
    target.mkdir(parents=True)
    (target / "mods").mkdir(exist_ok=True)
    (target / "config").mkdir(exist_ok=True)

    if base_release:
        src = mc_root / "releases" / Path(base_release).name
        if not src.exists():
            raise FileNotFoundError(f"基准版本不存在: {base_release}")
        if (src / "fabric-server-launch.jar").exists():
            shutil.copy2(src / "fabric-server-launch.jar", target / "fabric-server-launch.jar")
        if (src / "config").exists():
            shutil.copytree(src / "config", target / "config", dirs_exist_ok=True)
        if (src / "mods").exists():
            for jf in (src / "mods").glob("*.jar"):
                shutil.copy2(jf, target / "mods" / jf.name)

    if mc_version:
        if not re.match(r"^[0-9a-zA-Z._-]+$", mc_version) or not re.match(r"^[0-9a-zA-Z._-]+$", loader_version):
            raise ValueError("版本号格式不合法")
        url = f"https://meta.fabricmc.net/v2/versions/loader/{mc_version}/{loader_version}/1.1.1/server/jar"
        req = urllib.request.Request(url, headers={"User-Agent": "MC-Edge-WebOps/2.0"})
        with urllib.request.urlopen(req, timeout=45) as r:
            data = r.read()
        if len(data) < 50_000:
            raise RuntimeError("下载的 Fabric Server JAR 体积异常")
        (target / "fabric-server-launch.jar").write_bytes(data)

    link_shared_into_release(target)
    chown_mc(target)
    return {"created": new_name, "has_launcher": (target / "fabric-server-launch.jar").exists()}


def switch_active_release(target_name: str) -> dict:
    mc_root = Path(CONFIG["mc_root"])
    target = mc_root / "releases" / Path(target_name).name
    if not target.exists() or not (target / "fabric-server-launch.jar").exists():
        raise ValueError(f"目标版本不存在或缺少 fabric-server-launch.jar: {target_name}")

    snap = create_hot_backup(reason=f"switch_{target.name}")
    unit = CONFIG.get("systemd_unit", "mc-fabric.service")
    was_active = (get_service_state() == "active")
    if was_active and os.name == "posix":
        send_mc_command(f"say [系统维护] 服务器正在切换至版本 {target.name}，预计 10 秒后重连...")
        send_mc_command("save-all flush")
        time.sleep(2)
        subprocess.run(["systemctl", "stop", unit], check=False)
        time.sleep(1.5)

    link_shared_into_release(target)
    chown_mc(target)
    tmp_link = mc_root / ".current_next"
    if tmp_link.exists() or tmp_link.is_symlink():
        tmp_link.unlink()
    os.symlink(str(target), str(tmp_link))
    os.replace(str(tmp_link), str(mc_root / "current"))
    chown_mc(mc_root / "current")

    if was_active and os.name == "posix":
        subprocess.run(["systemctl", "start", unit], check=False)
    return {"switched_to": target.name, "pre_switch_backup": snap["filename"], "restarted": was_active}


# ---------------- Sandboxed Config Editor + Dynamic Chinese Documentation ----------------

ALLOWED_CONFIG_EXTS = {".properties", ".json", ".json5", ".toml", ".cfg", ".yml", ".yaml", ".txt", ".ini"}

SERVER_PROPERTIES_DOCS = {
    "server-ip": "服务端监听绑定 IP。留空表示同时监听 IPv6 (::) 与 IPv4 (0.0.0.0) 双栈连接（推荐留空）。",
    "server-port": "Minecraft 游戏连接 TCP 端口（默认 25565）。修改后需同步修改路由器与 firewalld 防火墙。",
    "motd": "客户端多人游戏列表显示的服务器欢迎标题与标语。",
    "max-players": "允许同时在线的最大玩家数（家庭 E3 主机建议 6~12 人）。",
    "online-mode": "正版在线会话验证开关。设为 false 允许使用启动器 --offline 跳过海外验证服务器进服（务必搭配 white-list=true）。",
    "enforce-secure-profile": "强制聊天公钥签名检查。在 online-mode=false 或跨版本联机时必须设为 false，否则玩家无法进服。",
    "white-list": "白名单准入开关。设为 true 后仅在白名单内的角色名可进入服务器，防止陌生人扫描进服。",
    "enforce-whitelist": "设为 true 时，在线移出白名单的玩家会被立即踢出服务器。",
    "pause-when-empty-seconds": "【关键】空服自动冻结等待秒数。MC 26.3 默认 60 秒会冻结主线程导致 RCON 超时与机器/跑图停摆，工业服强烈建议设为 -1（永不休眠）！",
    "view-distance": "服务端向玩家发送的最大区块视野半径（建议 8~12，过高会显著增加网络带宽与内存占用）。",
    "simulation-distance": "实体、机械动力、红石与农作物实际运算的区块半径（建议 6~8，对服务端 TPS 影响最大）。",
    "network-compression-threshold": "网络数据包压缩阈值（字节）。家庭联机建议 128~256，设为 -1 则禁用压缩。",
    "sync-chunk-writes": "是否同步阻塞写入区块。在 Linux SSD 上设为 false 可采用异步落盘显著减少跑图卡顿。",
    "enable-rcon": "是否开启远程控制台协议。必须保持 true 供本 WebOps 面板实现毫秒级同步指令回显。",
    "rcon.ip": "RCON 监听地址。强烈建议锁定为 127.0.0.1（仅本机回环访问，绝不暴露公网）。",
    "rcon.port": "RCON 本地通信端口（默认 25575）。",
    "rcon.password": "RCON 通信密钥（WebOps 会自动读取此密码与服务端握手）。",
    "broadcast-rcon-to-ops": "是否把 WebOps 面板执行的后台指令广播给游戏内 OP 玩家（设为 false 避免刷屏）。",
    "gamemode": "新进入玩家的默认游戏模式（survival 生存 / creative 创造 / adventure 冒险 / spectator 旁观）。",
    "difficulty": "世界难度（peaceful 和平 / easy 简单 / normal 普通 / hard 困难）。",
    "hardcore": "极限模式开关（true 时死亡永久旁观）。",
    "pvp": "是否允许玩家之间造成攻击伤害（true / false）。",
    "allow-flight": "是否允许生存模式飞行。安装喷气背包（Ala Industrial / TechReborn）或火车跳跃时建议设为 true 防止误踢！",
    "spawn-protection": "出生点保护半径（格），非 OP 玩家无法在范围内破坏方块；家庭熟人服建议设为 0。",
    "max-tick-time": "单刻卡死看门狗超时毫秒数（默认 60000，重型模组服可放宽至 120000 防误判崩溃）。",
    "level-name": "地图文件夹名称（默认 world，对应 shared/world 软链）。",
    "level-seed": "新生成世界时的地形种子（对已生成区块无影响）。",
    "entity-broadcast-range-percentage": "实体同步给客户端的距离比例（默认 100，调至 80 可减轻客户端渲染压力）。",
    "enable-command-block": "是否允许命令方块运行（true / false）。",
    "hide-online-players": "是否在服务器列表 ping 响应中隐藏在线玩家名单。",
}

START_SH_DOCS = {
    "-Xms8G": "JVM 初始分配堆内存（8GB）。与 -Xmx 设为一致可避免运行中反复向系统申请内存造成卡顿。",
    "-Xmx8G": "JVM 最大堆内存上限（8GB）。在 16GB 物理内存主机上预留另外 8GB 给 openEuler 内核缓存与系统服务最稳妥。",
    "-XX:+UseZGC": "启用 JDK 25 分代 ZGC 超低延迟垃圾回收器，可将 GC 停顿压至亚毫秒级，彻底消除传统老年代卡顿。",
    "-XX:+DisableExplicitGC": "禁止部分模组私自调用 System.gc() 触发全局停顿。",
    "-XX:+AlwaysPreTouch": "服务端启动时预先映射物理内存页，牺牲 2 秒启动时间换取运行期零缺页中断抖动。",
    "-XX:+PerfDisableSharedMem": "禁用 JVM 写 /tmp/hsperfdata 共享文件，避免磁盘高 IO 时偶发阻塞 GC 线程。",
    "-Djava.net.preferIPv4Stack=false": "允许 JVM 使用双栈网络套接字（开启家庭宽带动态公网 IPv6 直连必选）。",
    "-Djava.net.preferIPv6Addresses=system": "遵循操作系统双栈地址优先级策略。",
    "nogui": "禁用原版自带的 Swing 图形窗口，节省服务器无头环境内存开销。",
}


def build_config_descriptions(key: str, content: str) -> list:
    docs = []
    if key == "shared/server.properties":
        present_keys = []
        for line in content.splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                present_keys.append((k.strip(), v.strip()))
        for k, v in present_keys:
            desc = SERVER_PROPERTIES_DOCS.get(k, "Minecraft 服务端标准配置项（修改后需重启服务器生效）。")
            docs.append({"entry": k, "current": v if "password" not in k else "******", "desc": desc})
        # Append critical missing recommended entries if absent
        present_set = {k for k, _ in present_keys}
        for must_k in ("pause-when-empty-seconds", "allow-flight"):
            if must_k not in present_set:
                docs.append({"entry": f"{must_k} (当前未显式写入)", "current": "默认值", "desc": SERVER_PROPERTIES_DOCS[must_k]})
    elif key == "scripts/start.sh":
        for flag, desc in START_SH_DOCS.items():
            if flag in content:
                docs.append({"entry": flag, "current": "已启用", "desc": desc})
    elif key == "shared/whitelist.json":
        docs = [
            {"entry": "uuid", "current": "JSON 字段", "desc": "玩家角色唯一 UUID（日常增删白名单建议直接在【热操作中心】一键操作，无需手改此文件）。"},
            {"entry": "name", "current": "JSON 字段", "desc": "允许进入服务器的玩家精确角色名（区分大小写）。"},
        ]
    elif key == "shared/ops.json":
        docs = [
            {"entry": "name / uuid", "current": "JSON 字段", "desc": "拥有管理员权限的玩家角色名与 UUID。"},
            {"entry": "level", "current": "1 ~ 4", "desc": "OP 权限等级：1=无视出生点保护，2=命令方块/单人作弊指令，3=踢人/封禁/OP管理，4=最高权限（含 stop 关服与 spark）。"},
            {"entry": "bypassesPlayerLimit", "current": "true / false", "desc": "服务器满员时该管理员是否可无视人数上限挤进服务器。"},
        ]
    else:
        # Extract inline # or // comments preceding keys in .toml / .properties / .cfg
        pending_comments = []
        for line in content.splitlines():
            s = line.strip()
            if not s:
                pending_comments = []
                continue
            if s.startswith("#") or s.startswith("//"):
                c_txt = s.lstrip("#/").strip()
                if c_txt:
                    pending_comments.append(c_txt)
                continue
            if "=" in s and not s.startswith("["):
                k, v = s.split("=", 1)
                docs.append({
                    "entry": k.strip(),
                    "current": v.strip()[:48],
                    "desc": " ".join(pending_comments) if pending_comments else "模组自定义配置参数（修改后建议重启服务端生效）。",
                })
                pending_comments = []
    return docs


def list_editable_configs():
    mc_root = Path(CONFIG["mc_root"])
    files = []
    for key, p in [
        ("shared/server.properties", mc_root / "shared" / "server.properties"),
        ("shared/whitelist.json", mc_root / "shared" / "whitelist.json"),
        ("shared/ops.json", mc_root / "shared" / "ops.json"),
        ("scripts/start.sh", mc_root / "scripts" / "start.sh"),
    ]:
        if p.exists() and p.is_file():
            files.append({"key": key, "size_kb": round(p.stat().st_size / 1024.0, 1)})

    cfg_dir = mc_root / "current" / "config"
    if cfg_dir.exists():
        for p in sorted(cfg_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in ALLOWED_CONFIG_EXTS and p.stat().st_size <= 512 * 1024:
                rel = p.relative_to(cfg_dir).as_posix()
                files.append({"key": f"config/{rel}", "size_kb": round(p.stat().st_size / 1024.0, 1)})
    return files


def resolve_config_key(key: str) -> Path:
    mc_root = Path(CONFIG["mc_root"])
    fixed_map = {
        "shared/server.properties": mc_root / "shared" / "server.properties",
        "shared/whitelist.json": mc_root / "shared" / "whitelist.json",
        "shared/ops.json": mc_root / "shared" / "ops.json",
        "scripts/start.sh": mc_root / "scripts" / "start.sh",
    }
    if key in fixed_map:
        return fixed_map[key]
    if key.startswith("config/"):
        cfg_root = Path(os.path.realpath(str(mc_root / "current" / "config")))
        cand = Path(os.path.realpath(str(cfg_root / key[len("config/"):])))
        if str(cand).startswith(str(cfg_root) + os.sep) and cand.suffix.lower() in ALLOWED_CONFIG_EXTS:
            return cand
    raise PermissionError(f"不允许访问该配置路径: {key}")


# ---------------- HTTP / HTTPS Handler ----------------

STATIC_DIR = Path(__file__).resolve().parent / "static"


class WebOpsHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MCEdgeWebOps/2.0"

    def log_message(self, fmt, *args):
        pass

    def client_ip(self) -> str:
        return self.client_address[0]

    def send_json(self, code: int, payload: dict, extra_headers: dict = None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self, max_bytes: int = 1048576) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > max_bytes:
            raise ValueError("请求体过大")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def require_session(self, check_csrf: bool = True):
        c = http.cookies.SimpleCookie()
        c.load(self.headers.get("Cookie", ""))
        tok = c["mc_webops_sid"].value if "mc_webops_sid" in c else ""
        now = time.time()
        with STATE_LOCK:
            sess = SESSIONS.get(tok)
            if not sess or sess["exp"] < now:
                self.send_json(401, {"ok": False, "error": "会话未登录或已过期"})
                return None
            if check_csrf:
                hdr_csrf = self.headers.get("X-CSRF-Token", "")
                if not hdr_csrf or not hmac.compare_digest(hdr_csrf, sess["csrf"]):
                    self.send_json(403, {"ok": False, "error": "CSRF 令牌校验失败"})
                    return None
            return sess

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/ping":
            self.send_json(200, {"ok": True, "service": "mc-webops", "version": "2027.01.02", "ts": int(time.time())})
            return

        if ext2026.serve_signed_client_updater_get(self, CONFIG, path):
            return

        if path in ("/", "/index.html"):
            data = (STATIC_DIR / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/auth/me":
            sess = self.require_session(check_csrf=False)
            if sess:
                self.send_json(200, {"ok": True, "user": sess["user"], "csrf": sess["csrf"]})
            return

        sess = self.require_session(check_csrf=False)
        if not sess:
            return

        try:
            if path == "/api/telemetry":
                if qs.get("probe", ["0"])[0] == "1":
                    ROUTE_TRACKER.sample_routes()
                self.send_json(200, {"ok": True, "data": collect_telemetry()})
            elif path == "/api/console/logs":
                offset = int(qs.get("offset", ["0"])[0])
                log_file = Path(CONFIG["mc_root"]) / "current" / "logs" / "latest.log"
                if not log_file.exists():
                    self.send_json(200, {"ok": True, "text": "", "next_offset": 0})
                    return
                fsize = log_file.stat().st_size
                if offset <= 0 or offset > fsize:
                    offset = max(0, fsize - 48 * 1024)
                with open(log_file, "rb") as f:
                    f.seek(offset)
                    chunk = f.read(128 * 1024)
                    next_off = f.tell()
                if next_off < fsize and b"\n" in chunk:
                    last_nl = chunk.rfind(b"\n") + 1
                    chunk = chunk[:last_nl]
                    next_off = offset + last_nl
                raw_txt = chunk.decode("utf-8", errors="replace")
                filtered_lines = [ln for ln in raw_txt.splitlines() if not _RCON_NOISE_RE.search(ln)]
                clean_txt = ("\n".join(filtered_lines) + "\n") if filtered_lines else ""
                self.send_json(200, {"ok": True, "text": clean_txt, "next_offset": next_off})
            elif path == "/api/mods":
                self.send_json(200, {"ok": True, "data": list_mods_for_current()})
            elif path == "/api/versions":
                self.send_json(200, {"ok": True, "releases": list_releases()})
            elif path == "/api/configs":
                key = qs.get("key", [""])[0]
                if not key:
                    self.send_json(200, {"ok": True, "files": list_editable_configs()})
                else:
                    target = resolve_config_key(key)
                    content = target.read_text(encoding="utf-8", errors="replace")
                    self.send_json(200, {
                        "ok": True,
                        "key": key,
                        "content": content,
                        "descriptions": build_config_descriptions(key, content),
                    })
            elif path == "/api/worlds":
                self.send_json(200, {"ok": True, "data": list_worlds_and_recycle()})
            elif path == "/api/worlds/live_edits":
                self.send_json(200, {"ok": True, "data": ext2026.get_live_edit_overview(CONFIG)})
            elif path == "/api/multiworld/overview":
                self.send_json(200, {"ok": True, "data": ext2026.get_cluster_and_multiworld_overview(CONFIG, mc_local_status_ping, is_local_tcp_port_listening)})
            elif path == "/api/updater/status":
                self.send_json(200, {"ok": True, "data": ext2026.get_updater_admin_status(CONFIG)})
            elif path == "/api/backups":
                self.send_json(200, {"ok": True, "data": list_all_backups()})
            elif path == "/api/backups/download":
                tier = qs.get("tier", ["hot"])[0]
                fn = Path(qs.get("filename", [""])[0]).name
                bdir = Path(CONFIG["cold_backup_dir"]) if tier == "cold" else (Path(CONFIG["mc_root"]) / "backups")
                fp = bdir / fn
                if not fp.exists():
                    self.send_json(404, {"ok": False, "error": "备份文件不存在"})
                    return
                audit(sess["user"], self.client_ip(), "download_backup", f"{tier}:{fn}")
                self.send_response(200)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Length", str(fp.stat().st_size))
                self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
                self.end_headers()
                with open(fp, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            else:
                self.send_json(404, {"ok": False, "error": "未知接口"})
        except Exception as e:
            self.send_json(500, {"ok": False, "error": str(e)})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/auth/login":
            try:
                body = self.read_json_body()
                res, err = verify_login(self.client_ip(), str(body.get("username", "")), str(body.get("password", "")))
                if err:
                    audit(str(body.get("username", "?")), self.client_ip(), "login_failed", err)
                    self.send_json(401, {"ok": False, "error": err})
                    return
                audit(res["user"], self.client_ip(), "login_ok")
                secure_flag = "; Secure" if CONFIG.get("use_tls", True) else ""
                cookie = f"mc_webops_sid={res['token']}; Path=/; HttpOnly; SameSite=Strict; Max-Age={CONFIG.get('session_ttl_seconds', 43200)}{secure_flag}"
                self.send_json(200, {"ok": True, "user": res["user"], "csrf": res["csrf"]}, {"Set-Cookie": cookie})
            except Exception as e:
                self.send_json(400, {"ok": False, "error": str(e)})
            return

        if path == "/api/auth/logout":
            sess = self.require_session(check_csrf=True)
            if not sess:
                return
            c = http.cookies.SimpleCookie()
            c.load(self.headers.get("Cookie", ""))
            if "mc_webops_sid" in c:
                with STATE_LOCK:
                    SESSIONS.pop(c["mc_webops_sid"].value, None)
            self.send_json(200, {"ok": True}, {"Set-Cookie": "mc_webops_sid=; Path=/; Max-Age=0; HttpOnly"})
            return

        sess = self.require_session(check_csrf=True)
        if not sess:
            return

        try:
            if path == "/api/updater/upload":
                try:
                    self.connection.settimeout(180.0)
                except Exception:
                    pass
                rel_p = qs.get("rel_path", [""])[0]
                pol = qs.get("policy", ["enforce"])[0]
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 250 * 1024 * 1024:
                    self.send_json(400, {"ok": False, "error": "热更新文件大小需在 1B ~ 250MB 之间"})
                    return
                raw_b = self.rfile.read(length)
                res = ext2026.handle_updater_upload(CONFIG, rel_p, pol, raw_b)
                audit(sess["user"], self.client_ip(), "updater_upload", f"{rel_p} ({pol})")
                self.send_json(200, {"ok": True, "result": res, "data": ext2026.get_updater_admin_status(CONFIG)})
                return

            if path == "/api/mods/upload":
                try:
                    self.connection.settimeout(120.0)
                except Exception:
                    pass
                fn = Path(qs.get("filename", [""])[0]).name
                if not fn.endswith(".jar") or not re.match(r"^[a-zA-Z0-9._+\-\[\]() \u4e00-\u9fa5]+\.jar$", fn):
                    self.send_json(400, {"ok": False, "error": "仅允许上传合法命名的 .jar 模组文件"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 150 * 1024 * 1024:
                    self.send_json(400, {"ok": False, "error": "文件大小需在 1B ~ 150MB 之间"})
                    return
                data = self.rfile.read(length)
                with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                    has_fmj = "fabric.mod.json" in zf.namelist()
                mods_dir = Path(os.path.realpath(str(Path(CONFIG["mc_root"]) / "current"))) / "mods"
                mods_dir.mkdir(parents=True, exist_ok=True)
                dst = mods_dir / fn
                dst.write_bytes(data)
                chown_mc(dst)
                audit(sess["user"], self.client_ip(), "upload_mod", fn)
                self.send_json(200, {"ok": True, "mod": inspect_jar_metadata(dst), "has_fabric_json": has_fmj})
                return

            if path == "/api/worlds/upload":
                try:
                    self.connection.settimeout(600.0)
                except Exception:
                    pass
                orig_fn = Path(qs.get("filename", ["world.zip"])[0]).name
                world_name = qs.get("name", [Path(orig_fn).stem])[0]
                target_srv = qs.get("target_server", ["pool"])[0]
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 2048 * 1024 * 1024:
                    self.send_json(400, {"ok": False, "error": "地图压缩包大小需在 1B ~ 2GB 之间"})
                    return
                ensure_worlds_layout()
                fd, tmp_path = tempfile.mkstemp(prefix="upload_world_", suffix="_" + orig_fn, dir=str(Path(CONFIG["mc_root"]) / "worlds"))
                try:
                    rem = length
                    with os.fdopen(fd, "wb") as out_f:
                        while rem > 0:
                            chunk = self.rfile.read(min(262144, rem))
                            if not chunk:
                                break
                            out_f.write(chunk)
                            rem -= len(chunk)
                    with OP_LOCK:
                        res = import_uploaded_world_archive(Path(tmp_path), orig_fn, world_name, target_server=target_srv)
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                audit(sess["user"], self.client_ip(), "upload_world", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})
                return

            body = self.read_json_body()

            if path == "/api/telemetry/reset":
                TRACKER.reset()
                ROUTE_TRACKER.reset()
                audit(sess["user"], self.client_ip(), "reset_telemetry_stats")
                self.send_json(200, {"ok": True, "data": collect_telemetry()})

            elif path == "/api/service":
                act = body.get("action", "")
                unit = CONFIG.get("systemd_unit", "mc-fabric.service")
                if act not in ("start", "stop", "restart"):
                    self.send_json(400, {"ok": False, "error": "不支持的服务操作"})
                    return
                with OP_LOCK:
                    audit(sess["user"], self.client_ip(), f"service_{act}")
                    ensure_allowed_symlinks()
                    ensure_logs_layout()
                    if act in ("stop", "restart") and get_service_state() == "active":
                        msg = "服务器即将重启维护，正在安全保存存档..." if act == "restart" else "服务器即将关闭，正在安全保存存档..."
                        send_mc_command(f"say [运维中心] {msg}")
                        send_mc_command("save-all flush")
                        time.sleep(2)
                    _close_persistent_rcon()
                    r = subprocess.run(["systemctl", act, unit], capture_output=True, text=True, timeout=25)
                    if r.returncode != 0:
                        err_txt = r.stderr.strip() or f"systemctl {act} 执行失败"
                        self.send_json(500, {"ok": False, "error": err_txt, "output": err_txt})
                        return
                    if act in ("start", "restart"):
                        time.sleep(1.2)
                    ROUTE_TRACKER.sample_routes_async()
                st = get_service_state()
                self.send_json(200, {"ok": True, "state": st, "crash_hint": get_last_crash_hint() if (act != "stop" and st != "active") else ""})

            elif path == "/api/console/command":
                cmd = str(body.get("command", "")).strip()
                audit(sess["user"], self.client_ip(), "console_cmd", cmd)
                self.send_json(200, send_mc_command(cmd))

            elif path == "/api/hot":
                op = body.get("op", "")
                arg = str(body.get("arg", "")).strip()
                player = re.sub(r"[^a-zA-Z0-9_]", "", str(body.get("player", "")))
                audit(sess["user"], self.client_ip(), f"hot_{op}", f"player={player} arg={arg}")

                if op in ("whitelist_add", "whitelist_remove"):
                    if not player:
                        raise ValueError("请输入合法的玩家英文 ID")
                    sub = "add" if op == "whitelist_add" else "remove"
                    res = send_mc_command(f"whitelist {sub} {player}")
                    send_mc_command("whitelist reload")
                    self.send_json(200, res)
                elif op == "whitelist_list":
                    self.send_json(200, send_mc_command("whitelist list"))
                elif op == "whitelist_reload":
                    self.send_json(200, send_mc_command("whitelist reload"))
                elif op in ("op", "deop", "kick", "ban", "pardon"):
                    if not player:
                        raise ValueError("请输入合法的玩家英文 ID")
                    extra = f" {arg}" if (op in ("kick", "ban") and arg) else ""
                    self.send_json(200, send_mc_command(f"{op} {player}{extra}"))
                elif op == "broadcast":
                    if not arg:
                        raise ValueError("广播内容不能为空")
                    safe_txt = arg.replace('"', "'")[:120]
                    send_mc_command('title @a title {"text":"服务器通知","color":"aqua"}')
                    send_mc_command(f'title @a subtitle {{"text":"{safe_txt}","color":"yellow"}}')
                    self.send_json(200, send_mc_command(f"say [公告] {safe_txt}"))
                elif op == "reload_datapacks":
                    self.send_json(200, send_mc_command("reload"))
                elif op == "save_flush":
                    self.send_json(200, send_mc_command("save-all flush"))
                elif op == "spark_tps":
                    self.send_json(200, send_mc_command("spark tps"))
                elif op == "spark_health":
                    self.send_json(200, send_mc_command("spark health"))
                elif op == "spark_profile":
                    self.send_json(200, send_mc_command("spark profiler start --timeout 30"))
                elif op == "chunky_start":
                    rad = max(256, min(10000, int(arg) if arg.isdigit() else 2000))
                    send_mc_command("chunky world minecraft:overworld")
                    send_mc_command("chunky center 0 0")
                    send_mc_command(f"chunky radius {rad}")
                    self.send_json(200, send_mc_command("chunky start"))
                elif op in ("chunky_pause", "chunky_continue", "chunky_cancel", "chunky_progress"):
                    self.send_json(200, send_mc_command(f"chunky {op.split('_', 1)[1]}"))
                elif op == "hot_backup":
                    with OP_LOCK:
                        info = create_hot_backup(reason="web_hot")
                    self.send_json(200, {"ok": True, "backup": info, "output": f"在线热备份完成: {info['filename']} ({info['size_mb']} MB)"})
                else:
                    self.send_json(400, {"ok": False, "error": f"未知热操作: {op}"})

            elif path == "/api/mods/toggle":
                fn = Path(str(body.get("filename", ""))).name
                enable = bool(body.get("enable", True))
                cur = Path(os.path.realpath(str(Path(CONFIG["mc_root"]) / "current")))
                mods_dir = cur / "mods"
                dis_dir = get_release_disabled_dir(cur.name)
                legacy_dis = Path(CONFIG["mc_root"]) / "disabled_mods"
                with OP_LOCK:
                    if enable:
                        src = dis_dir / fn
                        if not src.exists() and (legacy_dis / fn).exists():
                            src = legacy_dis / fn
                        if not src.exists():
                            raise FileNotFoundError(f"在停用池中找不到: {fn}")
                        shutil.move(str(src), str(mods_dir / fn))
                        chown_mc(mods_dir / fn)
                    else:
                        src = mods_dir / fn
                        if not src.exists():
                            raise FileNotFoundError(f"在启用池中找不到: {fn}")
                        shutil.move(str(src), str(dis_dir / fn))
                        chown_mc(dis_dir / fn)
                audit(sess["user"], self.client_ip(), "toggle_mod", f"{fn} -> enable={enable}")
                self.send_json(200, {"ok": True, "data": list_mods_for_current()})

            elif path == "/api/versions/create":
                with OP_LOCK:
                    res = clone_or_create_release(
                        str(body.get("name", "")).strip(),
                        str(body.get("base_release", "")).strip(),
                        str(body.get("mc_version", "")).strip(),
                        str(body.get("loader_version", "0.20.1")).strip() or "0.20.1",
                    )
                audit(sess["user"], self.client_ip(), "create_release", str(res))
                self.send_json(200, {"ok": True, "result": res, "releases": list_releases()})

            elif path == "/api/versions/switch":
                with OP_LOCK:
                    res = switch_active_release(str(body.get("name", "")).strip())
                audit(sess["user"], self.client_ip(), "switch_release", str(res))
                self.send_json(200, {"ok": True, "result": res, "releases": list_releases()})

            elif path == "/api/configs":
                key = str(body.get("key", ""))
                content = str(body.get("content", ""))
                target = resolve_config_key(key)
                if target.suffix.lower() == ".json":
                    json.loads(content)
                bak = target.with_suffix(target.suffix + ".bak")
                if target.exists():
                    shutil.copy2(target, bak)
                    chown_mc(bak)
                target.write_text(content, encoding="utf-8")
                chown_mc(target)
                audit(sess["user"], self.client_ip(), "save_config", key)
                self.send_json(200, {
                    "ok": True, "saved": key, "backup": bak.name,
                    "descriptions": build_config_descriptions(key, content),
                })

            elif path == "/api/worlds/create_seed":
                with OP_LOCK:
                    res = create_seeded_world(
                        str(body.get("name", "")).strip(),
                        str(body.get("seed", "")).strip(),
                        str(body.get("gamemode", "survival")).strip(),
                        str(body.get("difficulty", "normal")).strip(),
                        str(body.get("note", "")).strip(),
                        bool(body.get("activate", False)),
                        str(body.get("target_server", "pool")).strip(),
                    )
                audit(sess["user"], self.client_ip(), "create_seeded_world", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/worlds/assign":
                wname = str(body.get("name", "")).strip()
                tsrv = str(body.get("target_server", "industrial")).strip()
                force_clean = bool(body.get("force_clean_regen", False))
                with OP_LOCK:
                    res = assign_world_to_server(wname, target_server=tsrv, force_clean_regen=force_clean)
                audit(sess["user"], self.client_ip(), "assign_world_to_server", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/worlds/server_backup":
                tsrv = "crossplay" if body.get("server") == "crossplay" else "industrial"
                reason = str(body.get("reason", f"web_{tsrv[:3]}")).strip()
                with OP_LOCK:
                    info = create_hot_backup(reason=reason, server=tsrv)
                audit(sess["user"], self.client_ip(), "server_hot_backup", f"{tsrv}:{info['filename']}")
                self.send_json(200, {"ok": True, "result": info, "worlds": list_worlds_and_recycle(), "backups": list_all_backups()})

            elif path == "/api/worlds/player_pos":
                tsrv = str(body.get("server", "industrial")).strip()
                pl = str(body.get("player", "")).strip()
                res = ext2026.get_online_player_position(CONFIG, send_mc_command, tsrv, pl)
                self.send_json(200, {"ok": True, "result": res})

            elif path == "/api/worlds/live_edit":
                with OP_LOCK:
                    res = ext2026.execute_live_world_edit(CONFIG, body, send_mc_command, create_hot_backup, chown_mc)
                audit(sess["user"], self.client_ip(), "live_world_edit", str(res.get("record", {})))
                self.send_json(200, {"ok": True, "result": res, "live_edits": ext2026.get_live_edit_overview(CONFIG), "backups": list_all_backups()})

            elif path == "/api/worlds/save_version":
                target_w = str(body.get("name", "")).strip()
                note = str(body.get("note", "")).strip()
                with OP_LOCK:
                    res = save_world_version_snapshot(target_w, note)
                audit(sess["user"], self.client_ip(), "save_world_version", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/worlds/activate":
                wname = str(body.get("name", "")).strip()
                tsrv = str(body.get("target_server", "industrial")).strip() or "industrial"
                with OP_LOCK:
                    res = activate_world(wname, target_server=tsrv)
                audit(sess["user"], self.client_ip(), "activate_world", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/worlds/delete":
                names = body.get("names", [])
                if not isinstance(names, list):
                    raise ValueError("names 必须是列表")
                with OP_LOCK:
                    res = batch_recycle_worlds(names)
                audit(sess["user"], self.client_ip(), "recycle_worlds", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/worlds/restore_recycle":
                rid = str(body.get("recycle_id", "")).strip()
                with OP_LOCK:
                    res = restore_recycled_world(rid)
                audit(sess["user"], self.client_ip(), "restore_recycled_world", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_worlds_and_recycle()})

            elif path == "/api/backups/cold":
                with OP_LOCK:
                    res = promote_to_cold_backup(str(body.get("filename", "")))
                audit(sess["user"], self.client_ip(), "promote_cold_backup", str(res))
                self.send_json(200, {"ok": True, "result": res, "data": list_all_backups()})

            elif path == "/api/backups/restore":
                with OP_LOCK:
                    res = restore_backup_archive(str(body.get("tier", "hot")), str(body.get("filename", "")))
                audit(sess["user"], self.client_ip(), "restore_backup", str(res))
                self.send_json(200, {"ok": True, "result": res})

            elif path == "/api/multiworld/action":
                with OP_LOCK:
                    res = ext2026.handle_multiworld_action(CONFIG, body, send_mc_command, chown_mc)
                audit(sess["user"], self.client_ip(), "multiworld_action", str(body.get("op", "")))
                self.send_json(200, {"ok": True, "result": res, "data": ext2026.get_cluster_and_multiworld_overview(CONFIG, mc_local_status_ping, is_local_tcp_port_listening)})

            elif path == "/api/updater/manage":
                res = ext2026.handle_updater_manage(CONFIG, body)
                audit(sess["user"], self.client_ip(), "updater_manage", str(body.get("op", "")))
                self.send_json(200, {"ok": True, "result": res, "data": ext2026.get_updater_admin_status(CONFIG)})

            else:
                self.send_json(404, {"ok": False, "error": "未知 POST 接口"})
        except Exception as e:
            self.send_json(500, {"ok": False, "error": str(e), "output": str(e)})


class DualStackThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    """
    Production-grade non-blocking Dual-Stack HTTPS Server (v2.1):
      - Keeps main accept() socket unwrapped so half-open TCP connections NEVER stall the accept loop.
      - Performs TLS handshake inside worker threads with a strict 12s handshake timeout & 25s I/O timeout.
      - Hot-reloads TLS certificates automatically when acme.sh renews fullchain.pem on disk.
    """
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def __init__(self, server_address, RequestHandlerClass):
        self.ssl_context = None
        self.tls_cert_path = ""
        self.tls_key_path = ""
        self.tls_mtime = 0.0
        self.tls_lock = threading.Lock()
        self.conn_sem = threading.BoundedSemaphore(64)
        host, _ = server_address
        if ":" in host and socket.has_ipv6:
            self.address_family = socket.AF_INET6
        super().__init__(server_address, RequestHandlerClass)

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except Exception:
                pass
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except Exception:
            pass
        super().server_bind()

    def configure_tls(self, cert_path: str, key_path: str):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
        with self.tls_lock:
            self.ssl_context = ctx
            self.tls_cert_path = cert_path
            self.tls_key_path = key_path
            self.tls_mtime = os.path.getmtime(cert_path)

    def _get_fresh_ssl_context(self):
        if not self.ssl_context:
            return None
        try:
            cur_m = os.path.getmtime(self.tls_cert_path)
            if cur_m > self.tls_mtime:
                self.configure_tls(self.tls_cert_path, self.tls_key_path)
        except Exception:
            pass
        return self.ssl_context

    def process_request_thread(self, request, client_address):
        if not self.conn_sem.acquire(timeout=5.0):
            self.shutdown_request(request)
            return
        try:
            ctx = self._get_fresh_ssl_context()
            if ctx is not None:
                request.settimeout(12.0)
                request = ctx.wrap_socket(
                    request,
                    server_side=True,
                    do_handshake_on_connect=False,
                )
                request.do_handshake()
            request.settimeout(25.0)
            self.finish_request(request, client_address)
        except (ssl.SSLError, socket.timeout, ConnectionError, OSError):
            pass
        except Exception:
            self.handle_error(request, client_address)
        finally:
            try:
                self.shutdown_request(request)
            finally:
                self.conn_sem.release()


def _bg_sampler_loop():
    interval = max(10, int(CONFIG.get("telemetry_sample_seconds", 20)))
    route_every = max(1, int(round(max(10, int(CONFIG.get("route_sample_seconds", 20))) / interval)))
    ROUTE_TRACKER.sample_routes()
    ticks = 0
    while True:
        time.sleep(interval)
        try:
            TRACKER.record_sample()
            ticks += 1
            if ticks % route_every == 0:
                ROUTE_TRACKER.sample_routes()
            if ticks % 180 == 0:  # Every ~1 hour check 7-day recycle & log expiry & symlinks
                purge_expired_recycle_items()
                purge_expired_logs()
                ensure_allowed_symlinks()
        except Exception:
            pass


def main():
    global CONFIG
    CONFIG = load_config()
    ensure_worlds_layout()
    ensure_logs_layout()
    purge_expired_recycle_items()
    purge_expired_logs()

    t = threading.Thread(target=_bg_sampler_loop, daemon=True)
    t.start()

    host = CONFIG.get("bind_host", "::")
    port = int(CONFIG.get("bind_port", 8443))
    try:
        httpd = DualStackThreadedHTTPServer((host, port), WebOpsHandler)
    except Exception:
        httpd = DualStackThreadedHTTPServer(("0.0.0.0", port), WebOpsHandler)

    if CONFIG.get("use_tls", True):
        cert = CONFIG.get("tls_cert", "")
        key = CONFIG.get("tls_key", "")
        if not (os.path.exists(cert) and os.path.exists(key)):
            raise FileNotFoundError(f"未找到 TLS 证书文件: {cert} / {key}")
        httpd.configure_tls(cert, key)
        proto = "https"
    else:
        proto = "http"

    ext2026.start_dedicated_updater_listener(CONFIG)
    sys.stderr.write(f"[MC-WebOps 2027.01.02 HA] Listening on {proto}://[{host}]:{port} (backlog=128, async-worker-tls=on)\n")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
