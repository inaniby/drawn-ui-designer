# PERF-A 宿主画布性能优化报告

日期：2026-12-29。范围：`drawn_editor.{h,cpp}`、`designer_page.{h,cpp}`、
`TieHuxer/CMakeLists.txt`、单测。不改模型格式、不砍语义；未装机、未拿真机锁。
改前备份：`drawn-component/backup-perf-a/`（含 CMakeLists/单测）。
基准程序与原始输出：`drawn-component/perf-a/bench.cpp`、`before-O2-rerun.txt`、
`after-O2-final.txt`（主机 g++ -O2，15 样本中位/p95，sink 校验输出等价：
前后每场景 sink 逐值相同）。

## Profile 结论（热点定位）

1. **现装包是 Debug(-O0)**：`build-android-pressure` CMAKE_BUILD_TYPE=Debug，
   画布两文件无优化。新代码同口径 -O0 vs -O2：frame 2153→206µs、
   100 图层帧 16207→1703µs、画笔求值 9261→1659µs（约 5.6–10.5x）。
   这是真机帧时（抓帧环中位 98.8ms/gfxinfo 50th 85ms）的大头嫌疑。
2. **每帧深拷贝**：`CurrentScene()` 把全库组件拷贝约 3 遍（envelope 组装 +
   ParseScene 再拷），每 pointer 事件 + 每页重建各一次；画布 lambda 还整份
   拷贝 `DrawnEditor`（含全库 + 最多 64 个 undo 快照）；放大镜、5 个时间轴
   缩略图各自再拷场景并各自 Evaluate。
3. **每帧全量求值**：缩放/平移/笔画采样（模型未变）也重新 flatten+Evaluate；
   洋葱皮 3 次、放大镜再 1 次。
4. **画笔**：预设包 JSON 每层每帧重新解析；`BrushSampleAt` 每 stamp 全扫
   samples 两遍重建序列；参数走 `map<string,double>::at` 每 stamp 多次。
5. **EffectiveLayer** 每层每帧深拷贝整个图层 Json（锚点/手柄/samples），
   即使无任何 override。SelectLayerAt miss 时逐层 flatten 全部图层。

## 优化（语义不变）

- CMake：`drawn_editor.cpp`/`designer_page.cpp` 在 Debug 下也 `-O2`
  （probe/缎带是预处理语义，不受影响；Release 为重复无操作）。
- 场景/求值缓存：`SceneCache`/`EvaluateCached`，128 位结构指纹
  （component+library/envelope+options；兄弟组件仅当含 instance 时哈希）。
  模型/选项任一变化必 miss 重算。主画布/放大镜共用槽，洋葱皮、5 缩略图、
  布局预览各有槽。缩放/平移/采样帧只剩指纹+命令重放。
- `SceneFor` 直建快照（单份拷贝，不再 envelope 往返 3 拷）；
  `DesignSize()` 供 pointer/pinch/点击处理，不再建场景。
- 画布快照瘦身：只捕获 paint 实际读的字段（选中图层单份、bounds、参考图），
  不再整份拷贝编辑器；场景 shared_ptr 共享（画布/放大镜/缩略图）。
- EffectiveLayer 无 override 时借用原图层不拷贝；画笔预设解析一次进程级缓存、
  定义借用、samples 序列预提取+游标查找（非单调回退原线性语义）、参数提为局部量。
- SelectLayerAt 锚点+手柄 bbox 预检跳过 flatten；LayerPolygon/ResampleClosed
  去拷贝与 reserve；KeyframeAt 栈帧缓冲；笔画采样向量保容量；
  网格/活笔画/对称镜像改为单 Path 描边（原逐段 DrawLine、镜像逐段分配）。

## 前后对照（主机 -O2，中位 µs；p95 见原始输出）

场景：minilib 12 组件真库；合成 100 图层（8 锚点+手柄 fill+stroke）；
500 锚点闭合路径；毛笔 100 锚点/64 samples；2000 点平滑/采样。

| 场景 | 前 | 后 | 倍率 |
|---|---:|---:|---:|
| frame-current（CurrentScene+Evaluate，cloud-button） | 833 | 206 | 4.0x |
| frame-cached（页面真实路径：场景缓存+求值缓存） | 833* | 43 | 19x |
| layers100-frame | 5258 | 1703 | 3.1x |
| layers100-cached | 5258* | 372 | 14x |
| currentscene | 772 | 185 | 4.2x |
| minilib12-eval（12 组件求值和） | 527 | 431 | 1.2x |
| layers100-eval | 1184 | 774 | 1.5x |
| brush500-eval | 3964 | 1659 | 2.4x |
| brush-cached | 3964* | 25 | 159x |
| anchor500-eval | 398 | 188 | 2.1x |
| hittest100 | 1013 | 561 | 1.8x |
| select100-miss | 557 | 143 | 3.9x |
| editor-copy（已移出画布路径，场景本身保留对照） | 775 | 623 | — |
| smooth2000 / stroke-sample2000 / zoom-pan | 491/136/0.03 | 486/134/0.03 | ~1x |

\* 缓存路径优化前不存在，以同场景无缓存帧为等价基线。
注：主机为共享 1.5 CPU，绝对值 inflated，只看同口径倍率；
真机帧时须父级判定（VD+注入同口径复测），本报告不称已达标。

## 单测

`drawn_editor_tests`：720 checks / 0 failures（709 + 新增 11：
缓存等价/命中/选项与模型变化 miss、SceneCache 命中与编辑 miss、
DesignSize、SceneFor 形状）；带 minilib 参数 751/0。
designer 174/0、designer_ui 219/0（后者一处既有 -Wparentheses 警告，非本轮）。

## 判定包

- 包：`TieHuxer/dist/TieHuxer-perfa-debug.apk`（34,730,011 B）
  sha256 `60698863a7c9d82354ae27e533d04cb930d3dedbae2f712c3ab409b9af401d2d`，
  md5 副本 `TieHuxer-perfa-debug-d2b8d350.apk`。
- 隔离构建 `build-android-perfa` + 压感 SDK `huxerui-pressure-sdk` +
  REUSE_PAYLOAD=1；与现装压感包逐项核对：`libaster.so` sha256 同为
  `9658801f…e14a`，`assets/compiler` 整树 diff 无差异（载荷 aster=123c03a
  未回退）。编译行核实 drawn_editor/designer_page 带 `-O2`（在 Debug
  CXX_FLAGS 之后）。现装包文件未覆盖（压感包 sha 仍 6c7f4ec9…b74a），未装机。
- 构建环境修复（具名）：/tmp/llvmroot 重建（include 指系统 llvm-18）、
  `toolchains/llvm-hpk/lib/clang/{21,23}` 补 NDK clang21 资源头符号链接，
  否则 hpk 宿主工具无法生成 SDK 文件。

## 残差

- 真机帧时未判：页面 View 树每 pointer move 全量重建 + HuxerUI 光栅
  不在主机基准内，须真机同口径（抓帧环/gfxinfo）验证 -O2+缓存的实际收益。
- 画笔 stamp 生成仍是求值大头（主机 1.66ms/层，264 stamps×32 点命令）；
  模型变化帧（拖节点改画笔层）仍全量重算，后续可做 stamp 增量/命令复用。
- 100 图层缓存帧仍付两次指纹哈希（场景+求值各一遍 component，372µs）；
  可合并为单指纹传递。
- 面板每重建的 Layers()/AvailableBrushes()/Validate() 未缓存（面板展开时）。
- 指纹为 128 位哈希，理论碰撞未做结构等价复核（概率可忽略，具名）。
