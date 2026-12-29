# P2 路C：编辑器行为组合面（TieHuxer 宿主 drawn_editor）

备份：`backup-p2-c/`（改前 5 文件）。只改 `drawn_editor.h/.cpp`、
`designer_page.cpp/.h`、`tests/drawn_editor_tests.cpp`；未改载荷、
未硬编码项目类型。原语表在 drawn_editor 通用面，宿主只渲染声明。

## 求值（DrawCmd 新种类 BackdropBlur/ClipRect/ClipEnd）
- backdrop：`fill.backdrop{blur,token|color,opacity}` → BackdropBlur
  命令（points 多边形、argb=tint alpha×opacity 缺省 0.45×图层
  opacity、backdrop_blur 随预览尺寸缩放）。
- layout：direction column/row/stack/grid、gap、padding 数或
  [t,r,b,l]、align/justify、columns；items rect 类换 cell、path 类
  包围盒映射到 cell、group 平移子层。`LayoutRects()` 公开。
- scroll：`behavior_state[bid].offset` 平移 items，ClipRect/ClipEnd
  包围连续 item 段；virtual（params.virtual 或 itemCount>0）只发与
  viewport+overscan（设计单位边距）严格相交的 item。
  `ScrollVisibleRange()` 按 itemSize 口径给可见下标区间。
- overlay：关闭不发 content（state.open 优先，其次绑定 property
  非零），打开 content 最后发。
- positionBinding：属性值（property_values 或声明默认）归一化后沿
  pathLayer 弧长定位图层包围盒中心。
- progressBinding：`EvalOptions.progress_set=false` 时由
  {property,min,max} 或 {behavior}（state.progress 或 value 按行为
  params min/max）定进度；显式 progress 优先。编辑器
  `use_progress_binding` 开关预览绑定进度。
- expanded：状态合并序 …selected<expanded<disabled。
- EvalOptions 新面：`behavior_state`（bid→Json）、
  `property_values`（属性 id→double）、`progress_set`。

## 行为组合数据面 API（drawn_editor 通用面）
- `BehaviorPrimitives()` 原语表 12 条：tap/press/focus/layout/
  scroll/select/valueDrag/gesture/overlay/rootContainer + legacy
  drag（已接线）/input（已知未接线 wired=false）。每条含 label、
  capability、needs_property/event、preview 声明
  （toggle-open/cycle-offset）、params schema（name/type/
  default/values；type=number/integer/boolean/string/enum/layer/
  layers/rect/size/padding/strings），参数集按 P2-CONTRACT 1.2。
- `DrawnEditor::Behaviors/AddBehavior/RemoveBehavior/
  SetBehaviorParam/SetBehaviorField`：添加填 schema 默认 +
  property/event 自动填首个声明（缺失留空待校验具名）、items/
  content/order 默认选中图层、id 唯一（缺省=primitive，冲突加
  序号）；改参校验 schema 内参数名+类型+枚举，Null 删参；未知
  存储字段（entry/params 内）编辑保存全保留，Save 回中立模型
  canonical JSON。
- stateMachine 列表读改：`StateMachine/SetStateMachine/
  SetStateMachineInitial/AddTransition/RemoveTransition`。
- `BehaviorInitialState()`、`BehaviorsOf()`、`BehaviorIdOf()`、
  预览状态 `SetBehaviorStateValue/BehaviorStateBool`。

## 校验新 code（对齐契约，error=blocking 除预算 warning）
budget-backdrop-area（budgets.maxBackdropArea，缺省 200000）、
backdrop-paint-conflict、missing-behavior-property、
missing-behavior-event（select/valueDrag/overlay）、
unknown-behavior-property、unknown-behavior-event、
duplicate-behavior-id、unwired-behavior（未知原语 + input）、
unknown-state-machine-state（initial/from/to 须声明状态：规范集/
states[]/stateOverrides 键，自定义名须在 states[] 声明且不再报
unknown-state）、unknown-state-machine-animation、
unknown-progress-property、unknown-progress-behavior、
unknown-position-property、unknown-position-path、
unknown-value-from。能力推断新增 layoutContainer/scroll/
focusTraversal/selection/valueDrag/pathScrub/gesture/overlay/
stateMachine/progressBinding/backdropBlur(fill.backdrop)。

## designer_page 最小 UI（插件面内）
- 状态循环加 expanded；「行为」开关开行为组合面板（画布下，
  实际预览仍渲染求值场景）。
- 面板全由原语表渲染：行为列表（点选/删除、声明 preview 动作
  浮层开/关、偏移+40 驱动 behavior_state）、添加原语按钮
  （wired 10 个）、参数循环+文本改参（数组逗号分隔）、
  property/event 循环接线、进度绑定开关。
- DrawSceneCmds 接新命令：BackdropBlur 以 tint 填充实际形状
  （真模糊是运行时画布事，几何为求值场景）；ClipRect/ClipEnd
  跳过完全在裁剪外的命令。

## 计数
- drawn 单测 295 checks / 0 failures（原 134，新增 161：每原语
  添加改参保存往返、求值命令、校验 code、未知字段保留、
  stateMachine 往返）。
- designer 133/0、designer_ui 190/0 不回归；designer_page.cpp
  用构建 include 集 host g++ -fsyntax-only 通过（宿主整包未构建、
  未真机判定）。

## 残差
- 宿主画布无裁剪 API 在用：部分相交命令整画（虚拟滚动求值层已
  裁剪）；BackdropBlur 预览为 tint 填充非真模糊。
- layout/scroll/overlay 只作用组件顶层图层（group 内 items 不
  参与）；多 layout 后者覆盖、多 scroll shift 累加 clip 后者胜。
- overscan 口径=设计单位边距（契约未定单位，待与 drawlib 对齐）。
- apply_behavior_event 等运行时纯函数不在本路（drawlib/适配器面）；
  编辑器只有求值+数据面。overlay modal 遮罩命令未发（运行时事）。
- 校验 code 名为本路按既有 kebab 风格定版，drawlib 侧 P2 未落地
  时无现成名可对，待协调者对齐。
