#!/usr/bin/env python3
"""Compile McEdgeTwinRouter.java into velocity/plugins/mc-edge-router-20261221.jar using JDK 21/25 javac."""
import pathlib, shutil, subprocess, tempfile, zipfile

HERE = pathlib.Path(__file__).resolve().parent
VEL_JAR = HERE / "velocity.jar"
SRC = HERE / "router-src/src/main/java/me/mjiang/edgerouter/McEdgeTwinRouter.java"
META = HERE / "router-src/velocity-plugin.json"
OUT = HERE / "plugins/mc-edge-router-20261221.jar"

javac = shutil.which("javac") or "/usr/local/java25/bin/javac"
if not VEL_JAR.exists():
    raise SystemExit("Please download velocity.jar first via: python3 server/releases/fetch_server_mods.py")

with tempfile.TemporaryDirectory() as td:
    cls_dir = pathlib.Path(td) / "classes"
    cls_dir.mkdir()
    subprocess.run([javac, "--release", "21", "-encoding", "UTF-8", "-cp", str(VEL_JAR), "-d", str(cls_dir), str(SRC)], check=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(META, "velocity-plugin.json")
        for cf in cls_dir.rglob("*.class"):
            zf.write(cf, cf.relative_to(cls_dir).as_posix())
print(f"[OK] Built {OUT} ({OUT.stat().st_size} bytes)")
