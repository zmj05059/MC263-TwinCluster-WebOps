#!/usr/bin/env python3
"""Generate Minecraft servers.dat binary NBT with ordered multi-channel penetration endpoints."""
import argparse, pathlib, struct

DEFAULT_SERVERS = [
    ("★首选1 樱花高速多线 [双子服/主线]", "frp-node1.example.com:24738"),
    ("★次选2 阿里云三网BGP [双子服/含语音]", "203.0.113.10"),
    ("★备选3 樱花高速多线 [双子服/异地备线]", "frp-node2.example.com:13261"),
    ("备选4 家庭公网IPv6直连 [满速/含语音]", "mc.example.com"),
    ("备选5 Tailscale内网专线 [远程运维灾备]", "100.64.0.10"),
]

def nbt_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack(">H", len(b)) + b

def build_servers_nbt(entries: list[tuple[str, str]]) -> bytes:
    items = bytearray()
    for name, ip in entries:
        items.extend(b"\x01" + nbt_str("acceptTextures") + struct.pack(">b", 1))
        items.extend(b"\x01" + nbt_str("hidden") + struct.pack(">b", 0))
        items.extend(b"\x08" + nbt_str("ip") + nbt_str(ip))
        items.extend(b"\x08" + nbt_str("name") + nbt_str(name))
        items.append(0x00)
    return b"\x0a" + nbt_str("") + b"\x09" + nbt_str("servers") + b"\x0a" + struct.pack(">i", len(entries)) + bytes(items) + b"\x00"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="servers.dat", help="Output servers.dat path")
    args = ap.parse_args()
    out_p = pathlib.Path(args.out)
    out_p.write_bytes(build_servers_nbt(DEFAULT_SERVERS))
    print(f"[OK] Wrote {len(DEFAULT_SERVERS)} server entries to {out_p} ({out_p.stat().st_size} bytes)")
