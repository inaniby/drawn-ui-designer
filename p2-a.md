# P2 路A 报告（中立模型+假适配器+一致性套件）

- 计数：`python3 tests/run_checks.py` **184/184 通过**（旧 129 项不回归，
  新增 55 项；旧期望按契约更新：backdropBlur 转真实现、迁移目标 1.2）。
  minilib 并行路已升 1.2（9 组件）：validate 无错误、completeness 无
  blocking、全组件参考/假适配器默认求值逐条一致（套件内断言，未硬编码
  组件数；schema 1.1/1.2 均兼容）。
- 改动文件（仅限路A）：`tools/drawlib.py`、`tools/adapter_fake.py`、
  `tests/run_checks.py`、`model/schema.md`，加本报告。
- schema drawlib/1.2：接受 1/1.1/1.2；expanded 状态（合并序
  selected<expanded<disabled，自定义状态机状态在其间）；新能力 id
  layoutContainer/scroll/focusTraversal/selection/valueDrag/pathScrub/
  gesture/overlay/stateMachine/progressBinding；behaviors 条目
  {id?,primitive,params?,property?,event?,stateMap?} 全参数校验
  （layout/scroll/focus/select/valueDrag/gesture/overlay，legacy
  drag/input 已知、input 未接线具名）；stateMachine 列表式；
  progressBinding {property,min,max}|{behavior}；positionBinding
  沿路径弧长；paint backdrop {blur,token|color,opacity} 恰一；
  semantics valueFrom/valueText、role 加 list。
- 求值：evaluate/evaluate_fake 同参数新增 behavior_state/properties
  （props 旧名保留）：layout cell 变换（rect 换 rect、path 包围盒映射，
  stack start 保留设计位置）、scroll offset 平移+clipRect/clipEnd
  包围+virtual 窗口（overscan 逻辑单位）、overlay 关闭隐藏/打开置尾、
  positionBinding 弧长定位、progressBinding 缺省进度归一化、
  backdropBlur 命令（tint alpha 乘 opacity 缺省 0.45）。
- 纯函数（双实现同名同口径）：behavior_initial_state、
  apply_behavior_event（tap/press/select toggle·single 组互斥·
  multiple/value 直线+沿路径/scroll 钳制/focusNext·Prev·focus/
  overlayOpen·Close/gesture/transition+guard，返回
  state/emitted/announcement{role,label,value,state}，不改入参）、
  layout_rects、scroll_visible_range、value_from_point、
  focus_traversal、next_focus。behavior_state 以行为 id 为键
  （scroll.offset/overlay.open/select.selected+value/valueDrag.value/
  focus.focused+index/gesture.last/stateMachine.current）；
  single 的 params.value 为本项标识、property 为当前选择。
- 假适配器：独立实现同口径（只共用 load_library），能力矩阵加
  backdropBlur 与全部新原语能力，只缺 imeComposition 具名降级；
  开放路径展平补末锚点（弧长口径对齐）。
- 完整性新 code：missing-expanded-state、budget-backdrop-area-exceeded、
  missing-backdrop-capability、missing-behavior-property/event
  （1.2 select/valueDrag/overlay）、unknown-state-machine-state/
  animation、unknown-progress-property、input unwired blocking。
- 迁移：1->1.1->1.2 与 1.1->1.2，report 含 steps+changes，1.2 步只
  显式写 behaviors id，幂等、未知字段保留、迁移前后求值一致。
- 残差：select 组互斥只在单组件内（跨组件窗口注册表属适配器/内核路）；
  guard 只支持属性真值与 ==/!= 简单式；scroll clip 只按 viewport
  缩放（容器自身被 layout 放置时 clip 不跟随）；backdrop 面积预算
  仅在 budgets.maxBackdropArea 声明时判超限（未声明只查能力声明）；
  minilib 仍在并行演进，最终以合并时套件复跑为准。
