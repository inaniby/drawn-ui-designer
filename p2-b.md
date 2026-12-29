# P2 路 B：minilib 验收组件 + aster 参考适配器/内核 + 样本

范围：只改 `minilib/`、`tools/adapter_aster.py`、`sample-app/main.t`、
`sample-app/debug/main.t`（绳包 `sample-app/绳包/空白迷你库/` 为适配器
生成物，随样本重生成）。未改 drawlib/adapter_fake/tests/exporter-t/编辑器；
drawlib 1.2 校验并行路已就绪，本路已补跑（见验证）。未合 main、未推送、
真机未判。

## 1. minilib（drawlib/1.2，v0.3.0，9 组件）

旧 3 保留并升 1.2（状态集加 expanded；徽标补 select toggle
property/event + focus、点击区 116×44 使 hit≥44，原 warning 消除；
云朵补 focus/gesture、卡片补 layout stack）。新增 6（长相全画出：
路径/文字/图标，行为靠 behaviors 组合）：

| 组件 | 设计尺寸 | behaviors | 语义 |
|---|---|---|---|
| list-row 列表行 | 320×56 | layout row（items 与作者坐标格对齐）+ select single 组 listRows + focus + gesture tap/longPress/swipe + tap | listItem，valueFrom=value |
| toggle-switch 切换开关 | 320×56 | select toggle + focus + tap；拇指 positionBinding(onAmount, thumbPath) | switch，valueFrom=selected |
| value-slider 滑杆 | 320×72 | valueDrag axis=path（弧线 thumbPath/track）+ gesture + focus + tap；拇指 positionBinding(value) | slider，valueFrom=value |
| expand-panel 展开面板 | 320×184 | select toggle(expanded) + overlay popup（anchor header、外点/返回关闭、content 三层）+ focus + tap；stateMachine collapsed⇄expanded(trigger=toggle, animation=expand)；expand 动画 progressBinding(expandProgress) | button，valueFrom=expanded |
| glass-card 毛玻璃卡 | 320×160 | focus + tap；glass 层 fill backdrop{blur18, token glassTint, opacity .45} 盖在渐变 blob/双圆之上 | button |
| scroll-list 滚动列表 | 320×240 | layout column + scroll vertical（viewport[0,48,320,192]、content 448、item 56×8、overscan 56）+ gesture + focus + tap；8 个 list-row instance（第乙行 selected） | list，valueFrom=scrollOffset |

令牌亮暗各新增 14（glassTint/glassOutline/rowSurface/rowSelected/
switchOff/switchOn/thumb/sliderTrack/sliderFill/panelSurface/scrim/
chevron/blobA/blobB），文字样式加 row-title/row-body/panel-title/
glass-title；focusOrder/examples 9 组件同步；capabilities required
加 layoutContainer/scroll/focusTraversal/selection/valueDrag/
pathScrub/gesture/overlay/stateMachine/progressBinding/backdropBlur
（optional 剩 imeComposition 等）；budgets 放宽至
layers128/shadow240000/vertices8192。全组件 7 状态齐全、hit 高≥44。
注：toggle 中文名用「切换开关」（「开关」与基本库类重名，构建实证）。

## 2. adapter_aster 内核 + 生成（2199→4324 行，接受 1/1.1/1.2）

画布（双载体同口径，分载体不变：安卓 Java/Canvas、原生自绘、纯 .t）：
- 抽象加保存/恢复/平移/裁剪矩形/填充矩形/毛玻璃多边形。
- 原生光栅：平移+裁剪矩形（状态栈 8 深，混合像素统一裁剪）、
  毛玻璃=像素表拷包围盒已绘内容→ARGB 盒式模糊（滑动窗两遍）+
  色调混合→扫描线贴回。
- 安卓：保存/恢复/平移/矩形裁剪走基本库画布对象；毛玻璃真
  backdrop——含 backdrop 的库整帧先绘入复用离屏 Bitmap（尺寸变
  才重建，根容器生成 需要毛玻璃 标记），毛玻璃读离屏像素盒式
  模糊+色调混合、裁剪路径贴回，帧末整图贴真画布；非离屏帧
  具名降级色调半透明（不应走到）。

基类参数化：布局字段（方向 column/row/stack/grid、gap、padding、
align、justify、列数，缺省=旧纵向居中 gap16 不回归）+ 测量/排布
子组件参数化；滚动偏移+裁剪+虚拟窗口判定；焦点（可聚焦/序号/组、
点按获取、设置可聚焦锁定）；选择组（toggle/single/multiple、组
互斥静默取消）；值拖动（横/纵轨/沿路径最近点弧长 scrub、步进吸附）；
手势 tap/longPress/drag/swipe（方向名）；浮层表字段+打开/关闭/
强制关闭；状态机当前态；绑定进度（与出现进度分开的动画种类）；
语义角色/标签/值/播报（role|label|value|state）；路径弧长取点/
最近点比例；展开态进状态名优先序（disabled>expanded>selected>…）。

窗口：move 触摸分发补齐；长按时钟（帧间隔累积时钟+登记长按，
双载体同路）；浮层表（登记/注销/顶层）、外点关闭（消费 down）、
返回键关浮层（返回键被按下 override + 按下某键 4）；焦点遍历
（树序收集+序号稳定排序+环绕）；选择组互斥遍历；动画表加种类/
起止值（绑定进度动画可反向）。

生成：配置行为把 behaviors 参数写基类字段（layout/scroll/focus/
select/valueDrag/gesture/overlay/stateMachine/progressBinding 初值
同步）；钩子同步属性/事件（值/选择/展开/滚动/手势/焦点/绑定进度）；
状态转移按 transitions 生成（动画时长/目标进度）；layout 生成期
格映射（口径同 drawlib layout_rects，stack start 为恒等）；scroll
绘制保存+裁剪视口+平移偏移+逐项虚拟窗口守卫+恢复；overlay 内容
绘制序提升最后+守卫（打开或进度>0）+遮罩（scrim 令牌，模态 .35/
非模态 .15 ×绑定进度）；positionBinding 顶层运行时路径偏移、
instance 内生成期烘焙；progressBinding 动画不透明度走绑定进度+
对应 motion 缓动；backdrop fill 种类 3 接线（含状态覆盖）；
ellipse 形状展平补齐；绘制分段方法（6 操作/段，滚动列表展开
操作多，单方法局部变量上限 500 实证）；元数据带 行为/语义/状态机/
焦点序、预览场景带 backdrop/layout/scroll/overlay 标记+behaviors/
semantics/stateMachine、预览形态按角色、展开/绑定进度属性入
schema；生成头 schema 随库版本；旧 1.1 模板生成不回归；逃生口
不覆盖、手改生成物警告+备份（/tmp 副本实证）。

## 3. 样本与包

main/debug 同布局：毛玻璃卡 120 + 滚动列表 180 + 切换开关 48 +
滑杆 62 + 展开面板 140 + 列表行×2 48 + 状态云朵 56（宽 320，
根布局间隔 8）。事件把结果写状态钮（开关开/关、滑杆值、已展开/
已收起、滚动偏移、选中行、长按、滑动方向）；debug 另有点状态钮
循环焦点顺序（状态钮自身不可聚焦，焦点环逐组件+焦点变化报当前
组件）、展开报状态机状态。判定入口：点按切换开关/列表行单选/
展开面板（外点、返回键关闭）、拖动滑杆沿弧线/滚动列表、长按/
滑动列表行、点状态钮移焦点。

构建口径同 P1（worktree drawn-p0-20261225 的 aster、基本库 79
文件、--placeholder-externals --runtime-dir、正式包无 debug 标志；
绳包字形集含样本 main/debug/逃生口用字 259 字形）。四包
verify-apk 全过、正式双包 strings 10 串（debug-bridge/HUI调试桥/
语义桥/measureFrames/inspect/snapshot/HUI窗口/桥传输/
debug_bridge/td_hui_bridge）UTF-8+UTF-16LE 全 0、生成物
TD-F-301 占位 0（基本库既有不计）、逃生口 sha256
409bcd74… 生成前后不变：

| 包 | 字节 | sha256 |
|---|---|---|
| sample-app/build/drawn-p2-sample-activity-7d768bde.apk | 122,053 | 7d768bde5c2dfa3e… |
| sample-app/build/drawn-p2-sample-native-5399383c.apk | 151,912 | 5399383c7a378cb5… |
| sample-app/build/drawn-p2-debug-activity-f5dd5ae8.apk | 122,630 | f5dd5ae8657d0d2b… |
| sample-app/build/drawn-p2-debug-native-4b1b7a4f.apk | 152,468 | 4b1b7a4fd93962c7… |

> 注（路 F）：上表四包哈希已被 p2-f.md 新四包取代
> （动画不透明度守卫修复后重构建），以 p2-f 为准。

主机验证：drawlib validate minilib `[]`、completeness `[]`
（blocking=0、warning=0）；一致性套件 tests/run_checks.py
**184/184**（含 minilib validate/completeness/全组件参考与假
适配器求值一致、中立 grep 0）；元数据注册表 10 项（根+9）、
属性 148、事件 24，预览标记 glass=backdrop、expand=overlay、
scroll-list=layout+scroll。

## 残差

- 真机未判：毛玻璃观感/离屏帧性能、滚动/滑杆拖动手感、长按
  时钟、焦点环、浮层外点/返回键（原生载体返回键是否回调
  返回键被按下 未证）、展开动画、亮暗。判定须拿锁。
- scroll-list 内 instance 行不单独命中/选中（烘焙展开，整表
  滚动/焦点）；列表行单选在独立行组件上判定。
- 安卓离屏整帧每帧重绘+模糊（半径上限 24px），动画帧成本
  未测；letterSpacing 安卓忽略、overflow 运行时未折行（既有）。
- .t 导出器未同步（并行路）：内核模板/生成面/元数据面跟随
  后五文件逐字节一致须其重跑，本路生成物已变。
- stateMachine guard 未接线（模型未用）；overlay 锚点定位
  按作者坐标（内容层设计位置），未做锚点相对浮动定位。
- 样本总高约 758dp，矮屏 justify center 上下可能裁切。
