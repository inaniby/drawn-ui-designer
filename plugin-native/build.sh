#!/bin/sh
# 桌面构建 UI库绘制设计器 .t 原生档插件包（tiehuxer.ui-designer.rmx）。
#   ASTER=/path/to/aster sh build.sh
#   ASTER_ROPE=/path/to/stdlib-t-linux sh build.sh
# ASTER 须支持 build-t --so --native-plugin；缺失具名失败，不回退。
# 导出器核心整合：../exporter-t/源代码/*.t 存在时同步进
# 源代码/导出核心/（删占位），宿主内插件工程打包同走 源代码/ 递归。
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ASTER=${ASTER:-$HOME/workspace/worktrees/drawn-p0-20261225/build/aster}
if [ ! -x "$ASTER" ]; then
  echo "plugin-native: 缺 aster 二进制：$ASTER（用 ASTER= 指定支持 build-t --so --native-plugin 的编译器）" >&2
  exit 1
fi
ROPE=${ASTER_ROPE:-$HOME/workspace/tiecode-huxerui/TieHuxer/build-android/payload/assets/compiler/stdlib-t-linux}
if [ ! -d "$ROPE" ]; then
  echo "plugin-native: Linux 基本库绳包不存在：$ROPE（用 ASTER_ROPE= 指定）" >&2
  exit 1
fi
CORE_SRC=$HERE/../exporter-t/源代码
# 源代码/导出核心/ 是生成目录：核心文件 + 适配.t 由本脚本同步，
# 宿主内插件工程打包直接用这份快照（源代码/ 递归）。
rm -f "$HERE/源代码/导出核心/"*.t
if [ -d "$CORE_SRC" ] && [ -f "$CORE_SRC/导出器.t" ]; then
  cp "$CORE_SRC"/*.t "$HERE/源代码/导出核心/"
  cp "$HERE/适配模板/核心适配.t" "$HERE/源代码/导出核心/适配.t"
  echo "plugin-native: 已整合导出器核心 $(ls "$CORE_SRC"/*.t | wc -l) 文件（exporter-t/源代码/ -> 源代码/导出核心/ + 核心适配）"
else
  cp "$HERE/适配模板/占位适配.t" "$HERE/源代码/导出核心/适配.t"
  echo "plugin-native: exporter-t 核心未就绪，用占位适配（导出具名失败，不假装成功）" >&2
fi
# 源文件清单：源代码/ 递归全部 .t（入口 + 导出核心）。
SOURCES=$(find "$HERE/源代码" -name '*.t' | sort)
echo "plugin-native: 源文件清单："
echo "$SOURCES"
rm -f "$HERE/plugin.so"
# shellcheck disable=SC2086
"$ASTER" build-t --so --soname plugin.so \
  --native-plugin tiehuxer.ui-designer \
  --rope "$ROPE" \
  $SOURCES -o "$HERE/plugin.so"
[ -s "$HERE/plugin.so" ] || { echo "plugin-native: aster 未产出 plugin.so" >&2; exit 1; }
rm -f "$HERE/tiehuxer.ui-designer.rmx"
(cd "$HERE" && zip -qr tiehuxer.ui-designer.rmx \
  META-INF/program.json plugin.so README.md resources)
ls -l "$HERE/tiehuxer.ui-designer.rmx" "$HERE/plugin.so"
sha256sum "$HERE/tiehuxer.ui-designer.rmx" "$HERE/plugin.so"
unzip -l "$HERE/tiehuxer.ui-designer.rmx"
