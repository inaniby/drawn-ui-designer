# P2 路 D：.t 导出器同步 + 插件重打包

范围：只改 `exporter-t/`、`plugin-native/`（生成目录
`源代码/导出核心/` 与包 `plugin.so`/`.rmx`）。未改
adapter_aster.py/minilib/编辑器；未合 main、未推送、真机未判。

## 1. 内核模板重生成

`exporter-t/tools/make_kernel_template.py` 重跑：KERNEL
89,532 B / 2,740 行 → `源代码/内核模板.t` 2,901 行
（149 段，含 `]]` 39 处；工具头注释计数改动态生成，
原写死 13）。仅包名一处替换，口径不变。

## 2. 生成逻辑同步（exporter-t 核心 11 文件共 10,363 行）

- 模型面（1,276 行）：属性/事件名表补
  subtitle/value/valueText/onAmount/expanded/expandProgress/
  scrollOffset 与 selectionChanged/valueChanged/scrollChanged/
  overlayChanged/longPressed/swiped/dragged/focusChanged；
  状态序加 expanded（…selected<expanded<disabled）+ 内部展开
  条件；ellipse 展平（36 点，旧具名差异消除）；新增行为工具
  （layer_natural_rect/path_points/point_at_arc/layout_cells
  四方向格映射/behavior_of 首个与 beh dict 末个双口径/prop_of）。
- 展开面（783 行）：全 animations 扫描（appear 种子后写覆盖；
  不透明度只记首个出现该图层的动画首帧、anim_kind
  bound/appear 随之定，与 Python op_by_layer 守卫逐项同）；
  instance expanded 属性入固定状态；top_layer 传播；
  positionBinding 顶层保留、instance 内按属性值弧长烘焙
  （path 顶点/text 矩形）；文本绑定按属性类型
  格式化数值/逻辑文本；icon 操作带动画/顶层图层。
- 生成面（1,988 行）：根容器 需要毛玻璃 标记；layout 生成期
  格映射；overlay 内容绘制序后置；属性 setter 同步
  （value→当前值/值文本、onAmount/expandProgress→绑定进度、
  scrollOffset→滚动偏移纵）；语义标签/值表达式；
  gen_behavior_wiring 全量（配置行为 layout/scroll/focus/
  select/valueDrag/gesture/overlay/stateMachine/
  progressBinding 初值 + 值/选择/展开/滚动/手势/焦点/
  同步绑定进度钩子 + 状态转移 + 沿路径填值路径/路径拖动比例）；
  位置绑定路径表/填路径（path 与 text）；绘制分段
  （6 操作/段）、scroll 保存+裁剪+平移+逐项虚拟守卫+恢复、
  overlay 守卫+遮罩（scrim 令牌/回退色、模态 .35/非模态 .15）、
  backdrop 填充种类 3（含状态覆盖）、毛玻璃变量、
  bound/appear 动画进度分支、hitAreas 事件名
  EVENT_NAMES.get(…,被单击) 口径。
- 元数据面（609 行）：根 行为 rootContainer；组件
  行为/语义/状态机/焦点序；状态属性加 展开、动画属性加
  绑定进度（在 出现进度 前）；预览形态按角色
  list/slider/switch/container；绘制库 capabilities；
  来源 schema 随库；预览场景 schema 随库版本
  （drawlib-preview/1.2 等）、markers（backdrop/layout/
  overlay/scroll 排序子集）、behaviors/stateMachine/
  semantics、图层 backdrop/layout/scroll/overlay/
  positionBinding/visible 标记。
- 导出器：接受 drawlib/1|1.1|1.2；生成头 schema 随库版本。
- 数学面精度两修（合成例实证）：弧度改 CPython
  math.radians 口径（角度×π/180 常量，原 (角度×π)/180
  差 1ulp）；斜边改 double-double 平方和+残差修正的
  正确舍入 hypot（原 sqrt(x²+y²) 差 1ulp，曾致 ellipse
  重采样顶点 -0.0 与 check 图标顶点 .xx25 边界翻转；
  two-sum 误差公式初版双计已修正并复验）。

## 3. 等价 harness（四模型，五文件逐字节一致）

`bash exporter-t/tests/run_equivalence.sh` exit 0：
minilib（drawlib/1.2 九组件）、blank、example
（1.1 模板）、synth（新增合成模型
`exporter-t/tests/synth-model/`：grid layout+横向 scroll+
overlay dialog 模态+backdrop color/token 状态覆盖+
valueDrag 横轴+select multiple+gesture 三类+focus 组+
stateMachine select/toggle 触发+progressBinding 通用属性+
positionBinding 顶层 text/instance 烘焙 path+text+
ellipse+image 跳过+spring+双 hitAreas）——
`源代码/内核.t`、`源代码/组件.t`、`组件元数据.json`、
`README.md`、`lib.json` 全部 IDENTICAL。
具名差异不变：`源代码/字形.t` 骨架（手机端无 PIL，
字形集 minilib 93/blank 20/example 44/synth 30 字），
`绳包.json` 仅字形条目 bytes/sha256 两行不同。
行为回归：重跑 7 文件全 unchanged；手改 组件.t 后
.handedit.bak 备份+警告、产物恢复与 Python 逐字节一致。

## 4. 插件重打包 + 探针

`plugin-native/build.sh` 同步核心 11 文件（与 exporter-t
逐文件 diff 一致）+ 核心适配，重打包：

| 包 | 字节 | sha256 |
|---|---|---|
| plugin-native/tiehuxer.ui-designer.rmx | 114,770 | f3941f39f814d77301a93592523bb29054455c411f1a6c26ff42c1c2e5f81692 |
| plugin-native/plugin.so | 443,080 | 159ce208d7f93427b61e9bb210750fd42ba6ea088efa484a71ada9c89ba41cde |

> 注（路 F）：上表插件包哈希已被 p2-f.md 重打包取代，
> 以 p2-f 为准。

plugin.so：dynsym 恰契约三符号
（tiehuxer_native_query_v1/call_v1/set_host_v1）、
零 DT_NEEDED、SONAME plugin.so（readelf 核）。
qemu 探针 `plugin-native/probe/run-probe.sh` exit 0：
**11/11 PASS**（probe checks: 11，progress=3、diag=6；
toolchain 导出成功、7 文件落盘、字形警告具名、
export_dir 逃逸与未知工具具名拒绝）。探针模板仍为
1.1 example（resources 未动，导出内核已是 P2 内核）。

## 残差

- 字形点阵手机端方框占位（具名差异不变）；真机未判，
  插件新包未装机（判定须拿锁，含 1.2 模型手机导出对照）。
- Python 侧观察（未改、等价复制）：expand_ops
  op_by_layer 守卫使每图层只记首个动画首帧不透明度，
  生成侧 `0 in ao and 1 in ao` 恒假，动画不透明度
  （含 progressBinding bound 分支）实际不生成；
  .t 同口径。若适配器修复此守卫，导出器须同步重跑等价。
  （路 F 已修复并同步导出器重跑等价，见 p2-f.md。）
- validate_on_export 仍为结构基本检查（既有）；
  几何点表 4096 点上限、非标量文本默认值等既有具名
  差异不变（EXPORT-REPORT §A）。
