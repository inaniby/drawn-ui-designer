# P2 路E：TieHuxer 宿主 checks + 双包构建（2026-12-26）

口径：EXPORT-REPORT §B——载荷 `REUSE_PAYLOAD=1` 复用 staged
aster=dddf945 不改、`HPK_LLVM_ROOT=/usr/lib/llvm-18`；新构建目录
`build-android-p2drawn` / `build-android-p2drawn-noribbon`，未覆盖
并行构建/包；未装机、未改载荷、未推送。环境补装（VM 替换后缺失）：
apt `libclang-18-dev` + `clang-18`（首轮 hpk 报
`HPK_LLVM_ROOT must point to an LLVM installation with clang and
libclang`，补装后增量续建通过）。

## host checks 四套件（run-tests.sh 同命令、独立输出目录）

| 套件 | 本轮 | 基线 |
|---|---|---|
| plugin | 412 checks, 0 failures | 412 |
| drawn | 295 checks, 0 failures | 295 |
| designer | 133 checks, 0 failures | 133 |
| designer_ui | 190 checks, 0 failures | 190 |

全对基线、无新增失败（仅既有 -Wmissing-field-initializers /
-Wparentheses 警告）。

## 双包（dist/）

- debug `TieHuxer-p2drawn1226-debug-b6bdacfd.apk` 33,448,870 B
  sha256 `3a1ef6a12237ab8e29957a68cb55d7def2e602153f79b4c9104b1e2b5222aa06`
  md5 `b6bdacfdab9ba528c59666888c9b05dc`；libtiehuxer.so 动态导出 2041。
- noribbon `TieHuxer-p2drawn1226-noribbon-9c500b02.apk` 30,045,094 B
  sha256 `b24e860b691c92b5a4e69c053cdbb52c402b24772e8803e85ca7e234227fd01e`
  md5 `9c500b02c9aea7ec39e7eba1743f474a`；动态导出 1823。
- 签名校验（apksigner verify --verbose，两包同）：Verifies，
  v2=true、v3=true、v1=false（脚本传 --v1-signing-enabled true，
  校验结果 v1 为 false，如实记）、signers=1。包名
  com.inanib.aster、minSdk 26、targetSdk 36。

## 并行线 WIP 插曲（具名，未擅改）

noribbon 首轮失败非本线：并行线正改 `src/core/project_store.h/.cpp`
（SaveProjectProperties 新增 `bool android_properties` 参数）与
`src/app.cpp` 调用点，构建撞上中间态
`app.cpp:7943 too few arguments, expected 4, have 3`；未改任何并行
文件，等其调用点补齐（android_props）后增量重跑 rc=0。
由此双包非同一源码尖：debug 建于该并行改动前、noribbon 建于其后
（noribbon 含并行 project_store/app 改动），严格对照须同尖重建。
本线 drawn_editor/designer_page 未在本轮改动。
