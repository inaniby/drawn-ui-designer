# 画笔系统模型面与盖印算法口径

状态：加性扩展（不升 drawlib 大版本），旧模型无画笔字段时行为不变。
本文供导出器/运行时内核/编辑器同步实现：数据形态、参数表、盖印算法、
常数与公式以本文为准，参考实现 tools/drawlib.py 与假适配器
tools/adapter_fake.py 已按本文双实现并在一致性套件逐命令对照。
schema 摘要见 model/schema.md §4.1。

## 1. 数据形态

笔画图层 = `path` 图层加 `brush` 字段（不新增图层 kind，理由见
schema §4.1）。笔画存路径 + 画笔引用 + 参数：

```json
{"id": "s1", "kind": "path",
 "shape": {"type": "path", "anchors": [[10, 60], [230, 40]],
           "handles": [null, null], "closed": false},
 "fill": {"token": "ink"},
 "brush": {"ref": "maobi", "size": 24,
           "params": {"spacing": 0.08},
           "seed": 7,
           "samples": [{"at": 0, "pressure": 0.3, "speed": 120},
                       {"at": 1, "pressure": 0.9, "speed": 640}]}}
```

- `brush` 恰有 `ref`（引用 `library.brushes` 中画笔 id）或
  `definition`（内嵌画笔定义）之一；`size` 缺省 16，范围 (0, 512]；
  `params` 逐项覆盖定义参数；`seed` 可选整数 0..4294967295；
  `samples` 可选，`at` 为弧长比例 0..1 升序，`pressure` 0..1，
  `speed` 为逻辑单位/秒非负数。
- 笔画 shape 须为 path（开放或闭合）；fill 恰有 token/color（墨色）；
  不带 stroke/shadow，违反具名拒绝（§6）。

画笔定义：`{"id", "name", "tipPath"|"motif", "params"?}`，恰有其一。

- `tipPath`：笔尖形状，shape 同模型 §4（path/roundRect/ellipse，
  path 须闭合）。单位坐标：原点为笔尖中心，x 轴为行进方向，
  1 单位 = 画笔 size；坐标应在 -2..2，包围盒宽高为正。
- `motif`：`{"paths": [子形, ...]}` 图案笔，子形同 tipPath 口径，
  每印发出全部子形（链条的环、藤蔓的叶与果一类）。
- 自制画笔 = 画一个 tipPath + 调 params，存为定义：工程内进
  `library.brushes`，全局经画笔包导出/加载（§5）。

## 2. 参数表

合并序：下表缺省 < 画笔定义 params < 笔画图层 brush.params
（状态/变体覆盖改 brush 子字段在其后）。未知参数/越界具名拒绝，
不静默钳制。

| 参数 | 缺省 | 范围 | 含义 |
|---|---|---|---|
| spacing | 0.25 | 0.02..4 | 步进 = spacing × size（逻辑单位） |
| scatter | 0 | 0..2 | 散布半径，size 的倍数（沿/垂两向均匀） |
| angleFollow | 1 | 0..1 | 0 固定 baseAngle，1 跟随笔画切线 |
| baseAngle | 0 | -360..360 | 固定笔尖角（度） |
| angleJitter | 0 | 0..180 | 角度抖动半幅（度，均匀） |
| sizeJitter | 0 | 0..1 | 大小抖动半幅（相对，均匀） |
| taperStart | 0 | 0..1 | 起笔渐细占弧长比例 |
| taperEnd | 0 | 0..1 | 收笔渐细占弧长比例（与 taperStart 和 ≤ 1） |
| speedWidth | 0 | -1..1 | 速度调宽：正=快则细，负=快则粗 |
| pressureWidth | 0 | 0..1 | 压感调宽强度 |
| opacity | 1 | 0..1 | 画笔不透明度 |
| flow | 1 | 0..1 | 单印流量（alpha 乘子） |
| grain | 0 | 0..1 | 颗粒感（渲染面，见 §4） |
| softness | 0 | 0..1 | 软边（渲染面，见 §4） |
| glow | 0 | 0..1 | 发光（渲染面，半径 = glow × 印宽） |
| stampCount | 1 | 1..16 整数 | 每步进盖印数（喷枪/颗粒） |

## 3. 盖印算法（双实现逐字同算法）

输入：笔画折线（shape 展平，贝塞尔段 64 步；闭合含回边段）、
合并后参数、size、samples、种子。输出 brushStamp 命令序列（§4）。

1. 弧长表：折线各段长与总长 L。步进 `step = spacing × size`；
   盖印弧长位 `s = 0, step, 2·step, ...` 取不大于 L 者，
   若 `L - 末位 > 1e-9` 补末位 L（保证收笔印落在终点）。
   L 为 0 时只在该点盖一印（切线取 baseAngle）。
   总印数 = 位数 × stampCount，上限 10000，超限具名
   `brush-stamp-overflow` 拒绝（不截断）。
2. 每位取折线点与切线角 tangent（度，atan2(dy, dx)；s 落在段内
   取该段，s = L 取末段）。u = s / L（L 为 0 时 u = 0）。
3. 宽度因子（每位算一次，同位 stampCount 印共用渐细/速度/压感）：
   - 渐细 taper：taperStart > 0 时 `sqrt(min(1, u/taperStart))`，
     taperEnd > 0 时 `sqrt(min(1, (1-u)/taperEnd))`，取小者；
     两者为 0 时 taper = 1。
   - 速度 speed、压感 pressure 由 samples 按 at 线性插值
     （缺该量的采样不参与；无采样 speed = 0、pressure = 1；
     u 在采样区间外取端点值）。
   - 速度因子 `1 - speedWidth × 0.7 × clamp(speed/800, 0, 1)`。
   - 压感因子 `(1 - pressureWidth) + pressureWidth × clamp(pressure, 0, 1)`。
   - 每印大小抖动因子 `1 + (r_size×2 - 1) × sizeJitter`。
   - 总因子 = taper × 速度因子 × 压感因子 × 抖动因子，
     钳制到 0.02..4；印宽 stampSize = size × 总因子。
4. 角度：`delta = ((tangent - baseAngle + 180) mod 360) - 180`，
   跟随角 = `baseAngle + delta × angleFollow`；
   每印角 = 跟随角 + `(r_angle×2 - 1) × angleJitter`（度）。
5. 散布：每印中心 = 位点 + 切线向 `(r_along×2 - 1) × scatter × size`
   + 垂向 `(r_perp×2 - 1) × scatter × size`
   （垂向为切线逆时针 90 度：(-ty, tx)）。
6. 笔尖轮廓：tipPath 或 motif 各子形展平后按弧长重采样 32 点
   （闭合，起始点为首锚点，同模型重采样口径）；每点先乘 stampSize、
   按印角旋转、平移到印中心，得设计坐标点列，再经图层既有变换
   （constraints/尺寸缩放/layout cell/scroll 平移）到实际坐标。
   印宽 size 字段与 glowRadius 按 `(sx + sy)/2` 缩放
   （sx/sy 为实际/设计尺寸比）。
7. 伪随机：LCG `state = (1664525 × state + 1013904223) mod 2^32`，
   取值 `state / 2^32`（先推进再取值）。每印固定抽 4 个数，序为
   r_along、r_perp、r_size、r_angle，参数为零也照抽
   （改参数不重排已有随机序列的对应关系）。
8. 种子：brush.seed 给定时直接用（0 映射为 0x9E3779B9）；
   缺省由 FNV-1a 32 位派生：初值 2166136261，对字符串
   `图层id|画笔id|size|spacing|scatter|angleFollow|baseAngle|`
   `angleJitter|sizeJitter|taperStart|taperEnd|speedWidth|`
   `pressureWidth|opacity|flow|grain|softness|glow|stampCount`
   的 UTF-8 字节逐个 `state = ((state xor byte) × 16777619) mod 2^32`，
   数值以 %.6g 格式（合并后参数全量，含缺省）；结果为 0 时
   映射 0x9E3779B9。注意：改任一参数会换种子、散布图案整体重排，
   要固定图案请显式写 seed。
9. 动画种子帧：关键帧 seed 使笔画折线各点按帧插值收拢到 seed 点
   （与路径图层种子口径一致），盖印随之收拢；opacity 帧同既有口径。
10. 数值舍入：命令 center/size/angle/glowRadius/alpha 与 paths
    坐标均 round 到 6 位小数。双实现容差 0.01 逻辑单位、
    颜色精确相等（同模型 §6 一致性口径）。

## 4. 命令形与渲染面义务

```json
{"op": "brushStamp", "brush": "maobi", "index": 0,
 "center": [10.0, 60.0], "size": 0.48, "angle": -12.5,
 "paths": [[[x, y], "...共 32 点"]],
 "color": "#1A1A2E...", "alpha": 0.828,
 "softness": 0.25, "grain": 0.0, "glow": 0.0, "glowRadius": 0.0}
```

- paths：笔尖 1 个子形或 motif 全部子形，闭合点列（末点连回首点，
  不重复首点），实际坐标。
- color：fill 墨色按主题解析，alpha 已乘
  图层 opacity（动画帧后）× params.opacity × params.flow；
  alpha 字段即所乘因子（供渲染面核对，不得重复乘）。
- softness：软边强度 0..1，渲染面以印宽为尺度做边缘羽化
  （0 为硬边）；grain：颗粒强度 0..1，渲染面在印内做确定性颗粒
  镂空/噪点（图案细节属渲染面，不进一致性对照，但强度须生效）；
  glow/glowRadius：发光强度与半径（实际坐标），渲染面在印下先画
  同色发光（模糊半径 glowRadius），再画印本体。
- index 为笔画内印序号（0 起，含 stampCount 展开序），
  brush 为画笔 id。instance 展开时 paths/center 随 rect 平移、
  alpha/color 随 instance opacity 缩放；根键盘避让 pan 同步平移。
- 命中：follow 点击区跟随全部盖印子形（射线法），非笔画包围盒。

## 5. 画笔包 drawbrush/1

```json
{"schema": "drawbrush/1", "id": "builtin-presets", "name": "内置画笔预设",
 "version": "1.0.0", "author": "可选",
 "brushes": [画笔定义, "..."]}
```

工具函数（tools/drawlib.py）：validate_brush_pack（具名问题列表）、
load_brush_pack（路径或对象，坏形具名拒绝）、make_brush_pack
（由定义数组组装分享包）、merge_brush_pack（合并进
library.brushes 返回新库，id 冲突默认具名 `duplicate-brush`、
replace 为真才替换）。内置预设包 brushes/presets.json 共 13 支：
毛笔（尖头叶形笔尖、渐细+速度/压感调宽）、马克笔（扁头斜切、
角度弱跟随）、铅笔（不规则颗粒笔尖）、钢笔针管笔（圆头）、
水彩（波浪软边）、喷枪（软边多印散布）、粉笔（锯齿高颗粒）、
蜡笔（圆钝中颗粒）、霓虹发光（小圆头+glow）、图案链条（环形
motif）、图案缝线（虚线段 motif）、图案藤蔓（叶+果+茎 motif）、
图案星点（四角星 motif）。预设笔尖均为真实路径定义，非占位。

## 6. 具名错误

validate/求值共用 code：unknown-brush（引用未声明）、bad-brush /
bad-brush-id / bad-brush-name / bad-brush-tip（笔尖与图案并存或皆无、
笔尖未闭合、坐标越界、包围盒退化）/ bad-brush-motif、
bad-brush-params / unknown-brush-param / bad-brush-param（越界）/
bad-brush-taper（渐细和超 1）、bad-brush-layer（brush 形态错或
不在 path 图层）、bad-brush-ref / bad-brush-size / bad-brush-seed /
bad-brush-samples / bad-brush-sample、bad-brush-shape（笔画 shape
非 path）、bad-brush-paint（fill 非 token/color）、
brush-stroke-unsupported / brush-shadow-unsupported、
duplicate-brush（库内或合并冲突）、bad-brush-pack-schema /
bad-brush-pack-brushes、brush-stamp-overflow（盖印超 10000）。
完整性：用画笔未声明 brushStamp 能力警告 missing-brush-capability。

## 7. 残差与边界

- fill 只认 token/color：渐变/毛玻璃墨色未做（具名拒绝，不兜底）。
- grain/softness/glow 的像素级呈现属渲染面，模型面只保证参数
  随命令下发且双实现一致；真机呈现判定不在模型面范围。
- 非等比尺寸缩放下笔尖随坐标变换变形（同 path 图层口径），
  size 字段取两轴比均值。
- samples 只存 at/pressure/speed 三量；原始触摸点列由编辑器
  拟合为 shape anchors 后入模型，不另存点列。
