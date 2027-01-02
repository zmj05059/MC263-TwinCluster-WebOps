#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MC Edge WebOps 2026.12.21 Extension Module:
  1. Velocity Twin-Server Cluster Manager (Velocity :25565 + UDP :19132, Crossplay :25566, Industrial :25567)
  2. Multiworld & 3-Scenario Custom Portals + 4-Tier LuckPerms/EssentialCommands Live Orchestrator
  3. Dual-Keypair (Primary + Backup RSA-2048-SHA256) High-Availability Client Hot-Updater Push Center & :18480 Signed File Server
"""

import base64
import datetime
import hashlib
import hmac
import http.server
import io
import json
import os
import re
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

SHA256_DER_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
UPDATER_LOCK = threading.Lock()
NONCE_LOCK = threading.Lock()
SEEN_NONCES = {}
_UPDATER_HTTPD = None

DEFAULT_WATCHLIST = [
    {
        "id": "stellaris_263",
        "name": "Stellaris 星系与太空火箭探索",
        "current_status": "已达 26.1.2 Fabric (v2.0.11)，等待官方发布 26.3 稳定版",
        "category": "星系/多维度",
        "note": "发布 26.3 稳定版后上传至上方热更新池，朋友运行一键更新脚本即可与核电产线联动登月。",
    },
    {
        "id": "slashblade_263",
        "name": "SlashBlade: Refabricated (拔刀剑)",
        "current_status": "已达 26.1.2 Fabric，等待 Sh1roCu 推送 26.3 构建",
        "category": "动作武器",
        "note": "客户端已预置其所需前置 ForgeConfigAPIPort，出包后可通过热更新零重装秒推。",
    },
    {
        "id": "twilight_forest_263",
        "name": "The Twilight Forest (暮色森林 Fabric)",
        "current_status": "26.3 已发 NeoForge 版 (4.11.4066)，等待 Fabric 分支合入 26.3",
        "category": "冒险维度",
        "note": "合入后上传并通过下方【场景二：冒险维度传送门】即可全服开启暮色探险。",
    },
]

PERMISSION_TIERS_SPEC = [
    {
        "tier": "default",
        "title": "Lv.0 普通玩家 (默认进服自动拥有，含手机基岩版)",
        "commands": "/spawn, /tpa, /tpaccept, /tpahere, /sethome (上限3个家), /home, /delhome, /back, /warp, /rtp, 金锄头圈地, 全息箱子开店",
        "lp_nodes": [
            "essentialcommands.spawn",
            "essentialcommands.tpa",
            "essentialcommands.tpaccept",
            "essentialcommands.tpdeny",
            "essentialcommands.tpahere",
            "essentialcommands.home.set",
            "essentialcommands.home.tp",
            "essentialcommands.home.delete",
            "essentialcommands.home.limit.3",
            "essentialcommands.back",
            "essentialcommands.warp.tp",
            "essentialcommands.warp.list",
            "essentialcommands.rtp",
            "flan.command.help",
            "flan.command.menu",
            "flan.command.list",
            "flan.command.permission",
            "flan.command.subclaim",
            "universal_shops.create",
            "universal_shops.use",
        ],
    },
    {
        "tier": "vip",
        "title": "Lv.1 资深建造者 / 核心好友 (VIP)",
        "commands": "继承普通玩家全部指令 + 设家上限扩容至 8 个 + /workbench (随身工作台) + /enderchest (随身末影箱) + /nick (彩色昵称) + /hat",
        "lp_nodes": [
            "group.default",
            "essentialcommands.home.limit.8",
            "essentialcommands.workbench",
            "essentialcommands.enderchest",
            "essentialcommands.nickname.self",
            "essentialcommands.hat",
        ],
    },
    {
        "tier": "moderator",
        "title": "Lv.2 领地巡查协管员 (Moderator)",
        "commands": "继承 VIP 全部指令 + /tp (免确认巡查传送) + /fly (建筑飞行) + /top + /ledger inspect & search (箱子与方块防熊查账) + /kick",
        "lp_nodes": [
            "group.vip",
            "essentialcommands.tp",
            "essentialcommands.fly.self",
            "essentialcommands.top",
            "ledger.commands.inspect",
            "ledger.commands.search",
            "ledger.commands.preview",
            "minecraft.command.kick",
        ],
    },
    {
        "tier": "admin",
        "title": "Lv.4 服主最高管理员 (Admin / OP)",
        "commands": "全服最高权限：/setspawn, /setwarp, /delwarp, /ledger rollback (一键防熊回滚), /mw create & tp (多世界创建), WorldEdit //wand, Easy NPC 编辑",
        "lp_nodes": [
            "group.moderator",
            "essentialcommands.*",
            "flan.*",
            "ledger.*",
            "universal_shops.*",
            "multiworld.*",
        ],
    },
]


# ---------------- Pure-Python RSA-2048 PKCS#1 v1.5 SHA-256 ----------------

def rsa_sign_sha256(msg: bytes, n_hex: str, d_hex: str) -> bytes:
    t = SHA256_DER_PREFIX + hashlib.sha256(msg).digest()
    em = b"\x00\x01" + (b"\xff" * (256 - len(t) - 3)) + b"\x00" + t
    n_int = int(n_hex, 16)
    d_int = int(d_hex, 16)
    return pow(int.from_bytes(em, "big"), d_int, n_int).to_bytes(256, "big")


def rsa_verify_sha256(msg: bytes, sig: bytes, n_hex: str, e_int: int) -> bool:
    if len(sig) != 256:
        return False
    t = SHA256_DER_PREFIX + hashlib.sha256(msg).digest()
    expected = b"\x00\x01" + (b"\xff" * (256 - len(t) - 3)) + b"\x00" + t
    n_int = int(n_hex, 16)
    s_int = int.from_bytes(sig, "big")
    if s_int >= n_int:
        return False
    em = pow(s_int, int(e_int), n_int).to_bytes(256, "big")
    return hmac.compare_digest(em, expected)


# ---------------- Generic Direct RCON Helper (for Industrial & Crossplay Twin Servers) ----------------

def direct_rcon_exec(host: str, port: int, password: str, cmd: str, timeout: float = 3.5) -> dict:
    if not password:
        return {"ok": False, "error": "RCON 密码未配置", "output": "RCON 密码未配置"}
    clean_cmd = cmd.lstrip("/").strip()

    def _pack(req_id: int, pkt_type: int, payload: str) -> bytes:
        body = struct.pack("<ii", req_id, pkt_type) + payload.encode("utf-8") + b"\x00\x00"
        return struct.pack("<i", len(body)) + body

    def _recv(sock: socket.socket):
        hdr = sock.recv(4)
        if len(hdr) < 4:
            raise EOFError("RCON closed")
        plen = struct.unpack("<i", hdr)[0]
        buf = bytearray()
        while len(buf) < plen:
            ch = sock.recv(plen - len(buf))
            if not ch:
                raise EOFError("RCON truncated")
            buf.extend(ch)
        rid, rtype = struct.unpack("<ii", buf[:8])
        txt = bytes(buf[8:-2]).decode("utf-8", "replace")
        return rid, rtype, txt

    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout)
            s.sendall(_pack(101, 3, password))
            rid, _, _ = _recv(s)
            if rid == -1:
                return {"ok": False, "error": "RCON 认证失败", "output": "RCON 认证失败"}
            s.sendall(_pack(102, 2, clean_cmd))
            _, _, out = _recv(s)
            out_clean = re.sub(r"§[0-9a-fk-orA-FK-OR]", "", out or "").strip()
            return {"ok": True, "output": out_clean or "(指令已执行完毕)"}
    except Exception as e:
        return {"ok": False, "error": str(e), "output": str(e)}


def get_unit_state(unit_name: str) -> str:
    if os.name != "posix":
        return "inactive"
    try:
        r = subprocess.run(["systemctl", "is-active", unit_name], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() or "inactive"
    except Exception:
        return "unknown"


# ---------------- Multiworld, 3 Portal Scenarios & Twin-Server Cluster ----------------

def _mw_meta_dir(cfg: dict) -> Path:
    d = Path(cfg["mc_root"]) / "shared"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_json_safe(p: Path, default):
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def get_cluster_and_multiworld_overview(cfg: dict, ping_fn, is_port_fn) -> dict:
    mc_root = Path(cfg["mc_root"])
    shared = _mw_meta_dir(cfg)

    vel_unit = cfg.get("velocity_unit", "mc-velocity.service")
    cross_unit = cfg.get("crossplay_unit", "mc-crossplay.service")
    ind_unit = cfg.get("systemd_unit", "mc-fabric.service")

    vel_port = int(cfg.get("velocity_port", 25565))
    cross_port = int(cfg.get("crossplay_port", 25566))
    ind_port = int(cfg.get("industrial_port", 25567))
    # Fallback if industrial server.properties still uses 25565 in standalone mode
    sp = shared / "server.properties"
    if sp.exists():
        for ln in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("server-port="):
                try:
                    ind_port = int(ln.split("=", 1)[1].strip())
                except Exception:
                    pass

    vel_state = get_unit_state(vel_unit)
    cross_state = get_unit_state(cross_unit)
    ind_state = get_unit_state(ind_unit)

    cross_ping = ping_fn("127.0.0.1", cross_port, 0.9) if (os.name == "posix" and is_port_fn(cross_port)) else None
    ind_ping = ping_fn("127.0.0.1", ind_port, 0.9) if (os.name == "posix" and is_port_fn(ind_port)) else None

    # Discover physical multiworld dimension directories + persisted metadata
    reg_file = shared / "multiworlds_registry.json"
    saved_mws = _load_json_safe(reg_file, [])
    known_ids = {x.get("world_id") for x in saved_mws}

    for srv_tag, wroot in [("industrial", mc_root / "shared" / "world"), ("crossplay", Path(cfg.get("crossplay_root", "/home/mcserver/crossplay")) / "world")]:
        dim_dir = wroot / "dimensions" / "multiworld"
        if dim_dir.exists():
            for sub in sorted(dim_dir.iterdir()):
                if sub.is_dir():
                    wid = f"multiworld:{sub.name}"
                    key = f"{srv_tag}:{wid}"
                    if wid not in known_ids and key not in known_ids:
                        saved_mws.append({
                            "world_id": wid,
                            "server": srv_tag,
                            "generator": "NORMAL",
                            "seed": "",
                            "warp": sub.name,
                            "desc": "自动扫描发现的 Multiworld 独立维度世界",
                            "created_at": datetime.datetime.fromtimestamp(sub.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                        })

    portals_file = shared / "portal_scenarios.json"
    default_portals = [
        {
            "id": "twin_hub_portal",
            "name": "主城 <-> 手机基岩互通共生服跨服通道",
            "scenario": "双子服互通",
            "frame_block": "海晶石砖 (或输入指令 /hub 与 /ind)",
            "rune_item": "青色传送符文 / 跨服指令直达",
            "target": "crossplay (手机与电脑同图游玩世界)",
            "created_at": "2026-12-21",
        },
        {
            "id": "resource_mine_portal",
            "name": "工业主城 <-> 独立采矿资源副世界传送门",
            "scenario": "独立地图文件世界",
            "frame_block": "哭泣黑曜石 / 铁块门框",
            "rune_item": "Custom Portals 紫色传送符文",
            "target": "multiworld:resource_world (可定期重置不伤主基地)",
            "created_at": "2026-12-21",
        },
    ]
    portal_rules = _load_json_safe(portals_file, default_portals)

    roles_file = shared / "player_permission_roles.json"
    assigned_roles = _load_json_safe(roles_file, [])

    return {
        "cluster": {
            "velocity": {
                "unit": vel_unit,
                "state": vel_state,
                "java_tcp_port": vel_port,
                "bedrock_udp_port": int(cfg.get("bedrock_udp_port", 19132)),
                "bedrock_endpoints": [
                    {"name": "通道1 阿里云三网BGP (RakNet+NetherNet双协议首选)", "addr": "203.0.113.10", "port": 19132},
                    {"name": "通道2 樱花穿透·枣庄多线 (RakNet高速直通)", "addr": "frp-node1.example.com", "port": 26209},
                    {"name": "通道3 家庭公网IPv6 (4G/5G双协议直连)", "addr": "mc.example.com", "port": 19132},
                ],
                "java_endpoints": [
                    {"name": "★首选1 樱花穿透·枣庄多线", "addr": "frp-node1.example.com:24738"},
                    {"name": "★次选2 阿里云三网BGP专线", "addr": "203.0.113.10"},
                    {"name": "★备选3 樱花穿透·宁波多线", "addr": "frp-node2.example.com:13261"},
                    {"name": "备选4 家庭公网IPv6直连", "addr": "mc.example.com"},
                ],
            },
            "crossplay": {
                "unit": cross_unit,
                "state": cross_state,
                "port": cross_port,
                "online": cross_ping["online"] if cross_ping else 0,
                "names": cross_ping["names"] if cross_ping else [],
            },
            "industrial": {
                "unit": ind_unit,
                "state": ind_state,
                "port": ind_port,
                "online": ind_ping["online"] if ind_ping else 0,
                "names": ind_ping["names"] if ind_ping else [],
            },
        },
        "subworlds": saved_mws,
        "portal_rules": portal_rules,
        "permission_tiers": PERMISSION_TIERS_SPEC,
        "assigned_roles": assigned_roles,
    }


def _exec_on_target_server(cfg: dict, send_ind_fn, target_srv: str, cmd: str) -> dict:
    if target_srv == "crossplay":
        rcon_pw = cfg.get("rcon_password", "")
        cross_rcon = int(cfg.get("crossplay_rcon_port", 25576))
        return direct_rcon_exec("127.0.0.1", cross_rcon, rcon_pw, cmd)
    return send_ind_fn(cmd)


def handle_multiworld_action(cfg: dict, body: dict, send_ind_fn, chown_fn) -> dict:
    shared = _mw_meta_dir(cfg)
    op = str(body.get("op", "")).strip()

    if op == "create_subworld":
        raw_name = re.sub(r"[^a-z0-9_]", "", str(body.get("name", "")).strip().lower())
        if not raw_name:
            raise ValueError("子世界英文标识名不能为空（仅限小写字母、数字与下划线，例如 shop_plots 或 mine_world）")
        target_srv = "crossplay" if body.get("server") == "crossplay" else "industrial"
        gen = str(body.get("generator", "NORMAL")).upper()
        if gen not in ("NORMAL", "FLAT", "VOID"):
            gen = "NORMAL"
        seed = re.sub(r"[^0-9a-zA-Z_-]", "", str(body.get("seed", "")).strip())
        desc = str(body.get("desc", "")).strip()[:80] or ("平坦商业地皮界" if gen == "FLAT" else "独立多世界地图")
        wid = f"multiworld:{raw_name}"

        mw_gen_arg = "FLAT" if gen == "FLAT" else "NORMAL"
        cmd = f"mw create {wid} {mw_gen_arg}" + (f" {seed}" if seed else "")
        rcon_res = _exec_on_target_server(cfg, send_ind_fn, target_srv, cmd)

        reg_file = shared / "multiworlds_registry.json"
        items = [x for x in _load_json_safe(reg_file, []) if not (x.get("world_id") == wid and x.get("server") == target_srv)]
        items.insert(0, {
            "world_id": wid,
            "server": target_srv,
            "generator": gen,
            "seed": seed,
            "warp": raw_name,
            "desc": desc,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        reg_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        chown_fn(reg_file)
        return {"ok": True, "world_id": wid, "server": target_srv, "rcon": rcon_res}

    if op == "tp_subworld":
        player = re.sub(r"[^a-zA-Z0-9_.]", "", str(body.get("player", "")).strip())
        wid = re.sub(r"[^a-z0-9_:]", "", str(body.get("world_id", "")).strip().lower())
        target_srv = "crossplay" if body.get("server") == "crossplay" else "industrial"
        if not player or not wid:
            raise ValueError("请填写目标在线玩家名与子世界 ID")
        res = _exec_on_target_server(cfg, send_ind_fn, target_srv, f"mw tp {wid} {player}")
        return {"ok": True, "rcon": res}

    if op == "save_portal_rule":
        name = str(body.get("name", "")).strip()[:60]
        scenario = str(body.get("scenario", "独立地图文件世界")).strip()[:30]
        frame_block = str(body.get("frame_block", "海晶石砖")).strip()[:40]
        rune_item = str(body.get("rune_item", "青色传送符文")).strip()[:40]
        target = str(body.get("target", "")).strip()[:80]
        warp_cmd_name = re.sub(r"[^a-zA-Z0-9_]", "", str(body.get("warp_name", "")).strip())
        if not name or not target:
            raise ValueError("传送门场景名称与目标世界/坐标不能为空")
        pfile = shared / "portal_scenarios.json"
        rules = _load_json_safe(pfile, [])
        pid = f"portal_{int(time.time())}"
        rules.insert(0, {
            "id": pid,
            "name": name,
            "scenario": scenario,
            "frame_block": frame_block,
            "rune_item": rune_item,
            "target": target,
            "warp_name": warp_cmd_name,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        pfile.write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
        chown_fn(pfile)
        return {"ok": True, "saved": pid}

    if op == "delete_portal_rule":
        pid = str(body.get("id", "")).strip()
        pfile = shared / "portal_scenarios.json"
        rules = [r for r in _load_json_safe(pfile, []) if r.get("id") != pid]
        pfile.write_text(json.dumps(rules, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "deleted": pid}

    if op == "bootstrap_tiers":
        logs = []
        for srv in ("industrial", "crossplay"):
            for tspec in PERMISSION_TIERS_SPEC:
                gname = tspec["tier"]
                if gname != "default":
                    _exec_on_target_server(cfg, send_ind_fn, srv, f"lp creategroup {gname}")
                for node in tspec["lp_nodes"]:
                    r = _exec_on_target_server(cfg, send_ind_fn, srv, f"lp group {gname} permission set {node} true")
                    logs.append(f"[{srv}:{gname}] {node} -> {r.get('ok')}")
        return {"ok": True, "applied_count": len(logs)}

    if op == "set_player_tier":
        player = re.sub(r"[^a-zA-Z0-9_.]", "", str(body.get("player", "")).strip())
        tier = str(body.get("tier", "default")).strip().lower()
        if not player or tier not in ("default", "vip", "moderator", "admin"):
            raise ValueError("请输入合法的玩家名（手机基岩版玩家请带英文句点前缀如 .Steve）并选择有效权限等级")
        r_ind = _exec_on_target_server(cfg, send_ind_fn, "industrial", f"lp user {player} parent set {tier}")
        r_crs = _exec_on_target_server(cfg, send_ind_fn, "crossplay", f"lp user {player} parent set {tier}")
        if tier == "admin":
            _exec_on_target_server(cfg, send_ind_fn, "industrial", f"op {player}")
            _exec_on_target_server(cfg, send_ind_fn, "crossplay", f"op {player}")
        roles_file = shared / "player_permission_roles.json"
        roles = [x for x in _load_json_safe(roles_file, []) if x.get("player", "").lower() != player.lower()]
        roles.insert(0, {
            "player": player,
            "tier": tier,
            "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        roles_file.write_text(json.dumps(roles, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "player": player, "tier": tier, "industrial_rcon": r_ind, "crossplay_rcon": r_crs}

    if op == "cluster_service":
        target = str(body.get("target", "")).strip()
        act = str(body.get("action", "")).strip()
        if target not in ("velocity", "crossplay") or act not in ("start", "stop", "restart"):
            raise ValueError("不支持的双子服组件或操作动作")
        unit = cfg.get("velocity_unit", "mc-velocity.service") if target == "velocity" else cfg.get("crossplay_unit", "mc-crossplay.service")
        if target == "crossplay" and act in ("stop", "restart") and get_unit_state(unit) == "active":
            _exec_on_target_server(cfg, send_ind_fn, "crossplay", "say [运维中心] 互通共生服即将维护保存...")
            _exec_on_target_server(cfg, send_ind_fn, "crossplay", "save-all flush")
            time.sleep(1.5)
        if os.name == "posix":
            r = subprocess.run(["systemctl", act, unit], capture_output=True, text=True, timeout=25)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or f"systemctl {act} {unit} 失败")
            time.sleep(1.0)
        return {"ok": True, "unit": unit, "state": get_unit_state(unit)}

    if op == "sync_whitelist":
        src_wl = Path(cfg["mc_root"]) / "shared" / "whitelist.json"
        cross_root = Path(cfg.get("crossplay_root", "/home/mcserver/crossplay"))
        if src_wl.exists() and cross_root.exists():
            dst_wl = cross_root / "whitelist.json"
            if not dst_wl.is_symlink():
                shutil.copy2(src_wl, dst_wl)
                chown_fn(dst_wl)
        r1 = _exec_on_target_server(cfg, send_ind_fn, "industrial", "whitelist reload")
        r2 = _exec_on_target_server(cfg, send_ind_fn, "crossplay", "whitelist reload")
        return {"ok": True, "industrial": r1, "crossplay": r2}

    raise ValueError(f"未知多世界/群组操作: {op}")


# ---------------- Client Hot-Updater Push Center & Dual-Keypair Server ----------------

def _updater_root(cfg: dict) -> Path:
    p = Path(cfg["mc_root"]) / "client_updates"
    (p / "staging" / "files").mkdir(parents=True, exist_ok=True)
    (p / "published" / "files").mkdir(parents=True, exist_ok=True)
    return p


def _keys_path(cfg: dict) -> Path:
    p = Path(cfg.get("updater_keys_file", "/etc/mc-webops/updater_keys_server.json"))
    if p.exists():
        return p
    local_fallback = Path(__file__).resolve().parent / "updater_keys_server.json"
    return local_fallback


def load_updater_keys(cfg: dict) -> dict:
    kp = _keys_path(cfg)
    if not kp.exists():
        raise FileNotFoundError(f"未找到客户端热更新公私钥文件: {kp}")
    return json.loads(kp.read_text(encoding="utf-8"))


def save_updater_keys(cfg: dict, data: dict):
    kp = _keys_path(cfg)
    kp.parent.mkdir(parents=True, exist_ok=True)
    kp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_updater_meta(cfg: dict) -> dict:
    mf = _updater_root(cfg) / "config_meta.json"
    default_meta = {
        "release_version": "20261221.1",
        "release_notes": "20261221 基线发布：新增 CC:Tweaked 核电中控、Tom整合仓储、储物抽屉、Easy NPC 7.23、OPAC小地图圈地、Custom Portals 自定义传送门，首选线路切换为樱花高速多线。",
        "policies": {},
        "removed_mods": [
            "fabric-api-0.166.0-26.3.jar",
            "realtime-net-hud-1.0.0-mc26.3.jar",
        ],
        "pending_watchlist": list(DEFAULT_WATCHLIST),
        "last_published_at": "-",
        "last_ecs_sync": {"ok": False, "time": "-", "detail": "尚未触发同步"},
    }
    data = _load_json_safe(mf, default_meta)
    for k, v in default_meta.items():
        data.setdefault(k, v)
    return data


def _save_updater_meta(cfg: dict, meta: dict):
    mf = _updater_root(cfg) / "config_meta.json"
    mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _record_pull_audit(cfg: dict, ip: str, key_id: str, role: str, action: str):
    af = _updater_root(cfg) / "pull_audit.json"
    with UPDATER_LOCK:
        logs = _load_json_safe(af, [])
        logs.insert(0, {
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "ip": ip,
            "key_id": key_id,
            "role": role,
            "action": action,
        })
        af.write_text(json.dumps(logs[:50], ensure_ascii=False, indent=2), encoding="utf-8")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(262144)
            if not b:
                break
            h.update(b)
    return h.hexdigest().lower()


CLIENT_OPTIONAL_EVEN_IF_ON_SERVER = {
    "ferritecore",
    "lithium",
    "appleskin",
    "voicechat",
    "jade",
    "roughlyenoughitems",
    "openpartiesandclaims",
}

CRITICAL_NON_MOD_PATHS = {
    "instances/26.3/mmc-pack.json",
    "instances/26.3/minecraft/servers.dat",
    "instances/26.3/minecraft/CustomSkinLoader/CustomSkinLoader.json",
}


def _extract_jar_mod_meta(fp: Path) -> tuple[str, str, str]:
    if fp.suffix.lower() != ".jar" or not fp.is_file():
        return "", "", ""
    try:
        with zipfile.ZipFile(fp, "r") as zf:
            if "fabric.mod.json" in zf.namelist():
                fmj = json.loads(zf.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
                return str(fmj.get("id", "")), str(fmj.get("version", "")), str(fmj.get("environment", "*"))
    except Exception:
        pass
    return fp.stem.lower(), "", "*"


def _scan_industrial_mod_ids(cfg: dict) -> set[str]:
    ind_mods_dir = Path(cfg.get("mc_root", "/home/mcserver")) / "releases" / "fabric_26.3" / "mods"
    if not ind_mods_dir.exists():
        # Fallback for local Windows dev testing
        cand = Path(__file__).resolve().parent.parent / "releases" / "fabric_26.3" / "mods"
        if cand.exists():
            ind_mods_dir = cand
    ids = set()
    if ind_mods_dir.exists():
        for jf in ind_mods_dir.glob("*.jar"):
            mid, _, _ = _extract_jar_mod_meta(jf)
            if mid:
                ids.add(mid)
    return ids


def _classify_entry_tier(rel: str, fp: Path, ind_mod_ids: set[str], meta: dict) -> tuple[str, str, str]:
    manual_tier = meta.get("tiers", {}).get(rel)
    if fp.suffix.lower() == ".jar" and rel.startswith("instances/26.3/minecraft/mods/"):
        mid, mver, menv = _extract_jar_mod_meta(fp)
        if manual_tier in ("critical", "optional"):
            return manual_tier, mid, mver
        if menv == "client" or (ind_mod_ids and mid not in ind_mod_ids) or (mid in CLIENT_OPTIONAL_EVEN_IF_ON_SERVER):
            return "optional", mid, mver
        return "critical", mid, mver
    if manual_tier in ("critical", "optional"):
        return manual_tier, "", ""
    if rel in CRITICAL_NON_MOD_PATHS:
        return "critical", "", ""
    return "optional", "", ""


def build_and_sign_manifest(cfg: dict, release_version: str = "", release_notes: str = "", push_ecs: bool = True) -> dict:
    import zipfile as _zf_unused  # ensure zipfile imported
    with UPDATER_LOCK:
        uroot = _updater_root(cfg)
        meta = _load_updater_meta(cfg)
        keys_data = load_updater_keys(cfg)
        pub_key = keys_data["publisher_key"]

        if release_version:
            meta["release_version"] = release_version
        if release_notes:
            meta["release_notes"] = release_notes

        sfiles_dir = uroot / "staging" / "files"
        pfiles_dir = uroot / "published" / "files"
        if pfiles_dir.exists():
            shutil.rmtree(pfiles_dir, ignore_errors=True)
        shutil.copytree(sfiles_dir, pfiles_dir)

        ind_mod_ids = _scan_industrial_mod_ids(cfg)
        entries = []
        for fp in sorted(pfiles_dir.rglob("*")):
            if not fp.is_file():
                continue
            rel = fp.relative_to(pfiles_dir).as_posix()
            pol = meta.get("policies", {}).get(rel)
            if not pol:
                pol = "if_missing" if (rel.endswith(".zip.txt") or rel.endswith("options.txt") or rel.endswith("CustomSkinLoader.json")) else "enforce"
            tier, mid, mver = _classify_entry_tier(rel, fp, ind_mod_ids, meta)
            entries.append({
                "rel_path": rel,
                "sha256": sha256_file(fp),
                "size": fp.stat().st_size,
                "policy": pol,
                "tier": tier,
                "mod_id": mid,
                "mod_version": mver,
            })
        entries.sort(key=lambda x: x["rel_path"])
        removed = sorted(set(x.strip() for x in meta.get("removed_mods", []) if x.strip()))
        pub_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        entries_summary = ";".join(f"{e['rel_path']}:{e['sha256']}:{e['size']}:{e['policy']}" for e in entries)
        removed_summary = ",".join(removed)
        summary_hash = hashlib.sha256(f"{entries_summary}|{removed_summary}".encode("utf-8")).hexdigest().lower()
        canonical = f"MCMANIFEST-v1|{meta['release_version']}|{pub_at}|{summary_hash}".encode("utf-8")
        sig_b64 = base64.b64encode(rsa_sign_sha256(canonical, pub_key["n_hex"], pub_key["d_hex"])).decode("ascii")

        crit_cnt = sum(1 for e in entries if e["tier"] == "critical")
        opt_cnt = len(entries) - crit_cnt
        manifest = {
            "schema": "mc-edge-manifest-v2",
            "release_version": meta["release_version"],
            "published_at": pub_at,
            "release_notes": meta.get("release_notes", ""),
            "publisher_key_id": pub_key["key_id"],
            "publisher_sig": sig_b64,
            "critical_count": crit_cnt,
            "optional_count": opt_cnt,
            "removed_mods": removed,
            "files": entries,
        }
        (uroot / "published" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        meta["last_published_at"] = pub_at
        if push_ecs:
            meta["last_ecs_sync"] = push_bundle_to_ecs_mirror(cfg, uroot / "published", keys_data["client_keys"], pub_key)
        _save_updater_meta(cfg, meta)
        return {"manifest": manifest, "ecs_sync": meta["last_ecs_sync"]}


def push_bundle_to_ecs_mirror(cfg: dict, published_dir: Path, client_keys: dict, pub_key: dict) -> dict:
    ecs_url = str(cfg.get("ecs_mirror_url", "")).strip().rstrip("/")
    if not ecs_url:
        return {"ok": False, "time": datetime.datetime.now().strftime("%H:%M:%S"), "detail": "未配置阿里云镜像地址"}
    push_tok = cfg.get("ecs_mirror_push_token") or hashlib.sha256((pub_key["d_hex"] + ":ecs_sync_20261221").encode()).hexdigest()
    fd, tmp_tar = tempfile.mkstemp(suffix=".tar.gz")
    os.close(fd)
    try:
        ck_bytes = json.dumps(client_keys, ensure_ascii=False).encode("utf-8")
        with tarfile.open(tmp_tar, "w:gz") as tf:
            ti = tarfile.TarInfo("client_keys.json")
            ti.size = len(ck_bytes)
            tf.addfile(ti, io.BytesIO(ck_bytes))
            mf = published_dir / "manifest.json"
            if mf.exists():
                tf.add(str(mf), arcname="manifest.json")
            fdir = published_dir / "files"
            if fdir.exists():
                tf.add(str(fdir), arcname="files")
        payload = Path(tmp_tar).read_bytes()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(
            ecs_url + "/mirror/v1/bundle",
            data=payload,
            headers={"Content-Type": "application/gzip", "X-Mirror-Token": push_tok},
            method="POST",
        )
        with opener.open(req, timeout=45) as r:
            res = json.loads(r.read().decode("utf-8"))
        return {
            "ok": bool(res.get("ok")),
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "detail": f"已同步至阿里云备用节点 ({round(len(payload)/1048576, 2)} MB)",
        }
    except Exception as e:
        return {
            "ok": False,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "detail": f"同步提示: {e}",
        }
    finally:
        if os.path.exists(tmp_tar):
            os.unlink(tmp_tar)


def push_keys_to_ecs_mirror(cfg: dict, keys_data: dict):
    ecs_url = str(cfg.get("ecs_mirror_url", "")).strip().rstrip("/")
    if not ecs_url:
        return
    pub_key = keys_data["publisher_key"]
    push_tok = cfg.get("ecs_mirror_push_token") or hashlib.sha256((pub_key["d_hex"] + ":ecs_sync_20261221").encode()).hexdigest()
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(
            ecs_url + "/mirror/v1/keys",
            data=json.dumps({"client_keys": keys_data["client_keys"]}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Mirror-Token": push_tok},
            method="POST",
        )
        opener.open(req, timeout=8).read()
    except Exception:
        pass


def get_updater_admin_status(cfg: dict) -> dict:
    uroot = _updater_root(cfg)
    meta = _load_updater_meta(cfg)
    keys_data = load_updater_keys(cfg)
    sfiles_dir = uroot / "staging" / "files"

    staged_files = []
    for fp in sorted(sfiles_dir.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(sfiles_dir).as_posix()
        pol = meta.get("policies", {}).get(rel) or ("if_missing" if rel.endswith(".zip.txt") else "enforce")
        staged_files.append({
            "rel_path": rel,
            "filename": fp.name,
            "size_kb": round(fp.stat().st_size / 1024.0, 1),
            "mtime": datetime.datetime.fromtimestamp(fp.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            "policy": pol,
        })

    pub_mf = _load_json_safe(uroot / "published" / "manifest.json", {})
    pull_logs = _load_json_safe(uroot / "pull_audit.json", [])

    ckeys_out = []
    for kid, kinfo in keys_data.get("client_keys", {}).items():
        ckeys_out.append({
            "key_id": kid,
            "role": kinfo.get("role", "primary"),
            "label": kinfo.get("label", kid),
            "status": kinfo.get("status", "active"),
            "pub_fingerprint": hashlib.sha256(bytes.fromhex(kinfo["n_hex"])).hexdigest()[:16].upper(),
        })

    return {
        "release_version": meta["release_version"],
        "release_notes": meta["release_notes"],
        "last_published_at": meta["last_published_at"],
        "published_file_count": len(pub_mf.get("files", [])),
        "last_ecs_sync": meta.get("last_ecs_sync", {}),
        "channels": [
            {"id": "sakura_ipv4", "name": "通道1：家庭主机·樱花穿透宁波多线IPv4", "url": "http://frp-node2.example.com:34616"},
            {"id": "home_ipv6", "name": "通道2：家庭主机·原生公网IPv6", "url": f"http://mc.example.com:{cfg.get('updater_port', 18480)}"},
            {"id": "aliyun_ecs_backup", "name": "通道3：阿里云ECS备用镜像节点", "url": cfg.get("ecs_mirror_url", "http://203.0.113.10:18480")},
        ],
        "keys": ckeys_out,
        "staged_files": staged_files,
        "removed_mods": meta.get("removed_mods", []),
        "pending_watchlist": meta.get("pending_watchlist", []),
        "pull_logs": pull_logs[:20],
    }


def handle_updater_upload(cfg: dict, rel_path: str, policy: str, raw_bytes: bytes) -> dict:
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    if not clean_rel or ".." in clean_rel.split("/") or clean_rel.startswith("/"):
        raise ValueError("非法客户端目标相对路径")
    if policy not in ("enforce", "if_missing"):
        policy = "enforce"
    uroot = _updater_root(cfg)
    dst = (uroot / "staging" / "files" / clean_rel).resolve()
    base = (uroot / "staging" / "files").resolve()
    if not str(dst).startswith(str(base) + os.sep):
        raise ValueError("路径越界拦截")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(raw_bytes)
    with UPDATER_LOCK:
        meta = _load_updater_meta(cfg)
        meta.setdefault("policies", {})[clean_rel] = policy
        # If uploading a mod that was previously in removed_mods, automatically un-retire it
        if clean_rel.startswith("instances/26.3/minecraft/mods/") and dst.name in meta.get("removed_mods", []):
            meta["removed_mods"] = [x for x in meta["removed_mods"] if x != dst.name]
        _save_updater_meta(cfg, meta)
    return {"rel_path": clean_rel, "size_kb": round(len(raw_bytes) / 1024.0, 1), "policy": policy}


def handle_updater_manage(cfg: dict, body: dict) -> dict:
    op = str(body.get("op", "")).strip()
    uroot = _updater_root(cfg)

    if op == "set_key_status":
        kid = str(body.get("key_id", "")).strip()
        new_st = str(body.get("status", "")).strip()
        if new_st not in ("active", "deprecated"):
            raise ValueError("状态仅支持 active 或 deprecated")
        keys_data = load_updater_keys(cfg)
        ckeys = keys_data.get("client_keys", {})
        if kid not in ckeys:
            raise ValueError(f"未找到密钥: {kid}")
        # Prevent deprecating both keys simultaneously
        other_active = any(v.get("status") == "active" for k, v in ckeys.items() if k != kid)
        if new_st != "active" and not other_active:
            raise ValueError("安全保护拦截：不能同时弃用主密钥与备用密钥，必须至少保留一把可用公私钥以防朋友客户端失联！")
        ckeys[kid]["status"] = new_st
        save_updater_keys(cfg, keys_data)
        threading.Thread(target=push_keys_to_ecs_mirror, args=(cfg, keys_data), daemon=True).start()
        return {"key_id": kid, "status": new_st}

    if op == "delete_staged_file":
        rel = str(body.get("rel_path", "")).replace("\\", "/").lstrip("/")
        retire_mod = bool(body.get("add_to_removed", True))
        base = (uroot / "staging" / "files").resolve()
        cand = (base / rel).resolve()
        if str(cand).startswith(str(base) + os.sep) and cand.is_file():
            fn = cand.name
            cand.unlink()
            with UPDATER_LOCK:
                meta = _load_updater_meta(cfg)
                meta.get("policies", {}).pop(rel, None)
                if retire_mod and fn.endswith(".jar") and fn not in meta["removed_mods"]:
                    meta["removed_mods"].append(fn)
                _save_updater_meta(cfg, meta)
        return {"deleted": rel}

    if op == "add_removed_mod":
        fn = Path(str(body.get("filename", "")).strip()).name
        if not fn.endswith(".jar"):
            raise ValueError("请输入需要让朋友客户端自动归档下线的 .jar 文件名")
        with UPDATER_LOCK:
            meta = _load_updater_meta(cfg)
            if fn not in meta["removed_mods"]:
                meta["removed_mods"].append(fn)
            _save_updater_meta(cfg, meta)
        return {"added": fn}

    if op == "del_removed_mod":
        fn = str(body.get("filename", "")).strip()
        with UPDATER_LOCK:
            meta = _load_updater_meta(cfg)
            meta["removed_mods"] = [x for x in meta["removed_mods"] if x != fn]
            _save_updater_meta(cfg, meta)
        return {"removed": fn}

    if op == "add_watchlist":
        name = str(body.get("name", "")).strip()[:60]
        status_txt = str(body.get("current_status", "待稳定性验证后通过热更新发放")).strip()[:80]
        note = str(body.get("note", "")).strip()[:120]
        if not name:
            raise ValueError("请输入待办模组或功能项名称")
        with UPDATER_LOCK:
            meta = _load_updater_meta(cfg)
            meta.setdefault("pending_watchlist", []).insert(0, {
                "id": f"watch_{int(time.time())}",
                "name": name,
                "current_status": status_txt,
                "category": str(body.get("category", "待办模组"))[:20],
                "note": note,
            })
            _save_updater_meta(cfg, meta)
        return {"ok": True}

    if op == "del_watchlist":
        wid = str(body.get("id", "")).strip()
        with UPDATER_LOCK:
            meta = _load_updater_meta(cfg)
            meta["pending_watchlist"] = [x for x in meta.get("pending_watchlist", []) if x.get("id") != wid]
            _save_updater_meta(cfg, meta)
        return {"ok": True}

    if op == "publish":
        ver = str(body.get("release_version", "")).strip()
        notes = str(body.get("release_notes", "")).strip()
        push_ecs = bool(body.get("push_ecs", True))
        return build_and_sign_manifest(cfg, ver, notes, push_ecs=push_ecs)

    raise ValueError(f"未知热更新管理操作: {op}")


# ---------------- Public Signed Client Pull Handler (:18480 & /updater/v1/*) ----------------

def serve_signed_client_updater_get(handler, cfg: dict, raw_path: str) -> bool:
    """Handles /updater/v1/* GET requests with strict Primary/Backup RSA-2048-SHA256 verification."""
    if not raw_path.startswith("/updater/v1/"):
        return False

    if raw_path == "/updater/v1/health":
        handler.send_json(200, {"ok": True, "node": "home_primary", "version": "20270102"})
        return True

    kid = handler.headers.get("X-MC-KeyId", "").strip()
    ts_s = handler.headers.get("X-MC-Timestamp", "0").strip()
    nonce = handler.headers.get("X-MC-Nonce", "").strip()
    sig_b64 = handler.headers.get("X-MC-Signature", "").strip()

    if not (kid and ts_s.isdigit() and len(nonce) >= 8 and sig_b64):
        handler.send_json(403, {"ok": False, "code": "AUTH_REQUIRED", "error": "缺少整合包专属 RSA 公私钥签名头，拒绝未授权拉取"})
        return True

    now = int(time.time())
    ts = int(ts_s)
    if abs(now - ts) > 600:
        handler.send_json(403, {"ok": False, "code": "CLOCK_SKEW", "error": "客户端系统时间偏差超过 10 分钟"})
        return True

    keys_data = load_updater_keys(cfg)
    ckeys = keys_data.get("client_keys", {})
    kinfo = ckeys.get(kid)
    if not kinfo:
        handler.send_json(403, {"ok": False, "code": "UNKNOWN_KEY", "error": "未知的客户端密钥 ID"})
        return True
    if kinfo.get("status") == "deprecated":
        handler.send_json(401, {"ok": False, "code": "KEY_DEPRECATED", "error": "默认主公私钥已弃用，请自动切换备用公私钥"})
        return True
    if kinfo.get("status") != "active":
        handler.send_json(403, {"ok": False, "code": "KEY_DISABLED", "error": "该密钥已停用"})
        return True

    try:
        sig = base64.b64decode(sig_b64)
    except Exception:
        handler.send_json(403, {"ok": False, "code": "BAD_SIG", "error": "签名 Base64 解码失败"})
        return True

    canonical = f"MCUPD-v1|{kid}|{ts}|{nonce}|GET|{raw_path}".encode("utf-8")
    if not rsa_verify_sha256(canonical, sig, kinfo["n_hex"], int(kinfo["e_int"])):
        handler.send_json(403, {"ok": False, "code": "SIG_INVALID", "error": "客户端 RSA-2048 数字签名校验未通过"})
        return True

    with NONCE_LOCK:
        for old_k in [k for k, v in SEEN_NONCES.items() if now - v > 650]:
            SEEN_NONCES.pop(old_k, None)
        nkey = f"{kid}:{nonce}"
        if nkey in SEEN_NONCES:
            handler.send_json(403, {"ok": False, "code": "REPLAY", "error": "防重放拦截"})
            return True
        SEEN_NONCES[nkey] = now

    uroot = _updater_root(cfg)
    pub_dir = uroot / "published"
    if not (pub_dir / "manifest.json").exists():
        build_and_sign_manifest(cfg, push_ecs=False)

    if raw_path == "/updater/v1/manifest":
        _record_pull_audit(cfg, handler.client_address[0], kid, kinfo.get("role", "primary"), "manifest_check")
        data = (pub_dir / "manifest.json").read_bytes()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)
        return True

    if raw_path.startswith("/updater/v1/file/"):
        rel = urllib.parse.unquote(raw_path[len("/updater/v1/file/"):]).lstrip("/")
        files_base = (pub_dir / "files").resolve()
        cand = (files_base / rel).resolve()
        if not str(cand).startswith(str(files_base) + os.sep) or not cand.is_file():
            handler.send_json(404, {"ok": False, "error": "请求的热更新文件不存在"})
            return True
        _record_pull_audit(cfg, handler.client_address[0], kid, kinfo.get("role", "primary"), f"pull:{cand.name}")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/octet-stream")
        handler.send_header("Content-Length", str(cand.stat().st_size))
        handler.end_headers()
        with open(cand, "rb") as f:
            shutil.copyfileobj(f, handler.wfile)
        return True

    handler.send_json(404, {"ok": False, "error": "未知热更新路径"})
    return True


class DedicatedUpdaterHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, server_address, handler_cls, cfg_ref: dict):
        self.cfg_ref = cfg_ref
        self.ssl_ctx = None
        cert_p = cfg_ref.get("tls_cert", "/etc/mc-webops/tls/fullchain.pem")
        key_p = cfg_ref.get("tls_key", "/etc/mc-webops/tls/privkey.pem")
        if cert_p and key_p and os.path.exists(cert_p) and os.path.exists(key_p):
            try:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(certfile=cert_p, keyfile=key_p)
                self.ssl_ctx = ctx
            except Exception:
                self.ssl_ctx = None
        host, _ = server_address
        if ":" in host and socket.has_ipv6:
            self.address_family = socket.AF_INET6
        super().__init__(server_address, handler_cls)

    def get_request(self):
        conn, addr = super().get_request()
        if self.ssl_ctx is not None:
            try:
                conn.settimeout(8.0)
                first = conn.recv(1, socket.MSG_PEEK)
                if first == b"\x16":
                    conn = self.ssl_ctx.wrap_socket(conn, server_side=True)
            except Exception:
                pass
        return conn, addr

    def server_bind(self):
        if self.address_family == socket.AF_INET6:
            try:
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            except Exception:
                pass
        super().server_bind()


class DedicatedUpdaterHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MCEdgeUpdaterBridge/20261221"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if not serve_signed_client_updater_get(self, self.server.cfg_ref, parsed.path):
            self.send_json(403, {"ok": False, "error": "此端口仅限签名客户端热更新协议访问"})


def start_dedicated_updater_listener(cfg: dict):
    global _UPDATER_HTTPD
    uport = int(cfg.get("updater_port", 18480))
    if uport <= 0:
        return None
    host = cfg.get("updater_bind_host", cfg.get("bind_host", "::"))
    try:
        srv = DedicatedUpdaterHTTPServer((host, uport), DedicatedUpdaterHandler, cfg)
    except Exception:
        srv = DedicatedUpdaterHTTPServer(("0.0.0.0", uport), DedicatedUpdaterHandler, cfg)
    _UPDATER_HTTPD = srv
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    sys.stderr.write(f"[MC-WebOps 2027.01.02] Signed Client Hot-Updater Bridge listening on [{host}]:{uport}\n")
    return srv


# ---------------- 2027.01.02 Online Running-Map Live Building & Terrain Workshop ----------------

LIVE_EDIT_PRESETS = [
    {
        "id": "spawn_plaza",
        "name": "🏛️ 出生点迎宾石砖广场与照明灯柱 (13×13)",
        "desc": "以指定中心坐标为基准，自动清平上方 6 格障碍物，铺设磨制安山岩边框 + 雕纹石砖迎宾广场，并在四角竖立海晶灯照明石柱。",
    },
    {
        "id": "factory_pad",
        "name": "🏭 工业厂房 / 核电基地平整地基 (21×21)",
        "desc": "以指定坐标为基准，一键清除上方 10 格树木杂草与山坡碎石，并铺设 21×21 磨制深板岩高承重工业平整地基（边缘嵌海晶灯）。",
    },
    {
        "id": "glass_dome",
        "name": "🔮 全景防怪生态玻璃穹顶 (半径 8 格)",
        "desc": "以指定坐标为圆心生成石英底座与半径 8 格的中空透明玻璃半球生态穹顶，顶部自带海晶灯照明，适合圈养或景观花园。",
    },
    {
        "id": "portal_pavilion",
        "name": "⛩️ 跨服 / 多世界传送门石质亭台 (9×9)",
        "desc": "生成 9×9 海晶石砖平台、四根海晶灯亭柱与中央 4×5 海晶石砖传送门标准门框（可直接用 Custom Portals 符文激活）。",
    },
]

LIVE_EDIT_BLOCKS = [
    {"id": "minecraft:stone_bricks", "name": "石砖 (stone_bricks)"},
    {"id": "minecraft:polished_deepslate", "name": "磨制深板岩 (polished_deepslate)"},
    {"id": "minecraft:polished_andesite", "name": "磨制安山岩 (polished_andesite)"},
    {"id": "minecraft:smooth_stone", "name": "平滑石头 (smooth_stone)"},
    {"id": "minecraft:quartz_block", "name": "石英块 (quartz_block)"},
    {"id": "minecraft:prismarine_bricks", "name": "海晶石砖 (prismarine_bricks)"},
    {"id": "minecraft:sea_lantern", "name": "海晶灯 (sea_lantern)"},
    {"id": "minecraft:glass", "name": "透明玻璃 (glass)"},
    {"id": "minecraft:oak_planks", "name": "橡木木板 (oak_planks)"},
    {"id": "minecraft:spruce_planks", "name": "云杉木板 (spruce_planks)"},
    {"id": "minecraft:iron_block", "name": "铁块 (iron_block)"},
    {"id": "minecraft:copper_block", "name": "铜块 (copper_block)"},
    {"id": "minecraft:grass_block", "name": "草方块 (grass_block)"},
    {"id": "minecraft:dirt", "name": "泥土 (dirt)"},
    {"id": "minecraft:water", "name": "水 (water)"},
    {"id": "minecraft:air", "name": "空气 / 清空区域 (air)"},
]

_BLOCK_ID_RE = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+(\[[a-z0-9_=,]+\])?$")
_DIM_ID_RE = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")


def _normalize_block_id(raw: str, default: str = "minecraft:stone_bricks") -> str:
    s = str(raw or "").strip().lower()
    if not s:
        s = default
    if ":" not in s and re.match(r"^[a-z0-9_]+$", s):
        s = f"minecraft:{s}"
    if not _BLOCK_ID_RE.match(s):
        raise ValueError(f"非法方块 ID 格式: {raw}")
    return s


def _normalize_dim_id(raw: str) -> str:
    s = str(raw or "minecraft:overworld").strip().lower()
    if ":" not in s:
        s = f"minecraft:{s}"
    if not _DIM_ID_RE.match(s):
        raise ValueError(f"非法维度 ID: {raw}")
    return s


def get_live_edit_overview(cfg: dict) -> dict:
    shared = _mw_meta_dir(cfg)
    hist = _load_json_safe(shared / "live_edits_history.json", [])
    reg_mws = _load_json_safe(shared / "multiworlds_registry.json", [])
    dims = ["minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"]
    for mw in reg_mws:
        wid = str(mw.get("world_id", "")).strip()
        if wid and wid not in dims:
            dims.append(wid)
    return {
        "presets": LIVE_EDIT_PRESETS,
        "blocks": LIVE_EDIT_BLOCKS,
        "dimensions": dims,
        "history": hist[:25],
    }


def get_online_player_position(cfg: dict, send_ind_fn, target_srv: str, player: str) -> dict:
    clean_p = re.sub(r"[^a-zA-Z0-9_.]", "", str(player or "").strip())
    if not clean_p:
        raise ValueError("请先填写或选择在线玩家名")
    srv = "crossplay" if target_srv == "crossplay" else "industrial"
    r_pos = _exec_on_target_server(cfg, send_ind_fn, srv, f"data get entity {clean_p} Pos")
    if not r_pos.get("ok"):
        raise RuntimeError(f"无法读取玩家坐标: {r_pos.get('error') or r_pos.get('output')}")
    out = r_pos.get("output", "")
    m = re.search(r"\[([-\d.]+)d,\s*([-\d.]+)d,\s*([-\d.]+)d\]", out)
    if not m:
        raise ValueError(f"未找到在线玩家 {clean_p} 的实时坐标（请确认该玩家当前在 {srv} 在线）: {out[:120]}")
    px = int(round(float(m.group(1))))
    py = int(round(float(m.group(2))))
    pz = int(round(float(m.group(3))))

    dim = "minecraft:overworld"
    r_dim = _exec_on_target_server(cfg, send_ind_fn, srv, f"data get entity {clean_p} Dimension")
    if r_dim.get("ok"):
        md = re.search(r'"([a-z0-9_.-]+:[a-z0-9_./-]+)"', r_dim.get("output", ""))
        if md:
            dim = md.group(1)
    return {"ok": True, "server": srv, "player": clean_p, "x": px, "y": py, "z": pz, "dimension": dim}


def _iter_subboxes(x1: int, y1: int, z1: int, x2: int, y2: int, z2: int, max_vol: int = 28000):
    xa, xb = min(x1, x2), max(x1, x2)
    ya, yb = min(y1, y2), max(y1, y2)
    za, zb = min(z1, z2), max(z1, z2)
    dx = xb - xa + 1
    dz = zb - za + 1
    layer = dx * dz
    if layer <= max_vol:
        step_y = max(1, max_vol // max(1, layer))
        cy = ya
        while cy <= yb:
            ny = min(yb, cy + step_y - 1)
            yield (xa, cy, za, xb, ny, zb)
            cy = ny + 1
    else:
        step_x = max(1, int(max_vol ** 0.5))
        step_z = max(1, max_vol // step_x)
        for cx in range(xa, xb + 1, step_x):
            nx = min(xb, cx + step_x - 1)
            for cz in range(za, zb + 1, step_z):
                nz = min(zb, cz + step_z - 1)
                for cy in range(ya, yb + 1):
                    yield (cx, cy, cz, nx, cy, nz)


def execute_live_world_edit(cfg: dict, body: dict, send_ind_fn, backup_fn, chown_fn) -> dict:
    srv = "crossplay" if body.get("server") == "crossplay" else "industrial"
    unit = cfg.get("crossplay_unit", "mc-crossplay.service") if srv == "crossplay" else cfg.get("systemd_unit", "mc-fabric.service")
    if os.name == "posix" and get_unit_state(unit) != "active":
        raise RuntimeError(f"目标服务器 ({srv}) 当前未运行，请先启动该子服后再执行在线地图修改")

    dim = _normalize_dim_id(body.get("dimension", "minecraft:overworld"))
    mode = str(body.get("mode", "preset_structure")).strip()
    auto_bak = bool(body.get("auto_backup", True))

    def _i(k, d=0):
        v = int(body.get(k, d))
        if v < -30000000 or v > 30000000:
            raise ValueError(f"坐标越界: {k}={v}")
        return v

    x1, y1, z1 = _i("x1", 0), _i("y1", 64), _i("z1", 0)
    if y1 < -64 or y1 > 319:
        raise ValueError("Y 高度需在 -64 ~ 319 之间")

    cmds = []
    summary = ""
    bbox = [x1, z1, x1, z1]

    if mode == "preset_structure":
        preset = str(body.get("preset", "spawn_plaza")).strip()
        cx, cy, cz = x1, y1, z1
        if preset == "spawn_plaza":
            r = 6
            bbox = [cx - r, cz - r, cx + r, cz + r]
            cmds.append(f"fill {cx-r} {cy+1} {cz-r} {cx+r} {min(319, cy+6)} {cz+r} minecraft:air")
            cmds.append(f"fill {cx-r} {cy} {cz-r} {cx+r} {cy} {cz+r} minecraft:polished_andesite")
            cmds.append(f"fill {cx-r+1} {cy} {cz-r+1} {cx+r-1} {cy} {cz+r-1} minecraft:stone_bricks")
            cmds.append(f"fill {cx-1} {cy} {cz-1} {cx+1} {cy} {cz+1} minecraft:chiseled_stone_bricks")
            cmds.append(f"setblock {cx} {cy} {cz} minecraft:sea_lantern")
            for px, pz in ((cx - r, cz - r), (cx - r, cz + r), (cx + r, cz - r), (cx + r, cz + r)):
                cmds.append(f"fill {px} {cy+1} {pz} {px} {min(319, cy+3)} {pz} minecraft:stone_brick_wall")
                cmds.append(f"setblock {px} {min(319, cy+4)} {pz} minecraft:sea_lantern")
            summary = f"生成迎宾石砖广场 (中心 {cx},{cy},{cz}, 13×13)"
        elif preset == "factory_pad":
            r = 10
            bbox = [cx - r, cz - r, cx + r, cz + r]
            for bx1, by1, bz1, bx2, by2, bz2 in _iter_subboxes(cx - r, cy + 1, cz - r, cx + r, min(319, cy + 10), cz + r):
                cmds.append(f"fill {bx1} {by1} {bz1} {bx2} {by2} {bz2} minecraft:air")
            cmds.append(f"fill {cx-r} {cy} {cz-r} {cx+r} {cy} {cz+r} minecraft:polished_deepslate")
            for lx in (cx - r, cx, cx + r):
                for lz in (cz - r, cz, cz + r):
                    cmds.append(f"setblock {lx} {cy} {lz} minecraft:sea_lantern")
            summary = f"生成工业核电平整地基 (中心 {cx},{cy},{cz}, 21×21)"
        elif preset == "glass_dome":
            r = 8
            bbox = [cx - r, cz - r, cx + r, cz + r]
            cmds.append(f"fill {cx-r} {cy+1} {cz-r} {cx+r} {min(319, cy+r+1)} {cz+r} minecraft:air")
            cmds.append(f"fill {cx-r} {cy} {cz-r} {cx+r} {cy} {cz+r} minecraft:quartz_block")
            for dy in range(1, r + 1):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        d2 = dx * dx + dy * dy + dz * dz
                        if (r - 0.85) ** 2 <= d2 <= (r + 0.45) ** 2 and (cy + dy) <= 319:
                            blk = "minecraft:sea_lantern" if (dy == r and dx == 0 and dz == 0) else "minecraft:glass"
                            cmds.append(f"setblock {cx+dx} {cy+dy} {cz+dz} {blk}")
            summary = f"生成全景生态玻璃穹顶 (圆心 {cx},{cy},{cz}, R={r})"
        elif preset == "portal_pavilion":
            r = 4
            bbox = [cx - r, cz - r, cx + r, cz + r]
            cmds.append(f"fill {cx-r} {cy+1} {cz-r} {cx+r} {min(319, cy+7)} {cz+r} minecraft:air")
            cmds.append(f"fill {cx-r} {cy} {cz-r} {cx+r} {cy} {cz+r} minecraft:prismarine_bricks")
            for px, pz in ((cx - r, cz - r), (cx - r, cz + r), (cx + r, cz - r), (cx + r, cz + r)):
                cmds.append(f"fill {px} {cy+1} {pz} {px} {min(319, cy+4)} {pz} minecraft:prismarine_bricks")
                cmds.append(f"setblock {px} {min(319, cy+5)} {pz} minecraft:sea_lantern")
            cmds.append(f"fill {cx-1} {cy+1} {cz} {cx+2} {min(319, cy+5)} {cz} minecraft:prismarine_bricks")
            cmds.append(f"fill {cx} {cy+2} {cz} {cx+1} {min(319, cy+4)} {cz} minecraft:air")
            summary = f"生成传送门石质亭台 (中心 {cx},{cy},{cz}, 9×9)"
        else:
            raise ValueError(f"未知的预设建筑类型: {preset}")

    elif mode in ("fill_area", "replace_blocks", "clone_structure"):
        x2, y2, z2 = _i("x2", x1), _i("y2", y1), _i("z2", z1)
        if y2 < -64 or y2 > 319:
            raise ValueError("Y2 高度需在 -64 ~ 319 之间")
        xa, xb = min(x1, x2), max(x1, x2)
        ya, yb = min(y1, y2), max(y1, y2)
        za, zb = min(z1, z2), max(z1, z2)
        vol = (xb - xa + 1) * (yb - ya + 1) * (zb - za + 1)
        if vol > 65536:
            raise ValueError(f"单次在线修改选区体积 ({vol} 格) 超过安全上限 65,536 格，请分批框选以保障服务器 TPS 稳定")
        bbox = [xa, za, xb, zb]

        if mode == "fill_area":
            fmode = str(body.get("fill_mode", "solid")).strip()
            blk = "minecraft:air" if fmode == "clear_air" else _normalize_block_id(body.get("block", "minecraft:stone_bricks"))
            if fmode in ("hollow", "outline") and vol <= 32768:
                cmds.append(f"fill {xa} {ya} {za} {xb} {yb} {zb} {blk} {fmode}")
            elif fmode in ("hollow", "outline"):
                # Build outer shell via 6 faces for volumes 32769..65536
                for fx1, fy1, fz1, fx2, fy2, fz2 in [
                    (xa, ya, za, xb, ya, zb), (xa, yb, za, xb, yb, zb),
                    (xa, ya, za, xb, yb, za), (xa, ya, zb, xb, yb, zb),
                    (xa, ya, za, xa, yb, zb), (xb, ya, za, xb, yb, zb),
                ]:
                    for sb in _iter_subboxes(fx1, fy1, fz1, fx2, fy2, fz2):
                        cmds.append(f"fill {sb[0]} {sb[1]} {sb[2]} {sb[3]} {sb[4]} {sb[5]} {blk}")
                if fmode == "hollow" and (xb - xa >= 2) and (yb - ya >= 2) and (zb - za >= 2):
                    for sb in _iter_subboxes(xa + 1, ya + 1, za + 1, xb - 1, yb - 1, zb - 1):
                        cmds.append(f"fill {sb[0]} {sb[1]} {sb[2]} {sb[3]} {sb[4]} {sb[5]} minecraft:air")
            else:
                for sb in _iter_subboxes(xa, ya, za, xb, yb, zb):
                    cmds.append(f"fill {sb[0]} {sb[1]} {sb[2]} {sb[3]} {sb[4]} {sb[5]} {blk}")
            summary = f"区域填充 [{fmode}] ({xa},{ya},{za})~({xb},{yb},{zb}) -> {blk} ({vol} 格)"

        elif mode == "replace_blocks":
            from_blk = _normalize_block_id(body.get("from_block", "minecraft:dirt"))
            to_blk = _normalize_block_id(body.get("to_block", "minecraft:stone_bricks"))
            for sb in _iter_subboxes(xa, ya, za, xb, yb, zb):
                cmds.append(f"fill {sb[0]} {sb[1]} {sb[2]} {sb[3]} {sb[4]} {sb[5]} {to_blk} replace {from_blk}")
            summary = f"批量替换 ({xa},{ya},{za})~({xb},{yb},{zb}): {from_blk} -> {to_blk}"

        elif mode == "clone_structure":
            if vol > 32768:
                raise ValueError(f"结构复制 (clone) 单次体积不能超过 32,768 格（当前 {vol} 格）")
            dx, dy, dz = _i("dx", xa), _i("dy", ya), _i("dz", za)
            cmode = "masked" if body.get("clone_mode") == "masked" else "replace"
            bbox = [min(xa, dx), min(za, dz), max(xb, dx + (xb - xa)), max(zb, dz + (zb - za))]
            cmds.append(f"clone {xa} {ya} {za} {xb} {yb} {zb} {dx} {dy} {dz} {cmode} normal")
            summary = f"结构复制 ({xa},{ya},{za})~({xb},{yb},{zb}) -> 目标起点 ({dx},{dy},{dz})"
    else:
        raise ValueError(f"未知的在线修改模式: {mode}")

    bak_info = None
    if auto_bak and backup_fn is not None:
        bak_info = backup_fn(reason=f"pre_edit_{srv[:3]}", server=srv)

    fl_x1, fl_z1, fl_x2, fl_z2 = bbox
    did_forceload = False
    if ((fl_x2 >> 4) - (fl_x1 >> 4) + 1) * ((fl_z2 >> 4) - (fl_z1 >> 4) + 1) <= 64:
        _exec_on_target_server(cfg, send_ind_fn, srv, f"execute in {dim} run forceload add {fl_x1} {fl_z1} {fl_x2} {fl_z2}")
        did_forceload = True

    outputs = []
    try:
        for c in cmds:
            r = _exec_on_target_server(cfg, send_ind_fn, srv, f"execute in {dim} run {c}")
            outputs.append(r.get("output", ""))
    finally:
        if did_forceload:
            _exec_on_target_server(cfg, send_ind_fn, srv, f"execute in {dim} run forceload remove {fl_x1} {fl_z1} {fl_x2} {fl_z2}")
        _exec_on_target_server(cfg, send_ind_fn, srv, "save-all flush")

    shared = _mw_meta_dir(cfg)
    hfile = shared / "live_edits_history.json"
    hist = _load_json_safe(hfile, [])
    rec = {
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "server": srv,
        "dimension": dim,
        "mode": mode,
        "summary": summary,
        "commands_executed": len(cmds),
        "safety_backup": bak_info["filename"] if bak_info else "",
    }
    hist.insert(0, rec)
    hfile.write_text(json.dumps(hist[:40], ensure_ascii=False, indent=2), encoding="utf-8")
    if chown_fn:
        chown_fn(hfile)

    return {
        "ok": True,
        "record": rec,
        "sample_outputs": [o for o in outputs if o][:6],
    }

