# C2 专业画板报告（贝塞尔手柄/节点类型/路径布尔）

状态：主机收口，真机判定部分通过；画布 Pointer Move 丢失问题
转入界面重构轮必修（gesture 层稳定 Key + 不打断手势），修后复判。
未合 main、未推送、载荷 aster=59bf96a 未改。

## 实现面

- 模型：path shape 加性可选 `anchorTypes`（corner/smooth/symmetric，
  与 anchors 等长，缺省 corner），validate 具名 `bad-anchor-types`，
  canonicalize 往返保留；几何真相仍 anchors/handles，导出器零改动，
  注入 anchorTypes 后生成物 diff 为空实证。模型不升版本。
- 编辑器核心：钢笔按下加锚点+拖动对称手柄（一次撤销）、节点类型
  角点/平滑（共线保长）/对称（镜像等长）、手柄拖动按类型约束对侧、
  手绘笔画 Catmull-Rom 拟合 handles+anchorTypes（锚点数不变）、
  路径布尔并/交/差/异或（自写多边形布尔，孔洞桥接 even-odd，
  失败具名不改动）、MoveAnchor 手柄随锚点平移、增删锚点保持等长。
- UI：手绘栏追加角点/平滑/对称与并/交/差/异或（伙伴为下方最近
  path 图层），画布 overlay 画手柄线+圆点，节点工具手柄优先命中。

## 计数

- 一致性 250/250（C2 新增 5 项；画笔模型面后升 273/273）。
- 编辑器单测 457 checks 0 failures（C2 新增 26 项：布尔四运算
  面积、带孔差集、手柄镜像/共线、手绘拟合等）。
- 导出等价：anchorTypes 不进生成物，diff 实证一致。

## 真机判定（虚拟屏，拿锁串行，包已装回主屏）

包 TieHuxer-c2canvas-debug.apk sha256
5371fdf4cfb39ae149978eeddf67a8cbcf21c47065efda6477320ab0beeb006f，
台账登记+三方核对 OK，HandDrawTest 前后未动，判定工程已清理。

- PASS：设计面打开、画布 bounds、钢笔四锚点落盘（相对几何精确，
  VD 原点 Y 残差 5 设计单位具名；主屏绝对落点 touchfix3 已证
  恒等变换）、节点类型按钮可达、布尔按钮可达。
- FAIL（产品侧）：钢笔拖手柄 Move 不生效（handles 停在锚点）、
  节点拖手柄只有 Down 生效、手绘笔画 Move 不生效无新图层、
  布尔并集未生成图层（原因未定性，消息未捕获）。
- 判定侧已排除：快拖/慢拖、栏滚动、保存按钮位置均已修正复判，
  Move 丢失在三轮一致。touchfix3 版手绘 Move 曾生效，C2 版回归，
  疑 Down 时整页重建打断手势（gesture 层无稳定 Key）。

## 残差

- Move 丢失必修后复判：手柄拖动镜像、布尔并集、手绘拟合落盘、
  节点类型切换（曾 PASS 一轮、复判 FAIL，滚动可达不稳）。
- 锚点多选框选、整层变换手柄本轮未做（界面重构轮补变换框）。
- 布尔退化情形（共边/相切）具名报错口径未真机。
- 亲测手感未判。

## 复判收口（2026-12-27）

Move 丢失根因：gesture_layer 同 View 上 DragGesture{0} 抢竞技场，
去掉后复判钢笔手柄对称 PASS（handles [[15.169,34.097],
[44.831,15.903]]）、布尔并集 PASS（layers [label,bool]）、
手绘拟合 PASS（8 锚点 smooth）。判定包 boolfix 733f3fc3…，
台账三方核对 OK，HandDrawTest 未动。
