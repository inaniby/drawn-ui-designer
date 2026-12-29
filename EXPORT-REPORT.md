# 导出器报告

## §A .t 导出器核心（任务 A，2026-12-25）

纯 .t 实现，输入中立模型目录（`library.json` + `components/*.json`），
输出绳包目录，产物与 Python `tools/adapter_aster.py` 等价（规格未改）。
不用 Java/C/C++/Python 运行时；`tools/make_kernel_template.py` 仅作者期
把 Python `KERNEL` 模板转成 .t 分段长文本，运行时不依赖。

### 接口

- 核心：`exporter-t/源代码/*.t`（11 文件），入口
  `绘制导出器.导出(模型目录, 输出目录, 额外字形): 导出结果`
  （`导出结果` 含 成功/消息/日志/警告/组件数/字形数），供工具链插件调用。
- 主机 harness：`exporter-t/harness.t`，
  `exporter <模型目录> <输出目录> [--glyphs 额外字符]`，用法错 exit 2、
  导出失败 exit 1、警告走 stderr、日志走 stdout。
- 构建/跑：`aster build-t --linux-static exporter-t/源代码/*.t
  exporter-t/harness.t -o /tmp/exporter` 后 `qemu-aarch64 /tmp/exporter …`
  （aster 取 worktrees/drawn-p0-20261225/build/aster）。

### 文件清单（7013 行 / 294,726 B）

| 文件 | 行 | 职责 |
|---|---|---|
| 源代码/JSON.t | 1042 | 复制 t-native-plugin JSON.t，补取小数/缩进输出（Python indent=1）/保序/数字规范化/已规范标记；依赖同目录 数字面.t |
| 源代码/文本面.t | 254 | 字节子串/查找/替换/比较/排序/UTF-8 编解码/长文本字面量 |
| 源代码/数字面.t | 756 | 大整数精确十进制：fnum（%.4f 去尾零、整数补 .0）、round 半偶、repr 最短往返、解析小数、颜色解析 |
| 源代码/数学面.t | 140 | 纯 .t sin/cos（象限归约+泰勒）、开方/斜边，不走 libm |
| 源代码/哈希.t | 179 | 纯 .t SHA-256 |
| 源代码/内核模板.t | 1383 | 内核模板分段长文本（53 段，只替换包名） |
| 源代码/模型面.t | 666 | 模型访问/深拷贝/覆盖块/操作/上下文/几何 flatten+64 点重采样 |
| 源代码/展开面.t | 657 | expand_ops 递归烘焙 instance/icon、覆盖序、int/float 传播 |
| 源代码/生成面.t | 860 | 组件.t/字形.t 骨架生成、变体/状态 if、渐变/阴影字段赋值 |
| 源代码/元数据面.t | 474 | 组件元数据.json DOM（保序、预览场景） |
| 源代码/导出器.t | 366 | 编排：读模型/写 7 文件/sha256 头/手改备份/unchanged/清单哈希 |
| harness.t | 34 | 主机 CLI 入口 |
| tests/浮点探针.t + float_probe.py | 108 | 浮点边界探针与 Python 对照 |
| tests/run_equivalence.sh | 32 | 三模型逐文件等价 harness |
| tools/make_kernel_template.py | 62 | 作者期模板转换（非运行时） |

### 等价结果（qemu vs Python，逐文件）

三模型（minilib、plugin blank、plugin example）结果一致：
`源代码/内核.t`、`源代码/组件.t`、`组件元数据.json`、`README.md`、
`lib.json` 五文件逐字节一致；`源代码/字形.t` 具名差异（见下）；
`绳包.json` 仅字形条目 bytes/sha256 两行不同，其余逐字节一致。
合成模型（image 图层 + 9 停靠渐变 + spring + 双 hitAreas）同样
五文件逐字节一致。`bash exporter-t/tests/run_equivalence.sh` exit 0。
minilib qemu 全程约 1–2 s 墙钟（共享 CPU 节流下）。

### 具名差异

1. 字形点阵：手机端无 PIL/字体光栅，`字形.t` 只出骨架
   （1769–1770 B，查找恒 -1、取行恒 0），原生载体文字走集外方框
   占位；每次导出具名警告（含字形集字数）。骨架与主机同。
   连带 `绳包.json` 字形条目 bytes/hash 不同。
2. ellipse/无 anchors 形状：Python `KeyError` 崩溃；.t 具名报错
   exit 1（合成模型实测，Python 侧同模型确崩）。
3. 文本含 `]]`（token/嵌套文本）：Python assert 崩溃；.t 具名报错。
4. 非标量文本默认值（dict/list 作属性默认）：Python `str()` 是
   Python repr 形，.t 退化为紧凑 JSON；规范模型未出现。
5. 几何点表上限：flatten 缓冲 4096 点（贝塞尔 24 点/段约 170 锚点），
   Python 无上限；超限未做具名防护，登记待办。
6. 解析小数：17–18 位数字拆段缩放，极端长小数仍可能 1 ulp；
   模型内短数字与已规范 repr 不受影响。

### 静默忽略登记（等价期复制 Python 行为，均具名警告）

- image/未知 kind 图层跳过（合成模型实测，警告具名图层 id）。
- 渐变停靠 >8 照写定长 8 数组（合成模型 9 停靠实测，产物与
  Python 逐字节一致）。
- spring motion 按恒等贝塞尔 [0,0,1,1]（合成模型实测）。
- hitAreas 只用 [0]，[1:] 忽略（合成模型实测）。
- behaviors/escapeHatches/capabilities/budgets/focusOrder 仅元数据透传；
  非 appear 动画忽略（与 Python 同，未单独警告）。

### 行为实测

- 重跑同输出：7 文件全 `unchanged`，mtime 不变；逃生口用户文件不动。
- 手改 `组件.t` 后重跑：旧内容备份 `.handedit.bak` + 具名警告，
  生成物恢复与 Python 逐字节一致。
- 坏 schema / 缺组件文件：具名报错 exit 1。
- `--glyphs 额外字`：字形集计数 20→23。
- 浮点探针 107/117 精确：fnum/round/repr/渐变 round6 全部精确
  （含半偶平局 0.03125、负零、科学计数阈值、长 repr）；
  sin/cos 9 处、sqrt(2) 1 处差 1 ulp（不影响 fnum 4 位与
  round6 输出，探针 sinf/cosf 全精确）。SHA-256 与 hashlib 一致。
- 一致性套件 `python3 tests/run_checks.py`：129/129 通过，exit 0。

### 关键实现注记

- `Linux文本取字节` 疑似全长扫描：64 KB 逐字节 16.8 s 墙钟 vs
  `Linux字节缓冲取字节` 0.07 s；大文本字节访问全走后者
  （导出全程 57 s → 约 1 s）。
- fnum/round/repr 按 double 精确二进制值大整数舍入，不走 %g；
  快路径单次乘/除精确幂、半值边界回落精确路。
- JSON 数字已规范标记：repr 生成的数字序列化不再二次解析
  （17 位数字二次解析会漂移 1 ulp，实测定位）。
- int/float 传播逐项跟踪（预览 rect、阴影 dx/dy/blur），
  元数据数字形态与 Python 逐字节一致靠此。
- 未改载荷、未推送、未改 `adapter_aster.py`；真机判定未做
  （本任务为 qemu 等价档）。

## §B 插件转 .t 原生档 + 工具链导出接线（任务 B，2026-12-25）

同插件整体转原生档：一个 `.rmx`（engine=native + plugin.so +
现有声明面/模板原样），导出走 `project.toolchain`；宿主最小补面
一处（build_target 加 `library`）。未装机，备包待批准判定。

### 插件包（plugin-native/）

- 工程：`META-INF/program.json`（native/target android-arm64-v8a/
  page_size any/worker_process，version 0.2.0/2）、`源代码/入口.t`
  （菜单/custom 入口 `UI设计工程管理` + 工具链入口 `绳包导出工具链`）、
  `源代码/导出核心/`（生成目录：exporter-t 核心 11 文件同步 +
  `适配.t`）、`适配模板/`（核心/占位两版适配源）、`resources/`
  两档模板原样、`build.sh`、`probe/`（清单探针 + qemu 契约探针）。
- 声明迁移：project.manager（类型/创建字段 4/模板 2/
  designer_surface drawlib/模型）、菜单 3、openWithEditor、
  settings 3 原样；services 补 `tiehuxer.host.progress`（共 4）；
  新增 project.toolchain `drawlib-export`（类 绳包导出工具链）；
  类型与导出运行配置声明 build_target=library +
  toolchain=drawlib-export，导出配置改 action=build_only/
  kind=release，其余 run_configs 不变。
- 入口逻辑：validate/preview custom 与菜单三项走原生 menu_action
  按 qualified_id 分发（validate 直读 模型/library.json 基本检查，
  无 16KiB 截断；preview 说明；菜单 export 说明指向运行配置，
  5 秒 deadline 不跑导出）；工具链入口读本插件设置快照
  export_dir（工程内相对校验，绝对/含 .. 具名拒绝）与
  validate_on_export（开则基本检查阻断），库名取 library.json
  name（缺失/转义/含 / 具名失败），产物
  `<export_dir>/绳包/<库名>`，调适配
  `绳包导出器.导出(模型目录, 绳包输出目录, 是否校验)`，
  成功须落盘验目录+lib.json 才报 ok/output_path；核心警告/日志
  经诊断上报进构建页，进度 10/40/100。缺工具链由宿主具名拒绝
  （不回退 aster），导出失败具名，不假装成功。
- 整合点：核心接口 `绘制导出器.导出(模型目录, 输出目录, 额外字形)
  : 导出结果`，适配层（适配模板/核心适配.t）转定死前缀
  成功:/错误:；build.sh 发现 exporter-t/源代码/导出器.t 时同步
  核心+核心适配，否则占位适配具名失败。宿主内插件工程打包用
  源代码/ 快照（递归 .t），核心更新后须重跑 build.sh 同步再打包。
  整合中途核心未完成版曾 qemu 段错误（progress 40 后），核心
  定版后同探针全过——占位期分发链已先行验通（具名失败腿）。
- 产物：tiehuxer.ui-designer.rmx 85,469 B
  sha256 de76e8209dba8a5730e4e8f2ce792cf1425b2cab4e597518b1c8a55d89925d5d
  （11 文件：清单/plugin.so/README/模板 8）；plugin.so 308,568 B
  sha256 a70586b88e5fc631f219449c2dc00484ffd92773716c33611b3d8af5730520af，
  dynsym 恰契约三符号、零 DT_NEEDED、SONAME plugin.so。
  构建：aster（drawn-p0 worktree）build-t --so --soname plugin.so
  --native-plugin tiehuxer.ui-designer --rope 载荷 stdlib-t-linux
  源代码/入口.t + 源代码/导出核心/*.t。

### 宿主最小补面（TieHuxer，备份 backup-export-b/）

- plugin_manifest.cpp/.h：IsKnownBuildTarget 加 `library`，
  校验错误文案与注释同步（绳包/库产物，插件工具链导出，
  永不喂 aster）；不硬编码项目类型。
- app.cpp run_compile：非 aster 工具链分发移到 ParseBuildTarget
  之前（library/plugin_rmx 不是 aster CompileTarget），仍须
  已声明已知 build_target 否则具名拒绝不猜；aster 路不变
  （library+aster 仍具名拒绝）。custom 原生 menu_action 分发
  已有，未动。
- plugin_tests.cpp：library 词表 + 清单解析/分发解析/ToJson
  往返指纹 3 新 check。
- 附带：并行编辑器线 WIP 的 plugin_page.cpp 内层 lambda 漏捕
  tasks 致双包构建失败，补一处捕获（备份同上）；其余并行文件未动。
- 旧包 FAIL/新包 PASS：补面前清单探针 2 errors
  （type 与 run_config 的 library 均无效）rc=1；补面后
  parse_ok=1 errors=0 warnings=0、files=11 file_errors=0、
  tier=native extensions=6 services=4 settings=3、
  roundtrip 指纹稳定（a36480f4…）。

### 主机验证

- checks 对照基线（同命令四套件）：plugin 400→403/0（+3 新）、
  drawn 134/0、designer 133/0、designer_ui 190/0，无新增失败。
- qemu dlopen 契约探针（probe/run-probe.sh，示例模板建工程）：
  11/11 PASS——query id、validate 基本检查通过、preview 说明、
  菜单 export 说明、未知动作具名、toolchain_build ok=true
  output_path=导出/绳包/示例库（产物 7 文件落盘、字形警告具名
  进诊断、progress 回调到达）、export_dir 逃逸具名拒绝、
  未知工具具名拒绝。占位期同探针 toolchain 腿为具名失败
  （导出器核心未整合），其余全过。
- 双包（载荷 REUSE_PAYLOAD 复用 staged aster=dddf945，未改载荷；
  HPK_LLVM_ROOT=/usr/lib/llvm-18，本轮 apt 补装 llvm-18/
  libclang-18-dev 与 gcc-aarch64-linux-gnu）：
  debug TieHuxer-export1225-debug-1bb168ea.apk 33,366,950 B
  sha256 b8a2a2758da04e037c0f1bf653c298b32f8f54ef875dcab15be296a6bbd2ae8e；
  noribbon TieHuxer-export1225-noribbon-2a81695e.apk 29,967,270 B
  sha256 70751f3145dd6875fb8242463cc69914562cd844804446bac33aebdc0ad800a2。
  注：noribbon 构建中途 VM 重启一次，增量续建完成；期间并行线
  新增文件亦进包，双包非同一源码尖的严格对照。

### 真机判定计划（待批准，未装机）

拿锁虚拟屏：装 export1225 debug + 导入原生 .rmx（批准卡应为
完全信任文案）→ 启用 → 新建 UI设计工程示例档 → 设计组件面
打开 → 运行配置导出绳包（构建页进度/诊断、产物
导出/绳包/<库名> 7 文件、字形警告具名）→ validate/preview
custom 与菜单三项 → 改 export_dir/validate_on_export 设置
复导出验生效 → 停用插件后导出具名拒绝 → 清理恢复宿主与
工程/插件目录。亲测手感/动画不在本轮。

### 残差

- 字形点阵手机端方框占位（§A 具名差异 1），导出日志已明示。
- validate_on_export 为结构基本检查，组件级全量
  validate/completeness 未移植（与探针建议一致，后置）。
- openWithEditor 无分发消费（既有缺口，未动）；库名含 JSON
  转义时入口具名失败（不猜目录名）。
- 核心快照同步靠 build.sh 手动重跑；宿主内打包不自动拉
  exporter-t 最新版。

## §C 真机判定（2026-12-25，拿锁虚拟屏）

判定包最终为修复包 `TieHuxer-exportfix1225-debug-0994c2fc.apk`
33,371,046 B，sha256
`2e20573c05d20663cd2e67966a3f357963fb405724d657756e34db134d5c1211`
（载荷未改）；插件 `tiehuxer.ui-designer.rmx` 85,469 B sha256
`de76e820…25d5d`。帧 `judge-frames/export-device/`（25 张）；
脚本 `judge-bundle-export/`。多轮口径：原包
`export1225-debug-1bb168ea` 首轮 9/25，暴露两个产品 bug；
修复后多轮脚本侧偶发（类型/开关滚动定位、设置跨卸载持久化、
中文 adb 输入丢字）逐轮修脚本，最终轮 23/25 + 帧证/补判
2 项，判定面 7 组全过。

### 产品 bug 与修复（旧 FAIL / 新 PASS）

1. 原生档插件模板建工程回滚：legacy 转换 staging 的声明快照
   `package_dir` 指向 staging 根，模板源在
   `resources/legacy-files/` 下，`CopyTemplateFiles` 找不到
   文件、宿主删工程回滚。修 `pluginkit_host.cpp` 两处
   `RecordSnapshot`（安装转换 + migration）`package_dir`
   改指 `resources/legacy-files`；主机 plugin 套件新增
   staging 布局回归（根 FAIL / legacy-files PASS），
   412 checks 0 failures（全套未跑完，不称全过）。
2. 字符串插件设置 UI 只读：`plugin_page.cpp` 字符串分支原
   display-only。改为 TextField + `保存<key>` 按钮（两行
   布局），走 boolean/enum 同一 `apply()` 保存路径。
   改前备份 `backup-export-judge/`。注：修复编辑期间并行线
   正在构建 unifiedrmx 包，其包可能部分纳入修复。

### 逐项（最终轮 + 补判）

| # | 项 | 结果 | 证据 |
|---|---|---|---|
| 1 | 导入原生 .rmx 完全信任批准卡→启用 | PASS | 帧 exp_approve.jpg 明示批准即完全信任/原生档/11 文件；插件页可见、开关翻禁用 |
| 2 | UI设计工程示例三组件+设计面实际预览 | PASS | 工程落盘；云朵按钮实际渲染 blue=45301；labels cloud-button/badge/card |
| 3 | 导出绳包进度/诊断/7 文件/probe | PASS | 构建成功、完成 100%、字形警告具名「字形点阵未生成…方框占位」；7 文件含 lib.json；probe toolchain_build done ok=1 |
| 4 | export_dir 改值复导出+validate 开关 | PASS | 设置 UI 改 export2→export3 产物落新目录 lib.json 在；validate on→off 两腿日志具名（开：基本检查通过；关：跳过导出前校验）；设置下次启用生效，停用→启用后生效 |
| 5 | 引用安卓工程设计器发现+实际预览 | PASS | 调色板添加根容器/云朵按钮/徽标/卡片；画布实际渲染 blue=7578。构建运行样本帧未判（二选一取设计器） |
| 6 | 停用后导出具名拒绝+卸载删数据 | PASS | 帧 exp_disabled_sheet.jpg「当前工程类型未声明运行配置」、无导出配置（语义 dump 漏 sheet 文本，脚本项 FAIL 属脚本侧）；卸载早轮 toast「已卸载并删除数据」PASS，最终补判插件页已无此插件、Programs 目录不存在 |
| 7 | 清理恢复 | PASS | 见下 |

### 产物对照（手机 vs 主机 Python 适配器同模型）

五文件 SAME：`源代码/内核.t aa4128d6d94fbdfa`、
`源代码/组件.t db8edc99b62f715c`、
`组件元数据.json 412e505d9265bb3d`、`README.md a861938cdfd3b0d4`、
`lib.json 4d64964936e63ab1`。具名差异（不算 FAIL）：
`源代码/字形.t` phone ff862ae5de7e6de7 / host 3e4c7ab05d926cb5；
`绳包.json` phone e42e886fa7dd2e55 / host 0bfe06b74f877c87。

### 清理核实

判定工程 UIJudgeExport/UIJudgeRef 与
`Programs/tiehuxer.ui-designer` 删净；宿主恢复判定前实装包
`editorp3-debug-f60c4475`，装回后 base.apk sha256
`408e94673923650bb8a6fc64376f0c990864e038a6f3e864ae510f0bd27a3b0d`
与判定前一致（中途 VM 重启致一轮恢复未完成、pre-host 备份被
判定包覆盖，后以 dist 同 sha 包补恢复并核对）；night 前后
`Night mode: no`；主屏 topResumed 前后 AuraMainActivity
未抢（虚拟屏判定）；adbd tcp port 恢复 `-1`；锁 status free。
不合 main、不推送、载荷未改。

### 残差

- 字形点阵手机端方框占位（导出日志已具名），原生载体文字
  集外方框。
- 引用工程构建运行样本帧未判；亲测手感未判，不冒充。
- 插件设置跨卸载持久化（export_dir/validate 卸载后仍在），
  判定脚本已按实际产物目录/状态翻转判定；是否应随卸载删
  设置待产品定。
- 设置保存为「下次启用生效」，改后须停用→启用。
