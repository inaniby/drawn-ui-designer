# UI设计工程插件报告

用户 2026-12-25 14:25 定：做成 TieHuxer 插件，新增「UI设计工程」
项目类型，专用于设计 UI 组件/布局；不合并进宿主核心、不开 P2。

## 0. 已合并部分处置

合并 editor-p1 回宿主的任务在落盘前被叫停：仅做了只读 diff 核对
与基线测试，TieHuxer 树零改动（drawn_editor 仍 P0 版、designer_page
未动），无需回滚。并行线 14:11 的主色 #1763EB 改动已识别，
后续三方合并保留。

## 1. 插件系统现状核实与形态定档

已有声明面（plugin_manifest）：project.manager 项目类型（identifier/
模板文件拷贝+{{key}} 替换/创建字段/build_target/toolchain）、
run_configs（action 枚举）、settings、file.openWithEditor、
creationOption、buildTask（原生档）、toolchain（原生档）、
ui 贡献（菜单/面板/主页）、language、designer.component（组件档）。

缺口：自定义编辑器/设计器面不存在。脚本档 .t 子集无数组/对象、
32KiB、宿主调用白名单无 UI；原生 .t/C++ PluginKit 在 worker 进程
执行，契约只有菜单/语言/工具链/构建任务四族，无页面面；plugin
custom 运行配置只调脚本沙箱动作。任何档都承载不了绘制编辑器面。

定档：脚本档声明插件（.rmx）承载项目类型/模板/创建字段/运行配置/
设置/校验动作；设计器面补宿主最小扩展点——插件在 project.manager
声明 designer_surface{kind:"drawlib",title,model_dir}，宿主通用
drawn 设计器面（P1 能力）按声明打开，不硬编码项目类型。导出绳包
的参考适配器现为 Python 工具，手机端导出需移植为原生 .t 工具链
插件（project.toolchain 已有扩展点），具名缺口，本轮全链主机验证
走参考适配器，插件内导出动作如实报告不假装。

## 2. 宿主扩展点（路 A）

（待路 A 回报追加）

## 3. 插件包与全链验证（路 B）

（待路 B 回报追加）

路 A 完成：plugin_manifest DesignerSurfaceDecl 解析/校验/ToJson/
指纹（kind 只认 drawlib、未知 kind 具名 warning 忽略回退脚本、
model_dir 拒 ../绝对/空、重复声明报错）；plugin_extension
DesignerSurfaceRegistry+FindDesignerSurface(plugin_id,project_type)；
app 分发：非内置 action=designer 且声明命中 → 宿主 drawn 独立面
（工程路径/model_dir，返回直回编辑器），无声明回退脚本、内置不变；
脚本回退 context 带 qualified_id=plugin_id/config_id，三 custom
可区分。drawn 面升级 P1（editor-p1 覆盖+designer_page 三方合并，
并行主色 #1763EB 保留，备份 backup-plugin-merge/ 14 文件）。
计数：plugin 378→400/0、drawn 57→134/0（带 minilib 149/0）、
designer 133/0、designer_ui 190/0，其余与基线全同，无新增失败。
双包：TieHuxer-surface1225-debug-0a0a6071.apk 33,755,163 B
sha256 8a26edfc…；noribbon-5633ae16.apk 30,351,387 B
sha256 3a0a9d1b…（载荷复用 staged aster=dddf945，未改载荷）。
构建注：HPK_LLVM_ROOT llvm-18 缺 clang，两 pluginkit 构建目录
cache 已改指 NDK llvm，并行线后续构建注意。

## 3. 插件包与全链验证（路 B）

插件 tiehuxer.ui-designer「UI库绘制设计器」脚本档 .rmx
14,148 B sha256 2237e95e…：类型 tiehuxer.ui-design「UI设计工程」
library、创建字段 4、模板 2 档（空白/示例三组件）、run_configs 4
（设计组件/完整性校验/导出绳包/预览运行）、菜单 3、settings 3、
openWithEditor .json priority=-10、designer_surface 声明。
全链 22/22：两档创建→validate 0→completeness blocking=0→
adapter 导出绳包 7/7 带 lib.json→引用构建双载体→套件 129/129。
适配器库 id 连字符包名非法已修（-→_ 映射，套件复跑 129/129）。

## 4. 缺口与待判定

- 导出/预览手机端：参考适配器 Python，须移植原生 .t 工具链
  插件（project.toolchain 扩展点已有）；插件内动作如实报告。
- openWithEditor 宿主无分发消费；脚本不能枚举组件、
  library.json 超 16KiB 截断具名警告。
- 真机待批准判定：装 surface1225 双包之一+导入 .rmx 批准启用→
  新建 UI设计工程两档→设计组件独立面打开/编辑/保存/返回→
  三 custom 动作区分→完整性校验报告；拿锁虚拟屏、清理恢复。

## 5. 真机判定（2026-12-25，用户批准拿锁）

宿主 debug 包 surface1225-0a0a6071（文件存储中转+sha 核对），
插件 .rmx scp 导入，虚拟屏判定，帧 judge-frames/plugin-device/。
四轮：前三轮判定脚本走错创建流程（模板选择/ESC 退页/类型列表
浮层吃点按），非产品失败；第四轮 22/27 PASS：批准卡/插件页/
启用/设置声明、空白档创建落盘、运行配置 sheet、drawn 独立面
打开（probe designer_surface_open plugin/type/dir/component）、
实际预览蓝像素 69360、三 custom 经 qualified_id 区分
（validate/export/preview probe_ok）、停用后类型消失、已有工程
打开降级（运行配置无设计组件）、卸载删数据。
未过 5 项均为判定脚本侧：示例模板选择（类型列表浮层未关吃
点按，已修 tap 列表项）、示例工程文件/三组件（连带）、编辑
保存（DEBUG 缎带压保存钮，已改 noribbon 包）、返回判据（已修）。
清理核实：判定工程/插件目录删、宿主恢复 editorp1fix
base.apk sha db5ff0d1… 一致、night no、主屏 Aura、adbd -1、
锁释放。复跑轮因 emulator-5554 并行出现 adb 多设备中止
（rc=10，未装包未动手机；当时主屏为并行线 hui_polish2，
adbd 5555 为其所用未动）；脚本须加 ANDROID_SERIAL 后复跑
补齐 5 项。亲测未判：真手指手感/动画流畅/绘制手感。

## 6. 复跑补齐 5 项（2026-12-25，用户确认包锁）

脚本加 ANDROID_SERIAL=127.0.0.1:5555（emulator-5554 并行在场
不再多设备中止），宿主 noribbon-5633ae16，虚拟屏，锁整轮持有。
首跑示例创建第二轮 FAB 点按落空（脚本侧），open_create 加重试
（至工程类型出现）后重跑。补判 5 项全 PASS：示例模板选中、
示例工程文件、三组件（cloud-button/badge/card，预览蓝像素
45299）、编辑保存落盘（dirty→badge.json 变更）、返回编辑器。
本轮整轮 23/27：designer_surface_probe 与三 custom probe_ok
FAIL，根因 noribbon=NDEBUG、ProbeLog 编译掉（app.cpp 实证），
动作分发标题逐一切换在位；该 4 项上轮 debug 包已 PASS。
总分定版：两轮并集 27/27（上轮 22 + 本轮补 5，probe 4 项
debug 轮已证、保存项 noribbon 轮已证，单包同轮全证需 debug
包避缎带压钮，未做具名）。清理核实：判定工程/插件目录删、
宿主恢复 editorp2-debug-5cbbf4b3（base.apk sha 51d4d02c… 与
判定前一致，未退 editorp1fix）、night no、主屏 Aura、
adbd -1（connect refused）、锁释放。亲测未判同 §5。
