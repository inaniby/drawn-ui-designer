# 触摸偏移修复 + 画布放大 + C1 专业画板（2026-12-26）

宿主包 TieHuxer-touchfix1226-debug-c79d3d60.apk
sha256 50ae127cb0a436eec5c09dd2ac230abaa48bf4d790cc0fbd6fa6c8971bf099e6
载荷 aster=59bf96a 未改。未合 main、未推送。判定后宿主留装主屏供用户复测。

## 偏移量与根因

- 用户视频量测：画布顶约 298dp，手算栏高 268dp，笔画在触摸点下方约 30dp≈98px。
- 根因：PointerEvent::position 是内容坐标，两设计器手算顶栏高相减，
  漏了根 SafeAreaPadding 的安全区 inset。
- 修法：OriginProbeLayout 以 PresentationBounds 记录画布原点，拖动事件
  window_position-position 校准；PresentationBounds 是窗口坐标，与
  Pointer 内容坐标差状态栏高（虚拟屏判定抓到：布局边界转换点低 24dp），
  以 window_h-content_h 换算（真机 edge-to-edge 差为 0）。

## 画布与按钮

- 栏高 44→40，五栏横滚可达；底面板合并限高 176dp 纵滚，消息常显；
  手绘栏「收面板/展面板」开关。
- 画布 411×446dp（r2/r3 轮）/ 411×310dp（r7/r8 轮，原因未定），
  原约 200dp 高。按钮横滚后「种子点」可达 r2/r3 PASS，r7/r8 滚动未动 FAIL（判定注入不稳）。

## C1

- 双指缩放平移（手动 Pointer pinch；TransformGesture 抢单指取消笔画已弃用）、
  网格吸附 5 单位（钢笔/节点/种子/圆角矩形，自由笔画不吸附）、
  节点拖动对齐参考线（兄弟锚点 ≤3 单位）、复位视图/网格开关。
- 计划 PRO-CANVAS-PLAN.md：C2 贝塞尔手柄/节点类型+路径布尔；
  C3 图层面板+对称；C4 颜色/渐变/描边/取色；C5 参考图/撤销历史/压感。
  C2–C5 待用户点头逐期开。

## 真机判定（虚拟屏，拿锁串行）

- 布局边界扫描：转换点 dy=0（预测边界 240.4dp）PASS，旧版低约 24dp。
- 手绘椭圆注入 x25..135/y8..56：落盘 12 锚点，cx=79.6，cy=35.5
  （容差 |cy-32|<5 PASS；残差 +3.5 设计单位≈8dp，未归零）。
- 缩放后中心钢笔锚点 (80,36.08) PASS（容差 ±5，吸附 5）。
- 设计面/画布 bounds/面积/按钮在屏（横滚溢出 6 项为滚动内容）PASS。
- buttons_reachable r7/r8 FAIL（r2/r3 PASS），滚动注入不稳，未定性。
- 主机单测 drawn 398 checks 0 failures（C1 新增 11 项）。
- HandDrawTest starter-button.json sha 前后一致
  29dde70f79fc5f535d4121dcdf1addc054eeca9709a13dba2fda1c52f8bf7e2d，
  用户图层未动；判定工程已删，night/adbd 恢复，主屏未抢。

## 残差

- cy 残差约 8dp 未归零；画布高度两轮不一致（446 vs 310）未定因。
- 真手指手感（落点/缩放/吸附）待用户亲测，不得冒充。

## 2026-12-26 19:05 用户视频复核

- 现装不是 touchfix 版：18:57 被并行线恢复的
  TieHuxer-payload59bf-debug-dca1a61e.apk（sha e1e15bfb…）覆盖，
  touchfix 包 sha 50ae127c…。用户视频偏移即旧包表现。
- 当前宿主树含触摸修复+C1+leaf，载荷 ASTER_SRC 指 59bf96a 树
  重建 TieHuxer-touchfix2-debug.apk，sha256
  38fa6fa8d1755a5fd47a39eac7fc1b6980949ca40dba784e1393dd04cf6f8c3a，
  与 touchfix 包同尺寸 33,984,539 B。
- 拿锁装机判定：installed_sha 与新包一致；布局点选边界扫描
  transition_dy=0 PASS，画布 bounds PASS，判定工程已删。
- 钢笔锚点本轮判定脚本基础设施失败（vd touch 异常），未证；
  同树 touchfix 包此前钢笔/手绘落盘 PASS。残差 cy 约 8dp 仍在。
- HandDrawTest 保留，adbd=-1，锁释放，新包留主屏供复测。

## 2026-12-26 19:23 主屏仍偏深修（touchfix3）

- 主屏探针：注入 tap y=338.5dp，ptr y=338.5（窗口坐标），
  画布 bounds top=120.9，存储 origin=68.0。差 52.9 =
  window_h(827.1)-content_h(774.2) = 上下安全区 inset 和。
  VD 探针同形：bounds top=88，存储 67.8，差 20.2；VD 判定
  dy=0 是判定边界公式与扣减同错相消，口径失效。
- 根因层：PointerSpaceOriginY 扣减本身。SDK event.h 明示
  ViewEvents Pointer 为窗口坐标，与 PresentationBounds/
  Drag window_position 同空间，无需转换。改恒等。
- 主屏判定（edge-to-edge 真 inset，步长 2dp，避开 S 手柄）：
  渲染边界 252.4dp，250.1/252.1 选按钮1，254.1 起选文本框1，
  转换点在容差 2dp 内 PASS；旧包同点选下一组件 FAIL。
  probe: ptr=118.2,252.0 origin=120.9 doc=102.3,79.6。
- 组件设计主屏：钢笔 tap (186.8,500) origin=280.9，
  落盘锚点 [80,55]，期望 (79.8,56.9) 吸附 5 后一致 PASS；
  判定锚点层已删，HandDrawTest 恢复，判定工程已删，adbd=-1。
- 包 TieHuxer-touchfix3-debug.apk sha256
  41200bbf6e955d2eac3f2ed0af5e07af1f161949795a06cc0b62824a30fd2746
  已装主屏供复测。未合 main、未推送。
