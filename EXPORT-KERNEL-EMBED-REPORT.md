# 内核并入源代码单包打包（2026-12-28）

用户选定：内核并入源代码一起打包（单 .tlb 分发，不再独立
依赖绳包）。

## 新结构
- 导出直写 `<工程>/源代码/{内核,组件,字形,初始代码}.t` +
  工程根元数据（lib.json/组件元数据.json/绳包.json/README），
  dependencies 为空，不再落 `绳包/绘制内核/`。
- 制作绳包单 .tlb 含内核+组件+字形+元数据，不含
  初始代码.t/.生成备份/模型；引用工程只导入一个包构建。
- 旧 `绳包/绘制内核/` 不自动删，导出日志具名提示可自行清理。

## 改动
- Python `tools/adapter_aster.py`：--project 即内嵌内核，
  README/layout 单包口径，旧目录 stderr 提示。
- .t `exporter-t/源代码/导出器.t`：导出到工程传内嵌=真，
  同口径 README/layout/旧目录日志；harness --project 同步。
- 插件入口校验改 `源代码/内核.t`、日志单包口径；插件升
  0.5.0（versionCode 5），rmx sha256 `7cc94aef…f4ac`
  （192,225 B），已装手机留装。备份 backup-export-kernel-embed/。

## 验证
- 等价 run_equivalence.sh rc=0（工程模式内核.t 等逐字节
  IDENTICAL、无导出目录/无绳包绘制内核）。
- verify_rope_export.py **40/40**：结构/旧目录保留+提示/
  无依赖/双载体编译/单 .tlb 含内核不含初始代码备份模型/
  只导入单包引用构建。
- 真机拿锁 install 类判定 **17/17**（排队等 HUI device145
  释放后跑）：0.5.0 批准导入启用、示例工程（brushes 首名
  毛笔+手写初始代码+预置旧绳包/绘制内核）导出结构逐项、
  无导出目录、旧内核目录保留且日志提示、lib.json
  dependencies=[]。
- 产物拉回主机核验 **5/5**：单 .tlb 7 文件（README/lib.json/
  源代码/{内核,字形,组件}.t/组件元数据.json/绳包.json），
  只导入单包引用构建 83,139 B。
- 清理：判定工程已删、HandDrawTest/UI绘制组件 模型 sha
  前后一致（b1b0cb82…/c9b1a5a4…）、night=no、锁 free；
  宿主未换包，现装 c4occ2 `2bc15323…f719` 台账与手机回读
  一致。未合 main、未推送。

残差：用户工程旧 `导出/` 与旧 `绳包/绘制内核/` 待重新
导出后自行清理；通用（非工程）导出模式仍共享内核绳包。
