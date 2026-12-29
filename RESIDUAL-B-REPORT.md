# 绘制设计器残差补证 B 组（五段清单未自动化）

主机证 + 真机证（判定锁 perf 类排队，现装 c4occ2
`2bc15323…f719` 不换包，虚拟屏）。未合 main、未推送。
用户工程/HandDrawTest 不动。

## 主机证（2026-12-28 本轮实跑）

- 一致性套件 `tests/run_checks.py`：**308/308**（画笔段 25 项：
  预设包校验、未知引用/参数越界/渐细/采样具名、全部预设双实现
  逐命令一致、盖印间距单调、渐细首尾、确定性种子、速度/压感
  公式、图案笔子形、自制内嵌定义双实现一致、画笔包往返
  导出/规范化/加载/合并求值不变、id 冲突具名+replace、
  盖印超上限具名、brush-sample 毛笔+图案笔盖印 72 印）。
- 导出等价 `exporter-t/tests/run_equivalence.sh` rc=0：
  **58 IDENTICAL**（5 模型共享 45 + 内嵌 6 + 工程模式 7，
  字形/绳包.json 字形条目具名差异除外）。
- 绳包核验 `tests/verify_rope_export.py`：**40/40**（minilib+
  brush-sample 工程模式结构、初始代码双载体编译
  activity 114,388 B / native 139,863 B、brush activity
  87,151 B、MakeTieLibPackage 单 .tlb 7 条目
  lib.json/组件元数据.json/绳包.json/README.md/
  源代码/{内核,字形,组件}.t 不含初始代码.t/备份/模型、
  InstallPackage、调色板发现注册表 minilib 13 / brush 2、
  只导入单包引用构建 83,139 B）。
- 编辑器单测 drawn_editor：**635 checks, 0 failures**
  （含自制笔尖归一化单位包围盒居中/直线笔尖具名拒绝/
  SaveCustomBrush 全局包落盘/BrushPackFiles/
  ExportBrushPackFile→新编辑器 LoadBrushPackFile 往返/
  重复具名拒绝+replace/坏 schema 具名）。
- 布尔退化主机探针（本轮新写，19 例，BooleanLayers 真 API）：
  **19/19 不崩**。共全边/共部分边/共线重叠顶边并集面积
  4800/4800/3600；相切点并集 4800（2 层）、交集空集成功
  0 层；自交蝴蝶（对称）具名「轮廓退化（面积为零或节点
  不足）」、自交非对称具名「轮廓自交，布尔运算不支持」，
  均图层不动；相离交集空集、差集 900、异或 1800；
  完全重合并集 2400、差集/异或空集成功；零面积共线与
  两点具名退化拒绝图层不动；重复点并集 3900；
  内含贴边差集 4200；顶点落边并集 3600；极细重叠
  0.001 并集 4800。

## 真机证（虚拟屏，锁 perf 排队，现装 c4occ2 不换包）

多轮判定（SSH/DERP 断连、VM 替换、adb 多设备等脚本侧
失败轮次不计结论，清理后重跑）：

- 自制笔尖小画布：画笔面板预设行 PASS；自制笔尖画布
  bounds (8,744)-(148,840) 打开、小画布拖画闭合菱形、
  保存自制画笔到全局 probe `drawn_brush_custom custom-1`、
  全局 `custom-1.drawbrush.json` 落盘、预设行滚至末尾
  含 `画笔预设 custom-1`（14 项）PASS。帧
  resb-02-tip-canvas md5 efa462f1…。
- 画笔包导出：`library-brushes.drawbrush.json` 1,425 B，
  drawbrush/1、含 custom-1 PASS。加载：新 UI 工程
  （预设 13 项无 custom）种子包文件后点「加载画笔包
  resb-custom.drawbrush.json」，预设行出现 custom-1
  PASS。帧 resb-03-pack-loaded md5 333a2cc6…。
- 盖印像素：brush-sample 初始代码 app（安卓窗口）真机
  渲染，墨色采样像素 6,052、紫色图案笔 6,056（step2
  采样，帧 resb-04 md5 18858f6a…，毛笔渐细点阵盖印+
  图案链条目视成立）PASS；点按计数像素 diff 28 PASS。
- 初始代码测试页运行：minilib 初始代码双载体真机运行，
  安卓窗口 blue 采样 18,077 / 非白 89,320、点按计数
  diff 5,838 PASS；安卓原生窗口 blue 1,830 / 非白
  84,872、点按 diff 5,549 PASS。帧 resb-06/07 双载体。
- 数据驱动渲染帧时：minilib 安卓窗口滑动 12 次 6.6 s，
  抓帧环（scrcpy max_fps=30，抓帧环非渲染帧率）包间隔
  中位 98.8 ms / p95 104.4 ms（80 包）；gfxinfo 同窗
  24 帧、50th 85 ms / 95th 97 ms、janky 24/24、Slow UI
  thread 24。口径：虚拟屏+注入滑动、触摸触发重绘，
  非连续滚动实测；此口径下帧时约 85–99 ms，未达
  16.7 ms，未称 60fps。连续滚动/真手指帧时亲测。
- 调色板发现：引用安卓工程种子导出绳包（空白迷你库
  单包）+引用入口，布局设计器调色板轮巡
  添加根容器/云朵按钮/徽标/卡片/列表行/切换开关/滑杆/
  展开面板/毛玻璃卡/滚动列表/输入框/多行文本区/
  对话面板 **12/12 PASS**。帧 resb-10-palette
  md5 9f667a15…、resb-09 md5 1c7bf457…。

清理/台账：判定工程 UIJudgeResB/2/Ref 已删、测试包
com.example.rope_export_test 已卸载、全局 brushes 恢复
判定前（空）、HandDrawTest library.json sha
b1b0cb82… 前后一致、night=no 恢复、adbd tcp -1、
三方核对 OK（声称/台账/手机回读
2bc15323b613fe0ace4a2a8e2a0baead6700172be14ef7b8e0af66a61b12f719）。

## 逐项结论

| 项 | 结论 | 证据 |
|---|---|---|
| 自制笔尖小画布 | PASS | 主机单测归一化/具名拒绝；真机小画布拖画保存全局 custom-1、预设行出现 |
| 画笔包加载导出 | PASS | 主机往返求值不变；真机导出 1,425 B drawbrush/1、新工程加载后预设行出现 custom-1 |
| 盖印像素 | PASS | 双实现 72 印一致；真机墨 6,052/紫 6,056 采样像素、目视渐细+图案链 |
| 初始代码测试页运行 | PASS | 双载体编译；真机双载体渲染+点按计数 diff 5,838/5,549，brush 点按 diff 28 |
| 制作绳包清单 | PASS（主机） | verify 40/40：单 .tlb 7 条目含内核/组件/字形/元数据、不含初始代码/备份/模型 |
| 调色板发现 | PASS | 主机注册表 13；真机引用工程调色板 12/12+根容器 |
| 数据驱动渲染帧时 | FAIL（口径内）/亲测 | 抓帧环中位 98.8/p95 104.4 ms，gfxinfo 50th 85/95th 97 ms、janky 24/24；VD+注入滑动触摸重绘口径，未达 16.7 ms，连续滚动真手指亲测 |
| 布尔退化 | PASS（主机） | 19/19：共线/共边/相切/空集/重合/重复点面积正确，自交/零面积/两点具名拒绝且图层不动 |

残差：帧时连续滚动与画笔手感/压感真手指亲测；
grain/softness/glow 近似像素（既有具名）。
判定束 judge-bundle-resb/，帧 judge-frames/resb/
（md5 见各帧，01 8f9cc16a… 02 efa462f1… 03 333a2cc6…
04 18858f6a… 06-activity db3b6d8c… 06-native
816cb9eb… 08 90ef8ae4… 10 9f667a15…）。
