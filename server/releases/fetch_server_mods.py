#!/usr/bin/env python3
"""Deterministically download and SHA-256 verify all Industrial (59) & Crossplay (37) mods + Velocity/Geyser/Floodgate."""
import hashlib, json, pathlib, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
UA = {"User-Agent": "MCEdgeModFetcher/20261221"}

def fetch_lock(lock_file: pathlib.Path, out_dir: pathlib.Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = json.loads(lock_file.read_text(encoding="utf-8"))
    ok, skipped = 0, 0
    for item in entries:
        dst = out_dir / item["filename"]
        if dst.exists() and hashlib.sha256(dst.read_bytes()).hexdigest() == item["sha256"]:
            ok += 1
            continue
        url = item.get("download_url", "")
        if not url:
            print(f"  [NOTE] {item['filename']} has no public Modrinth CDN URL (custom/bundled build); obtain from GitHub Release asset.")
            skipped += 1
            continue
        print(f"  Downloading {item['filename']} ...")
        data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != item["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch for {item['filename']}: expected {item['sha256']}, got {actual}")
        dst.write_bytes(data)
        ok += 1
    print(f"[OK] {out_dir}: {ok}/{len(entries)} verified (manual/release-only: {skipped})")

if __name__ == "__main__":
    fetch_lock(HERE / "industrial_mods_lock_20261221.json", HERE / "fabric_26.3/mods")
    fetch_lock(HERE / "crossplay_mods_lock_20261221.json", HERE / "crossplay_26.3/mods")
