#!/usr/bin/env python3
"""水墨样本 app 双载体构建 + verify-apk（主机侧，不碰真机）。

载荷树默认 ~/workspace/worktrees/hui-merge152-20261229
（aster main 123c03a），ASTER 环境变量可覆盖二进制，
ASTER_WT 可覆盖载荷树（stdlib-t + src/runtime 同树）。
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
WT = os.environ.get(
    "ASTER_WT",
    os.path.expanduser("~/workspace/worktrees/hui-merge152-20261229"))
ASTER = os.environ.get("ASTER", os.path.join(WT, "build", "aster"))


def run(cmd):
    print("+", " ".join(cmd[:6]), "...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:], file=sys.stderr)
    return r


def main():
    lib = sorted(os.path.join(dp, n)
                 for dp, _, ns in os.walk(os.path.join(WT, "stdlib-t"))
                 for n in ns if n.endswith(".t"))
    rope_src = os.path.join(ROOT, "rope", "水墨UI库", "源代码")
    rope = [os.path.join(rope_src, n)
            for n in ("内核.t", "字形.t", "组件.t")]
    entry = os.path.join(ROOT, "sample-app", "main.t")
    out_dir = os.path.join(ROOT, "sample-app", "build")
    os.makedirs(out_dir, exist_ok=True)
    ok = True
    for carrier in ("activity", "native"):
        apk = os.path.join(out_dir, f"ink-sample-{carrier}.apk")
        r = run([ASTER, "build-t-apk", "--carrier", carrier,
                 "--placeholder-externals", "--runtime-dir",
                 os.path.join(WT, "src", "runtime"),
                 "--package", "com.example.ink_sample",
                 *lib, *rope, entry, "-o", apk])
        built = r.returncode == 0 and os.path.isfile(apk) \
            and os.path.getsize(apk) > 0
        print(f"{'PASS' if built else 'FAIL'}  build {carrier}")
        if not built:
            ok = False
            continue
        digest = hashlib.sha256(open(apk, "rb").read()).hexdigest()
        v = run([ASTER, "verify-apk", "--expect-sha256", digest, apk])
        verified = v.returncode == 0
        print(f"{'PASS' if verified else 'FAIL'}  verify-apk {carrier} "
              f"{os.path.getsize(apk)} B sha256={digest[:16]}…")
        if v.stdout.strip():
            print("  ", v.stdout.strip().splitlines()[-1])
        ok = ok and verified
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
