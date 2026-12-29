# UI 库绘制设计器 P1 报告（主机轮）

用户 2026-12-25 12:12 批准开 P1（渐变/阴影+多组件）。范围以 DESIGN §11 P1 +
DC-6 为准；P0 验收 6 条已全证（P0-REPORT.md §12–13）。本轮主机轮先行，
真机判定备包+计划后等批准拿锁，不自行装机。不合 main、不推送、不改载荷，
不碰 HUI 打磨 / TieHuxer 编辑器 P1 并行线（编辑器 P1 在副本上做，见 §5）。

## 0. P1 契约冻结（协调者定版，三路同口径）

schema 演进：`drawlib/1` → `drawlib/1.1`（次版本加字段/图元，§9.8）。
validate 接受 1 与 1.1；迁移工具把 1 升 1.1 并出报告，未知字段原样保留。

新增/扩展字段（中立，无 aster/.t/绳包专属字段）：

- paint 渐变：`fill:{gradient:{type:"linear",angle:度,stops:[{at:0..1,token|color}...]}}`
  （angle 0=左→右，90=上→下）。求值命令 `{op:"fillGradient",points,angle,stops:[{at,color}]}`，
  stops 颜色令牌解析后精确值。
- 图层阴影：`shadow:{dx,dy,blur,token|color,opacity?}`，求值在该图层填充前发
  `{op:"shadowPath",points,dx,dy,blur,color}`（dx/dy/blur 随尺寸缩放）。
- 状态集：normal/hover/focused/pressed/selected/disabled。evaluate 的 state
  可为单名或列表，合并序 normal<hover<focused<pressed<selected<disabled。
- 变体轴：组件 `variantAxes:[{id,values:[...],default}]` +
  `variantOverrides:{轴id:{值:{图层id:{字段覆盖}}}}`；evaluate 参数
  `variants:{轴id:值}`，覆盖序：基础 < 变体 < 状态 < 动画。
- 嵌套/母版实例图层：`{kind:"instance",component:组件id,rect:[x,y,w,h],
  properties?:{},variants?:{},state?:,overrides?:{图层id:{字段}}}`。
  求值递归展开子组件命令并变换到 rect（子 designSize→rect 非等比缩放）；
  母版改动全引用处跟随，实例 overrides 优先于母版。引用成环 validate 具名报错。
- 图标集：库 `icons:{名:{viewBox:[w,h],layers:[path 图层...]}}`；组件图层
  `{kind:"icon",icon:名,rect,fill?}`，求值按 viewBox→rect 缩放展开为路径命令，
  fill 覆盖图标图层填充（currentColor 口径）。
- 拉伸区与锚点：图层 `constraints:{anchor:{left,right,top,bottom},
  stretchX:[a,b],stretchY:[c,d]}`（stretch 为设计坐标区间，区内拉伸区外保形；
  anchor 单边保偏移与尺寸、双边拉伸、无边居中跟随）。无 constraints 时
  沿用 P0 整体非等比缩放。
- 文字样式全库跟随：textStyles 值可含 `colorToken`、`letterSpacing`；
  改令牌/样式，引用处求值跟随。文字图层 `overflow:ellipsis|clip|wrap|shrink`、
  `maxLines`。
- 动效命名集：motions 已有；动画可带 `loop:{count:整数|"infinite"}`、
  `reducedMotion:"final"`；motion 引用不存在 validate 具名。
- 库级：`dependencies:[{id,version}]`、`examples:[组件id]`、
  `focusOrder:[组件id]`、`budgets:{maxLayers,maxVertices,maxShadowArea}`、
  `preview:{themes,states,scrub,sizes,longText}`（布尔能力声明）。
- 组件级：`behaviors:[{primitive,params?}]`、`escapeHatches:[{id,description?}]`、
  semantics 增 `focusable`、`stableId`；动画图层帧可带 `born:"seed|clip|fade"`。
- 能力 id 新增：`nestedInstance`、`variantAxis`、`iconDraw`、`semanticBridge`
  （gradientFill/shadow/focusOrder/reducedMotionSignal 已在 P0 清单）。
  假适配器实现 gradientFill/shadow/nestedInstance/variantAxis/iconDraw，
  仍缺 backdropBlur/imeComposition 具名降级。

完整性 §8.6 全 11 项逐项具名（code 见 §2 表），每项构造缺项样本命中。
验收：改令牌/母版全库引用帧对照跟随（主机求值）；校验逐项命中；
旧 schema 迁移报告。迷你库扩 ≥3 组件：云朵按钮（渐变+阴影+全状态+变体）、
徽标（图标+选中态）、卡片（嵌套实例+拉伸锚点）。

（以下各节由各路追加，协调者集成定版。）

## 2. 路 B 适配器与迷你库

迷你库 `minilib/` 升 `drawlib/1.1` v0.2.0，3 组件：云朵按钮（线性渐变
primaryLight→primaryDeep 90°+阴影、全状态 normal/hover/focused/pressed/
selected/disabled、变体轴 size×tone、保留点→形状种子动画+reducedMotion）、
徽标（icons 图标集 star/check 图标层+文字、选中态填充/图标/文字三处差异、
tone 变体）、卡片（嵌套实例云朵按钮 size=compact+overrides 描边一处、
嵌套徽标 state=selected、bg 拉伸区 stretchX/Y、标题左上锚/云朵左下锚/
徽标右下锚、标题/正文文字样式 colorToken）。库级补 icons、focusOrder、
examples、dependencies=[]、budgets、preview 五项声明；令牌表扩渐变端点/
阴影/选中/悬停/聚焦/卡面等，亮暗各 22 个；文字样式 4 个全带 colorToken
（button-text 另 letterSpacing）。中立 grep（aster/.t/绳包/HUI/TieDirect）
0 命中。

适配器 `tools/adapter_aster.py`：接受 drawlib/1 与 1.1。生成期递归展开
嵌套实例与图标为扁平操作（母版改动重新生成跟随；实例 variants/state/
overrides 烘焙、令牌仍运行时解析），顶层变体/状态保留运行时分支，覆盖序
基础<变体<状态（hover<focused<pressed<selected<disabled）<实例 overrides
<动画不透明度；基类新增悬停/聚焦/选中属性。纯 .t 内核双载体同算法：
渐变=沿轴 24 带 Sutherland 裁剪+停靠插值后走各载体填充多边形（安卓基本库
画板/原生像素光栅），阴影=偏移后模糊半径内 3×3 多遍 alpha；拉伸区区内
拉伸区外保形、锚点单边保偏移/双边缩放/无边居中，生成期按尺寸公式逐顶点
映射。安装宿主修复未回退；绳包带 lib.json+组件元数据.json（注册表 4 项=
根容器+3 组件，属性 43/事件 3，绘制预览为展开后实际场景含渐变/阴影/嵌套
标记，另带绘制库 focusOrder/examples/dependencies/budgets/preview/icons）。
重新生成不覆盖逃生口三测：逃生口.t sha256 409bcd74… 生成前/重生成后/
手改生成物重生成后不变，手改具名警告+备份（验证后已删备份）。

样本 `sample-app/`：卡片（含嵌套）+云朵变体（large/quiet）+徽标选中态+
计数钮，点云朵/卡片计数、点徽标切换选中。构建口径同 P0 §7（worktree
drawn-p0-20261225 的 aster，未改编译器源码；基本库 79 文件+绳包 3 文件+
main/逃生口，正式包无 debug 标志）。包（sample-app/build/，verify-apk
四包全过、strings 10 串全 0、生成物 placeholder trap 0——基本库既有
trap 不计）：正式安卓窗口 drawn-p1-sample-activity-153637ef.apk 54,559 B
sha256 153637ef…54cbd；正式原生 drawn-p1-sample-native-8dca8eeb.apk
67,565 B sha256 8dca8eeb…447b；debug 安卓窗口
drawn-p1-debug-activity-be18fa22.apk 54,680 B；debug 原生
drawn-p1-debug-native-43299e6e.apk 67,723 B。debug 包判定入口：点计数钮
循环云朵+卡片出现进度五档、点徽标切换选中、卡片拉长 340dp 验拉伸/锚点。

主机帧对照证据 `judge-frames/p1-ref/{evidence.py,evidence.json}`（路 A
drawlib 1.1 求值未就绪，口径=生成侧 expand_ops 等价计算+同分带插值，
具名）：改令牌 primaryLight/Deep 后渐变引用 2 处（cloud-button:shape、
card:action/shape 嵌套跟随）24/24 带色全变（带0 #6D9FF6→#FA0005、带23
#1F51B9→#0500FA）；改母版（云朵锚点+徽标图标 star→check）后卡片操作
action/shape、tag/glyph 跟随变（逐操作像素差 57/40 px @300×190），其余
6 操作不变。操作/顶点计数：云朵 2/64、徽标 3/128、卡片 8/256。

残差：真机未判（渐变分带接缝/阴影观感/嵌套命中/拉伸形变待判定轮拿锁）；
letterSpacing 仅原生光栅生效、安卓画板忽略；文字 overflow
ellipsis/wrap 仅模型+预览声明，运行时单行绘制未截断/折行；嵌套实例不
单独命中（卡片整体命中）；hover/focused 无平台输入接线、靠属性外部设定；
未合 main、未推送、未改载荷。

## 3. 路 C 编辑器副本

副本 `editor-p1/`（来源与合并方式见其 README）：TieHuxer 树无 git 且
编辑器 P1 并行线在跑，未改 TieHuxer 工作树；`src/designer/
drawn_editor.{h,cpp}`（307+2661 行）+ `tests/drawn_editor_tests.cpp`
（619 行）相对路径同宿主，合并回整文件覆盖。编辑器只读写中立模型。

求值升级到 drawlib/1.1 契约（递归求值器，覆盖序基础<变体<状态
<实例 overrides<动画；状态集按 normal<hover<focused<pressed<selected
<disabled 合并）：渐变填充出 Gradient 命令（angle+令牌解析后 stops
精确色）、阴影在填充前出 Shadow 命令（dx/dy/blur 随预览尺寸缩放）、
多组件库全量加载+`OpenComponent` 切换（未保存编辑 stash，母版/令牌
改动全引用处跟随）、变体轴（默认+选择）、嵌套实例递归展开到 rect
（properties/variants/state/overrides、成环跳过待校验具名、命令
layer_id 前缀 `实例/图层`）、图标图层按 viewBox→rect 展开（fill 覆盖
currentColor 口径）、拉伸区区内拉伸区外保形+锚点单边保偏移/双边
缩放/无边居中（`EvalOptions.size_w/h` 尺寸预览，无 constraints 沿用
P0 非等比缩放）、文字样式 colorToken/letterSpacing 跟随、
overflow ellipsis 截断/shrink 缩字号（wrap/clip 携带字段待宿主绘制）、
group 递归、image 出实际 rect 填充（编辑器核心无位图解码，几何如实、
像素待宿主）。`SetToken` 改令牌后当前组件与引用该令牌的其它组件/
嵌套实例求值色全变（单测断言），Save 同步写回 library.json。

完整性校验报告面：`ValidateLibrary(library, components,
target_capabilities)` / `DrawnEditor::Validate`，产出
`ValidationReport{issues[{code,component,location,severity,message}],
not_checked[]}`，error 阻断正式导出、warning 须作者确认。§8.6 十一项
编辑器可判子集与 code 对齐表（供路 A 集成对齐，口径同契约）：
1 状态 `missing-state`/`unknown-state`；2 深浅色 `missing-token`/
`hardcoded-color`；3 长文字 `text-overflow-policy`；4 密度阈值
`small-stroke`/`small-text`；5 无障碍 `missing-role`/`missing-label`/
`small-hit-target`；6 焦点序 `missing-focus-order`/
`focus-order-unknown`/`focus-order-cycle`；7 减少动效 `reduced-motion`；
8 静态预算 `budget-layers`/`budget-vertices`/`budget-shadow-area`；
9 语义桥 `missing-stable-id`；10 库结构 `missing-root`/
`missing-example`/`unknown-example`/`dependency-unlocked`/
`escape-hatch`/`unwired-behavior` 及引用 `unknown-instance`/
`unknown-icon`/`unknown-motion`/`instance-cycle`/
`unknown-variant-value`；11 目标能力 `missing-capability`/
`capability-degraded`（给了目标能力表才判）。工具/真机侧具名
not_checked 不冒充通过：`target-capability`（未选目标时）、
`density-device`、`preview-matrix`（§8.4 实际帧对照）、
`frame-budget`、`focus-runtime`。自建干净 fixture 校验 0/0，构造缺项
样本逐 code 命中（29 code 单测断言）；对路 B 真实 minilib 只读校验
0 error/2 warning（badge `small-hit-target`、cloud-button
`escape-hatch`，如实具名）。

画布预览包围盒残差（37×11dp vs 设计 160×72）根因已定位（只读核
TieHuxer 源码）：①`Document::AddNode` 不写任何属性，元数据
`默认属性` 宿主从未解析，属性 schema 默认值 160/72 只供面板显示；
②测量 `Resolve` 只看节点显式宽高（不用 schema 默认的 EffDp），缺省
落 `LeafIntrinsic` 元数据通用口径（分组「绘制」无专表）96×48；
③`DrawSceneCmds/FitScene` 再扣 32dp 内边距等比 contain 塞入，
scale=(48−32)/72≈0.222，设计盒只剩约 36×16dp、蓝形约 37×11。
副本内已修口径并单测：`ResolveNodeSize`（未声明/-2 包裹=设计尺寸，
不落通用 intrinsic）+ `FitPreview`（整 rect 拟合，padding 仅绘制
画布传入；96×48 拟合 scale 0.6，旧 padding 口径单测复现 <37dp
细条作对照）。宿主接线不在副本权限内，合并待办具名（下）。

主机单测：g++ -std=c++17 -Wall -Wextra 零警告；带真实 minilib
（已扩 1.1 三组件，只读切换+逐个求值+校验具名）149 checks/0
failures，无参数 134/0；P0 基线 65/0 不回退（原用例全保留）。
自建 fixture 三组件覆盖渐变/阴影/全状态/变体/图标/嵌套/拉伸锚点/
令牌跟随/校验缺项/包围盒口径，不依赖路 B 就绪状态。

合并回 TieHuxer 待办：①整文件覆盖 drawn_editor.{h,cpp} 与
tests/drawn_editor_tests.cpp，`tools/run-tests.sh` drawn 套件应报
149/0（带 minilib 路径时）；②designer_page 绘制 Gradient/Shadow
命令（渐变分带或 Canvas 渐变、阴影偏移+模糊）与 Text 的
letterSpacing/overflow/maxLines；③绘制模式 UI 接多组件切换/状态
页签/变体轴/尺寸预览/令牌表编辑/校验报告面板（核心 API 已备）；
④包围盒宿主修复：测量 Resolve 对元数据组件用 schema 默认宽高
（EffDp）或 AddNode 写默认属性，且节点预览 FitScene 去 32dp
padding（改用副本 FitPreview/ResolveNodeSize），真机帧对照
160×72 判定；⑤预览信封（绘制预览）需带 icons/嵌套展开或组件表，
否则布局画布嵌套/图标预览缺数据（路 B 已展开为实际场景，合并时
核对信封字段与本核心 ParseScene 的 components/icons 口径）。
未合 main、未推送、未碰并行线；真机判定待合并后拿锁。

## 1. 路 A 模型与套件（主机轮，已完成）

改动文件（独占面）：`model/schema.md`（1.1 定版）、`tools/drawlib.py`、
`tools/adapter_fake.py`、`tests/run_checks.py`、新增 `tests/fixtures/p0/`
（自建 drawlib/1 单组件样本）。未改 minilib/sample-app/adapter_aster/编辑器，
不合 main、不推送。

计数：一致性套件 **129/129 通过**（P0 旧 51 项保留不回退，迁自建 P0
fixture 跑；P1 新增 78 项跑自建 1.1 fixture 四组件 btn/badge/card/chip）。
minilib 只断言 validate 无错误、completeness 无 blocking、全组件参考/假
适配器求值一致（集成时 minilib 已是 1.1 三组件，实测通过；完整性仅
badge 点击区 116x28<44 一条 warning）。中立 grep（minilib+fixtures+
schema.md）无目标专属词。

实现口径：validate 接受 drawlib/1 与 1.1，新字段全校验（渐变 stops 升序/
互斥、阴影、状态集、变体轴/覆盖、instance 引用与成环具名、icons/icon、
constraints 区间、textStyles colorToken/letterSpacing、overflow/maxLines、
loop/reducedMotion/born、库级 dependencies/examples/focusOrder/budgets/
preview、behaviors/escapeHatches、semantics focusable/stableId、motion
引用）；未知字段保留往返。evaluate：fillGradient/shadowPath（填充前）、
状态列表合并序、覆盖序基础<变体<状态<动画、instance 递归展开变换+
properties/variants/state/overrides（母版跟随、override 不被冲，套件实证）、
icon viewBox→rect 展开+fill 覆盖、constraints 拉伸区/锚点逐轴映射、
文字 colorToken/letterSpacing 跟随、reducedMotion=final 终态；hit_test
跟随 path/渐变层/icon/instance 形状。假适配器独立实现同口径（只共用
load_library），能力集新增 nestedInstance/variantAxis/iconDraw/
semanticBridge 并实现 gradientFill/shadow，仍缺 backdropBlur/
imeComposition 具名降级。参数形展平密度两边统一提高（椭圆 288 段、
圆角每角 48 段），否则重采样坐标差 0.02 超 0.01 容差。

完整性 §8.6 全 11 项 code 表（签名向后兼容，新增可选参
target_primitives/migrated_escape_hatches）：

| 项 | code（级别） |
|---|---|
| 1 状态 | missing-pressed/disabled/focused-state（blocking）；missing-hover/selected-state（warning，按声明） |
| 2 令牌 | missing-dark/light-token（blocking，含渐变停靠点/阴影/样式引用）；hardcoded-color（warning） |
| 3 尺寸文字 | missing-text-overflow-policy、missing-preview-declaration（warning） |
| 4 密度 | density-stroke-too-thin（<1）、density-text-too-small（<10）（warning） |
| 5 无障碍 | missing-semantics-role/label（blocking）；hit-area-too-small（<44）、focus-order-missing-component（warning） |
| 6 焦点顺序 | missing-focus-order（warning）；duplicate-focus-order（重复=成环）、unknown-focus-order-component（blocking） |
| 7 减少动效 | missing-reduced-motion（warning，无限循环/大幅位移） |
| 8 预算 | budget-layers/vertices/shadow-area-exceeded（warning，instance 展开计数） |
| 9 语义桥 | missing-stable-id（warning）；duplicate-stable-id（blocking） |
| 10 库结构 | missing-root-container、dependency-version-unlocked、unwired-behavior-primitive（blocking）；missing-examples、escape-hatch-undocumented、unknown-behavior-primitive（warning） |
| 11 目标能力 | target-capability-missing（blocking）；target-capability-downgrade、unmigrated-escape-hatch（warning） |

交互组件口径：有事件/点击区且角色非 container/text/image（容器委托子
组件，自身按下/聚焦长相不强制；卡片据此不报 blocking）。

迁移口径：`drawlib.migrate(library, components)` + CLI `migrate <path>
[--out dir]`（不给 --out 只出报告不写盘）。只补缺省不改语义：库头补
icons/dependencies/examples/budgets/preview 空容器（不臆造示例/预算/
预览能力，完整性继续提示）+ focusOrder 按清单序派生；组件补
variantAxes/variantOverrides/escapeHatches 空集、behaviors（交互派生
tap）、semantics focusable/stableId 派生、动画 loop count 1 +
reducedMotion final、种子帧 born seed。报告 changes 逐项
{path,field,default,reason}；未知字段原样保留（构造样本实证）；P0
fixture 迁移后 validate 过、求值与迁移前逐命令一致、再迁移 changes
为空（幂等）。

残差：① 文字 overflow/maxLines/letterSpacing 只进命令声明，截断排版
本身不在求值口径内（适配器/编辑器呈现面判定）；② instance 阴影按
rect 多边形发 shadowPath，不逐子图层；③ born clip 无独立几何语义
（靠 seed 携带，fade 靠 opacity 插值）；④ 完整性项 3 的拉长/压扁只查
overflow+preview 声明，未做多尺寸求值溢出实测；⑤ 真机/设计器帧对照
不在本路范围，等协调者集成判定。

## 4. 集成定版（协调者复核，2026-12-25）

协调者独立复跑（非转述子任务数字）：
- 一致性套件 `tests/run_checks.py`：**129/129 通过**（P0 旧 51 保留 + P1 新增 78）。
- 编辑器副本单测：g++ 零警告编译，带真实 minilib **149 checks/0 failures**。
- 中立 grep：minilib/ 对 aster/.t/绳包/HUI/TieDirect 零命中。
- 令牌跟随（drawlib 真实求值，非生成侧等价计算）：改 light.primaryDeep
  #1D4FB8FF→#FF0000FF，云朵按钮渐变 stops 与卡片嵌套实例渐变 stops 同步变；
  改母版云朵锚点，卡片嵌套命令 points 变（母版跟随成立）。
- minilib 完整性：无 blocking；1 warning（badge 点击区 116×28 <44，具名保留）。
- 卡片求值 14 条命令含 3 条 shadowPath；徽标 selected 与 normal 命令不同。
- 四包 sha256 与文件名哈希后缀一致（协调者 sha256sum 复核）。

P1 验收逐条（主机轮口径）：
1. 改令牌/母版全库引用帧对照跟随：**主机已证**（求值命令级 + 路 B 生成侧
   24/24 带色/像素差证据）；构建帧对照待真机判定。
2. 完整性校验 §8.6 全 11 项逐项缺项样本具名命中：**主机已证**（套件内，
   code 表见 §1；编辑器侧子集+not_checked 具名见 §3）。
3. 旧 schema 迁移报告：**主机已证**（drawlib/1 fixture→1.1，报告逐项、
   未知字段保留、迁移前后求值一致、幂等，套件内）。
4. 渐变/阴影双载体参考适配器同算法、假适配器同步实现：**主机已证**
   （生成+构建+套件）；真机像素（分带接缝/阴影形态）待判定。
5. 多组件/嵌套/变体/图标集/动效命名集/全状态/拉伸锚点：**主机已证**
   （迷你库三组件+样本引用构建双载体正式包 verify 过、strings 10 串全 0、
   绳包带 lib.json、逃生口哈希不变）。

判定包（sample-app/build/，待用户批准拿锁判定）：
- 正式安卓窗口 drawn-p1-sample-activity-153637ef.apk 54,559 B
- 正式安卓原生窗口 drawn-p1-sample-native-8dca8eeb.apk 67,565 B
- debug 安卓窗口 drawn-p1-debug-activity-be18fa22.apk 54,680 B
- debug 安卓原生窗口 drawn-p1-debug-native-43299e6e.apk 67,723 B
判定计划（批准+拿真机判定互斥锁后，Tailscale SSH、虚拟屏、不抢主屏、
验完清理恢复同 P0 口径）：双载体渐变/阴影帧与设计器同档帧并排、卡片
340dp 拉伸锚点、徽标选中切换、云朵五档进度+变体、点击计数、亮暗；
宿主设计器多组件面板发现（须先合并 editor-p1 副本回 TieHuxer 并构建宿主，
避让编辑器 P1 并行线）；正式包 strings 复验。亲测项单列：真手指手感、
动画流畅、绘制画布手感。

残差/未核实：真机像素未判（渐变分带接缝、阴影、嵌套命中、拉伸）；
letterSpacing 安卓忽略、overflow 运行时未截断折行（命令声明已进）；
嵌套实例不单独命中；hover/focused 靠属性外部设定；编辑器副本未合并回
TieHuxer（五项待办 §3）、包围盒宿主接线未做；安卓 inset、原生字形裁切、
基本库置窗口布局待办同 P0 残差。分支：drawn-component 非 git 仓，产物
落盘；Aster 编译器零改动（复用 drawn-p0 worktree 构建产物）；未合 main、
未推送、未改载荷、未碰并行线。

## 5. 真机判定（2026-12-25，用户批准拿锁跑）

包与路线：样本 debug 小包 scp 传手机（最终版安卓窗口
`drawn-p1-debug-activity-19358ab6.apk` 58,668 B、原生
`drawn-p1-debug-native-01824a81.apk` 72,375 B）；正式包带修复重建
`drawn-p1-sample-activity-244bb2b7.apk` 54,561 B /
`drawn-p1-sample-native-2919e2f5.apk` 67,325 B，strings 10 串双包全 0。
宿主隔离构建 `TieHuxer-drawn-p1-f6727741.apk` 33,714,203 B
sha256 f6727741…f451（host-src-p1 副本合并 editor-p1 + §3 待办
②③④⑤判定必需面，未改 TieHuxer 工作树/dist/载荷；单测 drawn
149/0、designer 136/0、designer_ui 190/0），大包文件存储中转+
手机下载 sha 核对装机。锁：多轮排队避让 HUI device122/123/124、
TieHuxer 编辑器/载荷判定，虚拟屏，主屏 Aura 未抢。

样本双载体（帧 `judge-frames/p1-device/{act,nat}-*.png`，像素分析
`analyze_p1.py` **44/44 PASS**，明细 `judge-frames/p1-device/analyze.txt`）：
渐变方向/接缝（act seam jump 6.4 mono 0.98、nat 15.3/0.96）、
云朵+卡片阴影、嵌套像素、拉伸锚点（cloud_l 73.3/tag_r 358.5/
gap 71.8dp 双载体一致）、按下态、徽标选中切换、点击计数、
进度五档面积、亮暗令牌全 PASS。状态集悬停/聚焦/禁用靠设计器
属性设定判定（见下），样本内按下/选中真机成立。

设计器（帧 `p1d_*.jpg`，**15/15 PASS**）：三组件面板发现
（添加根容器/云朵按钮/徽标/卡片）、添加卡片嵌套实际预览
（蓝 4332px）、包围盒修复帧（蓝 bbox 宽 324dp，P0 云朵约 37dp）、
绘制模式实际预览、多组件切换 cloud-button/badge/card、状态六态
循环、变体 size/tone、尺寸预览、完整性面板（error 0 warning 2
未判 5 具名）、改令牌 primaryDeep→#FF0000FF 全库跟随
（红 6925→7706、蓝 5250→4367）。并排对照
`judge-frames/p1-device/contact-p1.png`（参考/安卓/原生 +
设计器模式/画布卡片/改令牌后）。

失败与修复（旧 FAIL/新 PASS）：
- 样本 pm install 从 /sdcard fuse 被 SELinux 拒（system_server
  无权读），改 adb install 流式安装后双载体 PASS。
- 渐变 24 带真机条纹（seam jump 27.6）；72 带后安卓仍 mono
  0.65（相邻带 AA 边缘双重覆盖），适配器内核渐变带模式下安卓
  关 AA（描边盖外缘）后 mono 0.98。套件复跑 129/129，逃生口
  哈希不变，正式包带修复重建（上）。
- 改令牌首判 FAIL：primary 在常态未被引用无视觉变化 + 键盘
  顶起布局点偏；改判 primaryDeep 并收键盘后 PASS（判定口径修，
  产品无改）。
- 原生 light 帧出现动画未完（约 80% 尺寸，4s 等待后全尺寸；
  prog-100 帧双载体同尺寸同锚点），原生帧时钟残差具名。

P1 验收定版：1 改令牌/母版跟随 **已证**（主机求值+设计器改
令牌真机帧）；2 完整性 §8.6 全项 **已证**（主机逐项+设计器
面板）；3 旧 schema 迁移 **已证**（主机）；4 渐变/阴影双载体
**已证**（真机像素 44/44）；5 多组件/嵌套/变体/图标/状态/
拉伸锚点 **已证**（样本+设计器真机）。

清理核实：样本每载体判后卸载（pkg_after 空）；宿主恢复
TieHuxer 当时最新判定包 editorp0-debug-80d8a698（sha 核对
install Success，未退旧；其后 TieHuxer 线自行装载荷判定包）；
drawn-minilib/drawnjudge/drawnjudge-src/DrawnJudgeP1 全删 ls
复核；night mode no；主屏 Aura；adbd tcp 恢复 -1（getprop
复核）；锁已释放。无残差。

残差/亲测：原生出现动画帧时钟（light 帧未完）、原生字形裁切、
letterSpacing 安卓忽略、overflow 运行时未折行、嵌套实例不单独
命中、hover/focused 靠属性设定、安卓 inset 未判、基本库置窗口
布局待办；真手指手感/动画流畅/绘制画布手感未判。未合 main、
未推送、未改载荷；editor-p1 合并回 TieHuxer 仍待办（副本
host-src-p1 含判定必需面实现可供合并参考）。
