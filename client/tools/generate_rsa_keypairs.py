#!/usr/bin/env python3
"""Generate Primary + Backup + Publisher RSA-2048 keypairs for WebOps, Friend Client Updater, and Aliyun ECS Mirror."""
import argparse, datetime, json, os, pathlib, secrets, subprocess, tempfile

def gen_rsa2048():
    with tempfile.TemporaryDirectory() as td:
        priv = pathlib.Path(td) / "priv.pem"
        pub = pathlib.Path(td) / "pub.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(priv)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(priv), "-pubout", "-out", str(pub)], check=True, capture_output=True)
        return priv.read_text(encoding="utf-8"), pub.read_text(encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="./_generated_keys", help="Output directory for generated key JSON files")
    ap.add_argument("--tag", default=datetime.date.today().strftime("%Y%m%d"), help="Date tag suffix for key IDs")
    args = ap.parse_args()

    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pub_priv, pub_pub = gen_rsa2048()
    pri_priv, pri_pub = gen_rsa2048()
    bak_priv, bak_pub = gen_rsa2048()
    sync_tok = secrets.token_hex(32)

    pid = f"primary_{args.tag}"
    bid = f"backup_{args.tag}"
    pubid = f"publisher_{args.tag}"

    server_json = {
        "publisher_key_id": pubid,
        "publisher_private_pem": pub_priv,
        "publisher_public_pem": pub_pub,
        "mirror_sync_token": sync_tok,
        "client_keys": {
            pid: {"label": "默认主公私钥 (Primary)", "role": "primary", "status": "active", "public_pem": pri_pub},
            bid: {"label": "应急接管备用公私钥 (Backup)", "role": "backup", "status": "active", "public_pem": bak_pub},
        },
    }
    mirror_json = {
        "mirror_sync_token": sync_tok,
        "client_keys": {
            pid: {"status": "active", "public_pem": pri_pub},
            bid: {"status": "active", "public_pem": bak_pub},
        },
    }
    client_json = {
        "build_version": args.tag,
        "channels": [
            {"name": "通道1：家庭主机·樱花穿透 (IPv4首选)", "url": "https://frp-node2.example.com:34616", "insecure_ip_tls": True},
            {"name": "通道2：家庭主机·原生公网IPv6直连", "url": "http://mc.example.com:18480"},
            {"name": "通道3：阿里云ECS三网BGP备用镜像通道", "url": "http://203.0.113.10:18480"},
        ],
        "publisher_public_pem": pub_pub,
        "keys": [
            {"key_id": pid, "role": "primary", "private_pem": pri_priv},
            {"key_id": bid, "role": "backup", "private_pem": bak_priv},
        ],
    }

    (out / "updater_keys_server.json").write_text(json.dumps(server_json, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "mirror_keys.json").write_text(json.dumps(mirror_json, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "client_auth_keys.json").write_text(json.dumps(client_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Generated RSA-2048 Primary ({pid}), Backup ({bid}), and Publisher ({pubid}) keyfiles in {out}")

if __name__ == "__main__":
    main()
