# C3 图层面板与对称绘制 + 笔画平滑（2026-12-27）

用户 2026-12-27 批准开 C3，亲测追加笔画平滑。未合 main、未推送、
未装机，载荷 aster=59bf96a 未改（REUSE_PAYLOAD，VERSION 核对），
HandDrawTest 未动，收纳形态不回退。

## 图层面板

- 底部把手加「图层面板」图标开关，可收纳面板（展开才占高推挤
  画布），顶层在前：36×28 多边形缩略图、名称+锁定标记、
  kind·混合·透明% 副行、显隐/锁定图标按钮、拖动把手纵拖过
  36dp 换序（上拖升序）。
- 选中层控制行：透明度滑杆、混合循环按钮（正常/正片叠底/
  滤色/叠加）、改名（文本框）、复制、删除。
- 锁定层不可移/变换/删/画布选中（具名「图层已锁定」），复制
  锁定层得到可编辑副本；隐藏层不渲染不命中（画布选中与套索
  均跳过）。

## 模型与导出（中立扩展）

- schema 图层通用字段加性扩展 `name?/locked?/blend?`
  （normal|multiply|screen|overlay），校验具名
  bad-name/bad-locked/bad-blend（图层/覆盖/图标层）。
- drawlib/假适配器 evaluate 非 normal 命令带 blend 键，阴影/
  backdrop/编辑 chrome 不带，隐藏层无命令。
- aster 适配器描述编码 `m=0..3`（基础 normal 不发、覆盖含
  blend 必发含 m=0 复位）；安卓基本库画笔无混合 API，内核
  @code 给 Paint 设 PorterDuffXfermode（MULTIPLY/SCREEN/
  OVERLAY，normal 清除）；原生光栅 混合像素 按公式与底色
  混合，系统字形批量快路混合时绕开逐像素。
- exporter-t 纯 .t 同步（内核模板重生成），等价 5 模型+embed
  51 IDENTICAL（字形具名差异除外）；synth 模型（含
  blend/name/locked/覆盖/instance）双载体 build-t-apk 编译过，
  安卓 DEX 含 PorterDuffXfermode 三模式。
- 设计器预览 PaintContext 无混合 API，预览 blend 为近似
  （具名残差），导出双载体为真混合。

## 对称绘制

- 面板头对称模式循环：关/垂直/水平/双轴/放射（6 份），轴
  默认组件中心、可居中、选择工具拖轴（14/fit.scale 容差）；
  画布虚线轴+轴心点+粉红镜像实时预览。
- 落笔镜像复制为真实图层（变换 anchors/handles，id 后缀
  Sym 唯一化，同一 undo 步），导出不依赖对称开关。

## 笔画平滑（用户亲测追加）

- 实时稳定器：拉线半径 pull=2+强度×16，半径内速度自适应
  EMA（快移 alpha 升高保拐角），预览点即稳定点；落笔补原始
  终点，笔画结束在抬指处。
- 落笔拟合：抽稀 + Chaikin 切角（passes=round(强度×3)）+
  3-tap + RDP（eps=1.2+强度×2.4）+ Catmull-Rom 手柄，手绘
  与画笔盖印路径同走；强度滑杆 0–100% 在图层面板头，默认
  65% 开。
- 对照（单测实测）：抖动线锚点 41→4、转角和 76.66→1.78；
  稳定器最大偏差 0.86（原始抖动 3.00）。
- 抗锯齿核查：设计器画布 HuxerUI FillPath/StrokePath 默认
  AA；安卓导出画笔 AA 开（渐变带内关防接缝，既有口径）；
  原生光栅原为硬边，本轮补 4 子行覆盖率 AA + 横向边缘覆盖
  率 alpha，盖章补 1px 边缘衰减（d² 线性近似无 sqrt）；
  双载体 synth 编译过，像素对照待真机判定。

## 计数与判定包

- 一致性 288/288（280+8 blend 项）；drawn 单测 596 checks,
  0 failures（568+28 C3/平滑/对称）。
- 判定包 TieHuxer-c3-debug.apk 34,308,123 B，sha256
  b3624a48dbc26cbd964d31cc812a74272c1f88bcdd9c51ed6fa8923fee56571a
  （dist/TieHuxer-c3-debug-b357d178.apk 同包，隔离目录
  build-android-uicollapse 增量，载荷 59bf96a）。
- 插件 tiehuxer.ui-designer.rmx 184,962 B，sha256
  221ddeb65db3fa25bad4ca41ddcb48653360fd32c24a6afdde9a5c2aafc60fad
  （导出核心已同步 blend+AA 内核）。
- 构建卡点已解：libclang-18-dev 缺失（apt 源 cogentco 失效，
  切 archive.ubuntu.com 单源装上），已补进 apt 离线缓存
  （46 个 .deb，restore.sh PKGS 加 libclang-18-dev）。

## 残差 / 待真机判定（等用户批准拿锁，不自行装机）

- 面板收展/拖序/显隐锁定/透明混合呈现、对称四模式+轴拖动、
  平滑前后手感与像素、图标辨识——全待判定轮；PorterDuff
  硬件呈现与原生混合像素对照未真机。
- stateOverrides 指向 instance 图层本身的 blend 导出不应用
  （同既有 opacity/visible 口径，evaluate 应用）；子层覆盖
  显式 normal+instance 非 normal 双面边缘不一致；image 图层
  导出既有跳过、blend 随之不导出；未新增 capability id。
- 设计器预览 blend 近似（PaintContext 无混合 API）。
