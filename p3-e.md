# P3 路E：宿主合并 + checks + 双包（2026-12-26）

## 合并方式
- 备份先行：TieHuxer 工作树改前 5 文件存 `backup-p3-e/`
  （designer_page.cpp sha256 4c17f52d…、designer_page.h 9b9c773c…、
  drawn_editor.cpp 42d536ab…、drawn_editor.h 22f14997…、
  drawn_editor_tests.cpp 688c0eaa…）。
- 三方核对：backup-p3-c 实为 P1 快照（非 P2 基线），不用作基线；
  路C 开工已把工作树 P2 面同步进 host-src-p1，故以
  「工作树现态 vs host-src-p1 P3 态」逐 hunk 核：全部差异为 P3
  增量（textEdit/root/新 DrawCmd/面板），被删行均为 P2 旧文案
  （input 未接线、表 12 条等），无并行线内容；主色 #1763EB
  （Rgb(23,99,235) ×2）两边已一致、合并后保留。结论：整文件
  拷入即三方合并，无冲突需手工解。
- 只动 `src/designer/{drawn_editor.h/.cpp,designer_page.cpp/.h}` +
  `tests/drawn_editor_tests.cpp`，合并后与 host-src-p1 逐字节
  一致（cmp 5/5，构建后复核仍一致）；未改载荷 staged
  aster=dddf945、未装机、未推送。

## host checks（run-tests.sh 同命令、独立输出 /tmp/p3e-tests）
| 套件 | 本轮 | 基线 |
|---|---|---|
| plugin | 412 checks, 0 failures | 412 |
| drawn | 359 checks, 0 failures | 295（+64，路C 新增） |
| designer | 133 checks, 0 failures | 133 |
| designer_ui | 190 checks, 0 failures | 190 |

警告仅既有（designer_ui -Wparentheses、plugin 既有警告）；
drawn/designer 零警告。

## 双包（dist/，新目录 build-android-p3drawn{,-noribbon}）
口径同 p2-e：`REUSE_PAYLOAD=1` 复用 staged 载荷不改、
`HPK_LLVM_ROOT=/usr/lib/llvm-18`。环境：VM 替换后 llvm-18 缺失，
脚本回退 NDK llvm 因缺 clang-c/Index.h 失败，apt 补装
libclang-18-dev + clang-18（与并行线 apt 撞锁，排队等其释放）
后重建通过。
- debug `TieHuxer-p3drawn1226-debug-0e5836e8.apk` 33,493,926 B
  sha256 `b5e6f3cc55796b9eaa873222ccb87190de39f0f91eeea37ad7d195e3ff3e9582`
  md5 `0e5836e8b21fdb3fd025b5774a4d471f`；libtiehuxer.so 动态导出 2041。
  （P2 debug 33,448,870 B，+45,056 B。）
- noribbon `TieHuxer-p3drawn1226-noribbon-7951227d.apk` 30,086,054 B
  sha256 `416ac2b090ac011d7a12c9edc88501c8d18481eddad1f6ab36f9f6af01742342`
  md5 `7951227d99cb96396d46b00f03f502e9`；动态导出 1823。
  （P2 noribbon 30,045,094 B，+40,960 B。）
- 签名（apksigner verify --verbose，两包同）：Verifies，
  v2=true、v3=true、v1=false（同 p2-e 如实记）、signers=1。
  包名 com.inanib.aster、minSdk 26、targetSdk 36。

## 残差
- 双包构建期间未监测 drawn/designer 外文件的并行改动（本轮
  构建未撞 WIP 中间态、两包均 rc=0）；严格同尖对照以 5 文件
  cmp 一致为据，其余文件未逐一核。
- 未真机判定（判定备包等批准，契约口径）；编辑器预览 caret
  口径差、估宽几何等残差见 p3-c.md，未在本路处理。
