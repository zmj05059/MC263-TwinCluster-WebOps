#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI tool to set or reset MC Edge WebOps administrator password."""
import getpass
import hashlib
import json
import os
import secrets
import sys

CFG = os.environ.get("MC_WEBOPS_CONFIG", "/etc/mc-webops/config.json")


def main():
    if not os.path.exists(CFG):
        print(f"错误: 配置文件不存在 {CFG}", file=sys.stderr)
        sys.exit(1)
    if len(sys.argv) >= 2:
        pw = sys.argv[1]
    else:
        pw = getpass.getpass("请输入新的 WebOps 管理员密码 (至少 8 位): ")
        pw2 = getpass.getpass("请再次确认密码: ")
        if pw != pw2:
            print("两次输入的密码不一致！", file=sys.stderr)
            sys.exit(1)
    if len(pw) < 8:
        print("密码长度至少为 8 位！", file=sys.stderr)
        sys.exit(1)

    with open(CFG, "r", encoding="utf-8") as f:
        data = json.load(f)
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    data["password_salt"] = salt
    data["password_hash"] = dk
    data["session_secret"] = secrets.token_hex(32)
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if os.name == "posix":
        os.chmod(CFG, 0o600)
    print("WebOps 管理员密码已更新，正在重启 mc-webops.service 使新密码生效...")
    if os.name == "posix":
        os.system("systemctl restart mc-webops.service 2>/dev/null || true")


if __name__ == "__main__":
    main()
