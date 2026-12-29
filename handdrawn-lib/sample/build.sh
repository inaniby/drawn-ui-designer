#!/bin/bash
# 手绘样本双载体构建（主机 verify，不装机；真机判定由父级统一排）。
set -eu
WT=${ASTER_WT:-$HOME/workspace/worktrees/hui-merge152-20261229}
DC=$HOME/workspace/drawn-component
OUT=$DC/handdrawn-lib/sample/build
mkdir -p "$OUT"
mapfile -t LIB < <(find "$WT/stdlib-t" -name '*.t' | sort)
ROPE=("$DC/handdrawn-lib/rope/源代码/内核.t"
      "$DC/handdrawn-lib/rope/源代码/字形.t"
      "$DC/handdrawn-lib/rope/源代码/组件.t")
for carrier in activity native; do
  "$WT/build/aster" build-t-apk --carrier "$carrier" \
    --placeholder-externals --runtime-dir "$WT/src/runtime" \
    --package com.example.handdrawn_sample \
    "${LIB[@]}" "${ROPE[@]}" "$DC/handdrawn-lib/sample/main.t" \
    -o "$OUT/handdrawn-sample-$carrier.apk"
  sha=$(sha256sum "$OUT/handdrawn-sample-$carrier.apk" | cut -c1-8)
  mv "$OUT/handdrawn-sample-$carrier.apk" \
     "$OUT/handdrawn-sample-$carrier-$sha.apk"
  ls -la "$OUT/handdrawn-sample-$carrier-$sha.apk"
  sha256sum "$OUT/handdrawn-sample-$carrier-$sha.apk"
done
echo BUILD_DONE
