# 画笔导出器/内核同步报告（2026-12-26，主机侧）

模型面口径见 BRUSH-MODEL.md 与 model/schema.md §4.1；本报告只记
aster 适配器、纯 .t 导出器与生成内核的画笔实现面、等价实证、
计数与残差。未拿真机锁、未装机、未合 main、未推送；载荷 aster
树 `~/workspace/worktrees/merge-argorder-main-20261224`（59bf96a）
未改（git status 干净）。

## 实现面

- **生成期盖印**：Python 适配器（tools/adapter_aster.py）与纯 .t
  导出器（exporter-t/）都在生成期按 BRUSH-MODEL 同一算法展开
  盖印子形表，生成组件保存全部盖印点（每子形 32 点）、印中心、
  印宽；运行时按实际尺寸、constraints、种子进度、
  positionBinding 映射。算法对齐点：笔画折线展平（贝塞尔 64 步、
  椭圆 288 段、圆角每角 48 段、开放补末锚点）、步进
  spacing×size 与末点补盖、总印数上限 10000 具名
  `brush-stamp-overflow`、sqrt 渐细、速度/压感宽度因子与
  0.02..4 钳制、角度跟随、沿/垂向散布、大小/角度抖动、LCG
  （1664525/1013904223 mod 2^32，先推进后取，每印固定抽 4 个，
  序 along/perp/size/angle）、显式 seed 0 映射 0x9E3779B9、
  缺省种子 FNV-1a 对 `图层id|画笔id|size|全16参数`（%.6g）
  派生、笔尖/图案子形弧长重采样 32 点、alpha =
  图层 opacity × brush opacity × flow 不重复乘、未知画笔具名
  `unknown-brush`。
- **内核条件段**：KERNEL 模板含 `__BRUSH_CANVAS__` /
  `__BRUSH_HIT__` 两占位，仅模型含画笔时拼入画笔段
  （`绘制画布.画笔盖印多边形/画笔颗粒填充/画笔缩放填充`、
  `绘制组件基类.点在多边形段/画笔命中`），无画笔替换为空。
  双载体共用共享算法，最终走各载体已有 `填充多边形`
  （安卓窗口 Canvas 路径、安卓原生窗口原生表面扫描线），
  参数同效。
- **softness/grain/glow 参数生效**（同色近似呈现，非像素规范）：
  glow 在本体下先画同色放大、低 alpha 多遍，近似半径
  glow×印宽；softness 多遍缩放 alpha 羽化且本体 alpha 相应
  降低，softness=0 单遍硬边；grain 印内确定性网格裁剪镂空
  （格宽 印宽/6 且最小 0.8、格哈希决定跳过与 alpha、跳过比例
  grain×0.55、Sutherland 四半平面裁剪）。
- **命中跟随盖印子形**：hitAreas follow 指向画笔图层时生成
  `画笔命中`，对全部盖印子形射线法判定，非包围盒。
- **覆盖语义**：烘焙的 instance/固定状态/固定变体覆盖在盖印前
  按 drawlib 口径浅合并 brush（params 整表替换），几何生效；
  运行时状态/变体覆盖的 fill/opacity/visible 与渲染参数
  opacity/flow/grain/softness/glow 生效（覆盖 params 时五项
  全量赋值，缺项回定义/缺省）。
- **预览**：每盖印子形输出一个 path 预览层，opacity 已乘
  brush opacity×flow，带 `brush` 信息（ref/index/sub/center/
  size/softness/grain/glow）与 `brush` marker。
- **exporter-t 双实现**：模型面（展平/重采样/操作字段）、展开面
  （完整盖印，含 .t 版 atan2 与 %.6g 文本）、生成面（字段/绘制/
  命中/布局格/位置绑定）、元数据面（预览印层）、内核模板
  （make_kernel_template.py 支持画笔段条件拼接，导出器传
  含画笔标志）。展开入参打包进导出上下文（避编译器嵌套调用
  参数上限 14）；长字符串拼接链拆步（同上限）。
- **样本**：新样本 brush-sample/（不扰动 minilib 消费者），组件
  「画笔笔画」320×200：毛笔 maobi 一层（size 26、spacing 覆盖
  0.22、带 pressure/speed samples）+ 图案笔 pattern-chain 一层
  （size 30、seed 7），hitAreas follow 毛笔层，appear 含种子点，
  pressed 覆盖渲染参数。

## 等价实证

- **无画笔生成物不变**：改前固化 minilib、synth 生成物为基线，
  改后重生成 `diff -r` 两模型均为空（NO-BRUSH-IDENTICAL）。
- **五文件逐字节一致**：exporter-t/tests/run_equivalence.sh
  （ASTER 指向载荷树）五模型 minilib/blank/example/synth/brush
  × 五文件（源代码/内核.t、源代码/组件.t、组件元数据.json、
  README.md、lib.json）= 25 处 IDENTICAL，退出码 0；
  源代码/字形.t 与绳包.json 字形条目为具名差异（手机端无 PIL
  点阵骨架），与既有口径同。
- **盖印数值一致**：样本适配器盖印与 drawlib `brushStamp`
  命令逐印对照 72 印，center/size/angle/全部 paths 最大差约
  5.0e-07（drawlib 六位小数舍入量级）；tests 内同口径断言。
- **一致性套件**：tests/run_checks.py 280/280 通过（基线 273
  只增不减，新增 7 项：样本 validate/completeness、参考/假适配
  器求值与双预设盖印、适配器盖印逐印一致、内核画笔段/绘制/
  命中/预览印层、无画笔不注入、未知画笔具名、几何覆盖警告且
  渲染参数生效；brush-sample 亦纳入中立 grep）。
- **双载体主机构建**（无现成 verify-apk 脚本，按
  judge-bundle-p3/build-sample.sh 口径，载荷树 aster +
  stdlib-t + runtime，样本 main 在 /tmp，未装机）：
  安卓窗口 activity APK 127,548 B
  sha256 0decf9f7f20c2c83…；安卓原生窗口 native APK
  144,442 B sha256 f7d7f371f946cb99…；两载体 rc 0。

## 计数

- 样本盖印：毛笔 61 印、图案链条 11 印（每印 4 子形），
  brushStamp 共 72，盖印子形 105，盖印点 3360。
- 等价：5 模型 × 5 文件逐字节一致；tests 280/280。
- 生成物量级（样本）：内核约 217 KB、组件约 229 KB、
  元数据约 249 KB（盖印点表占大头）。

## 残差

- grain/softness/glow 为参数同效的近似像素呈现（网格镂空、
  多遍缩放、同色放大层），非模型命令的像素级规范；真机呈现
  （软边阶梯、颗粒密度、发光范围）未判定。
- 运行时状态/变体覆盖画笔几何参数（ref/definition/size/seed/
  samples 及 spacing/scatter/角度/抖动/渐细/速度/压感/
  stampCount）不重盖印，生成期具名警告
  `brush-geometry-override-not-restamped`；渲染参数生效。
- 种子动画为盖印点/中心向 seed 插值（与既有 path op 同），
  不等同 drawlib 对收拢后折线重新盖印（印数/散布/笔尖尺寸
  口径不同）。
- exporter-t 展平点表容量 16384 点，超限具名
  `brush-shape-too-large`（Python 无此上限）；采样收集上限
  4096 个有效采样点，超过部分忽略。两处与 Python 行为不同，
  常规模型不触达。
- 非等比缩放下印宽/glow 尺度取两轴平均；盖印点本身按仿射
  变换（笔尖形随之变形）。
- fill 只支持 token/color 墨色；渐变/毛玻璃墨色、stroke/
  shadow 不作为笔画本体渲染（预览 stroke/shadow 为 null）。
- 定义无 id 时预览 ref 为空串（validate 要求 id，常规不触达）。
- 未做真机判定、未装机；双载体仅主机编译通过。
