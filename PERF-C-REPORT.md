# PERF-C 真机帧时优化报告（View 树重建）

日期：2026-12-29。范围：`designer_page.{h,cpp}`、`app.cpp`（pinch 合并+探针）。
不改模型格式、不砍语义（默认事件/权限/无障碍未动）；未合 main、未推送。
改前备份 `backup-perf-c/`；判定脚本 `judge-bundle-perfc/`（vd-perfc.py 同
PERF-A 口径：VD 注入、抓帧环 max_fps=30 包间隔中位/p95 + gfxinfo；
抓帧环间隔下限≈33.3ms，中位≤33 约等于每捕获帧都有新内容，不等于
渲染帧率；gfxinfo 50th 为直方图桶上界）。

## 分解计时（探针包 = perfa+探针，真机同口径）

探针：`drawn_perf`（build=BuildDrawnPage 整页 View 树构造、paint=主画布
paint lambda 命令录制、ptr=手势 handler、eval=EvaluateCached、
scene=CurrentSceneCached）+ `root_perf`（插件注册表刷新/设备文件读/
页面调用/toast），每 50 次构建打 logcat（debug 探针，正式包 ProbeLog
编译掉、无语义桥残留）。

| 段 | 笔画初期 | 笔画后期/拖动 | 占比判断 |
|---|---:|---:|---|
| build 整页重建 | 33–37ms | **91ms** | 大头，随模型增长 |
| paint 录制 | 2.3ms | 15–20ms | 第二（eval 含内 0.1→6.9ms） |
| scene 指纹/拷贝 | 0.07–0.17ms | 0.7–1.4ms | 小 |
| ptr handler | 0.04ms | 0.4ms | 可忽略 |
| root 刷新/文件读 | 0.2–0.7 / 0.02ms | 同 | 可忽略 |

定因：每 pointer move 的 bump 重建整页——图层/样式/参考图/历史/
时间轴缩略图/图轨/底栏/更多面板**折叠时也全量构造再丢弃**
（从不进 page_rows），且随图层/笔画增长（33→91ms）。其余帧时为
HuxerUI diff/layout/光栅/合成 + VD 编码（不在应用探针内）。

## 修法

1. **面板懒构造**：顶栏/手势条/状态条/P1 条（更多）、图层/样式/
   参考图/历史面板、时间轴缩略图、图层状态轨、底栏、放大镜，
   仅可见时构造；可见时构造代码逐字不变，折叠时本就不在树上，
   semantics/树不变。build 91→**1.5–2.5ms**。
2. **视口裁剪**：DrawSceneCmds 命令 bbox 完全在画布外（按描边/
   阴影/画笔辉光 reach 扩边）跳过录制+光栅（原仅 scroll clip 裁剪）；
   RootInsets/RootResize 不裁。
3. **不可见网格跳过（具名）**：吸附网格先描后被同盒不透明纸面
   完全覆盖，每帧约 80 条全长线是不可见工作，现跳过；吸附行为
   不变，画面除纸面圆角处外不变。
4. **snapshot 瘦身**：选中图层只拷 shape（paint 只读 anchors/
   handles），不再整层深拷（画笔 samples 随笔画增长）。
5. **事件合并**：pointer Move bump 合并至 ≥8ms 一次（Down/Up
   必 bump，状态已变更、下帧渲染最新）；pinch 探针日志按百分比
   变化打、bump 同样 8ms 合并（ended 必 bump）。

## 同口径前后（中位/p95 ms，gfx50）

| 场景 | perfa 基线 | 探针轮 | 懒构造轮 | 最终 |
|---|---|---|---|---|
| 笔画 | 49.8/101.4, 109 | 49.2/102.5, 109 | 34.4/102.2, 53 | **35.0/101.1, 57** |
| 拖动 | 83.9/102.3, 200 | 97.9/127.7, 250 | 39.6/111.8, 81 | **33.9/113.2, 81** |
| 缩放 | 97.2/144.1, 250 | 97.4/158.9, 300 | 82.8/174.3, 150 | **71.7/150.3, 150** |

**目标中位≤33ms：未达。**笔画/拖动 34–35ms 已贴抓帧环 30fps
下限（33.3ms），缩放 71.7ms 仍远。p95 约 100–150ms 含手势间
注入停顿（脚本 drag 间 sleep），非纯渲染。最终探针：build
1.5–2.5ms、paint 笔画 7–8/拖动 11.5–13（eval 3.7，拖动改模型
每帧重求值）/缩放 13–20ms、ptr≤0.45ms；剩余为 HuxerUI
diff/layout/光栅/合成+VD 编码，缩放时放大画笔 stamp 光栅为主。

## 回归与真机判定

- 主机：一致性 **308/308**、Web **155/155**、drawn_editor_tests
  **753/0**（带 minilib）、designer_ui **219/0**、导出等价
  run_equivalence 全 IDENTICAL rc=0。
- 旧 FAIL/新 PASS：探针 build_ms 91（旧）→1.5（新）；面板打开
  回归 6/6（图层/样式/时间轴/图轨/底栏/更多，懒构造后打开仍
  渲染）；真机判定最终 **13/13**（设计器打开/组件切换/工具切换/
  三场景帧时/保存/六面板）。
- 包：`TieHuxer/dist/TieHuxer-perfc-debug.apk`（34,738,203 B）
  sha256 `ac616dc620c4d082126174f25ee031bd5b54fd544f8ebd88703476282b3a0889`，
  隔离构建 build-android-perfa + 压感 SDK + REUSE_PAYLOAD=1
  （载荷未回退）。判定锁 perf 类串行三轮（探针/懒构造/最终），
  装包 record-install 登记，最终 check-installed 声称/台账/
  手机回读三方一致 ac616dc6… **已装回主屏**；判定工程
  UIJudgePerfC 已清理，HandDrawTest（131044b6…）与 UI绘制组件
  （c9b1a5a4…）哈希前后不变，未读剪贴板；night=no、
  adbd service.adb.tcp.port=-1 已恢复。
- 构建环境修复（具名）：/tmp/llvmroot 重建（bin/clang、
  lib/libclang.so 绝对链接、include 指 llvm-18），否则 hpk 失败。

## 残差（如实）

- 缩放中位 71.7ms 未达 ≤33：应用侧 build+paint 约 15–22ms，
  余为框架光栅/合成与 VD 编码；下一步须画布局部重组 scope
  （canvas 独立 State，只重组画布子树）或静态层缓存，属结构改动
  未在本轮做。不得称 60fps。
- 拖动 eval 3.7ms+scene 0.94ms/帧（改模型重求值+指纹），
  transform-only 预览未做（语义风险）。
- 网格不可见是既有绘制顺序问题，本轮只跳过浪费；若要网格
  可见须改绘制顺序并亲测，不在本轮。
- 探针计数器保留在正式包（仅计数，日志编译掉），开销可忽略；
  如需零残留可后续加 NDEBUG 门控。
