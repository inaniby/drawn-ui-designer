# 压感真机验证报告

日期：2026-12-29
范围：HuxerUI `PointerEvent` 压感字段（pressure/size/tilt_x/tilt_y）移植到宿主现行 SDK 后，在 TieHuxer 绘制设计器画笔上的真机注入判定。实测已完成，本文件为补写记录，未重跑真机判定、未重新装包。

## 判定包与装机

- 包：`TieHuxer-pressure-debug.apk`
- sha256：`6c7f4ec9a9b3ba2e7127ec6c46820ca9082c86847e7e881a2b113fc0fb5fb74a`
- 大小：34,742,299 B
- 已装回主屏，现装包台账三方核对一致（声称/台账/手机回读）。
- adbd 状态：`service.adb.tcp.port=-1`（未启用）。
- HandDrawTest 未动。

## 载荷与 SDK 路径

- 载荷 aster=`123c03a`；`libaster` 与 payload123c 逐字节一致。
- 宿主现行 SDK 为 0.8.0-official；0.9.7 全量迁移未做。
- `feat/pointer-pressure` 分支 7 文件 diff（81 insertions / 8 deletions）移植到隔离副本 `toolchains/huxerui-pressure-src`，重编 `libhuxerui_static.a`、`libhuxerui_testing.a` 与 `HuxerUIView`，隔离 SDK 为 `toolchains/huxerui-pressure-sdk`，宿主构建目录 `build-android-pressure`。
- PR 分支未提交、未推送、未开 PR（草稿见 `PRESSURE-PR-DRAFT.md`）。

## 画笔接入

- 画笔读 `event.pressure` / `event.size` / `event.tilt_x` / `event.tilt_y`。
- `ResolvePointerPressure`：pressure 为 0 时回退 1（probe `fallback=1`），大于 1 钳到 1。
- probe：`drawn_pointer_pressure`。

## 主机单测

- `drawn_editor_tests`：709/0。
- 回归腿：旧头 + 新单测编译 FAIL、新头 PASS。
- 梯度 0.2→1.0 时盖印末/首 >2.5x。

## 真机注入判定

- 注入梯度 probe 实测 pressure：0.150、0.283、0.417、0.517、0.650、0.717、0.783、0.850、0.917；低压 0.15、高压 0.95 均到达。
- 帧像素笔画粗细：48→61→97 px；高压段 96–101 px。
- 判定帧：`judge-frames/pressure/`。
- 判定结果：5/6。未过项 `saved_samples` 系判定脚本 grep 未容忍空格，保存成功消息已在帧中见到，非产品问题。

## 未证与残差

- size/tilt 注入恒 0，值域未证。
- 手指真压感未测，待用户主屏亲测。
- 真压感靠手写笔，无笔未判。
- 原生插件 `.rmx` 若使用 `PointerEvent`，须按新 ABI 重编，未逐个验证。
- 0.9.7 全量迁移与 PR 提交待用户定。

## 结论口径

注入压感经安卓后端到画笔的链路在真机成立：pressure 值如实到达、笔画粗细随压感单调变粗、低/高压端点到达。不得据此称手指/手写笔真压感已过，也不得称 size/tilt 值域已证。
