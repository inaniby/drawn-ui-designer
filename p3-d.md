# P3 路 D：.t 导出器同步 1.3 + 插件重打包

范围：只改 `exporter-t/`、`plugin-native/`（生成目录
`源代码/导出核心/` 与包 `plugin.so`/`.rmx`）与本报告。
未改 adapter_aster/minilib/编辑器；未合 main、未推送、真机未判。

## 1. 内核模板重生成

`exporter-t/tools/make_kernel_template.py` 重跑：KERNEL
164,559 B（含 `]]` 91 处、337 段）→ `源代码/内核模板.t`
5,221 行。仅包名一处替换，口径不变。

## 2. 生成逻辑同步（exporter-t 核心 11 文件共 13,229 行）

- 导出器（393 行）：接受 drawlib/1|1.1|1.2|1.3；字形集收集
  加校验文案字（必填长度不足超过上限•）与 behaviors
  placeholder/initialText，与 Python 同口径（四模型字形集数
  119/31/55/58 与 Python glyphs 逐一相等）。
- 模型面（1,334 行）：属性名加 label/cancelText/confirmText，
  事件名加 textChanged/submitted/confirmed/cancelled；
  导出操作加文本编辑标记；行为工具加查文本编辑（首个
  textEdit 优先 legacy input）与查文本编辑末（wiring dict
  口径两名同表末个胜）。
- 展开面（879 行）：顶层 text 层命中 textEdit textLayer 时
  内容=编辑显示文本() 并打文本编辑标记（legacy input 同）。
- 生成面（2,345 行）：根容器加声明边距上/下/左/右
  （root.insets）、避让模式（resize0/pan1/none2）、深色模式
  （follow0/light1/dark2）；属性 setter 文本属性同步编辑
  状态（光标/选区/组词清/校验）；语义值 password 掩码
  编辑掩码文本()；行为接线加浮层焦点陷阱（focusTrap 缺省
  modal）与 textEdit 配置块（多行/只读/占位/最大长度/
  输入类型/动作缺省单行 done 多行 none/校验必填最小长度/
  caret-selection-error 令牌色/编辑区矩形字号/initialText
  空填/编辑文本光标校验）+ 文字变化钩子/提交钩子
  （submitEvent 缺省 submitted）；绘制 textEdit 操作走
  绘制编辑文本（placeholder 令牌在时占位色分支）；
  hitAreas 重写：follow 取首个带 follow 者（旧
  hitAreas[1:] 忽略警告随 Python 移除），rect 区域全量
  生成命中区域序号/触发区域事件，closeOnEvents 声明优先、
  dialog 缺省 confirmed/cancelled 先关浮层再触发，
  rect 事件名走 EVENT_NAMES.get(…,原名) 口径。
- 元数据面（620 行）：预览图层 textEdit 标记 + markers
  加 textEdit（排序子集末位）；预览形态 textbox=输入框；
  绘制库加 root 透传（capabilities 后、icons 前）。

## 3. 等价 harness（四模型，五文件逐字节一致）

合成模型升 1.3 并扩覆盖：root insets/pan/dark、caret/
selection/error 令牌（placeholder 令牌故意缺席验无分支）、
新增 synth-input（password/search/校验/overlay dialog
focusTrap=false/closeOnEvents 仅 cancelled/rect 命中区
confirmed+cancelled/follow）与 synth-legacy（legacy input
映射、多行只读 email、initialText、动作缺省 none、事件/
submitEvent 缺省），共 5 组件。

`bash exporter-t/tests/run_equivalence.sh` exit 0：
minilib（1.3 十二组件）、example（1.1 模板）、blank
（旧 1.1）、synth（1.3 合成含 textEdit）——`源代码/内核.t`、
`源代码/组件.t`、`组件元数据.json`、`README.md`、`lib.json`
全部 IDENTICAL。具名差异不变：`源代码/字形.t` 骨架
（手机端无 PIL，字形集 119/55/31/58 字），`绳包.json`
仅字形条目 bytes/sha256 两行不同。行为回归：重跑 7 文件
全 unchanged；手改组件.t 后 .handedit.bak 备份+警告、
产物恢复与 Python 逐字节一致。一致性套件复跑 245/245。

## 4. 插件重打包 + 探针

- 模板 example 升 1.3 十二组件：由 minilib 1.3 重生成
  （library+12 组件，id/name 占位符口径不变，version
  0.4.0），program.json 模板文件清单加 text-field/
  text-area/dialog-panel、描述改十二组件/1.3，模板
  README 与插件 README 同步。blank 模板仍 1.2 骨架
  （兼容接受，未动）。
- 导出前检查不硬编码旧版：入口.t 基本检查改
  模式版本可接受()——接受 "drawlib/1" 与任意
  "drawlib/1.<数字>"，不枚举小版本清单；具体小版本
  是否支持由导出器核心具名判定。
- `plugin-native/build.sh` 同步核心 11 文件（与 exporter-t
  逐文件 cmp 一致）+ 核心适配，重打包：

| 包 | 字节 | sha256 |
|---|---|---|
| plugin-native/tiehuxer.ui-designer.rmx | 152,111 | b2286a115e7faa884ed3f9acc68bcdd147ad1eee6e1515f1e83b7faf09911118 |
| plugin-native/plugin.so | 546,160 | b4d1bd4a62e1cf6eb9bfd218d606b0995ad686f419b9ac18d86f35ab4c9b5ad4 |

plugin.so：dynsym 恰契约三符号、零 DT_NEEDED、SONAME
plugin.so（readelf/nm 核）。qemu 探针
`plugin-native/probe/run-probe.sh` exit 0：**11/11 PASS**
（probe checks: 11，progress=3、diag=6；模板示例库
12 组件 validate 基本检查通过、toolchain 导出成功
7 文件落盘、字形集 119 警告具名、export_dir 逃逸与
未知工具具名拒绝）。模板实例化模型另与 Python 五文件
逐字节一致（探针外复核）。

## 残差

- 字形点阵手机端方框占位（具名差异不变）；真机未判，
  插件新包未装机（判定须拿锁，含 1.3 模型手机导出对照
  与输入框中文候选上屏亲测）。
- validate pattern 内核未实现（路 B 具名残差，导出器
  等价复制 Python 口径）；caret/选区几何等宽估算同路 B。
- validate_on_export 仍为结构基本检查（既有）；几何点表
  4096 点上限、非标量文本默认值等既有具名差异不变
  （EXPORT-REPORT §A）。blank 模板仍 drawlib/1.2。
- 环境：VM 替换后 qemu/gcc-aarch64 缺失，apt 源
  azure/cogentco 卡死，按 AGENTS 兜底切 archive.ubuntu.com
  单源装回（qemu 8.2.2）；/etc 改动不随 VM 保留。
