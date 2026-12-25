#!/usr/bin/env python3
"""Deterministically download and SHA-256 verify all 43 PC Client mods for Minecraft 26.3."""
import hashlib, json, pathlib, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
UA = {"User-Agent": "MCEdgeClientModFetcher/20261221"}
entries = json.loads((HERE / "client_mods_lock_20261221.json").read_text(encoding="utf-8"))
out_dir = HERE / "mods"
out_dir.mkdir(parents=True, exist_ok=True)
ok, skipped = 0, 0
for item in entries:
    dst = out_dir / item["filename"]
    if dst.exists() and hashlib.sha256(dst.read_bytes()).hexdigest() == item["sha256"]:
        ok += 1
        continue
    url = item.get("download_url", "")
    if not url:
        print(f"  [NOTE] {item['filename']} has no public Modrinth CDN URL; obtain from GitHub Release asset.")
        skipped += 1
        continue
    print(f"  Downloading {item['filename']} ...")
    data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    assert hashlib.sha256(data).hexdigest() == item["sha256"], f"SHA-256 mismatch: {item['filename']}"
    dst.write_bytes(data)
    ok += 1
print(f"[OK] Verified {ok}/{len(entries)} client mods in {out_dir} (release-only: {skipped})")
