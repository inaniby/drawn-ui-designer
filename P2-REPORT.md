# UI 库绘制设计器 P2 报告（主机轮，2026-12-26）

用户 2026-12-26 06:33 批准开 P2 行为原语组合面。范围 DESIGN §11 P2 +
DC-6 毛玻璃。契约冻结 `P2-CONTRACT.md`；分路报告 p2-a..p2-f.md。
未合 main、未推送、未改载荷、真机未判（备包等批准拿锁）。

## 0. 原语抽取探针结论（布局+选择试抽，无成本异常）

- 布局：内核基类已有子表/添加组件/测量/排布（纵向居中 gap16 写死），
  模型已有 instance rect+constraints。抽取=方向/gap/padding/align/
  justify 参数化+生成期格映射，不需新算法。成本低。
- 选择：基类已有选中/按下/悬停/聚焦+状态覆盖运行时分支；缺口是窗口
  分发丢弃 move 动作（拖动类须先补）与组互斥注册表。成本低。
- 推论：焦点=遍历序，数值拖动=move+值映射（沿路径=烘焙点表最近点
  弧长），滚动=偏移+裁剪+虚拟窗口（画布加保存/恢复/平移/裁剪），
  手势=触摸序列+长按时钟，浮层=绘制序提升+遮罩+外点关闭。
- 毛玻璃：原生光栅有像素表真模糊；安卓硬件 Canvas 读不到已绘像素，
  含 backdrop 的库整帧离屏 Bitmap 复用后读像素盒式模糊。假适配器
  backdropBlur 转真实现，只剩 imeComposition 具名缺失（P3）。

## 1. 模型 drawlib/1.2（路A，p2-a.md）

接受 1/1.1/1.2，迁移 1→1.1→1.2 显式报告幂等。expanded 状态；
能力 id 加 layoutContainer/scroll/focusTraversal/selection/valueDrag/
pathScrub/gesture/overlay/stateMachine/progressBinding；behaviors
全参数校验（layout/scroll/focus/select/valueDrag/gesture/overlay）；
stateMachine 列表式；progressBinding/positionBinding；backdrop paint；
semantics valueFrom。求值 behavior_state 面：layout cell、scroll
offset+clip+virtual、overlay 开闭、弧长定位、进度归一化、backdropBlur
命令。纯函数 behavior_initial_state/apply_behavior_event（含值播报
announcement）/layout_rects/scroll_visible_range/value_from_point/
focus_traversal/next_focus，假适配器独立同口径。
一致性套件 **184/184**（旧 129 不回归，新增原语状态面 55）。

## 2. 验收组件与内核（路B+F，p2-b/p2-f.md）

minilib 1.2 v0.3.0 九组件：旧 3 + list-row（layout row+select single
组+focus+gesture）、toggle-switch（select toggle+拇指 positionBinding）、
value-slider（valueDrag 沿弧线 path scrub）、expand-panel（select+
stateMachine+progressBinding+overlay popup）、glass-card（backdropBlur
盖渐变 blob）、scroll-list（layout column+scroll virtual 8 行）。
validate/completeness 均 []（blocking/warning 0），中立 grep 0。

内核双载体：画布加保存/恢复/平移/裁剪/毛玻璃（原生像素盒式模糊；
安卓离屏 Bitmap 真 backdrop）；基类参数化布局/滚动虚拟窗口/焦点
遍历/选择组互斥/值拖动沿路径/手势 tap·longPress·drag·swipe/浮层表/
状态机/语义值播报；窗口补 move 分发、长按时钟、浮层外点与返回键
关闭、焦点环绕。生成 behaviors/stateMachine/progressBinding/
positionBinding/backdrop 接线，元数据带行为/语义/状态机。
路F 修动画不透明度守卫（旧生成 0 语句→minilib 7 条，bound 优先
appear），样本四包重构建 verify 全过、正式 strings 10 串全 0、
逃生口哈希不变：
正式安卓 9caafcee 122,439 B / 原生 4f526585 152,192 B；
debug 安卓 743e2000 125,845 B / 原生 bd66a419 155,286 B。

## 3. 编辑器组合 UI（路C，p2-c.md）

drawn_editor 求值新命令 BackdropBlur/ClipRect/ClipEnd + layout/scroll/
overlay/positionBinding/progressBinding/expanded；原语表 12 条含参数
schema（input 未接线具名），behaviors 添加/删除/改参保存回模型
（未知字段保留），stateMachine 列表读改，校验新 code 对齐。
designer_page 插件面行为面板全由原语表渲染（宿主不硬编码），
实际预览仍渲染求值场景（backdrop 预览为 tint 填充、真模糊运行时事）。
单测 drawn **295/0**（原 134），designer 133/0、designer_ui 190/0。

## 4. 导出器同步与插件（路D+F，p2-d/p2-f.md）

.t 导出器核心 10,363 行同步 P2 生成逻辑；等价 harness 四模型
（minilib 1.2 九组件/blank/example 1.1/synth 合成）五文件
**逐字节一致**，字形骨架具名差异不变。插件重打包
tiehuxer.ui-designer.rmx 115,109 B sha cc6b68cb…，plugin.so
447,272 B 三符号零 DT_NEEDED，qemu 探针 11/11。

## 5. 宿主双包（路E，p2-e.md）

checks plugin 412/0、drawn 295/0、designer 133/0、designer_ui 190/0
全对基线。debug TieHuxer-p2drawn1226-debug-b6bdacfd.apk
33,448,870 B；noribbon 9c500b02 30,045,094 B（载荷 staged
dddf945 未改；双包非同一源码尖，noribbon 含并行 project_store
改动，具名）。签名 v2/v3 true、v1 false 如实。

## 6. 待批准真机判定（拿锁虚拟屏）

1. 样本 debug 双载体：滚动列表拖动+帧统计、滑杆沿弧线拖动值播报、
   开关/列表行单选、展开面板外点/返回键关闭、长按/滑动、焦点顺序
   循环、毛玻璃观感与离屏帧成本、亮暗。
2. 宿主 debug+插件新包：UI设计工程行为面板添加/改参保存、实际预览、
   手机导出 1.2 模型绳包与主机五文件对照、引用构建。
3. 清理恢复（判定工程/插件删、宿主恢复当前版、主屏未抢、锁释放）。
亲测项单列：拖动手感、毛玻璃观感、动画流畅体感。

## 残差

- 真机全未判（上）；scroll-list 内行不单独命中/选中（烘焙展开）；
  安卓离屏整帧成本未测、模糊半径上限 24px；原生返回键回调未证；
  stateMachine guard 内核未接线（模型未用）；overlay 锚点按作者坐标
  未做相对浮动；编辑器 backdrop 预览 tint 非真模糊、宿主画布部分
  相交命令整画；字形手机端方框占位；样本总高约 758dp 矮屏可能裁切；
  宿主双包非同尖、v1 签名 false（既有脚本口径）。

## 7. 真机判定（2026-12-26，拿锁虚拟屏，四轮并集）

判定包：样本 debug 安卓 32a6b37f（修复后）/原生 bd66a419、宿主
debug-b6bdacfd、插件 123,568 B。帧 judge-frames/p2-device/
（67 张+contact-p2.jpg 并排图），脚本 judge-bundle-p2/。
口径：四轮并集，单轮全证未做（feeder 帧滞后/宿主 dump 通道
偶发，脚本侧为主）；清理每轮核实：判定工程/插件删净、宿主
恢复判定前 sha 408e9467…、night no、主屏 Aura 未抢、adbd -1。

### 产品 bug 与修复（旧 FAIL/新 PASS）
1. 安卓窗口样本全白：离屏 Bitmap 配置 ARGB_8888 静态常量无
   Java 半降 null，createBitmap NPE 被吞。改 valueOf 取配置+
   矩形贴回+直绘兜底，适配器与 .t 导出器同步，等价四模型
   五文件 IDENTICAL，复判渲染成立。基本库静态常量同坑未修具名。
2. 插件示例模板停在 1.1 三组件：模板升 1.2 九组件+
   program.json files 补 11 项；入口.t 导出前检查硬编码
   drawlib/1.1 改认 1/1.1/1.2，探针 11/11，手机导出成立。

### 逐项（并集）
- 样本双载体：launch/校准 PASS；毛玻璃梯度双载体 PASS
  （安卓 std18.6/p95 4.35、原生 std29.2/p95 10.37，非实边）；
  滚动拖动双载体 PASS（不同轮），帧统计抓帧环间隔中位
  安卓 220ms/原生 173ms、p95 525/636ms、空白帧 0
  （screencap/feeder 环口径，非渲染帧率，具名）；
  滑杆弧线拖动双载体 PASS（蓝质心移 72/75dp，值未 OCR）；
  开关双态安卓 PASS、原生状态带变化成立但帧滞后未单轮证；
  单选互斥安卓 PASS、原生帧滞后未单轮证；
  展开面板外点关闭原生 PASS（tint 0→16472→21）、安卓
  tint 0→15005→9 成立但 content_fill 判据未过；
  长按双载体 PASS；滑动原生 PASS、安卓未证；
  返回键关浮层双载体 FAIL（退桌面，浮层未消费返回键）；
  Tab 焦点序双载体 FAIL（无焦点环移动，键盘焦点未接线）。
- 宿主：导入批准/启用/九组件/1.2/运行配置/设计面/实际预览
  （blue 45300）/组件标签九/引用调色板九/画布渲染 PASS；
  手机导出 1.2 绳包 7 文件、五文件与主机逐字节 SAME
  （字形/绳包.json 具名差异）；行为面板可见（rows 实证）
  但改参保存未证（面板定位/设计面消失脚本侧）；停用拒绝未证。

### 残差
返回键浮层、Tab 焦点序为产品未接线；行为改参/停用/原生
开关单选单轮、安卓滑动未证；亲测手感（拖动/毛玻璃观感/
流畅体感）未判。未合 main、未推送、载荷未改。

## 8. 返回键与焦点接线复判（2026-12-26，用户批准拿锁）

### 根因（旧 FAIL 实证）
1. 安卓窗口宿主画板 View 不可聚焦、无 OnKeyListener，返回/Tab
   只走 Activity 默认（退桌面/系统焦点搜索）。
2. 编译器默认事件只派发入口窗口类上定义的处理器，中间基类
   绘制窗口 的 返回键被按下/按下某键 不被派发（旧样本 DEX
   只有 carrier Activity、onKeyDown 仅引用未定义）。
3. 安卓原生窗口内核缺 原生按键 钩子，登记传 0，返回/Tab 全走
   平台默认。HUI 平台桥已有同口径路径，本轮照此补。

### 接线
- 安卓窗口：安装宿主 给宿主 View setFocusable(+InTouchMode)、
  OnKeyListener（ACTION_DOWN、meta&193 判 Shift）转发
  绘制窗口.静态按键，未消费返回 false 平台默认照旧；
  setContentView 后 requestFocus。注：曾加 OnTouchListener 保
  焦点，二轮真机证其覆盖基本库画板触摸监听致点按全死，已撤。
- 原生窗口：新增 原生按键(键码,码点) 委托窗口 处理按键，
  未消费由运行时 finish（默认退出不砍）。
- 窗口 处理按键 双载体同口径：Back/Escape 关顶层浮层
  （dismissOnBack=false 不消费、无浮层不消费）；Tab/Shift-Tab
  按焦点序号环绕（原生靠 Shift 键码 59/60 先行记录）；方向键
  先给焦点组件（valueDrag 调值 step/缺省 (max-min)/20、scroll
  按轴），未消费再移焦点；Enter/Space/DPAD_CENTER 激活
  （浮层切换/select/tap 同点按口径）。焦点可见：作者 focused
  覆盖优先，无覆盖画琥珀描边环兜底。焦点变化安卓窗口经
  announceForAccessibility 播报，原生只记录最近焦点播报
  （无 TalkBack 通道，具名残差）。
- 模型面 apply_behavior_event 新增 key 事件
  （back/escape/tab/shiftTab/方向/enter/space），drawlib 与
  adapter_fake 独立同口径，key12 用例。生成代码与 .t 导出器
  同步（点击启用/焦点环已设计 配置镜像）。

### 主机计数
一致性 196/196（原 184+key12）；导出等价四模型五文件
IDENTICAL（字形/绳包.json 具名差异不变，qemu 恢复后复跑）；
编辑器 drawn 295/0、designer 133/0、designer_ui 190/0、
plugin 412/0 不回归。样本四包 verify-apk 全过、生成物占位 0、
正式包 strings 零注入：debug 安卓 4940f719（129,594 B）/
原生 f6eb6253（158,227 B），正式安卓 b6f6c488/原生 5a7ebbf1。
插件重打包 126,193 B sha256 9fdce273…（零 DT_NEEDED）。
逃生口 sha256 409bcd74… 不变。

### 真机复判（拿锁虚拟屏，四轮并集）
- 返回键关浮层双载体 PASS：安卓 tint 15021→0、原生
  17515→59，pkg 前台不退桌面；无浮层返回双载体默认退出
  PASS（默认事件未砍）。旧包同项双载体退桌面 FAIL 对照成立。
- Tab 焦点序环一圈双载体 PASS（四轮：安卓环心 y 序列
  533→236→684→744→410→474→531、原生 237→692→747→415→
  482→537，玻璃步 blob 与 focusRing 同琥珀不可判具名）。
- Shift-Tab 反向双载体 PASS（滑杆→开关，keyevent 59+61
  分发；keycombination 注入不带 shift 事件、未生效具名）。
- Enter/Space 激活双载体 PASS（开关蓝像素双向翻转）；
  方向键滑杆原生 PASS（蓝质心 +25/-8dp），安卓右 +18dp
  成立、左 -1dp 未证（帧滞后/质心口径，具名残差）。
- 宿主：导入批准/启用/九组件/1.2/设计面/实际预览/引用
  调色板 PASS；停用后导出具名拒绝 PASS（二轮：
  plugin_disabled+disable_export_named_refusal，运行配置
  无导出项）；手机导出 7 文件 PASS（二轮五文件除内核外
  SAME，内核 DIFF 为当时插件含已撤触摸监听、与主机时序差，
  三轮插件已对齐未再对照具名）。
- 行为改参保存仍未证：二轮 scroll-list 十图层把参数行顶出
  semantics dump 上限（param cycler []），三轮改 card 已达
  参数 gap:number 并输入，宿主轮 ssh 中断（host rc=255）
  未落盘核对。宿主核心单测 drawn 295 含每原语
  add→edit param→save→reload，设备 UI 改参保存具名未证。
- 清理每轮核实：判定工程/插件删净、样本卸载、宿主恢复
  判定前 sha 408e9467…、night no、主屏 Aura 未抢、
  adbd tcp -1、锁释放。帧 judge-frames/p2key-device/，
  脚本 judge-bundle-p2key/。

### 残差
行为改参保存设备未证（脚本/通道侧）；安卓方向键左未证；
安卓展开外点关闭 tint 已关但 content_fill 判据未过（脚本
口径）；原生无障碍播报无 TalkBack 通道；Shift 单独按下后
久置再 Tab 可能误判反向（原生无 meta 通道）；用户入口窗口
定义 按下某键 并消费时内核分发不收到（用户处理器优先）；
亲测手感未判。未合 main、未推送、未改 TieHuxer 载荷。
