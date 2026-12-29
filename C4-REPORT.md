# C4 颜色/渐变编辑器 + 描边样式 + 取色（主机轮，2026-12-27）

纪律：未装机、未拿判定锁、未合 main、未推送；载荷 aster=59bf96a
不变（REUSE_PAYLOAD，VERSION 核对）；HandDrawTest 未动；收纳/图标化/
长按气泡第三修/工具重叠避让/组件下拉/双指缩放未改机制（新图标走
icon_button 自动接气泡，底部把手丸加样式图标后障碍矩形 228→272 同步）。

## 四项完成度（主机证据，未真机判定）

1. **颜色编辑器**：样式面板（底部把手「样式面板」图标，可收纳，
   默认收起）目标切换填充/描边/画笔墨色；官方 Lib-ColorPicker
   Compact（饱和明度面+色相滑杆+透明度+RGB/HEX 输入+色板+取色
   钩子）+ 自绘色相环拖动设色相 + HSV/A 四滑杆数值；令牌色列表
   （色块+名，点选设令牌，停靠亦可）；工程级色板保存/删除模式 +
   最近颜色（`library.palette`/`recentColors`，随 library.json
   保存，导出忽略）；当前色块+HEX 读数；清除填充/描边（双空具名
   拒绝）。
2. **渐变编辑器**：无渐变/线性/径向切换（实色/令牌/backdrop 转
   两停靠保色，异种互转保停靠）；停靠条（渐变条+手柄，拖动移
   停靠、点空白加停靠、加/删按钮，封顶 8/下限 2 具名拒绝，选中
   停靠后颜色/令牌编辑作用于停靠）；角度转盘拖拽设方向；径向
   中心方框拖拽 + 半径滑杆；填充/描边均可渐变（描边渐变旧导出
   静默丢弃已修，图标描边渐变求值丢弃已修）。
3. **描边样式**：宽度滑杆、虚线开关+线段/间隙/偏移滑杆、端点
   平/圆/方、连接尖/圆/斜、描边对齐内/中/外（图标三选）；模型
   可表达（见下），缺省值不存字段；实色/令牌覆盖保留
   width+样式（求值/假适配器/描述编码/C++ 统一）。
4. **取色**：悬浮工具条「取色」吸管工具，拖动自动展开放大镜，
   松手采样（求值场景 src-over 合成，渐变/描边/虚线/对齐感知）
   应用到当前目标填充/描边/画笔墨色，probe
   `drawn_eyedropper #RRGGBBAA <target>`；ColorPicker 取色钩子
   同切此工具；墨色设置后新画笔/手绘/圆角矩形用字面色，未设
   保持令牌默认。

预览渲染实际效果：DrawSceneCmds 径向走原生 RadialGradient、
描边走 StrokeStyle（宽/虚线/端点/连接，旧 join 恒 Round 改按
模型）、渐变描边走 Brush+bounds、对齐内 PushPathClip+双倍宽
（精确），对齐外预览双倍宽居中近似（PaintContext 无 clip-out，
具名残差，导出精确）。

## 模型中立扩展（加性）

- 径向渐变 `{gradient:{type:"radial",center?:[0..1,0..1],
  radius?:(0,4],stops}}`（缺省 center [0.5,0.5]、radius 0.5
  包围盒长边比）；求值命令 radial 带实际 center/radius、无 angle，
  线性旧形不变；stops 上限 8。
- 描边样式 stroke 字段 `dash{on,off,offset?}`/`cap`/`join`/
  `align`，缺省 butt/miter/center/实线；求值只带非缺省键，
  虚线随描边缩放比缩放。
- `library.palette`/`recentColors` 工程级编辑器数据。
- 能力 id 新增 `radialGradient`/`strokeStyle`；校验具名：
  bad-gradient-type/center/radius、gradient-stops-too-many、
  bad-stroke-dash/cap/join/align、stroke-style-on-fill、
  bad-palette/bad-recent-colors；completeness 缺能力警告两码。
- 描述编码：填充径向 f=4、描边线性 s=2/径向 s=3、样式后缀
  6 项（全缺省旧形逐字节不变）；覆盖描边从基础块保留
  width/样式。schema.md 已补。

导出内核：径向同心带裁剪填充（28 带）、渐变描边圆盘采样
（双载体同算法）、安卓窗口 Paint cap/join/DashPathEffect +
clipPath/clipOutPath 对齐、安卓原生窗口四边形带虚线/端点/
连接/对齐。实证坑：@code 描边样式 peer 方法仅描边重写调用时
被 dex-gc 剪掉（synth/minilib activity dex 无 DashPathEffect），
改取画笔应用样式+填充无操作根裁剪方法后 dex 含
DashPathEffect/clipOutPath/clipPath/setStrokeCap/setStrokeJoin/
setPathEffect（旧 FAIL/新 PASS）。

## 计数与包

- 一致性 `tests/run_checks.py`：**308/308**（288→+20 C4 项：
  双适配器逐命令、径向实际值、样式键/缺省无键、图标渐变、
  虚线缩放、覆盖保留、校验具名、能力/completeness、描述编码、
  内核串、色板往返）。
- 双导出等价 harness：**51 IDENTICAL**（字形具名差异除外，
  synth 含 C4 图层）。
- 编辑器单测 drawn：**619 checks, 0 failures**（571→+48）；
  designer_ui 接线：**216, 0**（209→+7）；designer：174, 0；
  core：378, 0。run-tests.sh 全套在 plugin 套件停：426 checks
  1 failure（extension declaration needs class）——该文件
  2026-12-27 12:34 被并行线改动，非 C4 改动，未顺手修。
- synth 双载体编译（aster build-t-apk，基本库 79 文件）：
  安卓窗口 87,906 B sha256
  `16a61754f1a69690d1a1923a1a903048ed503c0ee1b658172791553015ab7465`；
  安卓原生窗口 93,974 B sha256
  `6f4c7ba8929c125dd52a29db2b95424c50b6da0a684b4ec818ddea78747deafd`。
- 插件包 `plugin-native/tiehuxer.ui-designer.rmx` 191,451 B
  sha256 `3ac84a585c7c4c986ed664b7ac94ba8e0a19e8451e4ad561ddb2d09fc7172bef`
  （plugin.so 716,400 B，导出核心已同步 C4）。
- TieHuxer 判定包 `dist/TieHuxer-c4-debug.apk`（同包
  `TieHuxer-c4-debug-6ab3571d.apk`）34,476,059 B sha256
  `99a65dfd1d343818b7b55a2aefa36695778395706c01d1ff20f85364a16d8eee`；
  包内 assets/compiler/VERSION 核对 aster=59bf96a 不变。
  构建口径 BUILD_DIR 须绝对路径（相对路径 zip 阶段失败 rc15，
  已复跑成功）。

## 残差（具名，未真机不得称已过）

- 径向半透明停靠：内核同心带叠加加深，预览原生 RadialGradient
  不叠加，两者半透明像素不一致（不透明精确）。
- 渐变描边：平端点近圆、尖/斜连接近圆（圆盘采样）；半透明盘叠加。
- 描边 backdrop 导出仍旧形无色（求值 backdropBlur，导出不真实现）。
- 预览描边对齐外近似（无 clip-out）；取色合成忽略 blend；
  预览 blend 近似（既有）。
- DashPathEffect phase 语义、clipOutPath、原生四边形带像素、
  色相环/停靠条/角度转盘拖动手感、取色放大镜、样式面板布局
  与工具条零重叠——全待真机判定。
- 停靠条拖动以面板宽估算（window_w-24），窄窗/分屏可能偏移；
  颜色/停靠/滑杆拖动逐事件 PushUndo（撤销步数多，未合并）。
- 条件覆盖块之间描边 width/样式互保只从基础块保留（边缘）。
- 样式面板深层行有文字标签（HSV/虚线数值行），图标化残差同前。
- synth 模型既有校验/求值不干净问题非 C4 引入，未改口径。

## 判定口径（等批准，不自行判定）

样式面板收展与把手气泡、目标切换、色相环/饱和明度面/HSV/RGB/
HEX/透明度、令牌色、色板保存删除、最近颜色、停靠增删拖动、
角度/径向中心半径拖拽、虚线/端点/连接/对齐像素（预览与构建
后双载体并排对照）、取色 probe 与放大镜、工具条零重叠、
旧项不回退（收纳/图标气泡/组件下拉/双指缩放/图层面板）。
装机前按台账三方核对 sha256。
