# P2 路 F：动画不透明度生成守卫缺陷修复

范围：只改 `tools/adapter_aster.py`、`exporter-t/`（展开面/生成面）、
`plugin-native/`（导出核心同步 + 重打包）、`sample-app/build` 与绳包
生成物。未合 main、未推送、真机未判。

## 1. 根因与口径

旧 `expand_ops` 守卫 `lid not in op_by_layer` 使每图层只记首个
动画首帧不透明度，生成侧 `0 in ao and 1 in ao` 恒假，动画
不透明度实际不生成（路 D 残差）。新口径（Python 与 .t 导出器
逐项同，注释写在两处展开面）：

- 每图层只取一个动画、记 at=0/at=1 两端 `anim_opacity` 与
  `anim_kind`；**bound 优先于 appear**：bound = 首个
  progressBinding 动画（drawlib evaluate 默认 scrub 选帧口径，
  生成面绑定进度/缓动点同源），appear = id=appear 且无
  progressBinding 的动画（出现进度通道）；同图层两者都有时
  bound 整表胜、appear 不叠加。
- 缺一端按 drawlib `_layer_opacity` 补：该端无 opacity 且
  born=fade 为 0，否则为图层基础不透明度——生成面乘法口径下
  即因子 1.0。中间帧不参与（生成面 at0→at1 线性插值，
  既有设计不变）；同 at 重复帧后写覆盖。种子扫描不变。
- 生成面不变式保留：两端齐全才发插值语句，bound 走
  `贝塞尔缓动(绑定进度,…)`、appear 走 `贝塞尔缓动(出现进度,…)`
  （.t 生成面补同口径注释）。

## 2. 旧 FAIL / 新 PASS（生成物 grep）

修前四模型 `组件.t` 插值语句（`不透明N = 不透明N * (…)`）
全 0；修后：minilib 7（appear 4 + bound 3，展开面板
panel/bodyText/contentIcon 走绑定进度，卡片/云朵文字淡入走
出现进度）、example 4、synth 2（a bound + b appear）、blank 0。
合成探针（/tmp 模型，a 同时有 bound 0→1 与 appear 0.2→0.8、
b 只有 at0=0.3）：生成 a 为 bound 0.0→1.0（bound 胜）、
b 为 0.3→1.0（缺端补 1.0），Python/.t 两侧组件.t 逐字节
一致；born=fade 探针 expand_ops 得 {0:0, 1:0.9} appear。

## 3. 等价 / 一致性 / 插件

- `bash exporter-t/tests/run_equivalence.sh` exit 0：四模型
  （minilib/blank/example/synth）五文件全部 IDENTICAL，
  字形/绳包.json 具名差异不变。
- 一致性套件 `tests/run_checks.py` **184/184**。
- `plugin-native/build.sh` 同步核心（与 exporter-t 逐文件
  diff 一致，适配.t 除外）重打包：

| 包 | 字节 | sha256 |
|---|---|---|
| plugin-native/tiehuxer.ui-designer.rmx | 115,109 | cc6b68cb4e189272… |
| plugin-native/plugin.so | 447,272 | 0956f8abba7bb158… |

  plugin.so dynsym 恰契约三符号、零 DT_NEEDED、SONAME
  plugin.so（readelf 核）；qemu 探针 **11/11 PASS**
  （progress=3、diag=6）。

## 4. 样本四包（口径同 p2-b）

绳包重生成（字形集含样本 main/debug/逃生口非 ASCII 字，
259 字形；仅组件.t/绳包.json 变，逃生口 sha256 409bcd74…
生成前后不变，生成物 TD-F-301 占位 0）。构建同 p2-b
（worktree drawn-p0-20261225 aster、基本库 79 文件、
--placeholder-externals --runtime-dir、正式包无 debug 标志；
debug 包复构建逐字节同哈希）：

| 包 | 字节 | sha256 |
|---|---|---|
| sample-app/build/drawn-p2-sample-activity-9caafcee.apk | 122,439 | 9caafceec43b0147… |
| sample-app/build/drawn-p2-sample-native-4f526585.apk | 152,192 | 4f52658522926658… |
| sample-app/build/drawn-p2-debug-activity-743e2000.apk | 125,845 | 743e2000939364e0… |
| sample-app/build/drawn-p2-debug-native-bd66a419.apk | 155,286 | bd66a419c27c0ea0… |

四包 verify-apk 全过（v1+v2+v3）；正式双包 strings 10 串
（debug-bridge/HUI调试桥/语义桥/measureFrames/inspect/
snapshot/HUI窗口/桥传输/debug_bridge/td_hui_bridge）
UTF-8+UTF-16LE 全 0。p2-b 四包与 p2-d 插件包哈希已被本路
取代（两文件已注明）。

## 残差

- 真机未判：展开面板内容淡入/卡片云朵文字淡入观感与时序
  须拿锁判定（含插件新包装机、1.2 模型手机导出对照）。
- 多 progressBinding 动画只取首个（与 drawlib 默认选帧及
  生成面缓动点同源）；非 appear 非 bound 动画（如无绑定
  stateMachine 转移）不参与不透明度，与 drawlib 默认
  evaluate 静止形一致，显式 animation 求值不在生成面通道内。
- 字形点阵手机端方框占位等既有具名差异不变。
