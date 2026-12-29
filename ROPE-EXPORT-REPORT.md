# 导出绳包 × 制作绳包（主机侧，2026-12-26）

用户要求：导出产物按制作绳包工程结构落盘，生成 .t 进源代码目录；
初始代码.t 只作测试入口、打包排除；制作绳包产出可被引用工程正常导入。
未拿真机锁、未装机、未合 main、未推送。备份 `backup-rope-export/`。

## 原版结构核实（本地实证）

- 原版工程模板：`.gitignore` + `源代码/初始代码.t` + 空 `绳包/`
  （`tiecode-huxerui/research/TIE-LIB-TLB.md` §2，五模板同形）。
- 原版 .tlb：ZIP，根 `lib.json` + `源代码/*.t`（+`依赖库/`、
  `extra_java/`、`extra_xml/`），无组件元数据（同上 §1，三样本）。
- TieHuxer 现状：`MakeTieLibPackage`（tie_lib.cpp）打包
  源代码/依赖库/extra_java/extra_xml 全部文件 + 生成根 lib.json，
  **初始代码.t 未排除（与原版不符，本轮修）**；根
  组件元数据.json/绳包.json/README 不打包（绘制绳包经 .tlb 导入后
  调色板发现不到，本轮修）。引用构建 `IsTieLibSourceExcluded`
  未排除绳包内初始代码.t（直拷导出目录进 绳包/ 会编进应用，本轮修）。
- 导出器现状：已落 `<导出>/绳包/<库名>/源代码/{内核,字形,组件}.t`
  + 根 lib.json/组件元数据.json/绳包.json/README（7 文件），
  缺初始代码.t 测试入口（本轮补）。

## 改动

1. 双导出器生成 `源代码/初始代码.t`（测试入口）：根容器 +
   逐组件按设计尺寸实例展示，首个带 clicked 事件组件点按计数
   回写其文字/标题/标签属性。Python `tools/adapter_aster.py`
   `gen_initial` 与纯 .t `exporter-t/源代码/导出器.t`
   `生成初始代码` 逐字节一致；README/绳包.json（testEntry 字段+
   清单条目）同步；字形集补「点按次」。
2. 插件：`plugin-native/源代码/入口.t` 导出后校验
   源代码/初始代码.t 落盘、日志具名新结构；build.sh 同步导出核心
   进 `源代码/导出核心/` 并构建 .rmx（sha256 a3e44800…，主机）。
   HandDrawTest 导出路径不变：`<工程>/导出/绳包/<库名>/`，
   新结构在其内：`源代码/{内核,字形,组件,初始代码}.t` +
   根 `lib.json/组件元数据.json/绳包.json/README.md`（8 文件）。
3. 宿主打包（TieHuxer `src/core/tie_lib.cpp/.h`）：
   `MakeTieLibPackage` 排除 `源代码/初始代码.t`（仅剩初始代码的
   工程具名拒绝），根 组件元数据.json/绳包.json/README.md 存在
   则入包（符号链接拒绝）；`IsTieLibSourceExcluded` 恒排除
   `绳包/<名>/源代码/初始代码.t`。
4. 单测：`tests/tie_lib_tests.cpp` 加断言（旧 tie_lib.cpp 跑新
   单测 110 检查 5 FAIL → 新代码 110/110 PASS，旧 FAIL/新 PASS
   固化）；`plugin/verify_chain.py` 文件清单补初始代码.t。

## 主机验证计数

- 等价 harness（5 模型）：6 文件逐字节一致 30/30（含初始代码.t），
  字形.t/绳包.json 字形条目具名差异不变。
- `tests/verify_rope_export.py` 24/24：minilib+brush-sample 结构
  8 文件、初始代码展示全部组件（12/1）+点按计数、载荷树
  （merge-argorder-main-20261224，59bf96a）build-t-apk 编译
  minilib 双载体（activity 176,710 B / native 203,828 B）、
  brush activity（127,708 B）；MakeTieLibPackage 产 .tlb 7 条目
  不含初始代码.t、含根元数据；InstallPackage 安装目录无初始代码；
  引用工程调色板发现模拟（app.cpp 口径：enabled ref +
  组件元数据.json）注册表 13/2 组件；引用工程构建通过。
- 一致性套件 `tests/run_checks.py` 280/280（基线不回归）。
- tie_lib 主机单测 110/110。

## 残差（待真机判定，未判定）

- 导出目录结构真机所见（HandDrawTest 导出后文件树）。
- 初始代码.t 测试页真机可运行（组件展示/点按计数回写，双载体）。
- 绳包管理制作绳包真机打包清单不含初始代码.t、.tlb 导入引用
  工程后调色板发现组件。
- 插件 .rmx（a3e44800…）未装机判定；宿主 tie_lib 改动未进包判定。
