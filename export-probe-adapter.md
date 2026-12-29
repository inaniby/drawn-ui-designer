# Python 导出适配器拆解（移植 .t 准备，只读分析 2026-12-25）

对象：`tools/adapter_aster.py` 2199 行/86,870 B；`tools/drawlib.py` 2147 行/108,875 B；
`minilib/`（library.json + cloud-button/badge/card 三组件，均为 canonicalize 规范化单行 JSON）；
`plugin/chain-out/example/导出/绳包/链路验证库/` 产物。
实证：本机重跑 `python3 tools/adapter_aster.py plugin/chain-out/example/模型 /tmp/exp-example`
与 chain-out 产物 `diff -rq` 零差异（逐字节可复现）；minilib 导出与 example 仅差库名/id 长度 1 B 级。

## 1. 适配器管线分段

入口 `main(argv)`（2127–2196）：`adapter_aster.py <模型目录> <输出绳包目录> [--glyphs 额外字符]`。

| 段 | 位置 | 做什么 |
|---|---|---|
| 读模型 | main 2140–2145 | `json.load(library.json)`，按 `lib["components"]` 顺序读 `components/<cid>.json`。包名段由 `lib.id` 派生：非 `[A-Za-z0-9_]`→`_`，数字开头/空加 `lib` 前缀，`pkg="绘制."+seg` |
| 校验 | main 2141 一行 | **仅** `assert schema in (drawlib/1, drawlib/1.1)`。不调 drawlib.validate/completeness；坏模型直接 KeyError/AssertionError 崩。校验在链外：`plugin/verify_chain.py` 导出前另跑 `drawlib.py validate+completeness` |
| 字形集收集 | main 2148–2155 | 字符集 = `--glyphs` ∪ `0123456789.:：%+-/ ` ∪ 各组件属性 default ∪ 各图层 properties 值，`sorted(chars)`（码点序）后 `gen_glyphs` |
| 求值/展开 | `expand_ops` 1529–1660 | 见下；产出扁平 ops 列表（path/text），坐标已变换到顶层组件设计坐标 |
| 生成 | `gen_components/gen_one_component` 1745–1984、`gen_metadata/preview_scene/base_props` 1988–2125、`gen_glyphs` 1429–1501、KERNEL 常量 108–1426 | 拼 .t 源码行列表 + 元数据 dict |
| 写盘 | `write_generated` 16–42、main 2178–2194 | .t 加两行头（`sha256=<正文哈希>`）；旧文件头哈希与正文不符判手改，备份 `<文件>.handedit.bak` 并警告；内容相同报 unchanged 不重写。最后写 `绳包.json`（含前 6 文件 bytes+sha256，`sorted(files)`） |

`expand_ops(lib, comps_by_id, comp, ox, oy, sx, sy, ctx, prefix)` 递归展开，ctx =
`{top, fixed_state, fixed_variants, prop_values, overrides, constraints}`：

- **嵌套 instance**：递归子组件，原点/缩放按 `rect/designSize` 累乘；实例的 state/variants/
  properties/overrides 在展开时**烘焙**（`selected=True` 属性自动并入 state）；constraints
  传给子组件全部图层（再嵌套时被内层 instance 的 constraints 替换，不累积）。
- **图标 icon**：查 `lib.icons[icon]`，每图标图层按 viewBox→rect 缩放成 path op；
  fill 取图层优先、否则图标层，stroke 只取图标层。
- **path**：`flatten`（45–75：roundRect 每角 12 点弧；path 每段三次贝塞尔 24 点，无 handles
  取锚点）→ `resample`（77–92：闭合弧长重采样恒 **64 点**）→ 仿射变换。shadow 的 dx/dy/blur
  随实例缩放预乘。`appear` 动画的 seed 点与 opacity 关键帧（at=0/1）挂到 op。
- **text**：rect 变换；顶层 bind→`内部<属性名>` 运行时变量，嵌套 bind→实例属性值/默认值烘焙
  为 `[[...]]` 字面量；fill 缺省回退 textStyles 的 colorToken；bold=fontWeight≥600。
- **变体/状态覆盖块 blocks**：每 op 带 `[(条件表达式|None, {字段})]`。顶层组件：变体轴→
  `内部尺寸/色调 == [[value]]`、状态→`内部悬停/聚焦/按下/选中/可用==假`，保留**运行时分支**；
  嵌套实例命中的变体/状态/overrides→条件 None，生成时合并进 base 烘焙。覆盖序固定：
  基础 < 变体（轴声明序、值 dict 序）< 状态（STATE_ORDER=hover<focused<pressed<selected<
  disabled）< 实例 overrides < 动画不透明度（gen_one 末尾乘）。
- **渐变/阴影**不在展开期求值：fill.gradient/shadow 原样进 base/blocks，生成期
  `fill_assign_stmts/field_assign_stmts`（1689–1743）译成字段赋值（渐变轴 cos/sin、
  停靠位/色数组、影横/纵/模糊/色/不透明），运行时由内核 72 带裁剪绘制。

minilib 展开规模：cloud-button 2 ops（shape+label）、badge 3（bg+glyph 图标+label）、
card 8（bg/title/body + 嵌套 action 2 + tag 3）；共 7 个 path op × 64 顶点。

### 生成文件清单（example 产物实测）

| 文件 | 行/字节 | 内容来源 |
|---|---|---|
| 源代码/内核.t | 1320 / 42,170 | 模板常量 KERNEL（1318 行）仅替换 1 处 `__PKG__` + 2 行哈希头。模型无关 |
| 源代码/字形.t | 4512 / 86,723 | 固定骨架 66 行 + 每字 101 行 × 44 字（查找 3 行 + 取行 98 行）；字集与点阵随模型/主机字体变 |
| 源代码/组件.t | 2078 / 63,900 | 全模型派生：令牌表+根容器+三组件接线（383/526/1014 行/组件） |
| 组件元数据.json | 3824 / 62,105 | 模型派生 + 固定 schema 骨架：注册表 4 条（根+3）、属性 43、事件 3，含每组件 `绘制预览` 场景 |
| README.md | 5 / 276 | 模板句式 + lib name/id/version/root 名 |
| lib.json | 1 / 175 | 固定键序 dict，name/description/project/version 派生（宿主绳包发现标记） |
| 绳包.json | 45 / 1,159 | 清单：name/version/package/sourceModel/componentCount，files[] 为前 6 文件 bytes+sha256 |

合计 7 文件 256,508 B。JSON 均为 `json.dumps(ensure_ascii=False)`：元数据/绳包 `indent=1`，
lib.json 无 indent；键序=构造插入序（不 sort_keys）。

## 2. 模板 vs 变量划分

**内核.t = 纯模板，可原样内嵌。** KERNEL 常量 23,864 字符/41,948 B，8 个类
（绘制平台/绘制画布/绘制颜色工具/绘制安卓画布/绘制光栅画布/绘制组件基类/绘制根布局/
绘制窗口，约 74 方法，含 5 处 `@code` Java 逃生口），唯一变量是首行 `包名 __PKG__`。
blank 与 example 两产物除哈希头与包名行外逐字节相同（实证）。注意：模板内含 `[[`/`]]`
各 13 处、Tab 2,948 个——.t 里不能整段塞进一个 `[[...]]` 长文本，须分段拼接或换转义策略。

**字形.t = 固定骨架 + 变量表。** 骨架（66 行）：包名、类 绘制字形、UTF-8 解码
（解码/是否宽字）与 查找/取行 方法签名，逐字生成 if 链。变量：`rows_by_char:
dict[char, list[32] 个 int32 行位图]`（32×32 点阵，阈值 >100，位序 MSB 在左，
有符号化 `bits-2^32`）。点阵由主机 PIL + NotoSansCJK/DejaVu 28px 光栅化（1429–1455）；
无 PIL/字体时整表为空 + 具名警告，原生载体走集外方框。**这是唯一依赖主机环境的部分。**

**组件.t = 固定句式 + 模型数据，无大块常量。** 结构：① `绘制主题.令牌`：light/dark 各
`sorted(tokens)` 逐条 if 返回 ARGB int（minilib 各 22 条，`parse_color` #RRGGBB[AA]→
有符号 ARGB），兜底 -16777216；② 根容器类（名随 `lib.root.name`，句式固定）；
③ 每组件一类。变量数据结构即 ops 与模型字段的直译：

- 顶点表：每 path op 128 行 `顶点别名[k]=fnum(round(v,3))`（7 op 共 896 行，占组件.t 43%），
  外加固定的 填顶点/刷新当前表 方法骨架（种子插值、axis_stmts 拉伸/锚点映射、64 点循环）；
- 属性/变体轴：`内部<名>` 变量 + 属性读/写句式（名映射表 PROP_NAMES/AXIS_NAMES/
  EVENT_NAMES 共 9 条常量，未知 id 原样用）；selected/hover/focused 三属性跳过（基类已有）；
- 绘制内容：每 op 一组字段变量声明（填充种类/色/轴/停靠/描边/阴影/不透明/可见，句式固定）
  + base 赋值 + 运行时覆盖块 if 链 + 画布调用（阴影→渐变/填充→描边；文字走 画文字）；
- 设计宽高/出现时长/语义角色/标签、hitAreas[0] 的 命中形状/触发点击（仅第一个命中区）。

**组件元数据.json**：`base_props` 8 条通用属性、选中/悬停/聚焦/出现进度 4 条状态属性为
固定模板；每组件属性 schema、事件集、默认宽高（=designSize）模型派生；`绘制预览` =
preview_scene：展开 ops 的 points（round 2 位）/rect/fill/stroke/shadow/constraints +
tokens/textStyles/stateOverrides/variantOverrides/motions 原样透传。

适配器**静默忽略/不支持**（移植须决定复制还是具名拒绝）：behaviors、escapeHatches、
capabilities、budgets、focusOrder（仅透传元数据）；非 appear 动画；spring motion→
恒等贝塞尔 [0,0,1,1]；ellipse 形状（flatten 只认 roundRect/path，ellipse 会 KeyError，
而 drawlib 支持）；image 等未知图层 kind（expand_ops 无分支，静默丢）；渐变停靠 >8
（生成数组定长 8，无检查）；hitAreas[1:]。

## 3. drawlib.py 实际用到的子集：导出路径为零

`adapter_aster.py` **不 import drawlib**（只用 hashlib/json/math/os/sys，unicodedata
导入未用）。几何与求值是适配器自带重实现，且常数与 drawlib 不同：

| drawlib 函数 | 导出路径 | 实际调用方 |
|---|---|---|
| validate（298–840，含 _validate_component/shape） | ✗ | tests、verify_chain 导出前预检、drawlib CLI |
| completeness（1642–1917） | ✗ | 同上 |
| evaluate/evaluate_package（1271–1485） | ✗ | tests、adapter_fake 对照、参考帧 |
| hit_test/hit（1488–1567） | ✗ | tests |
| canonicalize（99–115） | ✗ | tests（模型文件落盘规范化：键排序、浮点 round 3、紧凑分隔） |
| flatten_shape/resample_closed（853–917） | ✗（适配器自带 flatten/resample） | evaluate 内部 |
| migrate（1922–2017）、load_library（73–86） | ✗ | tests、CLI、adapter_fake |

常数差异（移植勿拿 drawlib 当规格）：贝塞尔展平适配器 24 点/段 vs drawlib 有 handles
64 步；roundRect 适配器 12 点/角 vs drawlib 49 点/角；重采样同为 64。适配器顶点与
drawlib evaluate 命令流**不逐点相等**，一致性套件比的是 drawlib vs adapter_fake。

结论：移植范围 = adapter_aster.py 本体（2199 行，其中 1319 行是 KERNEL 模板字符串，
真逻辑约 880 行）；drawlib 2147 行不在导出移植范围（除非 .t 侧也要 validate/completeness）。

## 4. 移植到 .t：分段估算与风险

前提待核：.t 原生档插件 SDK 是否提供 JSON DOM、文件枚举/读写、sha256、字符串构建器。
（插件脚本档明确无数组/无文件枚举，见 plugin README；原生档能力未在本分析内核实。）
以下按「JSON DOM+文件 IO+sha256 可用」估，缺一则该段先补基础设施。

| 段 | Python 行 | .t 工作量 | 说明 |
|---|---|---|---|
| 内核模板内嵌 | 1319（常量） | S | 42 KB 字符串分段拼接（避 `]]`）；包名替换 1 处 |
| 读模型+写盘+手改检测 | main/write_generated ~86 | S–M | sha256、目录创建、.bak 逻辑直译 |
| 几何 flatten/resample/parse_color/fnum/tstr | 45–106，~62 | S | 纯浮点/整数运算；fnum 见风险 |
| expand_ops | 132 | M | 递归+ctx dict+blocks 列表；.t 需自建 op/块数据结构（类或平行数组） |
| 组件生成（axis/fill/field/gen_one） | 1662–1984，~323 | M–L | 行列表拼接规模最大；句式直译但 f-string 168 处需改拼接 |
| 元数据+preview+base_props | 1988–2125，~138 | M | dict 构造+JSON 序列化（indent=1 格式复刻） |
| 字形骨架生成 | 1456–1501，~46 | S | if 链生成直译 |
| 字形点阵光栅化 | 1429–1455，~27 | **L/外部依赖** | PIL+系统字体在手机 .t 无等价物：三选一——(a) 点阵表作为输入随模型带入（主机预生成），(b) .t 内 TrueType 光栅（工程量另计），(c) 接受集外方框降级。决定等价口径前先定此项 |

风险点：

1. **浮点格式化**：`fnum(x)=f"{x:.4f}"` 去尾零、整数补 `.0`（如 4e-05→`0`、-0.0→`-0.0`）；
   顶点先 `round(v,3)`、渐变轴 `round(,6)`、预览 points `round(,2)`。Python format/round
   是二进制 double 上的 round-half-even；.t 小数若同为 double 且格式化同为 half-even
   可逐字节等价，须探针实测边界值（x.xxxx5、负零、大数）。元数据 JSON 里 float 走
   Python repr 最短往返（如 0.1），.t JSON 序列化器须同口径，否则元数据逐字节 diff 必挂。
2. **JSON**：读侧需保序 dict（见 3）；写侧 indent=1、ensure_ascii=False、分隔符
   `", "`/`": "`、键插入序——现成 JSON 库默认格式大概率不同，可能要自写序列化器（S–M）。
   模型字符串含 `]]` 时 tstr 直接 assert 崩，.t 版应具名报错而非生成坏源码。
3. **排序确定性**：已排序处——令牌表、字形集、icons 名、绳包 files。未排序、靠 JSON
   插入序处——variantOverrides 的值序（影响运行时 if 序与烘焙合并序）、预览令牌、
   preview_scene 透传的 tokens/stateOverrides/variantOverrides。JSON DOM 若用哈希表
   丢序，产物会漂移；须保序结构或对这些处补排序并接受与 Python 产物 diff（语义等价）。
   字符串排序：Python 按码点，UTF-8 字节序与码点序一致，.t 按字节排序可等价。
4. **字符串拼接规模**：单次导出拼约 7,900 行/256 KB（组件.t 2078 行、元数据 3824 行）。
   .t 若只有不可变字符串 `+`，逐行累加是 O(n²) 拷贝（256 KB 量级约 10^8 字节拷贝，
   手机上可能秒级）；须行数组+一次 join 或构建器，先探针测 .t 拼接性能再定结构。
5. **哈希与手改检测**：头哈希/绳包清单都需 sha256；无现成实现则自写（S，标准算法，
   但要对 42–87 KB 文件跑，性能探针一并测）。
6. **复制 bug vs 修复**：§2 静默忽略清单（ellipse 崩、image 丢、停靠>8 溢出等）——
   逐字节等价要求复制，产品正确性要求具名拒绝。建议等价期先复制、差异清单登记，
   等价达成后再逐项改具名错误并更新基线。

**等价 diff 口径建议（分层）**：
- 一层（主判据）：minilib + blank + example 三模型，7 文件**逐字节 diff**。可行性已证
  （Python 侧可复现）；字形.t 前提是点阵表同源（方案 a）或同字体同光栅，否则该文件
  降为二层。头哈希自洽（sha256(正文)==头记录）单独断言。
- 二层（兜底）：JSON 三文件解析后规范化比对（键排序、浮点容差 1e-9、points 容差 0.005）；
  .t 三文件在 fnum 边界未对齐前，允许仅数字字面量差异的规范化 diff 并逐条列出，不许整文件豁免。
- 负例：手改生成物重跑须出 .bak+警告；坏 schema/缺组件文件具名失败；含 `]]` 文本具名失败。

## 5. 一致性套件

`tests/run_checks.py`（891 行），一键：

```sh
cd ~/workspace/drawn-component && python3 tests/run_checks.py
```

本机实跑 **129/129 通过**，退出码 0，失败具名。覆盖：validate 正/负例、evaluate
（状态/变体/嵌套/图标/渐变阴影/动画）、hit、canonicalize 幂等、completeness 11 项、
migrate、drawlib vs adapter_fake 命令流逐条一致（容差 0.01）、minilib 无 blocking。
**注意：套件 import 的是 drawlib+adapter_fake，不跑 adapter_aster**——aster 适配器产物
无主机套件覆盖，现有覆盖只有 `plugin/verify_chain.py`（validate+completeness→导出→
绳包哈希核→aster 构建双载体→抽跑 run_checks；依赖 `~/workspace/worktrees/drawn-p0-20261225`
的 aster，本次未跑）。移植等价 harness 需新建（§4 口径），不能指望 129/129 兜底。
