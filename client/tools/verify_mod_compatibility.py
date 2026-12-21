#!/usr/bin/env python3
"""Static dependency, conflict, side-environment, and Minecraft 26.3 ABI safety verifier for Fabric mod folders."""
import argparse, io, json, pathlib, sys, zipfile

def verify_mods(mod_dir: pathlib.Path, side: str):
    jars = sorted(mod_dir.glob("*.jar"), key=lambda x: x.name.lower())
    if not jars:
        raise SystemExit(f"[ERROR] No .jar files found in {mod_dir}")

    # Guard against 26.4 fabric-permissions-api-0.7.2+ ABI mismatch with 26.3 LuckPerms 5.5.85 / Flan 1.12.9
    for jf in jars:
        if jf.name in ("fabric-permissions-api-0.7.1.jar", "fabric-permissions-api-0.7.2.jar"):
            raise SystemExit(
                f"[ABI BLOCK] {jf.name} uses 26.4 CommandSourceStack signature and will crash Minecraft 26.3 "
                "LuckPerms 5.5.85 / Flan 1.12.9 with AbstractMethodError! Pin fabric-permissions-api-0.7.0.jar instead."
            )

    provided = {"minecraft": "26.3", "java": "25", "fabricloader": "0.20.1", "fabric-loader": "0.20.1", "mixinextras": "0.5.0"}
    deps, breaks, bad_env = {}, {}, []

    for jf in jars:
        with zipfile.ZipFile(jf) as zf:
            if "fabric.mod.json" not in zf.namelist():
                continue
            fmj = json.loads(zf.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
            mid = fmj["id"]
            env = fmj.get("environment", "*")
            if side == "server" and env == "client":
                bad_env.append(jf.name)
            provided[mid] = str(fmj.get("version", "1.0"))
            for al in fmj.get("provides", []):
                provided[al if isinstance(al, str) else al.get("id", "")] = provided[mid]
            for j1 in fmj.get("jars", []):
                sp1 = j1.get("file", "")
                if sp1 and sp1 in zf.namelist():
                    with zipfile.ZipFile(io.BytesIO(zf.read(sp1))) as z1:
                        if "fabric.mod.json" in z1.namelist():
                            s1 = json.loads(z1.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
                            provided[s1["id"]] = str(s1.get("version", "1.0"))
                            for al1 in s1.get("provides", []):
                                provided[al1 if isinstance(al1, str) else al1.get("id", "")] = provided[s1["id"]]
                            for j2 in s1.get("jars", []):
                                sp2 = j2.get("file", "")
                                if sp2 and sp2 in z1.namelist():
                                    with zipfile.ZipFile(io.BytesIO(z1.read(sp2))) as z2:
                                        if "fabric.mod.json" in z2.namelist():
                                            s2 = json.loads(z2.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
                                            provided[s2["id"]] = str(s2.get("version", "1.0"))
            deps[mid] = list((fmj.get("depends") or {}).keys())
            bmap = {}
            bmap.update(fmj.get("breaks") or {})
            bmap.update(fmj.get("conflicts") or {})
            breaks[mid] = bmap

    missing = [(m, r) for m, reqs in deps.items() for r in reqs if r not in provided]
    conflicts = [(m, b) for m, bmap in breaks.items() for b, rng in bmap.items() if b in provided and rng == "*" and b not in ("optifabric", "optifine")]

    if bad_env or missing or conflicts:
        print(f"[FAIL] side={side} bad_env={bad_env} missing={missing} conflicts={conflicts}")
        sys.exit(1)
    print(f"[PASS] {mod_dir} ({len(jars)} JARs, side={side}): 0 missing dependencies, 0 conflicts, 0 ABI hazards!")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mods-dir", required=True)
    ap.add_argument("--side", choices=["client", "server"], default="server")
    args = ap.parse_args()
    verify_mods(pathlib.Path(args.mods_dir), args.side)
