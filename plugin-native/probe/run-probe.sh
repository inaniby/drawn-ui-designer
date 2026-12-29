#!/bin/sh
# qemu dlopen 契约探针：示例模板建工程 -> 驱动 plugin.so。
# 需 aarch64-linux-gnu-gcc + qemu-aarch64（/usr/bin，勿用 cross stub）。
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
PLUGIN=$(cd "$HERE/.." && pwd)
TMP=$(mktemp -d /tmp/ui-designer-probe.XXXXXX)
trap 'rm -rf "$TMP"' EXIT
PROJ=$TMP/示例工程
mkdir -p "$PROJ/模型/components" "$PROJ/build/toolchain-drawlib-export"
for f in library.json; do
  sed -e 's/{{library_name}}/示例库/g' -e 's/{{library_id}}/examplelib/g' \
    "$PLUGIN/resources/templates/example/$f" > "$PROJ/模型/$f"
done
for src in "$PLUGIN/resources/templates/example/components/"*.json; do
  sed -e 's/{{library_name}}/示例库/g' -e 's/{{library_id}}/examplelib/g' \
    "$src" > "$PROJ/模型/components/$(basename "$src")"
done
aarch64-linux-gnu-gcc -O1 -o "$TMP/host" "$HERE/host.c" -ldl
SYSROOT=$(aarch64-linux-gnu-gcc -print-sysroot)
[ -e "$SYSROOT/lib/ld-linux-aarch64.so.1" ] || SYSROOT=/usr/aarch64-linux-gnu
qemu-aarch64 -L "$SYSROOT" "$TMP/host" "$PLUGIN/plugin.so" "$PROJ" \
  > "$TMP/probe.log" || { cat "$TMP/probe.log"; echo "probe: host 失败" >&2; exit 1; }
cat "$TMP/probe.log"
if grep -q "TOOLCHAIN_RESULT exported" "$TMP/probe.log"; then
  # 整合核心：产物绳包 + lib.json 须落盘。
  find "$PROJ/导出" -name lib.json | grep -q . || {
    echo "probe: 工具链报告成功但 导出/ 下无 lib.json" >&2; exit 1; }
  echo "probe: 导出产物落盘："
  find "$PROJ/导出" -type f | sort
else
  echo "probe: 占位核心具名失败（exporter-t 未整合），分发链已验"
fi
