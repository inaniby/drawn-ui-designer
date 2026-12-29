# drawlib 中立模型 schema（drawlib/1、1.1、1.2 与 1.3）

状态：P3 定版（2026-12-26）。真相是中立模型，各目标源码为适配器生成物
（DESIGN §7）。schema 次版本演进：`drawlib/1` 为 P0 子集，`drawlib/1.1`
加字段/图元（渐变、阴影、状态集、变体轴、嵌套实例、图标集、拉伸锚点、
文字样式跟随、动效循环、库级声明），`drawlib/1.2` 加行为原语状态面
（布局/滚动/焦点/选择/值拖动/手势/浮层/状态机/进度与位置绑定、毛玻璃
backdrop、`expanded` 状态），`drawlib/1.3` 加文本编辑状态面（textEdit
光标/选区/组词/剪贴板/撤销/校验、textbox 角色、根容器 inset 与键盘
避让、对话框焦点陷阱）。校验接受四个版本；迁移工具把 1 显式经
1.1、1.2 升 1.3 并出报告（§8）。未知字段往返原样保留，不得静默丢弃
或兜底。画笔系统为加性扩展（不升大版本，见 §4.1）：旧模型无画笔字段时
行为不变，新字段在旧工具按未知字段往返保留。
模型无任何目标专属字段。

## 1. 文件形态

目录包 + 规范化 JSON（DC-10）：

```
<库目录>/
  library.json            库头/令牌/文字样式/动效/图标/能力/根容器
  components/<id>.json    每组件一文件，文件名 = 组件 id
  assets/                 图片等资源（可缺）
```

规范化（工具 canonicalize 子命令）：键序固定（sort_keys）、浮点保留
3 位小数、紧凑分隔符、UTF-8 原样输出中文。规范化幂等；未知字段保留。

坐标：逻辑单位（dp 等价），原点为组件左上，y 向下。颜色：`#RRGGBB` 或
`#RRGGBBAA`。中立 id：`^[a-z][a-z0-9-]*$`；显示名可为中文。

## 2. 库头字段（library.json）

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `schema` | string | 是 | `drawlib/1`、`drawlib/1.1`、`drawlib/1.2` 或 `drawlib/1.3` |
| `id` | string | 是 | 中立库 id |
| `name` | string | 是 | 显示名 |
| `version` | string | 是 | 库版本（语义化） |
| `author` | string | 否 | 作者 |
| `tokens` | object | 是 | 主题族 → 令牌名 → `#RRGGBBAA`；至少 `light`，完整库须含 `dark` 且令牌齐 |
| `textStyles` | object | 否 | 样式名 → `{fontSize, fontWeight?, lineHeight?, colorToken?, letterSpacing?}`；colorToken 为默认文字色令牌，letterSpacing 随字号缩放 |
| `motions` | object | 否 | 动效名 → `{type:"bezier",points:[x1,y1,x2,y2]}` 或 `{type:"spring",stiffness,damping}`（damping 为阻尼比 ζ，stiffness 为 ω²） |
| `icons` | object | 否（1.1） | 图标名 → `{viewBox:[w,h], layers:[path 图层]}`；图标图层同 §4 path 图层 |
| `capabilities` | object | 否 | `{required:[能力id], optional:[能力id]}`，见 §5 |
| `components` | string[] | 是 | 组件 id 清单，顺序即面板顺序 |
| `root` | object | 完整性必需 | `{id, name?, insets?{top,bottom,left,right}, keyboardAvoidance?:resize\|pan\|none（缺省 resize）, darkMode?:follow\|light\|dark（缺省 follow）}` 根容器声明（1.3 扩 inset/避让/深色）；缺失为完整性阻断项，未知字段保留 |
| `dependencies` | array | 否（1.1） | `[{id, version}]`；完整库 version 须锁定（无范围符号） |
| `examples` | string[] | 否（1.1） | 示例组件 id 清单 |
| `focusOrder` | string[] | 否（1.1） | 可聚焦组件焦点遍历顺序，不得重复/引用未知组件 |
| `budgets` | object | 否（1.1） | `{maxLayers, maxVertices, maxShadowArea, maxBackdropArea}` 性能预算，超限警告 |
| `brushes` | array | 否 | 画笔定义数组（§4.1），id 库内唯一；工程内自制画笔存此，全局画笔由画笔包加载合并进来 |
| `preview` | object | 否（1.1） | `{themes, states, scrub, sizes, longText}` 布尔能力声明 |
| `palette` / `recentColors` | string[] | 否（C4） | 工程级色板/最近颜色（`#RRGGBBAA` 数组），编辑器数据，导出忽略；非法具名 `bad-palette`/`bad-recent-colors` |

## 3. 组件字段（components 目录下每文件）

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `schema` | string | 是 | `drawlib/1`、`drawlib/1.1`、`drawlib/1.2` 或 `drawlib/1.3` |
| `id` / `name` | string | 是 | 中立 id / 中文显示名 |
| `designSize` | [w,h] | 是 | 设计尺寸，作者在此尺寸绘画 |
| `properties` | array | 否 | `[{id,type,default}]`；type ∈ text/number/boolean/colorToken/enum/image/icon；enum 另含 values |
| `events` | array | 否 | `[{id}]` |
| `states` | string[] | 是 | 状态集，须含 `normal`；全集 normal/hover/focused/pressed/selected/expanded/disabled（合并序同此，expanded 在 selected 与 disabled 之间） |
| `layers` | array | 是 | 图层，顺序即绘制顺序，见 §4 |
| `stateOverrides` | object | 否 | 状态名 → 图层 id → 字段覆盖表（fill/stroke/opacity/visible/blend/fontSize 等；paint 整体替换，描边未给 width/dash/cap/join/align 时保留基础值） |
| `variantAxes` | array | 否（1.1） | `[{id, values:[...], default}]`，default 须在 values 内 |
| `variantOverrides` | object | 否（1.1） | 轴 id → 取值 → 图层 id → 字段覆盖表 |
| `hitAreas` | array | 否 | `[{follow:图层id,event}]` 跟随形状（path/渐变层/icon/instance/text/image 均可），或 `[{rect:[x,y,w,h],event}]` 矩形 |
| `animations` | array | 否 | 见下 |
| `behaviors` | array | 否（1.1） | `[{id?, primitive, params?, property?, event?, stateMap?}]` 行为原语声明，见下 |
| `stateMachine` | object | 否（1.2） | `{initial, transitions:[{from,to,trigger,animation?,guard?}]}` 列表式状态机（DC-8）；from/to 为状态名或自定义状态名（由使用处定义），自定义状态可有 stateOverrides，合并序在 expanded 与 disabled 之间 |
| `escapeHatches` | array | 否（1.1） | `[{id, description?}]` 手写逻辑逃生口挂点清单 |
| `semantics` | object | 交互组件必需 | `{role, label?, labelFrom?, valueFrom?, valueText?, focusable?, stableId?}`；role ∈ button/switch/slider/text/image/container/checkbox/radio/tab/listItem/list/custom/textbox（1.3）；textbox 的 valueFrom 指向文本属性；labelFrom/valueFrom 为属性 id，valueText 可含 `{value}` 占位；expanded 语义靠状态播报；stableId 为语义桥稳定标识 |

动画：`{id, trigger, durationMs, motion, layoutMode, loop?, reducedMotion?,
progressBinding?, keyframes}`。progressBinding（1.2）为
`{property,min,max}` 或 `{behavior}`（恰有其一）：求值 progress 缺省时由
属性值或行为状态归一化定进度（scrub），min/max 缺省 0/1，布尔属性按
0/1；未知属性/行为具名。
trigger 为中立触发名（如 `appear`）；motion 引库头 motions 名，不存在校验具名
`unknown-motion`；layoutMode ∈ `finalSize`（占最终尺寸，默认，DC-5）/
`participate`（参与布局）。loop 为 `{count:正整数|"infinite"}`；
reducedMotion ∈ `final`（减少动效时直接终态）/`none`。
关键帧：`[{at:0..1, layers:{图层id:{seed:[x,y],born?}|{rest:true}|{opacity:v}}}]`，
at 升序。seed 表示该帧图层所有顶点收拢于种子点（点→形状，DESIGN §5.4）；
born ∈ `seed|clip|fade`（fade 帧未给 opacity 时按 0 插值）。

行为原语（behaviors 条目 id 缺省取 primitive，同组件内 id 唯一；
property/event 在条目顶层，引用须已声明；stateMap 为状态名映射表）：
primitive ∈ tap/press/focus/layout/scroll/select/valueDrag/gesture/
overlay/rootContainer/textEdit（1.3），legacy drag 已知、legacy
input 映射 textEdit（不再未接线阻断）。参数面：

- layout：`{direction:column|row|stack|grid, gap, padding(数或[上,右,下,左]),
  align:start|center|end|stretch, justify:start|center|end|spaceBetween,
  columns(grid), items:[图层id]}`，另可带 rect 限定容器区（缺省设计尺寸）。
- scroll：`{axis:vertical|horizontal|both, viewport:[x,y,w,h],
  contentSize:[w,h], itemSize(数或[宽,高]), itemCount, overscan(逻辑单位
  外扩), items:[图层id], virtual?}`；itemSize 与 itemCount 齐备时缺省
  虚拟化。
- focus：`{order:[图层id], group, wrap}`（wrap 缺省真）。
- select：`{mode:toggle|single|multiple, group, value}`；single 时
  value 为本项标识、property 为当前选择，同 group 互斥。
- valueDrag：`{min,max,step, axis:horizontal|vertical|path, pathLayer,
  trackLayer}`；axis 为 path 时 pathLayer 必需，沿路径弧长映射。
- gesture：`{kinds⊂tap|longPress|drag|swipe|pinch, longPressMs,
  swipeThreshold}`。
- overlay：`{kind:popup|dialog|drawer|tooltip, anchor(图层id), modal,
  dismissOnOutside, dismissOnBack, focusTrap?, content:[图层id], open?}`。
  dialog 且 modal（缺省真）时焦点陷阱：Tab/Shift-Tab 与 focusNext/
  focusPrev 只在 content 图层内环（focusTrap 为假时不陷阱）；drawer
  的 dismissOnBack 缺省真。
- textEdit（1.3）：`{multiline?(缺省假), placeholder?, maxLength?
  (正整数码点数), inputType?:text|number|password|email|phone|search
  (缺省 text), action?:done|next|search|send|none(缺省单行 done/
  多行 none), readOnly?(缺省假), textLayer(文本图层 id，必填),
  initialText?, validate?:{required?,minLength?,pattern?},
  submitEvent?}`；property 为文本属性、event 为 change 事件（条目
  顶层，同 select 口径），submitEvent 须为已声明事件。pattern 为
  正则字符串，求值面按 fullmatch 同口径校验（不留残差）；空文本且
  非 required 时跳过 minLength/pattern。

参数形态/枚举/引用错误校验具名 `bad-behavior-params` 等（§7）。

## 4. 图层

通用：`{id, kind, name?, locked?, blend?, opacity?(0..1,默认1), visible?,
shadow?, constraints?, positionBinding?}`（name/locked/blend 为加性扩展，
不升大版本，旧工具按未知字段往返保留）。

显示名与锁定（编辑语义）：`name` 为图层显示名（非空字符串，缺省由编辑器
以 id 呈现），`locked` 为布尔锁定标记（缺省假，锁定图层在编辑器内不可
选中/移动/删除）；两者不影响求值与导出，导出忽略但模型往返（规范化/迁移/
旧工具读写）原样保留。形态错误校验具名 `bad-name`/`bad-locked`。

混合模式：`blend` ∈ `normal|multiply|screen|overlay`，缺省 `normal`；
非法值校验具名 `bad-blend`。状态/变体/实例覆盖可改 blend（覆盖表同查）。
求值时图层有效 blend 非 normal，其绘制命令带 `blend` 键（§6）；渲染面
按公式与底色混合（multiply 源×底、screen 反相乘、overlay 按底色明暗
二选一，均为逐通道 0..1 归一），源 alpha 仍乘 opacity 后与底色合成。
阴影、毛玻璃 backdrop 与文本编辑选区/光标/组词下划线不混合（恒 normal）；
instance/icon 外层 blend 作用于无自有 blend 的子命令，子层自有 blend
优先；隐藏层不发命令。

位置绑定（1.2）：`positionBinding:{property,min,max,pathLayer}`，图层包围盒
中心沿 pathLayer 路径弧长按属性值在 min..max 间归一化定位（滑杆/开关拇指）；
开放路径不闭合、闭合与参数形含回边；未知属性/路径图层具名。

阴影（1.1）：`shadow:{dx,dy,blur,token|color,opacity?}`，求值在该图层填充前
发 shadowPath 命令，dx/dy/blur 随尺寸缩放。

约束（1.1）：`constraints:{anchor:{left,right,top,bottom}, stretchX:[a,b],
stretchY:[c,d]}`。stretch 为设计坐标区间：区内拉伸、区外保形平移，优先于
anchor。anchor 逐轴：双边拉伸（整体缩放）、单边保偏移与尺寸（近边不变、
远边平移）、无边居中跟随（平移半差）。无 constraints 时整体非等比缩放。

| kind | 字段 | 说明 |
|---|---|---|
| `path` | `shape`, `fill?`, `stroke?`（至少其一）, `brush?` | 自由路径或参数形（DC-4 保留参数）；带 `brush` 时为笔画图层（§4.1） |
| `text` | `slot?`, `bind?`(属性id), `text?`(固定文本), `style`, `align`(left/center/right), `rect`, `fill?`, `fontSize?`(覆盖样式字号), `overflow?`, `maxLines?` | 文字槽；bind 优先于 text；无 fill 时用样式 colorToken；overflow ∈ ellipsis/clip/wrap/shrink |
| `image` | `asset`, `fit`(cover/contain/stretch), `rect` | 资源引用 |
| `instance` | `component`(母版组件id), `rect`, `properties?`, `variants?`, `state?`(单名/列表), `overrides?`(图层id→字段) | 嵌套/母版实例（1.1）；求值递归展开并变换到 rect，母版改动全引用处跟随，overrides 优先于母版；引用成环校验具名 `instance-cycle` |
| `icon` | `icon`(图标名), `rect`, `fill?`, `stroke?` | 图标实例（1.1）；按 viewBox→rect 缩放展开，fill 覆盖图标图层填充（currentColor 口径） |

shape 三形：

- `{type:"path", anchors:[[x,y]...], handles?, anchorTypes?, closed:true}`：
  锚点序列；handles 与 anchors 等长，每项 `[[入控x,入控y],[出控x,出控y]]`
  绝对坐标或 null（直线段）。段 i 的控制点为 handles[i] 出控与
  handles[i+1] 入控。anchorTypes（加性可选）与 anchors 等长，值
  `corner|smooth|symmetric`，缺省 `corner`：仅编辑语义（拖动手柄的联动
  方式），几何真相仍是 handles，求值/导出只读 anchors/handles 不受其
  影响；不等长或非法值校验具名 `bad-anchor-types`，旧工具按未知字段
  往返保留。
- `{type:"roundRect", rect:[x,y,w,h], radius}`：参数形保留参数。
- `{type:"ellipse", rect:[x,y,w,h]}`。

paint（fill/stroke）：恰有 `token`（令牌名）、`color`（写死颜色，完整性
警告）、`gradient` 或 `backdrop` 之一；stroke 另含 `width`（逻辑单位）。
毛玻璃（1.2）：`fill:{backdrop:{blur, token|color, opacity?}}`，求值发
backdropBlur 命令（§6），tint 为令牌解析色 alpha 乘 opacity（缺省 0.45）。
渐变（1.1）：`{gradient:{type:"linear", angle:度, stops:[{at:0..1,
token|color}...]}}`，angle 0=左→右、90=上→下，stops 至少 2 个且 at 升序。
径向渐变（C4 加性）：`{gradient:{type:"radial", center?:[cx,cy],
radius?:r, stops}}`，center 为包围盒相对坐标 0..1（缺省 [0.5,0.5]），
radius 为包围盒长边比例（缺省 0.5，合法 (0,4]）；stops 至多 8 个
（`gradient-stops-too-many`），type 非 linear/radial 具名
`bad-gradient-type`，center/radius 非法具名 `bad-gradient-center`/
`bad-gradient-radius`。填充与描边均可渐变。
描边样式（C4 加性，stroke paint 字段，缺省 butt/miter/center/实线）：
`dash?:{on>0,off>=0,offset?}`、`cap?:butt|round|square`、
`join?:miter|round|bevel`、`align?:center|inside|outside`；非法具名
`bad-stroke-dash`/`bad-stroke-cap`/`bad-stroke-join`/`bad-stroke-align`，
样式字段出现在 fill 上具名 `stroke-style-on-fill`。

### 4.1 画笔（加性扩展）

形态选择：笔画 = `path` 图层加 `brush` 字段，不新增图层 kind。理由：
笔画本体就是一条路径（开放或闭合），复用 shape 的 anchors/handles、
fill 墨色、状态/变体覆盖、constraints、命中与动画种子帧，新增面只有
画笔引用与参数；新 kind 会把这套既有语义全部复制一遍。无 `brush`
字段的 path 图层行为与旧模型逐字节一致。

画笔定义（库级 `library.brushes` 数组条目，或笔画内嵌 `definition`）：

`{id, name, tipPath|motif, params?}`，恰有其一：

- `tipPath`：笔尖形状路径，shape 同 §4（type 为 path/roundRect/ellipse，
  path 须闭合），单位坐标：原点为笔尖中心，x 轴为行进方向，
  1 单位 = 画笔 size，坐标应在 -2..2、包围盒宽高为正。盖印时笔尖
  轮廓展平后按弧长重采样 32 点，旋转/缩放/平移到笔画上。
- `motif`：`{paths:[子形...]}` 图案笔（链条/缝线/藤蔓/星点一类），
  子形同 tipPath 口径，每印发出全部子形。
- `params`：参数面（缺省值/范围见 BRUSH-MODEL.md 参数表）：
  `spacing`（步进=size 的倍数）、`scatter`（散布）、`angleFollow`
  （0 固定 baseAngle、1 跟随切线）、`baseAngle`、`angleJitter`、
  `sizeJitter`、`taperStart`/`taperEnd`（起收笔渐细占弧长比例，
  和不大于 1）、`speedWidth`（正=快则细）、`pressureWidth`（压感调宽）、
  `opacity`、`flow`（单印流量）、`grain`（颗粒）、`softness`（软边）、
  `glow`（发光）、`stampCount`（每步进印数，喷枪/颗粒）。
  未知参数/越界校验具名，不静默钳制。

笔画图层 `brush` 字段：`{ref|definition, size?, params?, seed?,
samples?}`。恰有 `ref`（引用 library.brushes 的画笔 id，未声明具名
`unknown-brush`）或 `definition`（内嵌自制画笔定义，自包含可分享）；
`size` 缺省 16 逻辑单位；`params` 逐项覆盖画笔定义参数；`seed` 为
确定性伪随机种子（缺省由图层 id+画笔 id+size+全参数派生）；
`samples` 为绘制采样 `[{at:弧长比例 0..1 升序, pressure?:0..1,
speed?:逻辑单位/秒}]`，求值按 at 线性插值供速度/压感调宽。
笔画图层 shape 须为 path，fill 须恰有 token/color（墨色），
不带 stroke/shadow（宽度由 size 与参数决定，发光用 glow），
违反具名拒绝。状态/变体覆盖可改 `brush.params` 等子字段。

画笔包（加载/分享中立格式）：`{schema:"drawbrush/1", id, name,
version, author?, brushes:[画笔定义...]}`，JSON 文件。工具
load_brush_pack/validate_brush_pack/make_brush_pack/merge_brush_pack：
包合并进 library.brushes，id 冲突默认具名拒绝、replace 才替换。
内置预设包在 brushes/presets.json（毛笔/马克笔/铅笔/钢笔针管笔/
水彩/喷枪/粉笔/蜡笔/霓虹发光/图案链条·缝线·藤蔓·星点）。
自制画笔：画笔尖（tipPath）+ 调参（params）存为定义，工程内进
library.brushes，全局经画笔包导出/加载。

## 5. 能力 id 清单

能力 id 版本化发布，未知 id 校验具名报错（`unknown-capability`）。

| id | 含义 |
|---|---|
| `pathFill` / `pathStroke` | 路径填充/描边 |
| `textDraw` / `imageDraw` | 文字/图片绘制 |
| `hitShape` | 跟随形状命中 |
| `animationKeyframe` | 关键帧/种子点变形 |
| `semantics` / `semanticBridge` | 语义角色标签 / 语义桥 inspect |
| `gradientFill` / `shadow` | 渐变填充 / 图层阴影（1.1） |
| `nestedInstance` / `variantAxis` / `iconDraw` | 嵌套实例 / 变体轴 / 图标集（1.1） |
| `focusOrder` / `reducedMotionSignal` | 焦点顺序 / 减少动效信号 |
| `backdropBlur` / `imeComposition` | 毛玻璃 backdrop（1.2 真实现） / 输入法组合输入（1.3 真实现） |
| `textEdit` / `clipboard` | 文本编辑原语 / 剪贴板 copy·cut·paste（1.3） |
| `rootInsets` / `keyboardAvoidance` | 根容器 inset / 键盘避让 resize·pan·none（1.3） |
| `pathClip` / `scrollVirtualization` / `windowInsets` | 路径裁剪 / 滚动虚拟化 / 窗口 inset |
| `layoutContainer` / `scroll` / `focusTraversal` / `selection` | 布局容器 / 滚动 / 焦点遍历 / 选择（1.2） |
| `valueDrag` / `pathScrub` / `gesture` / `overlay` | 值拖动 / 沿路径 scrub / 手势 / 浮层（1.2） |
| `stateMachine` / `progressBinding` | 列表式状态机 / 进度绑定（1.2） |
| `brushStamp` | 矢量画笔盖印（§4.1，加性扩展） |
| `radialGradient` / `strokeStyle` | 径向渐变 / 描边样式（虚线/端点/连接/对齐，C4 加性） |

协商口径（§9.7）：库声明 required/optional；目标缺 required → 导出阻断
具名；缺 optional → 按预声明替代降级并在报告具名。不静默兜底。

## 6. 求值口径（一致性对照面，§9.1/§9.9）

纯函数：模型 + 状态（单名/列表）+ 变体 + 动画进度 + 实际尺寸 + 主题族 +
属性值 + 母版表 → 归一化命令序列。参考实现为工具 evaluate，假适配器独立
实现同口径（坐标容差 0.01 逻辑单位，颜色令牌解析后精确相等）。

- 覆盖序：基础 < 变体（轴声明序，缺省取 default）< 状态（列表按
  normal<hover<focused<pressed<selected<expanded<disabled 合并，
  自定义状态机状态在 expanded 与 disabled 之间）< 动画关键帧；
  instance overrides 在母版变体/状态之后（优先于母版）。
- 路径展平（贝塞尔）后按弧长重采样 **N=64** 闭合顶点，起始点为首锚点；
  参数形同样重采样（展平密度椭圆 288 段、圆角每角 48 段）。种子帧所有
  顶点 = seed；进度 p 先经动效缓动，再在关键帧间线性插值顶点与 opacity。
  reducedMotion=final 且求值声明减少动效时直接取终态。
- 尺寸变换：无 constraints 时 x/y 分别按 actual/design 非等比缩放；
  有 constraints 时逐轴按 §4 映射。字号随文字 rect 高度比缩放（图层
  fontSize 覆盖优先于样式），描边宽随映射包围盒两轴比均值缩放；
  opacity 乘入颜色 alpha（instance 整体 opacity 乘入子命令）。
- instance：子组件以 rect 尺寸求值（properties/variants/state/overrides
  传入）后平移到 rect 原点；icon：图标图层按 viewBox→rect 变换后展开。
- 令牌按引用方主题解析（DC-7）：引用方令牌表优先，库默认表兜底；
  缺失具名报错 `missing-token`（含令牌名/主题族/图层）。文字样式
  colorToken/letterSpacing 与令牌改动在引用处求值跟随。
- 命令序列：`{op:"shadowPath",points,dx,dy,blur,color}`（填充前）、
  `{op:"fillPath",points,fill}`、`{op:"fillGradient",points,angle,
  stops:[{at,color}]}`、`{op:"strokePath",points,width,stroke}`、
  `{op:"strokeGradient",points,width,angle,stops}`（径向渐变命令改带
  `type:"radial",center:[实际x,实际y],radius:实际半径` 且无 angle；
  描边命令非缺省样式另带 `dash:{on,off,offset}`/`cap`/`join`/`align`
  键，虚线长度随描边缩放比缩放，缺省不带键）、
  `{op:"drawText",text,rect,fontSize,color,align,letterSpacing?,
  overflow?,maxLines?}`、`{op:"drawImage",asset,rect,fit,opacity}`、
  `{op:"backdropBlur",points,blur,tint}`（blur 随尺寸缩放）、
  `{op:"clipRect",rect}`/`{op:"clipEnd"}`（滚动裁剪包围）、
  文本编辑（1.3）`{op:"selectionRect",rect,color}`、
  `{op:"compositionUnderline",rect,color}`、
  `{op:"caretRect",rect,color}`（drawText 后按此序发；placeholder
  时 drawText 带 `placeholder:true`）；图层 blend 非 normal 时其
  fillPath/fillGradient/strokePath/strokeGradient/drawText/drawImage/
  brushStamp 命令另带 `blend` 键（normal 不带键，shadowPath/backdropBlur/
  selectionRect/compositionUnderline/caretRect 不带），根命令（顶层求值最先发，
  instance 子求值不重复）`{op:"rootInsets",insets,keyboardAvoidance,
  darkMode}`（声明 insets 时）、`{op:"brushStamp",brush,index,center,size,angle,paths,color,alpha,
  softness,grain,glow,glowRadius}`（笔画图层逐印发出，paths 为笔尖/
  图案子形轮廓点列，color 已含 alpha 乘子、alpha 为所乘因子，
  softness/grain/glow 为渲染面参数，盖印算法口径见 BRUSH-MODEL.md：
  步进 spacing*size 补末点、LCG 确定性散布/抖动、渐细 sqrt 曲线、
  速度/压感宽度公式，双实现逐命令一致），`{op:"rootResize",keyboardHeight,
  width,height}`、`{op:"rootPan",dy,keyboardHeight}`。
  颜色均为 `#RRGGBBAA` 精确值；points 为实际尺寸空间，闭合（末点连回
  首点，不重复首点）。
- 命中：点击区 follow 时按当前进度形状射线法判定，path/渐变层跟随路径、
  icon 跟随图标路径、instance 跟随子组件绘制形状、其余跟随 rect；
  rect 点击区按缩放后矩形。
- progress 缺省 = 静止形（带 progressBinding 的动画除外，见 §3）；
  动画占位默认 finalSize（布局尺寸恒为终态）。
- 行为状态面求值：`evaluate(..., behavior_state=None, properties=None)`
  （props 为 properties 旧名，properties 优先；behavior_state 缺省取
  behavior_initial_state，属性值口径为默认值 < 行为状态回写 < props <
  properties）。layout 计算 items cell 并变换图层（rect 类换 rect、
  path 类包围盒仿射映射到 cell；column/row 主轴自然尺寸加 gap、
  justify 定分布、align 定交叉轴缺省 stretch；stack 的 start 保留
  设计位置、stretch 拉满；grid 按 columns 均分格）；scroll 按
  behavior_state 中该行为 offset（钳制到 contentSize 与 viewport 之差、
  非滚动轴归零）平移 items 并以一对 clipRect/clipEnd 包围，虚拟化时
  只发与 viewport 加 overscan 相交的条目；overlay 关闭不发 content
  图层命令、打开时 content 最后发；positionBinding 按属性值平移图层；
  progressBinding 定进度。textEdit 的 textLayer 文本由
  behavior_state 覆盖（缺省 initialText/属性默认值；显式 props/
  properties 属性值优先于初始文本，显式 behavior_state 文本最
  优先）；空文本且无组词发 placeholder（placeholder 令牌、次选
  muted 令牌、再降图层色 alpha 一半）；password 掩码 `•`（播报
  同样掩码）；聚焦（focused 状态/focus 行为指向该层/组词中）发
  caretRect，选区非空发 selectionRect，组词发
  compositionUnderline。坐标为文字度量桩口径（具名）：ASCII 码点
  宽 0.6 倍字号、非 ASCII 宽 1.0 倍字号，另加 letterSpacing，
  按换行分行、行高为字号乘样式 lineHeight（缺省 1.25），align
  定行内起点，不做自动换行/溢出裁剪；selection/caret 颜色取
  selection/caret 令牌，缺失降图层色 alpha。根键盘避让：
  behavior_state 的 root 键 `{keyboardHeight, insets?}`，
  keyboardHeight 大于 0 时 resize 发 rootResize（height 为实际
  高减键盘高）、pan 发 rootPan 且内容命令实际 y 上移键盘高
  （渲染方不得重复平移）、none 不发避让命令。
- 行为纯函数（参考与假适配器同口径独立实现）：behavior_initial_state、
  apply_behavior_event（事件到新状态、emitted 列表与
  announcement{role,label,value,state}，不修改入参状态）、
  layout_rects、scroll_visible_range（虚拟窗口条目区间，overscan 为
  逻辑单位）、value_from_point（直线按 trackLayer 包围盒、path 沿弧长
  最近点占比，均按 min/max/step 钳制吸附）、focus_traversal/next_focus
  （wrap 缺省真）。behavior_state 以行为 id 为键：scroll 的 offset、
  overlay 的 open、select 的 selected/value、valueDrag 的 value、
  focus 的 focused/index、gesture 的 last、tap/press 的 pressed、
  textEdit 的 `{text,caret,selStart,selEnd,composing,undo,redo,
  valid,error}`（索引为 Unicode 码点，平台桥负责与 UTF-16 索引
  转换；text 含组词串，composing 为 null 或
  `{start,end,text}` 区间在 text 内；error 为
  required/minLength/maxLength/pattern 或 null），stateMachine
  键的 current，root 键的 keyboardHeight。事件形为
  `{type:tap|press|select|value|scroll|focusNext|focusPrev|focus|
  overlayOpen|overlayClose|gesture|transition|key|textInsert|
  textDelete|setSelection|compositionStart|compositionUpdate|
  compositionCommit|compositionCancel|clipboard|undo|redo|submit,
  behavior?, value?, item?, point?, offset?, delta?, kind?,
  trigger?, to?, target?, text?, dir?, start?, end?, op?, key?}`。
  文本事件口径：textInsert 替换选区（单行剥换行），textDelete
  按 dir 删选区或一码点，setSelection 钳制并归一化序，组词中
  backspace 先改组词串不删正文，compositionCommit（可带 text）
  替换组词区间并进 undo（组词本身不进，undo/redo 栈上限 64，
  新编辑清 redo），compositionCancel 删组词串，clipboard 的
  copy/cut 经 emitted clipboard 条目回传选中文本、paste 插入
  事件 text（缺文本具名拒绝 emptyClipboard），maxLength 截断
  emitted 带 `truncated:true`，readOnly 拒改 emitted 带
  `rejected:"readOnly"`（copy 与 submit 仍可），submit emitted
  带 valid/error/action。key 扩 backspace/delete/home/end/
  selectAll/copy/cut/paste/undo/redo 与方向键编辑（多行 up/down
  移行、单行 enter 为 submit、多行 enter 为换行、back 先取消
  组词再关浮层）；emitted 条目为
  `{event, behavior, value, property?, ...}`。

## 7. 完整性校验（§8.6 全 11 项）

工具 completeness 子命令，分 blocking/warning，全部具名
（code + 组件 + 定位）。可选目标参数：target_capabilities（目标能力集）、
target_primitives（目标已接线行为原语集）、migrated_escape_hatches
（目标已迁移逃生口 id 集）；不给则对应目标项不查。交互组件 = 有事件/
点击区且语义角色非 container/text/image（容器把交互委托给子组件）。

| 项 | code | 级别 | 条件 |
|---|---|---|---|
| 1 状态齐全 | `missing-pressed-state` / `missing-disabled-state` / `missing-focused-state` | blocking | 交互组件缺按下/禁用/聚焦态长相 |
| 1 | `missing-hover-state` / `missing-selected-state` / `missing-expanded-state` | warning | 声明了悬停/选中/展开态但无长相覆盖 |
| 2 深浅令牌 | `missing-dark-token` / `missing-light-token` | blocking | 令牌缺暗/亮色值（含渐变停靠点、阴影、样式 colorToken 引用） |
| 2 | `hardcoded-color` | warning | 图层/覆盖/图标写死颜色未引令牌 |
| 3 尺寸长文字 | `missing-text-overflow-policy` | warning | 文字图层无 overflow 策略（长/空文字、压扁截断口径未声明） |
| 3/10 | `missing-preview-declaration` | warning | 无 preview 能力声明 |
| 4 密度 | `density-stroke-too-thin` / `density-text-too-small` | warning | 描边宽 <1 或字号 <10 逻辑单位 |
| 5 无障碍 | `missing-semantics-role` / `missing-semantics-label` | blocking | 交互组件缺角色/标签 |
| 5 | `hit-area-too-small` | warning | 点击区任一维 <44 |
| 5 | `focus-order-missing-component` | warning | 可聚焦组件不在 focusOrder 声明内 |
| 6 焦点顺序 | `missing-focus-order` | warning | 有可聚焦组件但未声明 focusOrder |
| 6 | `duplicate-focus-order` / `unknown-focus-order-component` | blocking | focusOrder 重复（遍历成环）/引用未知组件 |
| 7 减少动效 | `missing-reduced-motion` | warning | 无限循环或大幅位移（种子点距图层中心超设计对角线一半）片段无 reducedMotion 替代 |
| 8 性能预算 | `budget-layers-exceeded` / `budget-vertices-exceeded` / `budget-shadow-area-exceeded` / `budget-backdrop-area-exceeded` | warning | 图层数（instance 展开计）/顶点数/阴影面积/毛玻璃面积超 budgets |
| 8 | `missing-backdrop-capability` | warning | 用 backdrop 但库未声明 backdropBlur 能力 |
| 8 | `missing-brush-capability` | warning | 用画笔但库未声明 brushStamp 能力 |
| 8 | `missing-radial-gradient-capability` / `missing-stroke-style-capability` | warning | 用径向渐变/描边样式但库未声明 radialGradient/strokeStyle 能力（C4） |
| 9 语义桥 | `missing-stable-id` | warning | 交互组件无 stableId |
| 9 | `duplicate-stable-id` | blocking | stableId 跨组件重复 |
| 10 库结构 | `missing-root-container` | blocking | 库无根容器 |
| 10 | `missing-examples` | warning | 库无示例声明 |
| 10 | `dependency-version-unlocked` | blocking | 依赖 version 缺失或含范围符号 |
| 10 | `escape-hatch-undocumented` | warning | 逃生口无说明，挂点清单不完整 |
| 10 | `unwired-behavior-primitive` | blocking | 声明行为原语目标未接线（给 target_primitives 时），阻断正式导出 |
| 10 | `unknown-behavior-primitive` | warning | 未给目标原语集时声明未知原语名 |
| 10 | `missing-behavior-property` / `missing-behavior-event` | blocking | 1.2 起 select/valueDrag/overlay 缺 property/event 绑定 |
| 10 | `missing-text-edit-layer` / `unknown-text-edit-layer` / `bad-text-edit-layer` | blocking | textEdit 缺 textLayer/引用未知图层/引用非文本图层（1.3） |
| 10 | `missing-text-edit-property` / `missing-text-edit-event` | blocking | textEdit 缺 property/event 绑定（1.3） |
| 10 | `missing-text-placeholder` | warning | textEdit 缺 placeholder（1.3） |
| 10 | `missing-textbox-label` | blocking | textbox 缺语义标签（1.3） |
| 10 | `missing-textbox-role` / `missing-textbox-value` | warning | 有 textEdit 但角色非 textbox / valueFrom 未指向文本属性（1.3） |
| 10 | `missing-text-edit-capability` | warning | 用 textEdit 但库未声明 textEdit/imeComposition/clipboard 能力（1.3） |
| 10 | `negative-root-inset` / `bad-root-insets` | blocking | root inset 负值/非数值（1.3） |
| 10 | `unknown-keyboard-avoidance` / `unknown-root-dark-mode` | blocking | keyboardAvoidance/darkMode 未知值（1.3） |
| 10 | `unknown-state-machine-state` / `unknown-state-machine-animation` | blocking | 状态机转移状态为空或引用未知动画 |
| 10 | `unknown-progress-property` | blocking | progressBinding 绑定未知属性 |
| 11 目标能力 | `target-capability-missing` | blocking | 目标缺必需能力 |
| 11 | `target-capability-downgrade` | warning | 目标缺可选能力，须具名降级 |
| 11 | `unmigrated-escape-hatch` | warning | 逃生口未迁移到目标（给 migrated_escape_hatches 时） |

结构校验 validate 与完整性分开：前者查字段形态/引用完整（schema、id、
图层 kind、shape、handles 等长、关键帧升序、渐变 stops、变体轴、instance
引用与成环、图标引用、constraints 区间、overflow、loop/reducedMotion/born、
motion 引用、库级声明形态、未知能力、behaviors 参数面与 id 唯一、
stateMachine/progressBinding/positionBinding 引用、backdrop 形态、
semantics valueFrom、textEdit 参数面、root inset/避让/深色、画笔定义/
笔画字段/画笔包等），后者查库是否完整。两者都不静默通过。

## 8. 版本规则与迁移（§9.8）

- schema 语义化版本：主版本破坏性变更，次版本加字段/图元/原语，
  修订只澄清。当前接受 `drawlib/1`、`drawlib/1.1`、`drawlib/1.2`
  与 `drawlib/1.3`。
- 迁移是显式动作：工具 migrate 子命令把 1 经 1.1、1.2 升 1.3
  并生成迁移报告（steps 列路径、changes 逐项列补了什么默认值与
  理由），不在保存时静默改写。迁移只补缺省字段、不改语义：1.1 步库头
  补 icons/dependencies/examples/budgets/preview 空容器与按清单序派生
  的 focusOrder，组件补 variantAxes/variantOverrides/escapeHatches
  空集、behaviors（交互组件派生 tap）、semantics 的 focusable/stableId
  派生值、动画 loop count 1 与 reducedMotion final、种子帧 born seed；
  1.2 步把 behaviors 条目 id 显式写出（缺省取 primitive 且唯一时）；
  1.3 步只显式写 schema 与 textEdit behaviors id，并把 legacy
  input 映射为 textEdit（id 为 input 时同步改，自定义 id 保留），
  不臆造 root inset/键盘避让/textLayer/绑定/stateMachine/示例/
  预算/预览能力。未知字段原样保留；迁移前后求值一致；迁移幂等。
- 旧编辑器读新模型：未知字段原样保留往返；未知图元/原语具名只读占位。
- 适配器声明支持的 schema 区间；模型超出区间导出阻断并具名所需版本。
- 新图元/原语/能力 id 进 schema 须带一致性套件用例。
