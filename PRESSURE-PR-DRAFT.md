# PR 草稿：HuxerUI 指针压感字段（未推送、未开 PR，等用户看过）

基线：main `7be80e97`（v0.9.7，2026-12-27 拉取，本地原 `ebcea474` 落后 71 提交已快进）
分支：`feat/pointer-pressure`（改动在工作区，未提交）

## 提交信息（按仓库 Conventional Commits 风格）

```text
feat(input): report pointer pressure, contact size, and pen tilt
```

## PR 标题

```text
feat(input): report pointer pressure, contact size, and pen tilt
```

## PR 正文（英文，按仓库语言规范）

```markdown
## Motivation

`PointerEvent` carries position, device kind, buttons, and modifiers, but no
contact pressure, contact size, or pen tilt. Drawing surfaces built on
`ViewEvents::Pointer` (brush strokes, handwriting, signature pads) cannot vary
stroke width or opacity with pressure, even on platforms that report it.
Android already provides these values on every `MotionEvent`; they are dropped
in the Android backend when converting to `PointerEvent`.

## Changes

- `include/huxerui/event.h`: add `pressure`, `size`, `tilt_x`, and `tilt_y`
  to `PointerEvent`, all defaulting to 0. `pressure` is normalized contact
  pressure (1 is a typical full press; values above 1 are possible), `size` is
  normalized contact size in the range 0 to 1, and `tilt_x`/`tilt_y` are pen
  tilt from the surface normal in radians. Zero means no contact or that the
  platform does not report the value, so existing consumers and backends are
  unaffected.
- Android backend (`HuxerUIView.java`, `android_adapter.cpp`): read
  `getPressure()`, `getSize()`, `AXIS_TILT`, and `AXIS_ORIENTATION` per
  pointer and pass them through the existing `nativePointer` JNI entry.
  Tilt magnitude and orientation are decomposed into x/y components in Java so
  consumers need no axis math. JNI signature, cached call sites, and the C++
  handler are updated together.
- Testing (`ui_test.h`, `ui_test.cpp`): `UiPointerOptions` gains matching
  `pressure` (default 1), `size`, `tilt_x`, and `tilt_y` fields, carried by
  every event in `Tap()`/`TapAt()` and `Drag()` sequences.
- Docs (`docs/guide/components.md`): document the new fields next to the raw
  pointer input paragraph.
- Tests (`tests/runtime/ui_testing.cpp`): cover injected pressure/size/tilt
  through tap and drag sequences, including zero defaults.

Other platform backends need no changes: events they construct keep the zero
defaults until they choose to report real values.

## Testing

- Public headers compile standalone; a small program checks the zero defaults
  on `PointerEvent` and the `UiPointerOptions` defaults.
- Android Java sources compile against `android.jar` (API 36).
- `android_adapter.cpp` passes an NDK clang syntax check for
  `aarch64-linux-android26`; `testing/ui_test.cpp` passes a host syntax check.
- Full CMake build and the runtime test suite were not run locally: the
  development host lacks GTK 4.14+ and GCC 14 required by the Linux backend.
  CI should run the common test suite, including the new
  `[ui-testing]` case, and an Android build to cover the JNI signature change.
- On-device check (2026-12-29, NX789J): this 7-file change was ported onto
  the host app's current 0.8.0-official SDK (the 0.9.7 migration itself was
  not done), rebuilt in isolation, and exercised through a pressure-aware
  brush. Injected pressure reached the app as sent (probe values 0.150 to
  0.917 across a ramp, with 0.15 and 0.95 endpoints delivered), stroke width
  grew with pressure (48 to 61 to 97 px, 96-101 px at high pressure), and
  pressure 0 fell back to 1 in the consumer. Host unit tests for the brush
  passed 709/0, with an old-header/new-test compile failure as the
  regression leg. Not covered: real finger pressure, stylus pressure (no
  pen available), and size/tilt value ranges (injection delivered 0).
```

## 改动文件清单与 diffstat

```text
 docs/guide/components.md                           |  2 +-
 include/huxerui/event.h                            | 18 +++++++++++++
 include/huxerui/testing/ui_test.h                  |  8 ++++++
 .../huxerui/src/main/cpp/android_adapter.cpp       | 13 +++++++---
 .../src/main/java/org/huxerui/HuxerUIView.java     | 12 +++++++--
 testing/ui_test.cpp                                |  6 +++--
 tests/runtime/ui_testing.cpp                       | 30 ++++++++++++++++++++++
 7 files changed, 81 insertions(+), 8 deletions(-)
```

逐文件：

- `include/huxerui/event.h`：`PointerEvent` 尾部加 `pressure/size/tilt_x/tilt_y` 四个 float，默认 0，Doxygen 注释按现有风格写明归一化口径与 0 的含义。加在结构体尾部，现有聚合初始化不受影响；ABI 变化，重编即可。
- `platform/android/.../HuxerUIView.java`：`sendPointer` 读 `getPressure(index)`、`getSize(index)`、`AXIS_TILT`、`AXIS_ORIENTATION`，倾斜量+方向分解为 tiltX/tiltY，随 `nativePointer` 传入；native 声明同步加四参。
- `platform/android/.../android_adapter.cpp`：JNI 入口、`Pointer()` 方法签名同步加四参，填入 `PointerEvent` 聚合初始化尾部。
- `include/huxerui/testing/ui_test.h` + `testing/ui_test.cpp`：`UiPointerOptions` 加同名字段（pressure 默认 1，其余 0），Tap/Drag 序列全程携带。
- `tests/runtime/ui_testing.cpp`：新增用例，TapAt 注入 pen 压感/面积/倾斜、Drag 注入压感，断言事件收到且未注入项为 0。
- `docs/guide/components.md`：原始指针段落补字段说明。

## 验证结果（如实）

- 头文件独立编译+默认值断言：PASS
- 安卓 Java 全量对 android-36 编译：PASS（仅既有 finalize 弃用警告）
- `android_adapter.cpp` NDK clang（aarch64-android26）语法检查：PASS
- `testing/ui_test.cpp` 主机 g++ 语法检查：PASS
- `git diff --check`：PASS
- 全量 CMake 构建与 runtime 测试套件：未跑。本机缺 GTK 4.14+（配置在 `cmake/platform/Linux.cmake` 失败）且 g++ 为 13（仓库要求 GCC 14）。新测试用例只做了语法层核对，未实际运行。
- 真机判定（2026-12-29，NX789J，详见 `PRESSURE-DEVICE-REPORT.md`）：7 文件 diff 移植到宿主现行 0.8.0-official（0.9.7 全量迁移未做），隔离重编后经绘制设计器画笔判定。注入梯度 probe pressure 0.150/0.283/0.417/0.517/0.650/0.717/0.783/0.850/0.917，低 0.15/高 0.95 到达；帧像素粗细 48→61→97px、高压 96–101px；pressure 0 回退 1、大于 1 钳 1。判定 5/6，未过项 `saved_samples` 系脚本 grep 未容忍空格（保存成功消息已见），非产品项。画笔单测 `drawn_editor_tests` 709/0，旧头+新单测编译 FAIL/新 PASS。判定包 `TieHuxer-pressure-debug.apk` sha256 `6c7f4ec9a9b3ba2e7127ec6c46820ca9082c86847e7e881a2b113fc0fb5fb74a`，已装回主屏台账三方一致。
- 未证：size/tilt 注入恒 0 值域未证；手指真压感未测待用户亲测；手写笔无笔未判。

## 待用户定

- 字段语义口径：pressure 归一化、0=无接触/不报、tilt 分量弧度，是否合意。
- 是否只做安卓后端先行（其他平台默认 0），还是等各平台一起。
- 看过后是否提交、推送、开 PR（当前均未做）。
