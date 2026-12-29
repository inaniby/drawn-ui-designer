# UI 库绘制设计器 P0 实施报告

状态：主机轮完成（2026-12-25 用户批准 DC-1~DC-12 全按推荐、开 P0）。真机判定待用户批准+拿锁，本轮只备判定包与判定计划，未自行装机。验收 6 条中 3 条主机已证、3 条部分已证待真机（§9）。

## 0. 隔离与基线

- 设计稿：~/workspace/drawn-component/DESIGN.md（604 行）。
- Aster 仓库 main=origin/main=f1a6e52；主工作树在 fix-default-events-toast-context（并行线，未动）；HUI 毛玻璃分支 hui-button-slider-20261224 在独立 worktree（未动）。
- TieHuxer 树 ~/workspace/tiecode-huxerui/TieHuxer 无 .git（非 git 管理），src/designer/ 文件最后修改 2026-12-24；编辑器改动以新文件+最小钩子进行，原文件备份到 drawn-component/backup/。
- 本线工作区：~/workspace/drawn-component/（L0 模型/工具/迷你库/套件）；Aster 侧独立 worktree+分支 drawn-p0-20261225（自 main f1a6e52）。

## 1. L0 中立 schema 与模型工具

- `model/schema.md`：drawlib/1 P0 最小子集（库头/组件/图层/动画字段表、16 个能力 id 清单、求值口径、完整性 code 表、版本规则 §9.8）。目录包+规范化 JSON（DC-10），参数形保留参数（DC-4），状态机列表式（DC-8），令牌引用方解析（DC-7），动画默认占最终尺寸（DC-5），P0 图元路径/文字/图片（DC-6）。
- `tools/drawlib.py`（Python 标准库，含 CLI validate/completeness/evaluate/hit/canonicalize）：validate 结构校验具名报错（bad-schema/unknown-layer-kind/bad-handles/unknown-capability 等，未知字段允许往返保留）；canonicalize 键序固定+浮点 3 位+紧凑分隔、幂等；completeness §8.6 P0 子集（缺按下/禁用态、缺暗/亮色令牌、缺语义角色/标签、无根容器、目标必需能力缺失为 blocking；写死颜色、点击区<44dp、目标可选能力降级为 warning，全部具名到组件/令牌/能力）。
- 自定细节：handles 为每锚点 `[[入控],[出控]]` 绝对坐标或 null；spring 的 damping 为阻尼比 ζ、stiffness 为 ω²；字号随 y 缩放、描边宽随 (sx+sy)/2 缩放、opacity 乘入颜色 alpha；命令序列不带图层 id，points 闭合不重复首点。

## 2. 空白迷你库

- `minilib/`（id `minilib`，名「空白迷你库」）：单组件 `cloud-button`「云朵按钮」，设计尺寸 160x72，12 锚点不规则云朵贝塞尔路径+文字槽（属性 text 默认「确定」）+跟随形状点击区（clicked）+点→形状出现动画（seed [80,37]，easeOut 360ms，finalSize，文字 opacity 0→1）+按下态（primaryPressed）+禁用态（primaryDisabled+文字 0.6），亮/暗令牌各 6 个齐，根容器声明在库头。必需能力 pathFill/pathStroke/textDraw/hitShape/animationKeyframe/semantics，backdropBlur/imeComposition/imageDraw 列 optional。
- 模型文件已规范化落盘；grep aster/.t/绳包/HUI/TieDirect（大小写不敏感）零命中；完整性校验干净（点击区 bounds ≥44dp）。

## 3. 参考求值器与一致性套件

- 参考求值 `tools/drawlib.py evaluate/hit`：状态覆盖先合并、动画覆盖其后；路径展平后按弧长重采样 N=64（起始点首锚点），种子帧全点=seed，缓动作用于进度后线性插值顶点/opacity；实际尺寸 x/y 非等比缩放；令牌按主题族解析、缺失具名 `missing-token`；命中按当前进度形状射线法。输出归一化命令序列 fillPath/strokePath/drawText/drawImage。
- 一致性套件 `tests/run_checks.py` 一键主机检查 **51/51 通过**（失败具名、退出码非零）：schema 正/负样本、image/roundRect/ellipse 图元、往返幂等+未知字段保留、完整性对删按下态/删暗色令牌等副本具名命中、五档进度（种子面积≈0、单调展开、终帧=静止形）、亮/暗令牌、拉长/拉高缩放、命中内/外/变形中途/缩放、假适配器逐条比对（容差 0.01，实测最大坐标差 ≤1e-6）、能力缺失具名、中立 grep。主机侧证据，未上真机。

## 4. aster-t 参考适配器与纯 .t 内核

子任务 B 交付（主机侧，未上真机）：`tools/adapter_aster.py`（纯标准库，字形点阵在主机有 PIL+CJK 字体时生成、否则具名警告+集外方框）读中立模型目录，生成绳包：`源代码/内核.t`（纯 .t 共享内核）、`源代码/字形.t`（32x32 字形点阵，样本 26 字）、`源代码/组件.t`（令牌亮/暗表、根容器、组件接线）、`组件元数据.json`、`绳包.json`、`README.md`。生成物文件头 `drawlib-generated ... sha256=<正文哈希>`；重新生成只重写生成物，手改生成物时具名警告并备份 `<文件>.handedit.bak`（已实测）。

实证的 API 形态（本地源码，非记忆）：声明式 `@声明式组件` 基类 + 容器 `添加组件` + 窗口 `设置根布局` + `@组件配置({..}, 父布局=/根布局=真)` + `事件 字段:被单击()` + `定义事件/触发无参事件([[被单击]])`（stdlib-t-hui 核心/按钮、examples/hui-counter、check-hui-p0 探针）。安卓窗口自绘走基本库 `画板`（`订阅事件`+`支持触摸`+`置窗口布局`，事件 `绘制操作(画布对象)`/`被触摸(触摸事件)`）+ `画布对象.画路径2/画文字基线/填充` + `绘图路径.移动到/直线到/闭合` + `画笔对象`（类型/颜色值/宽度/文字大小/测量文字宽度）；密度/深色/毫秒/postDelayed 经静态 `@code` 叶子（照 HUI 平台桥形态，只在安卓分支引用）。安卓原生窗口走 `@原生表面` 窗口类 + `原生表面登记()` + 回调 `原生表面变化/原生触摸(0按下/1移动/2抬起/3取消,px)/原生配置变化/原生帧` + `原生表面提交(整数[] ABGR 像素,宽,高)` + `原生表面密度/深色/原生请求帧/原生帧间隔`（t_lowering 原生表面原语、td_runtime_r5 注释、HUI 平台桥对照）；分支写 `如果 原生表面是否启用()` 只降被选分支（原生包构建日志确认 native surface channel、dex peer 8 vs 安卓 15）。无新注解。

内核求值：路径展平（三次贝塞尔 handles=[入,出] 绝对控制点；roundRect 参数形展平）+ 弧长重采样 64 点由生成器预计算写入顶点表；种子帧全点=seed、进度经贝塞尔缓动（.t 内二分求解 motion 控制点）插值顶点；状态覆盖（pressed/disabled 填充、disabled 文字不透明）生成分支；令牌按系统深色解析亮/暗表；命中跟随当前插值形状（点在多边形）；出现动画自动播放（首次排布登记，安卓 postDelayed 16ms+SystemClock、原生 原生请求帧+帧间隔累计），`出现进度` 属性可设 scrub；`文字` 属性、`被单击` 事件、语义角色/标签方法生成。双载体绘制：安卓 Canvas 路径填充/描边+系统字体文字；原生纯 .t 扫描线偶奇填充+描边盖章+生成字形点阵文字（集外方框占位，`--glyphs` 扩字集；任意运行时文本的集外字在原生载体为方框，具名限制）。

预览声明（供编辑器子任务 C 对接）：`组件元数据.json` 信封含既有 `预览令牌`（亮色 #RRGGBB）与每组件 `预览形态:"按钮"`（旧枚举兜底），新增每组件字段 **`绘制预览`** = `{schema:"drawlib-preview/1", designSize:[w,h], tokens:{light,dark}, textStyles, layers:[{id,kind:"path",points:[[x,y]×64 重采样],fill,stroke,opacity}|{id,kind:"text",rect,bind,style,align,fill,opacity}], stateOverrides, appear:{durationMs,motion,keyframes}, motions}`，即实际场景数据，编辑器按进度求值渲染实际效果。C 侧 designer.cpp 已接受 `绘制预览` 字段名（另兼容 预览场景/previewScene/scene）。

踩坑实证（生成器已规避）：`否则 按下态` 裸属性 else-if 不接受（须 `== 真`）；定长数组字段传 `小数[]` 参/字段数组直接索引 codegen 失败（须动态数组字段+本地别名索引，照 HUI 子组件表形态）；`:` 转换优先级高于 `+`（`+ 0.5 : 整数` 只转 0.5）；静态可空窗口字段须先落本地变量再读成员。lower-t dump 非基本库 TD-F-301 占位 0。

Aster worktree 无源码改动（仅 build/ 构建产物，未提交）；分支 drawn-p0-20261225 仍 @ f1a6e52。

## 5. 假适配器探针

- `tools/adapter_fake.py`：只读中立模型，独立实现最小求值（de Casteljau 展平、二分求贝塞尔缓动、独立弧长重采样与令牌解析；只共用 `load_library` 模型加载，不 import 参考求值/命中，套件有断言守此界）。输出记录命令序列+能力差异报告（supported/missingRequired/missingOptional/downgrades/blocked）。
- 能力矩阵故意缺 backdropBlur 与 imeComposition：对迷你库报告 missingOptional=[backdropBlur, imeComposition]、missingRequired=[]、blocked=false，降级逐项具名；完整性校验同口径报两条 warning、无 blocking。五档进度+暗色按下+拉长+禁用共 8 组命令与参考求值逐条一致（容差 0.01）。接口未被迫理解任何目标专属形态，探针成立（主机侧）。

## 6. 编辑器绘制模式最小面

子任务 C（主机侧，未上真机、未合并推送）。实证：原预览为枚举形态近似——`designer.h` PreviewSpec（预览令牌+预览形态）、`designer_page.cpp` DrawNode 按形态（按钮/输入/开关/…）Canvas 自绘；页面为顶栏+设备条+画布（Canvas+手势层+红浮钮）+状态条+左右抽屉；主机检查 `tools/run-tests.sh` 逐套 g++ 纯 C++ 编译运行报计数；CMake 以 `src/*.cpp` glob 收源（新文件自动进宿主构建，未改 CMakeLists）。

### 文件清单

- 新文件：`TieHuxer/src/designer/drawn_editor.{h,cpp}`（188+1661 行，纯 C++ 无 HuxerUI：中立模型 JSON 解析/规范化保存、场景求值、工具状态）、`TieHuxer/tests/drawn_editor_tests.cpp`（282 行）。
- 最小钩子（改前备份在 `drawn-component/backup/` 保留相对路径；工作期间 src/designer/ 文件 mtime 未被他人改动，无冲突）：
  - `designer.h` +9：PreviewSpec 增 `scene_json`（实际场景声明）。
  - `designer.cpp` +59：元数据条目预览场景数据解析+重序列化，PreviewForKind 透出。
  - `designer_page.h` +13：DesignerState 增 drawn_mode/DrawnEditor/预览 scrub 状态。
  - `designer_page.cpp` +599/-3：DrawSceneCmds 实际场景绘制、DrawNode 场景分支、设备条「绘制」入口、选中场景组件时预览 scrub 条、BuildDrawnPage 绘制模式页、DesignerBack 先退绘制模式。
  - `tools/run-tests.sh` +8：drawn 套件入主机检查。

### 预览实际场景渲染（与 B 对齐）

- B 实际字段（读 `tools/adapter_aster.py` 实证）：组件条目 `绘制预览`，值 `drawlib-preview/1`（designSize/tokens/textStyles/layers[points 预重采样 64 点]/stateOverrides/appear{keyframes}/motions）。宿主按 `绘制预览` 首选、兼容 `预览场景/预览场景数据/previewScene/scene` 读取；求值器同时认中立模型原形（anchors/handles/roundRect/animations）与预览形（points/appear）。
- 布局模式：带场景数据的组件预览渲染实际路径形状+文字（FillPath/StrokePath/DrawText），不再走枚举形态；文字取节点文本属性（schema 默认值兜底）。选中该组件出现 scrub 条：普通/按下态切换、亮/暗/主题跟随三档、进度滑杆 Step 25（0/25/50/75/100）。求值口径：路径展平（贝塞尔 16 分）+弧长重采样 64 点、种子帧全点=seed、关键帧进度插值、文字不透明度插值、令牌按亮/暗主题解析（#RRGGBBAA）、stateOverrides 按下态覆盖。

### 绘制模式最小面

- 入口：设计器设备条「绘制」钮（同设计器内模式切换，DC-3）；系统返回先退绘制模式。默认库目录 `/sdcard/AsterIDE/drawn-minilib`（宿主共享根口径），页面内路径可改+「打开」。
- 画布：当前组件场景实际求值（亮/暗、按下态、进度滑杆 scrub 五档），叠加设计尺寸虚线框、文字槽位虚线框、选中路径锚点、种子点标记。
- 工具：钢笔（点选加锚点，handles 平行补角点；无路径层时新建）、圆角矩形（点选落 80×36 r12 参数形层）、文字（选文字槽位+下方改默认文本，同步 bind 属性 default）、点击区（切换跟随形状/矩形）、种子点（点选标 appear 首帧 seed，缺动画自动建）。
- 图层树列表（点选高亮、槽位标注、点击区跟随状态）、时间轴关键帧列表（`appear：0% 种子(x,y) → 100% 静止形状`）+scrub 滑杆、保存回中立模型 JSON（规范化：键字母序固定、浮点 3 位、原子写；注：A 模型工具为紧凑形，本编辑器保存为缩进规范形，语义等价、字节形态不同）。

### 主机验证计数

- drawn_editor 单测 65 checks / 0 failures（含真实 minilib 只读加载五档求值、种子帧面积≈0、面积单调、64 点、亮/暗/按下令牌、文字 bind/`*` 覆盖、命中跟随、五工具编辑+保存往返+键序/浮点格式、预览信封令牌）。
- B 对齐探针：`adapter_aster.py minilib` 生成真实组件元数据.json → 宿主 LoadComponentMetadata → PreviewForKind（云朵按钮）scene 3389 B → 五档求值面积 0.0/294.7/1178.8/2652.2/4715.0、文字「确定」、暗色按下 argb 与亮色不同，PROBE OK。
- 既有套件回归：designer tests 133/0、designer ui tests 190/0。
- `designer_page.cpp` 主机语法编译过（g++ -fsyntax-only + HuxerUI/Lib-ColorPicker 头文件；警告均为既有）。

### 未验项（诚实分级）

- 宿主全量构建未验：TieHuxer 全量为 Android/HuxerUI 工具链构建（tools/build-apk.sh，PluginKit 并行线判定中），本轮只做主机侧，未跑全量构建、未装机；绘制模式 UI 与预览实际帧的真机形态（点选坐标、滑杆、抽屉共存）待真机判定，不得称宿主 UI 已验。
- 绘制画布点选坐标按 Pointer 窗口坐标减顶栏/工具栏高换算（沿布局画布既有口径），真机未核。
- 多组件切换、锚点拖动/贝塞尔手柄编辑、图层增删排序、状态页签编辑未做（P0 最小面外）。

## 7. 引用工程与构建

样本工程 `sample-app/`：`main.t`（启动窗口 : 绘制窗口，声明式根布局放两个云朵按钮，改文字属性「点我云朵」，绑被单击计数）、`逃生口.t`（手写计数逻辑独立文件）、`绳包/空白迷你库/`（适配器生成绳包）。构建：worktree 内 cmake 编 aster 本体（Release），`build-t-apk --carrier activity|native --placeholder-externals --runtime-dir src/runtime --package com.example.drawn_sample` + 基本库 79 文件 + 绳包源代码 3 文件 + main/逃生口；正式包不带 `--debuggable/--debug-log/--debug-bridge`。

双载体正式包（`sample-app/build/`，verify-t-apk 双过）：安卓窗口 `drawn-sample-activity-4b1d0aa3.apk` 43,032 B sha256 4b1d0aa314fbfc0612afc1aeb9055a7b64a01bae3df036954a1735733d9c9aa4；安卓原生窗口 `drawn-sample-native-030af0d6.apk` 50,565 B sha256 030af0d6d65f9151a9f82b66a9fa85b31158a0dbe2216004bcfe79868ba456a9。strings 检查（APK 全部条目字节，UTF-8+UTF-16LE）：`debug-bridge/HUI调试桥/语义桥/measureFrames/inspect/snapshot/HUI窗口/桥传输/debug_bridge/td_hui_bridge` 双包计数全 0。

重新生成不覆盖验证：逃生口.t sha256 409bcd74f345f51b74ec7b8788ac5f9d30b76cb0af07d9f18748dff917d713d0，生成前/重跑生成器后/手改生成物重生成后三测不变；手改 `组件.t` 后重生成具名警告并备份 `.handedit.bak`（验证后已删备份）。未核实：真机渲染/触摸/动画/深色/inset 避让（内容偏移只用原生 content rect、安卓未做状态栏偏移）待判定轮；原生文字集外方框为已知限制。

## 8. 主机检查计数

- A 一致性套件 `tests/run_checks.py`：51/51 通过（协调者复跑一致）。
- C 编辑器：drawn 单测 65/0、既有 designer 133/0、designer_ui 190/0、B 真实元数据探针 PROBE OK、designer_page.cpp 主机语法编译过。宿主全量构建未验。
- B 构建：verify-t-apk 双载体过；lower-t 非基本库占位 0；strings 9 串双包全 0；逃生口哈希三测不变。
- 中立 grep：minilib/ 对 aster/.t/绳包/HUI/TieDirect 零命中（协调者复核）。
- 判定包哈希复核：双包 sha256 与 §7 一致。

## 9. 验收 6 条逐条对照

1. 五档 scrub 设计器帧 vs 构建帧并排：**部分已证，待真机**。主机侧参考求值/假适配器/编辑器求值五档一致（种子面积 0→4715 单调、终帧=静止形）；构建 app 五帧未截。缺口：正式样本包无语义桥设进度入口（正式包零注入与设进度判定冲突，§10 设进度指令未接），判定轮须先备 debug 判定包（进度可设、不进正式包）再对照。
2. 两尺寸+亮/暗帧对照：**部分已证，待真机**。主机求值拉长/拉高、亮/暗/按下令牌已验；构建帧未对照。
3. 引用工程面板发现/改属性/绑事件/构建运行/重生成不覆盖：**部分已证，待真机**。元数据发现主机探针成立（宿主 LoadComponentMetadata→场景 3389 B）；样本构建双载体成立；重生成不覆盖已证；设计器内拖放/改属性/绑事件 UI 与点击计数运行待真机。
4. 完整性校验具名报告：**主机已证**（删按下态/删暗色令牌等副本具名命中，51 套件内）。
5. 假适配器一致性+能力缺失具名+中立 grep：**主机已证**（8 组命令逐条一致、missingOptional 两项具名、grep 零命中）。
6. 正式包零注入：**主机已证**（strings 9 串双包全 0，不带 debuggable/debug-log/debug-bridge）。

亲测项（单列，不拿自动项冒充）：真手指点按手感、点→形状动画流畅体感、绘制模式画布点选手感——均待用户亲测/视频判定。

## 10. 判定包与判定计划（待用户批准）

已备包（sample-app/build/）：安卓窗口 `drawn-sample-activity-4b1d0aa3.apk` 43,032 B sha256 4b1d0aa3…c9aa4；安卓原生窗口 `drawn-sample-native-030af0d6.apk` 50,565 B sha256 030af0d6…a456a9。分支 drawn-p0-20261225 @ f1a6e52（Aster 无源码改动）；编辑器改动在 TieHuxer 树（无 git，备份在 backup/）。

判定前还须备（待批准后做）：① debug 判定包（出现进度可由外部设定，五档帧对照用，不进正式包）；② TieHuxer 宿主全量构建包（含绘制模式，PluginKit 并行线判定中，构建时机须避让）。

判定计划（批准+拿真机判定互斥锁后，Tailscale SSH Termux 通道、虚拟屏、不抢主屏、验完清理）：
1. 双载体样本：出现动画五档进度帧、按下态、点击计数、亮/暗切换、拉长尺寸帧，与设计器同档帧并排对照。
2. 宿主设计器：引用迷你库绳包自动出现面板、拖放云朵按钮、改文字、绑点击、构建运行；绘制模式打开 minilib、钢笔加点、scrub 五档、保存后模型往返。
3. 正式包复核 strings 零注入；判定后卸载样本、恢复现场。

## 11. 未核实/冲突项

- 真机渲染/触摸/动画/深色/inset 全部未判；安卓载体未做状态栏 inset 偏移（原生用 content rect）。
- 宿主全量构建未验（Android/HuxerUI 工具链）；绘制 UI 真机形态、画布点选坐标换算未核。
- 原生载体文字集外字方框占位（字形点阵 26 字，--glyphs 扩集；任意运行时文本为已知限制）；字形生成依赖主机 PIL+CJK 字体，缺失具名警告。
- 编辑器保存为缩进规范形、A 工具为紧凑形，语义等价字节不同（往返语义已验，字节统一未做）。
- spring 动效只定口径未进套件断言；image 图层未验资源打包；多组件切换/锚点拖动/图层增删未做（P0 外）。
- 冲突：无。工作期间并行线文件未被触碰；TieHuxer src/designer/ mtime 无他人改动。Aster worktree 仅 build/ 产物，未提交、未推送、未合 main、未改载荷。

## 12. 真机判定（2026-12-25，用户批准备 debug 包拿锁跑）

判定包与路线：
- debug 样本安卓窗口（修复后）`drawn-debug-activity-7fc3aa13.apk` 42,981 B sha256 `7fc3aa13…b0c`；旧包 `drawn-debug-activity-7097206a.apk` 43,185 B 为 FAIL 对照保留。debug 原生 `drawn-debug-native-7eb52350.apk` 50,675 B sha256 `7eb52350…649`。小包 scp（Tailscale SSH Termux）传手机，sha256 核一致。
- 宿主全量构建包 `TieHuxer-drawn-p0-8bde3302.apk` 33,640,475 B sha256 `9310fe41…f85`（含绘制模式，§11「宿主全量构建未验」已验掉；构建隔离 BUILD_DIR/OUT_NAME，载荷只读复用未改）。大包走文件存储中转+手机侧下载，sha256 核一致。宿主已装机启动，项目列表帧 `judge-frames/device/host-home.png`。
- 正式包未动：activity `4b1d0aa3…` 43,032 B / native `030af0d6…` 50,565 B；strings 零注入复验 9 串双包全 0。注：正式安卓包仍含修复前内核（见下），判定后须重建正式双包再交付。
- 锁：排队等 PluginKit 四期（08:52 起）与 HUI device119 后 10:22 拿到 judge 锁；租约进程中途退出后 10:39 立即重拿（其间无人占用）。虚拟屏判定（display 373/374/376），主屏 Aura 未抢（一次手动 launch 误上主屏已立即 force-stop，主屏恢复 Aura）；night mode 判定后恢复 no；样本包每载体判后卸载，pkg_after 空。

逐项判定（像素证据，帧在 `judge-frames/device/`，参考帧 `judge-frames/ref-sample/`，五档并排 `judge-frames/device/contact-5step.png`）：
- 五档进度双载体：**PASS（形状/颜色）**。云朵包围盒逐档与参考帧像素级一致（如 25% 档双载体 x 474–605 = 参考 474–605；100% 档 370–710×1025/26–1150/51）；compare_frames 裁剪对照 75/100% 档双载体 PASS（IoU 0.90–0.93、面积比 0.99–1.00、主色差 ≤2.4），50% 档形状面积比 1.00/IoU 0.89 仅文字分差，25% 档形状包围盒全等、面积比差来自参考帧白字孔洞。0% 档原生为种子点（12px）、安卓为空，具名。文字差异具名：原生点阵字形下部裁切、安卓文字不透明度随进度渐入（参考帧文字全白），形状/颜色不受影响。
- 两尺寸：**PASS**。设计尺寸云朵钮 160×72 与拉长计数钮 240×72 同帧可见（`act-count1-crop.png`/`nat-count1.png`），拉长形横比正确。
- 亮/暗：**PASS** 双载体。背景像素亮 (244,246,250)=surface 令牌、暗 (19,25,34)；暗帧 compare PASS（IoU 0.93）。
- 点击计数：**PASS** 双载体。点云朵钮计数钮文字变「点击 1 次」。
- 按下态：**PASS** 双载体。按下云朵主色 (27,76,183) vs 常态 (45,110,236) 差异可见（帧提取时刻偏移一档，标签与内容错位一帧，证据帧 act-light-100 为按下形、act-pressed-100 为常态形）。
- 设计器侧发现+预览：**未判定**（宿主已装机启动、minilib 模型与绳包已置入手机项目，设计器 UI 操作判定中途 Tailscale SSH 通道中断，帧未取回；拖放/改文字/绑点击同未判定，不冒充）。
- 正式包零注入：**PASS**（strings 复验全 0）。

失败与修复（旧 FAIL/新 PASS）：
- 安卓窗口首判全帧空白 FAIL（旧包 7097206a，帧 act-light-100 旧版背景 (249,249,249)≠surface）。根因：内核安卓分支用 `窗口.置窗口布局` 挂宿主，调在脱离的窗口 peer 半上，setContentView 永不安装到真载体（HUI 平台桥已趟过此坑）。修复在适配器模板层（`tools/adapter_aster.py` 新增 `绘制平台.安装宿主` 经 view.getContext() 回真载体 setContentView），重新生成绳包仅内核.t 变，逃生口哈希不变；新包 7fc3aa13 复判上屏、五档/计数/按下/暗色全成立。一致性套件复跑 51/51，verify-t-apk 双过。
- 基本库 `窗口.置窗口布局` 脱离 peer 问题本身未修（编译器/基本库线），本线绕开，建议另行登记。

验收 6 条最终状态：1 五档并排 **已证**（双载体形状/颜色，文字渲染差具名）；2 两尺寸+亮/暗 **已证**；3 面板发现/改属性/绑事件/构建运行/重生成不覆盖 **部分已证**（构建运行+计数+重生成不覆盖已证，设计器 UI 操作未判定）；4 完整性具名 **已证**（主机）；5 假适配器+中立 **已证**（主机）；6 正式包零注入 **已证**（复验全 0；正式安卓包须带修复内核重建）。

亲测项（单列未判）：真手指点按手感、点→形状动画流畅体感、绘制画布手感。
残差：设计器 UI 判定未完成；安卓 inset 未做（直装 content view，按钮居中不遮，状态栏区口径未判）；原生点阵字形裁切；正式双包待重建；判定清理（宿主恢复原版、项目绳包副本移除、临时文件、adbd tcp 恢复 -1）待 SSH 通道恢复后执行并在此补记。

## 13. 续判设计器 UI + 清理恢复（2026-12-25，用户批准）

主机侧：带修复重建正式双包——安卓窗口 `drawn-sample-activity-fb26d8b3.apk` 42,818 B sha256 `fb26d8b3…5a12`，安卓原生窗口 `drawn-sample-native-533ced2d.apk` 50,492 B sha256 `533ced2d…7cd4`（sample-app/build/）；verify-apk 双过，strings 10 串双包全 0，一致性套件复跑 51/51。基本库 `窗口.置窗口布局` 脱离 peer 问题登记待办（编译器/基本库线），本线适配器模板层绕开，不擅自改基本库。

通道与锁：SSH 已恢复。首轮拿锁后 adb offline（TieHuxer 编辑器 P0 perf 判定后 adbd tcp 已恢复 -1，Termux 本地 adb 无设备），场景未跑、清理未成；外层脚本改开局 `su` 拉起 adbd 5555+connect、收尾 su 恢复 -1。后续与 HUI device121、TieHuxer 编辑器 P0 复判排队串行，虚拟屏判定，主屏 Aura 未抢。

设计器 UI 判定（自建 DrawnJudge1225 工程，判后删除；帧 `judge-frames/device/drawn_*.jpg`）：
- 首判 FAIL 根因：生成绳包缺 `lib.json`，宿主 `ListProjectTieLibs` 只认带 lib.json 的 绳包/<名>/ 目录，designer_open registries=0、面板只有基本库 20 项。修复在适配器（`tools/adapter_aster.py` 生成 lib.json），重新生成仅新增 lib.json+绳包.json，源代码三文件与逃生口哈希不变，套件 51/51。旧 FAIL/新 PASS：registries 0→1，面板 2 项（添加根容器/添加云朵按钮）。
- 附带修复：元数据宽度/高度默认值由 -2 改设计尺寸 160/72（属性行显示「160（默认）/72（默认）」已证）；但画布节点预览包围盒仍约 37×11dp（根容器排布口径），云朵形状实际渲染非通用盒子（蓝像素 643，帧 drawn_canvas_added.jpg），节点尺寸口径具名残差。
- 复判全项 PASS（15/15）：面板自动发现、添加云朵按钮1、预览实际云朵场景、画布拖动移动（87,194→79,152）、文字属性行、改文字 CloudOK、保存落盘 `文字 = [[CloudOK]]`、事件列表、绑被单击落盘 `事件 云朵按钮1:被单击()`、绘制模式打开（图层/时间轴/工具行）+实际云朵预览（蓝像素 41268，帧 drawn_mode.jpg）。

验收 6 条定版：1 已证；2 已证；3 **已证**（面板发现/拖放添加+拖动/改文字/绑事件真机成立，构建运行+计数 §12、重生成不覆盖主机已证）；4 已证；5 已证；6 已证（正式双包已带修复重建）。

清理逐项核实：宿主恢复 TieHuxer 线最新判定包 editorp0-debug-80d8a698（sha256 b617ea1b…，文件存储中转+手机下载核哈希，install Success；未退回 pluginkit4 debug-69a39cec，该线判定基线由其自行装旧包）；`/sdcard/AsterIDE/drawn-minilib`、`/sdcard/drawnjudge`、`/sdcard/drawnjudge-src`、我的应用1/绳包/空白迷你库副本、DrawnJudge1225 工程均已删（ls No such file 复核）；adbd tcp 恢复 -1（getprop 复核）；night mode no；主屏 Aura；锁已释放（status free）。无残差。

残差/亲测项：画布节点预览尺寸口径（37×11dp vs 设计 160×72）；安卓 inset 未判；原生点阵字形裁切；基本库置窗口布局待办；真手指点按手感、动画流畅体感、绘制画布手感未判。
