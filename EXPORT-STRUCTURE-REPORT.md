# 导出绳包结构与截图不符修复（2026-12-28）

## 根因（手机实证）
1. **手机插件是旧版**：宿主 APK 各轮更新不带插件，手机上
   tiehuxer.ui-designer 仍是 0.2.0 时期导出器（内核.t 内嵌、
   无初始代码.t）。用户 03:18 导出产物即旧结构；「我的组件库」
   是 12-26 22:51 旧导出残留。
2. **库名误取画笔名**：插件入口 `取库名` 取 library.json 首个
   `"name"`。规范化排序后 brushes 排在顶层 name 前，用户工程
   首个 name =「毛笔」（其次水彩、我的组件库、根容器），
   导出目录遂误命名「毛笔」。新导出器同样会中招，须修代码。

## 修复
- `plugin-native/源代码/入口.t` `取库名` 改深度感知扫描：
  只认顶层（深度 1）`"name"` 键，嵌套 brushes/root 的 name
  跳过；空名/含 `/`/`.`/`..`/转义仍具名失败。备份
  `backup-export-structure/`。
- 插件升 0.3.0（versionCode 3），build.sh 重建
  tiehuxer.ui-designer.rmx sha256 `ab4ca03e…d99e`（191,683 B），
  含当前导出器核心（初始代码.t + 共享绘制内核）。
- 旧导出目录（我的组件库/毛笔）不自动删：用户文件，具名保留；
  重新导出后新结构落「我的组件库」+同级「绘制内核」，
  「毛笔」旧目录可由用户自行删。

## 主机验证
- 库名逻辑旧 FAIL（毛笔）/新 PASS（我的组件库）夹具实证。
- `tests/verify_rope_export.py` 34/34。

## 真机判定（拿锁 install 类，虚拟屏）
- 12/12 PASS：0.3.0 批准导入更新、启用、判定工程
  UIJudgeExport2（示例模板）注入 brushes 使首个 name=毛笔后
  导出，产物 `导出/绳包/我的组件库/{lib.json,绳包.json,
  README.md,组件元数据.json,源代码/{字形,组件,初始代码}.t}`
  + 同级 `绘制内核/{lib.json,绳包.json,README.md,源代码/内核.t}`，
  无「毛笔」目录，lib.json name=我的组件库。
- 新插件留装手机（交付本身）；宿主未换包，现装
  c4occ2 `2bc15323…f719` 台账三方核对 OK；判定工程已删、
  HandDrawTest 与用户工程 library.json sha 前后一致、
  night=no、adbd -1、锁 free。
- 脚本 `judge-bundle-export/vd-export-structure.py` +
  `run-export-structure-judge.sh`（首轮脚本入口接法错 1/2，
  修后复跑 12/12）。
- 未合 main、未推送。残差：用户工程旧「毛笔」目录待其
  重新导出后自行清理；库名改名入口仍靠创建字段/library.json
  name（设计器内改库名未做）。
