# P2 安卓窗口样本全帧空白修复（主机轮，2026-12-26）

范围：只改 `tools/adapter_aster.py` 内核模板、`exporter-t/源代码/内核模板.t`
（脚本重生成）、样本绳包生成物与 `sample-app/build/` 四包。
未上真机、未合 main、未推送；真机复判由协调员拿锁做。

## 1. 根因

不是尺寸 0、不是未贴回、不是硬件层：**离屏 Bitmap 根本没建起来**。

- 旧模板两处 `位图对象.创建空位图(w, h, 位图配置.ARGB_8888)`。
  `位图配置.ARGB_8888` 是基本库 `@静态常量`（无初值，靠
  `@code static { #ARGB_8888=Config.ARGB_8888; }` 赋值，
  `stdlib-t/图像/安卓_图像类.t` 位图配置类），该值无 Java 半、
  降低为 null（.so 内有 `p7 java-of-native: unnoted value
  (native pointer, no Java half), null` 机制串）。
- 主机实证（旧包 `drawn-p2-debug-activity-743e2000.apk`）：
  DEX 无 `Bitmap$Config.ARGB_8888` 字段引用、无 Config 型字段；
  DEX+.so 全文无 `ARGB_8888` 字样。`createBitmap(IILConfig;)`
  引用在、调用包装在，唯独 Config 实参无来源 = null。
- `Bitmap.createBitmap(w,h,null)` 抛 NPE，在
  `开始离屏帧` 第一帧即抛出，被叶子胶水吞掉
  （.so `jni exception in ` 路径），`根组件.绘制` 与
  `结束离屏帧` 永不执行，真画布只剩窗口白底——与
  `judge-frames/p2-device/p2_activity_launch.jpg` 全白、
  scroll/slider 后帧仍全白一致。原生载体不走此路故正常；
  P1 无毛玻璃离屏故正常。HUI 平台桥 `画图片` 同样写
  `位图配置.ARGB_8888`（`stdlib-t-hui/平台桥.t:165`），
  同坑疑似未判，具名不在本轮范围。

## 2. 修复（adapter_aster.py KERNEL，绘制安卓画布）

1. 取配置改走静态方法：新增 `取位图配置()` 返回
   `位图配置.到配置([[ARGB_8888]])`（基本库
   `code return Config.valueOf(#配置名);`），离屏/毛玻璃
   两处建图都用它。注释写明根因防回退。
2. 贴回改区域贴图（照 HUI 平台桥 `画图片` 已趟路径）：
   `结束离屏帧` 与毛玻璃贴回由 `画位图(x,y,位图,画笔)`
   改 `画区域位图(位图, 源矩形, 目标浮点矩形, 画笔)` 1:1，
   避 `drawBitmap(bitmap,x,y)` 按位图/画布密度比缩放错位。
3. 守卫：`开始离屏帧` 尺寸 ≤0 或建图结果为空时本帧直绘
   真画布（毛玻璃走既有色调降级），`离屏帧有效` 标志门控
   `结束离屏帧` 贴回，不拿 0 尺寸建图抛异常吞整帧。
   离屏位图复用不清屏：根容器每帧 `填充背景(surface)`
   全覆盖，不另加清屏（语义不变）。

## 3. 旧 FAIL / 新 PASS（主机证据）

| 检查 | 旧包 743e2000 | 新包 32a6b37f |
|---|---|---|
| DEX `ARGB_8888` 字符串 | 无 | 有 |
| `Bitmap$Config.valueOf(String)` 引用 | 无 | 有 |
| `drawBitmap` 原型 | `(Bitmap;FFPaint;)` | `(Bitmap;Rect;RectF;Paint;)` |
| 生成内核 `位图配置.ARGB_8888` 调用 | 2 处 | 0 处（仅注释提及） |

构建口径先复现旧包逐字节同哈希 743e2000（worktree
drawn-p0-20261225 aster、基本库 79 文件、
`--placeholder-externals --runtime-dir src/runtime`、
debug=`--debuggable --debug-log`、正式无 debug 标志），
再换新绳包重构建，口径无漂移。

## 4. 等价 / 一致性 / 绳包

- `exporter-t/tools/make_kernel_template.py` 重生成
  `exporter-t/源代码/内核模板.t`（153 段，kernel 91,329 B）。
- `bash exporter-t/tests/run_equivalence.sh` exit 0：
  四模型（minilib/blank/example/synth）五文件全部
  IDENTICAL，字形/绳包.json 具名差异不变。
- 一致性套件 `tests/run_checks.py` **184/184**。
- 绳包重生成（字形集含样本 main/debug/逃生口非 ASCII，
  259 字形不变）：仅 `源代码/内核.t` 与 `绳包.json` 变，
  组件/字形/元数据/lib.json 不变，逃生口 sha256
  409bcd74… 不变。

## 5. 样本四包（sample-app/build/）

| 包 | 字节 | sha256 |
|---|---|---|
| drawn-p2-debug-activity-32a6b37f.apk | 127,131 | 32a6b37fbc666a54… |
| drawn-p2-debug-native-bd66a419.apk | 155,286 | bd66a419c27c0ea0…（与旧包同哈希，原生分支未受影响） |
| drawn-p2-sample-activity-367c5ffc.apk | 123,762 | 367c5ffc96f63c85… |
| drawn-p2-sample-native-4f526585.apk | 152,192 | 4f52658522926658…（同旧） |

四包 `verify-apk` 全过（v1+v2+v3 同证书）；正式双包
strings 10 串（debug-bridge/HUI调试桥/语义桥/
measureFrames/inspect/snapshot/HUI窗口/桥传输/
debug_bridge/td_hui_bridge）UTF-8+UTF-16LE 全 0。

## 6. 展开面板高度结论（具名，不改语义）

**设计占位，不是高度未生效。** 模型 expand-panel 设计
320×184：header 图层 rect [0,2,320,52]，浮层内容
panel/bodyText/contentIcon 在 y=64..168。样本配置
高度=140，布局槽位按 140 预留、纵向按 140/184 缩放
（header 约 40dp，帧上约 48dp 量级）；折叠态浮层内容
不绘，只画 header，槽位剩余约 90dp 即与行甲之间空隙。
展开时内容在预留槽位内绘出、不推挤兄弟（浮层占位
语义，DC 动画占最终尺寸同口径）。若要折叠紧凑须改
样本高度或模型语义（折叠高/展开高分离），本轮不擅自改。

## 残差

- 真机未判：安卓样本首帧/毛玻璃观感/离屏帧成本须拿锁
  复判（新 debug 安卓包 32a6b37f）。
- `plugin-native/源代码/导出核心/内核模板.t` 仍是旧模板
  副本、插件包未重打包（本轮范围外）：手机端经插件导出
  的绳包仍带旧内核，下一轮插件同步+重打包须带上。
- 基本库 `位图配置` 静态常量无 Java 半是编译器/基本库
  层问题（HUI 画图片同写法），本轮只在适配器模板绕开，
  未修基本库。
