#!/bin/bash
# 等价 harness：五模型 .t 导出器(qemu) vs Python adapter_aster.py
# （minilib 1.3 十二组件 + example 1.1 模板 + blank 旧 1.1 +
# synth 1.3 合成 backdrop/behaviors/grid/scroll/overlay/绑定/
# stateMachine/textEdit/legacy input/矩形命中区/root inset 例 +
# brush 画笔样本毛笔/图案笔盖印）逐文件 diff。另 minilib 工程
# 模式（--project，工程根即绳包根、内核并入源代码）同口径 diff。
# 默认共享内核模式：
# 库 5 文件 + 同级 绘制内核 绳包 3 文件须逐字节一致；字形.t 仅
# 点阵数据骨架差异与库 绳包.json 字形条目为具名差异。另 minilib
# 内嵌回退模式 6 文件逐字节一致。ASTER/EQ_WORK 可覆盖。
set -u
cd "$(dirname "$0")/../.."
ASTER="${ASTER:-$HOME/workspace/worktrees/drawn-p0-20261225/build/aster}"
WORK="${EQ_WORK:-/tmp}"
"$ASTER" build-t --linux-static exporter-t/源代码/*.t exporter-t/harness.t \
    -o "$WORK/exporter-t-bin" || exit 1
fail=0
for spec in "minilib minilib" "blank plugin/chain-out/blank/模型" \
            "example plugin/chain-out/example/模型" \
            "synth exporter-t/tests/synth-model" \
            "brush brush-sample"; do
    set -- $spec
    rm -rf "$WORK/eq-py-$1" "$WORK/eq-t-$1"
    mkdir -p "$WORK/eq-py-$1" "$WORK/eq-t-$1"
    python3 tools/adapter_aster.py "$2" "$WORK/eq-py-$1/lib" >/dev/null || fail=1
    qemu-aarch64 "$WORK/exporter-t-bin" "$2" "$WORK/eq-t-$1/lib" >/dev/null || fail=1
    for f in lib/源代码/组件.t lib/源代码/初始代码.t lib/组件元数据.json \
             lib/README.md lib/lib.json \
             绘制内核/源代码/内核.t 绘制内核/README.md 绘制内核/lib.json \
             绘制内核/绳包.json; do
        if cmp -s "$WORK/eq-py-$1/$f" "$WORK/eq-t-$1/$f"; then
            echo "$1 $f IDENTICAL"
        else
            echo "$1 $f DIFF"; fail=1
        fi
    done
    echo "$1 lib/源代码/字形.t NAMED-DIFF (skeleton, no PIL glyphs)"
    if diff "$WORK/eq-py-$1/lib/绳包.json" "$WORK/eq-t-$1/lib/绳包.json" | \
       grep -v 'bytes\|sha256\|^[0-9]\|^---$' | grep -q .; then
        echo "$1 lib/绳包.json DIFF beyond glyph entry"; fail=1
    else
        echo "$1 lib/绳包.json NAMED-DIFF (glyph entry only)"
    fi
done
# 内嵌回退模式（minilib）：内核回库内，6 文件逐字节一致。
rm -rf "$WORK/eq-py-embed" "$WORK/eq-t-embed"
python3 tools/adapter_aster.py minilib "$WORK/eq-py-embed" --embed-kernel >/dev/null || fail=1
qemu-aarch64 "$WORK/exporter-t-bin" minilib "$WORK/eq-t-embed" --embed-kernel >/dev/null || fail=1
for f in 源代码/内核.t 源代码/组件.t 源代码/初始代码.t 组件元数据.json README.md lib.json; do
    if cmp -s "$WORK/eq-py-embed/$f" "$WORK/eq-t-embed/$f"; then
        echo "embed $f IDENTICAL"
    else
        echo "embed $f DIFF"; fail=1
    fi
done
# 工程模式（minilib）：生成物直写工程根，内核并入源代码。
rm -rf "$WORK/eq-py-project" "$WORK/eq-t-project"
mkdir -p "$WORK/eq-py-project" "$WORK/eq-t-project"
python3 tools/adapter_aster.py minilib "$WORK/eq-py-project" --project >/dev/null || fail=1
qemu-aarch64 "$WORK/exporter-t-bin" minilib "$WORK/eq-t-project" --project >/dev/null || fail=1
for f in 源代码/内核.t 源代码/组件.t 源代码/初始代码.t 组件元数据.json README.md lib.json; do
    if cmp -s "$WORK/eq-py-project/$f" "$WORK/eq-t-project/$f"; then
        echo "project $f IDENTICAL"
    else
        echo "project $f DIFF"; fail=1
    fi
done
if [ -e "$WORK/eq-py-project/导出" ] || [ -e "$WORK/eq-t-project/导出" ] || \
   [ -e "$WORK/eq-py-project/绳包/绘制内核" ] || [ -e "$WORK/eq-t-project/绳包/绘制内核" ]; then
    echo "project 导出/旧内核依赖目录不应存在 DIFF"; fail=1
else
    echo "project 无导出目录/无绳包绘制内核 IDENTICAL"
fi
if diff "$WORK/eq-py-project/绳包.json" "$WORK/eq-t-project/绳包.json" | \
   grep -v 'bytes\|sha256\|^[0-9]\|^---$' | grep -q .; then
    echo "project 绳包.json DIFF beyond glyph entry"; fail=1
else
    echo "project 绳包.json NAMED-DIFF (glyph entry only)"
fi
exit $fail
