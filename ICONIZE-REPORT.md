# 设计面图标化补轮 + 双指缩放修复 + 组件下拉（2026-12-27）

用户亲测三项：放大镜收不掉、文字按钮占地（长按图标显示名称）、
双指缩放没效果、组件选择改上方下拉列表框。未合 main、未推送、
未装机，载荷 aster=59bf96a 未改（REUSE_PAYLOAD），HandDrawTest
未动，收纳/C3 不回退。备份 backup-iconize/。

## 放大镜根因与修法

- 根因：收起按钮在坐标行右侧，底部中央收纳把手丸在 Stack
  中排在 coord_overlay 之后、位置正好盖住该按钮（截图坐标
  文字被把手丸截断即证据）；判定脚本按语义标签点按能命中，
  真手指点不到。
- 修法：关闭把手移到放大镜框上方独立一行（✕ 图标 36dp）；
  坐标读数随放大镜一并收起；coord_overlay 抬高 64dp 避开
  把手丸且 Stack 顺序移到把手之后。默认仍收起、只留放大镜
  图标，开关状态在页面状态内记住。

## 图标化清单

- 画笔预设 13 支：逐支笔触预览图标（毛笔收锋/马克平头/
  铅笔细纹/针管发丝/水彩宽晕/喷枪散点/粉笔断续/蜡笔双线/
  霓虹光晕/链条/缝线/藤蔓/星点），语义标签保留
  「画笔预设 <id>」，长按显示中文名。
- 画笔面板：大小增减、参数切换/增减/重置、自制画笔、
  画笔包替换开关、加载画笔包、导出画笔包、切换手绘、
  清除笔尖、保存自制画笔、保存到全局，全图标；大小只留
  数字读数。
- 底栏布尔并/交/差/异或改双圆图标（语义保留单字）；
  图层轨/状态轨标题改图标，状态名保留紧凑文字（确需文字）；
  顶栏返回/保存图标化；图层面板对称/轴居中/混合/改名/
  复制/删除图标化（对称与混合的当前值在长按气泡与语义
  标签里）。
- 更多面板深层表单行（行为/令牌/校验等）仍文字，具名残差。

## 长按气泡

- 全部 icon_button 加 LongPressGesture：长按在手指上方显示
  中文名气泡（深色丸、语义「图标名称 <名>」），松开/取消
  消失；长按松手的点击被抑制（700ms 内同名），只看名不
  触发动作。语义标签保留。

## 双指缩放根因与修法（单列）

- 根因：MainActivity 捏合桥（HuxerUI 0.8.0 安卓多指塌陷为
  单 pointer_id=0）消费全部双指 MotionEvent，只路由编辑器/
  终端字体，绘制页没接；画布手动 Pointer 捏合在真机永远
  看不到两指。判定注入绕过 Java 桥，故曾判 PASS。
- 修法：桥补传捏合中心 X/Y 分数与中心位移分数；
  pinch_routing 加 Drawn 目标（绘制模式优先）；app 路由到
  designer_page::ApplyDrawnPinch：ZoomView 锚定捏合中心 +
  PanView 中心位移，开始时 CancelStroke 防误笔画，比例
  读数（缩放芯片 %）实时变，探针日志 drawn_pinch scale=N%。
  画布手动 Pointer 捏合保留（注入/其他平台路径）。
- 判定证据口径：真双指注入（adb 多指/sendevent）后查
  语义「展开缩放 N%」变化 + probe drawn_pinch scale 变化；
  主机 core 单测加 Drawn 路由两项。真手指手感待亲测。

## 组件下拉（单列）

- 设计面顶部中央下拉框常驻（顶栏收起/展开都可达）：显示
  当前组件名 + 箭头，展开列全部组件、当前项粉红+勾，点选
  切换（同原循环按钮的 OpenComponent 清理口径），语义
  「组件下拉 <当前>」/「切换组件 <id>」。
- 原下方更多面板里的组件循环按钮已去掉。
- 编辑器现无新建组件入口，下拉未加新建项，具名残差。

## 计数与判定包

- 主机全套 run-tests.sh rc=0：core 378/0（含 Drawn 捏合
  路由 +2）、drawn 563/0、designer 159/0、designer_ui
  190/0、plugin 417/0 等全过。
- 判定包 TieHuxer-iconize-debug.apk 34,332,699 B，sha256
  1683db1536d76831894ab4ca4226d712dc5db2939457f675da97863b27ac7172
  （dist/TieHuxer-iconize-debug-5e8c9657.apk 同包，隔离目录
  build-android-uicollapse 增量，REUSE_PAYLOAD 载荷不变）。
- 判定口径补充：放大镜点 ✕ 后只剩图标；长按任一图标出
  「图标名称 <名>」气泡且松手不触发；双指注入后缩放 %
  语义与 drawn_pinch probe 变化；顶部下拉展开点
  「切换组件 <id>」后下拉显示新组件名。

## 残差 / 待真机判定

- 放大镜收展真手指、图标辨识、长按气泡位置/抑制点击、
  双指捏合缩放平移与读数、组件下拉切换，全待真机判定
  （等批准拿锁，不自行装机）；真手指手感亲测项。
- 更多面板深层表单仍文字；无新建组件入口。

## 气泡松手不消失修复（2026-12-27 主机轮，未装机）

- 判定证据：长按出「图标名称 图层面板」、松手 1.2s 后气泡
  仍在 dump、面板未触发。
- 根因：气泡显示时页面根从 page 变 Stack{page, overlay}，
  根形状变化使图标按钮子树中途重建，长按手势的指针抬起
  Ended 送不到（点击同样没送到，面板未触发与此一致）；
  清除代码本身（Ended/Canceled clear）在旧包就有、没机会跑。
- 修法：根恒为 Stack{page, overlay}，隐藏时 overlay 同形状
  空渲染（已有常驻 overlay 不挡触摸）；气泡状态机抽到
  designer_ui_core::IconTooltip，Ended/Canceled 无条件清除
  （标签不匹配也不留残），Ended 盖时间戳、700ms 内同名
  点击抑制不变。
- 单测：designer_ui 190→199/0（显示→松手清除→抑制成立→
  窗口后可点→他图标不抑制→取消清除 + 接线检查旧包
  FAIL/新包 PASS）；run-tests.sh 全套 rc=0，drawn 563/0、
  designer 159/0 不变。
- 判定包 TieHuxer-tooltipfix-debug.apk sha256
  1504df2bde78fc6519bd106d10847c0d5f6510420a63cc05d5cd30cc794e2e27
  （build-android-uicollapse 增量、REUSE_PAYLOAD 载荷不变）。
  等批准拿锁判定：长按出气泡、松手 dump 无「图标名称」、
  面板不触发；未装机、未合 main、未推送。

## 工具重叠修复（2026-12-27 主机轮，未装机）

- 用户截图：纵向工具条顶端压组件下拉下方、条身盖画布
  左部；顶部返回/保存/下拉/100% 与底部把手丸/放大镜
  潜在重叠。根因：LayoutToolbar 只钳画布边界，不知固定
  控件存在，拖到顶部/底部即重叠。
- 修法：LayoutToolbar 加障碍矩形参数（drawn_editor 纯
  几何），钳制后若与障碍相交（4dp 间隙）广度优先搜
  推出候选，取离请求中心最近的画布内零重叠位；每次
  布局都算，拖动中实时让开、横/纵切换自动重钳。
  designer_page 按当前状态喂障碍：顶栏把手（收起时）、
  组件下拉（含展开列表高度）、缩放芯片（收/展两形）、
  底部把手丸、放大镜（图标/展开两形）。拖动松手把
  存储中心吸附到避让后位置。下拉 overlay 本就在
  Stack 中位于工具条之上，展开列表不被盖。
- 单测：drawn 563→571/0（默认位、下拉下、四边、左下
  放大镜、展开列表零重叠）；run-tests 全套 rc=0，
  designer 159/0、designer_ui 199/0 不变。
- 判定包 TieHuxer-toolbarfix-debug.apk sha256
  757c9065b3ef5870ac3c4a9642ff8ed41a8453b57361679ffae5f04d81f0d8ab
  （build-android-uicollapse 增量、REUSE_PAYLOAD 载荷
  不变，含气泡修复）。判定口径：默认态及拖到四边后
  「悬浮工具条」bounds 与顶栏把手/组件下拉/缩放芯片/
  收纳把手/放大镜 bounds 零重叠，下拉展开列表可见
  可点。未装机、未合 main、未推送，HandDrawTest 未动。

## 气泡不显示修复（2026-12-27 主机轮，未装机）

- 判定两轮 16/17：工具重叠全过、长按不触发过，但图层
  面板/画笔图标按住 3.6s dump 无「图标名称」（iconize 包
  曾显示、松手不消失）。帧 judge-frames/toolbar/
  02-longpress-bubble.png 无气泡。
- 根因（与两轮证据一致的唯一改动面）：上轮修复把 overlay
  改成常驻全屏 Spacer 列（Stretch 撑满整页）压在手指点
  上方；气泡一重建，长按指针被 overlay 子树夺走/取消，
  Started 后即 Canceled 清除，dump 无节点、松手点击也
  不触发。旧 iconize 版 overlay 只在显示时出现（指针已
  被图标持有）故能显示、但根形状变化致 Ended 丢失不消失。
- 修法：根恒 Stack 不变；overlay 改气泡尺寸（固定 spacer
  定位、无 Spacer 撑满、无 Stretch，Align Start/Start），
  不再覆盖手指点；气泡子树隐/显同形（空文本+透明底+
  空语义 vs 名称+深底+「图标名称 X」）；Canceled 也盖
  时间戳抑制松手点击；Started/Ended/Canceled 加 probe
  `drawn_tooltip show <名>/hide ended/hide canceled`
  供判定区分三态。
- 单测：designer_ui 199→203/0（cancel 抑制 + overlay
  非全屏/气泡同形接线检查，旧包 FAIL/新包 PASS 已对
  backup-tooltip2 核）；run-tests 全套 rc=0，drawn
  571/0、designer 159/0 不变。
- 判定包 TieHuxer-tooltip2-debug.apk 34,336,795 B，
  sha256 63e32e30e4d3315c163c28b1a3335ca4c53f99571c9bfc1a633989bbcdd7325e
  （build-android-uicollapse 增量、REUSE_PAYLOAD 载荷
  不变，含工具重叠修复）。判定口径：按住出「图标名称」
  + probe show、松手消失 + probe hide ended、面板不
  触发。未装机、未拿锁、未合 main、未推送。

## 气泡第三修：显示与手势解耦（2026-12-27 主机轮，未装机）

- 复判 7/9：画笔长按 probe show 后 0.6s hide canceled
  （气泡一出指针被取消）、图层面板无 show。结论：任何
  overlay 树重建都会取消长按指针，调 overlay 形状无用。
- 换机制（解耦）：Started 显示气泡；手势 Canceled 只
  盖点击抑制时间戳、保留气泡、不隐藏、不 bump（probe
  `drawn_tooltip keep canceled`）；隐藏靠页面根
  PointerIntercept 观察全局 pointer Up/Cancel（恒返回
  false 不夺所有权，probe `hide ended`，松手重盖抑制
  窗口防 release click 触发）；正常 Ended 到达也隐藏；
  Started 时启动 8s 代次守卫兜底过期（probe
  `hide canceled`），防气泡粘住。三态 probe 保留。
- 状态机 designer_ui_core::IconTooltip 新增
  PointerReleased/Expire/generation，Canceled 改保留。
- 单测 designer_ui 203→209/0（cancel 保留→全局松手
  隐藏+重盖抑制→无气泡松手 no-op→过期代次守卫+
  接线检查）；旧包 backup-tooltip3 无 keep canceled
  接线（grep 0 vs 新 1，旧 FAIL/新 PASS）；run-tests
  全套 rc=0，drawn 571/0、designer 159/0 不变。
- 判定包 TieHuxer-tooltip3-debug.apk 34,344,987 B，
  sha256 aedfe1b3f9b8fbedc18d3fa29aa55d88be88268b334162ee9abefbb39194c9d8
  （build-android-uicollapse 增量、REUSE_PAYLOAD 载荷
  不变，含工具重叠修复）。判定口径：按住 dump 出
  「图标名称」+ probe show 后可跟 keep canceled 但
  气泡仍在、松手消失 + probe hide ended、面板不
  触发。未装机、未拿锁、未合 main、未推送，
  HandDrawTest 未动。残差：根 PointerIntercept 能否
  收到 Up 待真机证（收不到则 8s 兜底隐藏，probe
  hide canceled 区分）。
