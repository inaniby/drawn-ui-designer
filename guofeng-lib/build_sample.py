#!/usr/bin/env python3
"""国风样本 app 双载体构建 + verify-apk（主机侧，不碰真机）。

用法：python3 build_sample.py [--aster PATH]
载荷树默认 ~/workspace/worktrees/merge-argorder-main-20261224
（同 tests/verify_rope_export.py 口径），ASTER 环境变量可覆盖。
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
WT = os.path.expanduser(
    "~/workspace/worktrees/merge-argorder-main-20261224")
ASTER = os.environ.get("ASTER", os.path.join(WT, "build", "aster"))


def run(cmd):
    print("+", " ".join(cmd[:6]), "...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:], file=sys.stderr)
    return r


def main():
    if "--aster" in sys.argv:
        aster = sys.argv[sys.argv.index("--aster") + 1]
    else:
        aster = ASTER
    lib = sorted(os.path.join(dp, n)
                 for dp, _, ns in os.walk(os.path.join(WT, "stdlib-t"))
                 for n in ns if n.endswith(".t"))
    rope_src = os.path.join(ROOT, "rope", "国风UI库", "源代码")
    rope = [os.path.join(rope_src, n)
            for n in ("内核.t", "字形.t", "组件.t")]
    entry = os.path.join(ROOT, "sample-app", "main.t")
    out_dir = os.path.join(ROOT, "sample-app", "build")
    os.makedirs(out_dir, exist_ok=True)
    ok = True
    for carrier in ("activity", "native"):
        apk = os.path.join(out_dir, f"guofeng-sample-{carrier}.apk")
        r = run([aster, "build-t-apk", "--carrier", carrier,
                 "--placeholder-externals", "--runtime-dir",
                 os.path.join(WT, "src", "runtime"),
                 "--package", "com.example.guofeng_sample",
                 *lib, *rope, entry, "-o", apk])
        built = r.returncode == 0 and os.path.isfile(apk) \
            and os.path.getsize(apk) > 0
        print(f"{'PASS' if built else 'FAIL'}  build {carrier}")
        if not built:
            ok = False
            continue
        digest = hashlib.sha256(open(apk, "rb").read()).hexdigest()
        v = run([aster, "verify-apk", "--expect-sha256", digest, apk])
        verified = v.returncode == 0
        print(f"{'PASS' if verified else 'FAIL'}  verify-apk {carrier} "
              f"{os.path.getsize(apk)} B sha256={digest[:16]}…")
        if v.stdout.strip():
            print("  ", v.stdout.strip().splitlines()[-1])
        ok = ok and verified
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
