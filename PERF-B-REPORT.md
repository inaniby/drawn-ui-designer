# PERF-B 导出器+导出内核+Web 运行时性能优化报告

日期：2026-12-29。备份 `backup-perf-b/`（改前 tools/tests/exporter-t）。
未装机、未拿真机锁。口径：minilib 12 组件；evaluate=12 组件×7 状态
=84 例/轮，hit=12 组件×9 点=108 点/轮；导出=子进程墙钟与进程内
main 各 15 轮。机器并行负载高（load 2–3），前后对照以**交错 A/B**
（备份版 vs 新版同轮交替）中位为准，p95 受并行/GC 污染只作参考。

## Profile 热点（改前）

- aster 导出：`gen_glyphs` 占进程内约 70%——逐像素 `getpixel`
  （10 轮 1.24M 次调用）；其次 expand_ops/preview_scene 重复
  flatten+resample、desc 格式化。
- drawlib evaluate：flatten_shape+resample_closed 每轮重算
  （ellipse 288 点/roundRect 196 点三角、路径 64 步/段三次）+
  `_merged_layers` 全图层 deepcopy + instance 子命令 deepcopy。
- drawlib hit：同上 flatten/resample/deepcopy。
- Web runtime：`mergedLayers` JSON 深拷贝全图层、flatten 重算；
  **hitTest 调 evaluate 后丢弃命令**（死算，hit≈evaluate 耗时）。
- 体积：字形.t 237,168 B（121 字×32 行逐行 if 链）为单库最大件。

## 优化（不砍语义）

1. `tools/drawlib.py`：flatten/resample 按**形状内容键**缓存
   （编辑改形键随变、返回副本防污染、上限 4096 清空）；mergedLayers
   copy-on-write（无覆盖图层共享模型、命中覆盖才浅拷贝，
   `_apply_override` 只换顶层键）；instance 子命令去 deepcopy
   （本轮新建就地平移）；Transform 双轴仿射快路（浮点与旧 lambda
   逐位同）；bbox/径向渐变单遍。
2. `tools/adapter_aster.py`：字形光栅 `tobytes()` 一次取像素；
   **字形打包表**：码点表每字 4 字符、点阵表每行 6 字符
   （高/低半字各 3 字符，字母表 A-Za-z0-9+/，半字组合避有符号
   溢出），`查找/取行` 接口不变、内核模板未动；flatten/resample
   内容键缓存；fnum/desc_num1 记忆化。
3. `exporter-t/源代码/生成面.t`：生成字形骨架同步打包表空表形，
   与 Python 无点阵骨架逐字节一致（实测 identical）。
4. `tools/web/runtime.js`：几何内容键缓存（flatten/rest/bbox）；
   mergedLayers copy-on-write+浅拷贝；hitTest 去死算 evaluate
   （状态校验仍在 mergedLayers，与参考 hit_test 不解析颜色同口径）；
   clone 原语快路；instance 子命令去 clone；bbox/渐变单遍。
   `web-adapter/minilib-web` 已随套件重生成同步新 runtime。
5. `adapter_web.py`/`adapter_fake.py` 未改（Web 导出耗时由
   validate/completeness+IO 主导，无热点）。

## 前后对照（交错 A/B 中位）

| 项 | 改前 | 改后 | 变化 |
|---|---|---|---|
| aster 导出子进程墙钟 | 364.0ms | 293.2ms | −19% |
| aster 导出进程内 main | ~142ms | ~84ms | −41% |
| web 导出子进程墙钟 | 95.9ms | 94.3ms | 无显著变化 |
| drawlib evaluate 84 例 | ~296ms | ~92ms | 3.2× |
| drawlib hit 108 点 | ~69ms | ~7.5ms | 9.2× |
| Web evaluate 84 例 | ~70–76ms | ~6.8–8.7ms | ~9× |
| Web hit 108 点 | ~81–90ms | ~0.7–1.1ms | ~90× |

改前低负载首测参考：aster 导出 254.0ms（p95 348.8）、进程内
108.2ms、web 导出 71.7ms、drawlib evaluate 214.7/hit 45.2ms、
Web evaluate 33.1/hit 46.4ms。结果计数前后一致（evaluate 命令
835、py hit 93、web hit 108）。

## 生成体积（minilib 工程模式逐文件）

| 文件 | 改前 B | 改后 B |
|---|---|---|
| 源代码/内核.t | 267,886 | 267,886 |
| 源代码/字形.t | 237,168 | **27,077（−88.6%）** |
| 源代码/组件.t | 95,034 | 95,034 |
| 源代码/初始代码.t | 1,967 | 1,967 |
| 组件元数据.json | 82,212 | 82,212 |
| 其余（README/lib.json/绳包.json） | 2,148 | 2,147 |
| **aster 合计** | **686,415** | **476,323（−30.6%）** |
| web 合计 | 122,958 | 124,118（runtime +1,160） |

## 验证

- `tests/run_checks.py` **308/308**；`tests/run_web_checks.py`
  **155/155**；`tests/verify_rope_export.py` **40/40**（双载体
  编译+单 .tlb 打包/安装/引用构建，含新字形.t）。
- `exporter-t/tests/run_equivalence.sh` 全 IDENTICAL（五模型+
  内嵌+工程模式；字形/绳包.json 具名差异口径不变），rc=0。
- 字形数据等价：新打包表 Python 解码 vs 旧 if 链逐字逐行
  121 字×32 行 **0 不符**；.t 实跑（linux-static+qemu）全字
  取行校验和与旧数据一致（60785325），查找/越界（-1/行 32/
  索引越界→0）与旧语义一致。
- COW/缓存探针：evaluate+hit 全状态后模型逐字节不变（py/js）；
  缓存返回副本改动不污染；原地改形状不读旧几何。
- 环境：qemu 缺失已按 AGENTS 跑离线 apt 缓存恢复（llvm 包报错
  与本任务无关，qemu 可用）。

## 残差（如实）

- 导出内核 .t 运行时帧时未判定（本任务禁装机/真机锁）；内核
  模板未改，字形静态文本表在安卓载体仅编译过、运行时未亲测
  （linux 载体实跑过），下轮真机判定须覆盖原生回退文字。
- Web hitTest 对 instance/icon 仍 rect 近似（既有残差，未动）；
  hit 不再因令牌缺失等求值错误抛错（与参考 hit_test 同口径）。
- p95 数字受并行负载/GC 污染（Web evaluate p95 仍有 ~65ms
  尖峰，中位/min 稳定），未做隔离机复测。
- 内核.t 267,886 B、组件元数据 82,212 B 未再瘦身；aster 导出
  墙钟仍含 Python+PIL 启动与 413KB 适配器解析（进程外约 200ms）。
- 未合 main、未推送。
