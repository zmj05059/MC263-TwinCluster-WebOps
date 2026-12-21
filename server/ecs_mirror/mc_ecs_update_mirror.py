#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MC Edge Client Hot-Update Backup Mirror Server (Aliyun ECS BGP Node :18480)
Enforces exact same Primary + Backup RSA-2048-SHA256 client request signature authentication
and serves signed manifest & client files pushed from Home WebOps Center.
"""
import base64
import hashlib
import hmac
import http.server
import json
import os
import shutil
import socketserver
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

ROOT_DIR = Path(os.environ.get("MC_MIRROR_ROOT", "/var/lib/mc-updater-mirror"))
KEYS_PATH = Path(os.environ.get("MC_MIRROR_KEYS", "/etc/mc-ecs-relay/mirror_keys.json"))
BIND_PORT = int(os.environ.get("MC_MIRROR_PORT", "18480"))
SHA256_DER_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")
NONCE_LOCK = threading.Lock()
SEEN_NONCES = {}

def load_keys() -> dict:
    return json.loads(KEYS_PATH.read_text(encoding="utf-8"))

def rsa_verify_sha256(msg: bytes, sig: bytes, n_hex: str, e_int: int) -> bool:
    if len(sig) != 256:
        return False
    t = SHA256_DER_PREFIX + hashlib.sha256(msg).digest()
    expected = b"\x00\x01" + (b"\xff" * (256 - len(t) - 3)) + b"\x00" + t
    n_int = int(n_hex, 16)
    s_int = int.from_bytes(sig, "big")
    if s_int >= n_int:
        return False
    em = pow(s_int, e_int, n_int).to_bytes(256, "big")
    return hmac.compare_digest(em, expected)

class MirrorHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MCEdgeMirror/20261221"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, code: int, obj: dict):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def verify_client_request(self, raw_path: str) -> bool:
        kid = self.headers.get("X-MC-KeyId", "").strip()
        ts_s = self.headers.get("X-MC-Timestamp", "0").strip()
        nonce = self.headers.get("X-MC-Nonce", "").strip()
        sig_b64 = self.headers.get("X-MC-Signature", "").strip()
        if not (kid and ts_s.isdigit() and len(nonce) >= 8 and sig_b64):
            self.send_json(403, {"ok": False, "code": "AUTH_REQUIRED", "error": "缺少客户端公私钥签名凭证"})
            return False
        now = int(time.time())
        ts = int(ts_s)
        if abs(now - ts) > 600:
            self.send_json(403, {"ok": False, "code": "CLOCK_SKEW", "error": "本机时间偏差超过10分钟，请校准系统时间"})
            return False
        keys_data = load_keys()
        ckeys = keys_data.get("client_keys", {})
        kinfo = ckeys.get(kid)
        if not kinfo:
            self.send_json(403, {"ok": False, "code": "UNKNOWN_KEY", "error": "未知客户端密钥ID"})
            return False
        if kinfo.get("status") == "deprecated":
            self.send_json(401, {"ok": False, "code": "KEY_DEPRECATED", "error": "默认主公私钥已弃用，请自动切换备用公私钥"})
            return False
        if kinfo.get("status") != "active":
            self.send_json(403, {"ok": False, "code": "KEY_DISABLED", "error": "该密钥已停用"})
            return False
        try:
            sig = base64.b64decode(sig_b64)
        except Exception:
            self.send_json(403, {"ok": False, "code": "BAD_SIG", "error": "签名格式非法"})
            return False
        canonical = f"MCUPD-v1|{kid}|{ts}|{nonce}|GET|{raw_path}".encode("utf-8")
        if not rsa_verify_sha256(canonical, sig, kinfo["n_hex"], int(kinfo["e_int"])):
            self.send_json(403, {"ok": False, "code": "SIG_INVALID", "error": "客户端RSA数字签名校验失败"})
            return False
        with NONCE_LOCK:
            expired = [k for k, v in SEEN_NONCES.items() if now - v > 650]
            for k in expired:
                SEEN_NONCES.pop(k, None)
            nkey = f"{kid}:{nonce}"
            if nkey in SEEN_NONCES:
                self.send_json(403, {"ok": False, "code": "REPLAY", "error": "防重放拦截"})
                return False
            SEEN_NONCES[nkey] = now
        return True

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        p = parsed.path
        if p == "/updater/v1/health":
            self.send_json(200, {"ok": True, "node": "aliyun_ecs_backup", "version": "20261221"})
            return
        if not self.verify_client_request(p):
            return
        if p == "/updater/v1/manifest":
            mf = ROOT_DIR / "manifest.json"
            if not mf.exists():
                self.send_json(404, {"ok": False, "error": "镜像节点尚未同步清单"})
                return
            data = mf.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if p.startswith("/updater/v1/file/"):
            rel = urllib.parse.unquote(p[len("/updater/v1/file/"):]).lstrip("/")
            files_root = (ROOT_DIR / "files").resolve()
            cand = (files_root / rel).resolve()
            if not str(cand).startswith(str(files_root) + os.sep) or not cand.is_file():
                self.send_json(404, {"ok": False, "error": "文件不存在"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(cand.stat().st_size))
            self.end_headers()
            with open(cand, "rb") as f:
                shutil.copyfileobj(f, self.wfile)
            return
        self.send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        # Authenticated push endpoint from Home WebOps Center
        tok = self.headers.get("X-Mirror-Token", "")
        keys_data = load_keys()
        expected_tok = keys_data.get("mirror_push_token", "")
        if not expected_tok or not hmac.compare_digest(tok, expected_tok):
            self.send_json(403, {"ok": False, "error": "Forbidden"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if self.path == "/mirror/v1/keys":
            new_ckeys = json.loads(self.rfile.read(length).decode("utf-8"))
            keys_data["client_keys"] = new_ckeys["client_keys"]
            KEYS_PATH.write_text(json.dumps(keys_data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json(200, {"ok": True})
            return
        if self.path == "/mirror/v1/bundle":
            ROOT_DIR.mkdir(parents=True, exist_ok=True)
            fd, tmp_tar = tempfile.mkstemp(suffix=".tar.gz")
            try:
                rem = length
                with os.fdopen(fd, "wb") as out:
                    while rem > 0:
                        chunk = self.rfile.read(min(262144, rem))
                        if not chunk:
                            break
                        out.write(chunk)
                        rem -= len(chunk)
                stage = Path(tempfile.mkdtemp(prefix="mirror_stage_"))
                with tarfile.open(tmp_tar, "r:gz") as tf:
                    tf.extractall(str(stage))
                if (stage / "client_keys.json").exists():
                    ck = json.loads((stage / "client_keys.json").read_text(encoding="utf-8"))
                    keys_data["client_keys"] = ck
                    KEYS_PATH.write_text(json.dumps(keys_data, ensure_ascii=False, indent=2), encoding="utf-8")
                for sub in ("files", "manifest.json"):
                    src = stage / sub
                    dst = ROOT_DIR / sub
                    if src.exists():
                        if dst.is_dir():
                            shutil.rmtree(dst, ignore_errors=True)
                        elif dst.exists():
                            dst.unlink()
                        shutil.move(str(src), str(dst))
                shutil.rmtree(stage, ignore_errors=True)
            finally:
                if os.path.exists(tmp_tar):
                    os.unlink(tmp_tar)
            self.send_json(200, {"ok": True})
            return
        self.send_json(404, {"ok": False})

class ThreadedMirrorServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

if __name__ == "__main__":
    ROOT_DIR.mkdir(parents=True, exist_ok=True)
    srv = ThreadedMirrorServer(("0.0.0.0", BIND_PORT), MirrorHandler)
    sys.stderr.write(f"[MC-ECS-Updater-Mirror] Listening on 0.0.0.0:{BIND_PORT}\n")
    srv.serve_forever()
