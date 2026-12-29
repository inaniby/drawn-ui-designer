# P2 契约冻结（协调者定版，2026-12-26）

## 原语抽取探针结论（布局+选择试抽）
- 布局：内核基类已有子表[32]/添加组件/测量/排布子组件（纵向居中写死 gap16），
  模型已有 instance rect+constraints。抽取=把方向/gap/padding/align/justify
  参数化进基类字段+生成期给组件内图层算 rect；不需新算法。成本低。
- 选择：基类已有内部选中/按下/悬停/聚焦+处理触摸（但窗口分发丢弃 move
  动作1，拖动类原语须先补 move 分发）；状态覆盖运行时分支已有。
  抽取=select 模式/property/event 接线+组互斥（窗口级注册表）。成本低。
- 推论其余原语同形：焦点=遍历序+聚焦字段；数值拖动=move 分发+值映射
  （沿路径=生成期烘焙路径点表最近点弧长）；滚动=偏移+裁剪+虚拟窗口
  （画布须加保存/恢复/平移/裁剪）；手势=触摸序列识别（长按靠帧时钟）；
  浮层=绘制序提升+遮罩+外点关闭（窗口级浮层表）。无成本异常，全量排期成立。
- 毛玻璃：原生光栅有像素表可真模糊已绘内容；安卓 Canvas 硬件画布读不到
  已绘像素，须整帧离屏 Bitmap（复用、尺寸变才重建）后读像素盒式模糊。
  假适配器转真实现（命令面 backdropBlur），不再具名缺失；imeComposition
  仍缺（P3）。

## schema drawlib/1.2（接受 1/1.1/1.2；迁移 1->1.1->1.2 显式报告）
- 状态集加 `expanded`（合并序 …selected<expanded<disabled）。
- 能力 id 加：layoutContainer/scroll/focusTraversal/selection/valueDrag/
  pathScrub/gesture/overlay/stateMachine/progressBinding（backdropBlur 已有）。
- behaviors 条目：`{id?, primitive, params?, property?, event?, stateMap?}`，
  id 缺省=primitive，同组件内 id 唯一。primitive ∈ tap/press/focus/layout/
  scroll/select/valueDrag/gesture/overlay/rootContainer（legacy drag/input
  仍已知但 input 未接线具名）。
  - layout params: direction column|row|stack|grid, gap, padding
    (数或[t,r,b,l]), align start|center|end|stretch,
    justify start|center|end|spaceBetween, columns(grid), items[图层id]
  - scroll params: axis vertical|horizontal|both, viewport[x,y,w,h],
    contentSize[w,h], itemSize, itemCount, overscan, items[图层id]
  - focus params: order[图层id], group, wrap
  - select params: mode toggle|single|multiple, group, value
  - valueDrag params: min,max,step, axis horizontal|vertical|path,
    pathLayer, trackLayer
  - gesture params: kinds⊂tap|longPress|drag|swipe|pinch, longPressMs,
    swipeThreshold
  - overlay params: kind popup|dialog|drawer|tooltip, anchor(图层id),
    modal, dismissOnOutside, dismissOnBack, content[图层id]
  - property/event 在条目顶层（select/valueDrag/scroll/overlay 用）。
- 组件 `stateMachine:{initial, transitions:[{from,to,trigger,animation?,
  guard?}]}` 列表式（DC-8）；from/to 为状态名或自定义状态名。
- 动画 `progressBinding:{property,min,max}` 或 `{behavior}`：
  evaluate progress 缺省时由属性值归一化（scrub）。
- 图层 `positionBinding:{property,min,max,pathLayer}`：图层包围盒中心
  沿 pathLayer 路径弧长定位（滑杆拇指/开关拇指）。
- paint 加 backdrop：`fill:{backdrop:{blur,token|color,opacity}}`，
  求值命令 `{op:"backdropBlur",points,blur,tint}` tint=令牌解析色
  alpha 乘 opacity（缺省 0.45）。恰有 token/color/gradient/backdrop 之一。
- semantics 加 `valueFrom`(属性id)、`valueText?`；角色加 list/expanded 语义
  靠 state 播报。

## 求值/行为状态面（drawlib 与假适配器同口径独立实现）
- evaluate(..., behavior_state=None, properties=None)：layout 计算 items
  rect 并变换图层（rect 类换 rect、path 类包围盒映射到 cell）；
  scroll 按 behavior_state[bid].offset 平移 items 并发 clipRect/clipEnd
  命令包围，virtual 时只发与 viewport+overscan 相交 item 的命令；
  overlay 关闭时不发 content 图层命令，打开时 content 最后发；
  positionBinding 按属性值平移图层；progressBinding 定进度。
- 纯函数：behavior_initial_state(comp)、apply_behavior_event(comp,state,
  event)->(state, emitted[], announcement{role,label,value,state})、
  layout_rects、scroll_visible_range、value_from_point（含沿路径）、
  focus_traversal/next_focus。事件形：{type:tap|select|value|scroll|
  focusNext|focusPrev|overlayOpen|overlayClose|gesture|transition,...}。
- 完整性：backdrop 面积预算、select/valueDrag/overlay 缺 property/event
  具名、stateMachine 未知 from/to/animation 具名、progressBinding 未知
  属性具名、未接线原语 blocking（既有）、焦点序（既有）。

## 验收组件（minilib 扩至 9，schema 1.2，完整性 blocking=0）
list-row（layout row+select single+focus+gesture）、toggle-switch
（select toggle+positionBinding）、value-slider（valueDrag path scrub+
positionBinding）、expand-panel（select toggle+stateMachine+
progressBinding+overlay popup 内容）、glass-card（backdropBlur）、
scroll-list（layout column+scroll virtual，8 行 instance）。
旧三组件保留。focusOrder/examples/capabilities 同步，令牌亮暗齐。

## 适配器/内核/导出器
- 内核基类参数化：布局字段、滚动偏移+裁剪、焦点遍历、选择组、值拖动
  （含沿路径）、手势识别、浮层表、状态机当前态、语义值播报字段；
  窗口补 move 分发、长按时钟、浮层外点、返回键关浮层。
- 画布加：保存/恢复/平移/裁剪矩形/毛玻璃多边形。原生=像素表盒式模糊；
  安卓=整帧离屏 Bitmap 复用+像素盒式模糊后贴回（真 backdrop）。
- 生成：behaviors/stateMachine/progressBinding/positionBinding/backdrop
  接线；元数据带 behaviors/semantics 值；预览场景带 backdrop/layout/
  scroll/overlay 标记供编辑器实际预览。
- .t 导出器同步：内核模板重生成+生成面/展开面/元数据面跟随，
  与 Python 五文件逐字节一致（字形具名差异不变）。

## 编辑器（插件面内，宿主最小通用面）
drawn_editor 求值支持 backdrop/layout/scroll/overlay/positionBinding 命令；
行为组合 UI 数据面：原语清单/参数 schema/添加删除改参保存回模型；
校验对齐新 code。宿主 designer_page 只渲染声明面，不硬编码原语表
（原语表在 drawn_editor 通用面）。
