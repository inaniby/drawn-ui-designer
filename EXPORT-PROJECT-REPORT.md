# 导出结构按用户纠正重做：工程即绳包工程（2026-12-28）

用户原话：「是让你导出后.t文件放在`项目根目录/源代码`目录，
不是新建一个`导出`目录再放绳包」。此前
`<工程>/导出/绳包/<库名>/...` 结构作废。

## 新结构
UI设计工程本身即绳包工程，导出直写工程根，不建 `导出/`：
- `<工程>/源代码/{组件,字形,初始代码}.t`（初始代码.t 测试
  入口，制作绳包打包排除）
- `<工程>/{lib.json,组件元数据.json,绳包.json,README.md}`
- `<工程>/绳包/绘制内核/{lib.json,绳包.json,README.md,源代码/内核.t}`
  （共享内核依赖绳包，版本锁定 1.0.0）
- 旧 `导出/` 目录不自动删（用户文件），导出日志具名提示可
  自行清理；用户工程模型不动。

## 覆盖保护
已有同名文件非上次生成物（.t 无生成头/头哈希与正文不符，
如用户手写/模板自带初始代码.t；元数据无生成标记）具名警告
并备份到 `<工程>/.生成备份/<相对路径>.handedit.bak` 再生成；
备份不在 `源代码/` 内，制作绳包不打包。内容相同 unchanged
不重写，备份不被生成物覆盖。

## 改动
- 导出器核心 .t `exporter-t/源代码/导出器.t`：新增
  `导出到工程` 工程模式（内核落 `绳包/绘制内核`、README/
  layout 工程口径、备份口径如上）；harness 加 `--project`。
- Python 参考适配器 `tools/adapter_aster.py` 同步 `--project`
  与备份口径，双导出逐字节等价保持。
- 插件入口改传工程根、删 `export_dir` 设置与校验、落盘核验
  改工程根逐项；适配模板接口改 `导出到工程`；插件升
  0.4.0（versionCode 4），rmx sha256 `3825fd40…47fe`
  （192,085 B），已装手机留装。
- 备份：`backup-export-project/`。

## 主机验证
- 等价 `exporter-t/tests/run_equivalence.sh` rc=0：五模型 +
  内嵌 + 工程模式（minilib）逐文件 IDENTICAL（字形/绳包.json
  字形条目具名差异同前），工程模式无导出目录。
- `tests/verify_rope_export.py` **42/42**：工程根结构、无
  导出目录、手写初始代码备份+警告、重导出 unchanged、
  双载体初始代码编译、MakeTieLibPackage .tlb 不含初始
  代码/备份/模型/说明、内核打包、调色板发现、引用构建。

## 真机判定（拿锁 install 类，虚拟屏）
- **15/15 PASS**：0.4.0 批准导入更新、启用、示例工程注入
  brushes（首个 name=毛笔）+ 预置手写初始代码后导出，
  结构逐项（根元数据+源代码三 .t+绳包/绘制内核四文件+
  .生成备份）、无 `导出/`、无「毛笔」目录、手写初始代码
  备份含标记、初始代码已生成、lib.json name=我的组件库。
- 产物树拉回主机核验 **6/6**：工程根 MakeTieLibPackage+
  Install（.tlb 6 文件，不含初始代码/备份/模型/导出）、
  绘制内核打包安装、引用工程构建 83,139 B。
- 脚本 `judge-bundle-export/vd-export-project.py` +
  `run-export-project-judge.sh` +
  `host-check-export-project.py`。
- 清理：判定工程 UIJudgeExport3 已删、HandDrawTest 与用户
  工程 library.json sha 前后一致（b1b0cb82…/c9b1a5a4…）、
  night=no、adbd -1、锁 free；宿主未换包，现装 c4occ2
  `2bc15323…f719` 台账三方核对 OK。未合 main、未推送。

## 残差
- 用户工程旧 `导出/`（含「我的组件库/绘制内核」旧产物）
  待其重新导出后自行清理，未自动删。
- 设计器内改库名入口仍未做（靠创建字段/library.json name）。
