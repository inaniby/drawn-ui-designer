# P3 路C：编辑器文本原语+宿主面（host-src-p1 drawn/designer）

备份：`backup-p3-c/`（改前 5 文件）。注意：host-src-p1 原为 P1 快照
（drawn 134），P2 行为组合面只在 TieHuxer 工作树；开工先把 drawn/
designer 5 文件从工作树同步进 host-src-p1 对齐基线 295，再在其上
做 P3。只改 `drawn_editor.h/.cpp`、`designer_page.cpp/.h`、
`tests/drawn_editor_tests.cpp`；未碰并行线文件、未合 main、未推送。
原语表/root 设置表在 drawn_editor 通用面，宿主只渲染声明。

## 原语表（13 条）
- 新增 `textEdit`（能力 textEdit、needs property/event、preview
  声明 cycle-text），参数 schema 10 项：multiline/placeholder/
  maxLength/inputType(text|number|password|email|phone|search)/
  action(done|next|search|send|none，缺省不写=单行 done/多行
  none 口径)/readOnly/textLayer(必填 layer)/initialText/
  validate(object)/submitEvent。Null 缺省不落盘。
- legacy `input` 转接线同 schema（label 文本输入（旧）），
  `input` 未接线具名消除；校验侧 textInput 同映射 textEdit。
- 添加：schema 缺省 + 必填 layer 参数默认选中图层（textLayer）+
  property/event 自动填首个声明；改参校验 schema/枚举/maxLength
  正整数/validate 子字段；未知 entry/params 字段编辑保存全保留
  （单测 futureField/futureParam）。

## 预览求值（DrawCmd 新种类）
SelectionRect/CaretRect/CompositionUnderline/RootInsets/
RootResize（rect+argb+behavior_id；RootInsets rect={l,t,r,b}，
RootResize 带 keyboard_height）。
- textLayer 文本：behavior_state.text > initialText > 属性默认 >
  图层文本；maxLength 按码点截断；空文本发 placeholder
  （placeholder/mutedText 令牌、cmd.placeholder、左上锚）；
  password 掩码 •；选区/组词下划线（高 2）/光标（宽
  max(1,font*0.08)）按码点索引+EstimateTextWidth 估宽、多行按
  \n 分行、行高 style.lineHeight 缺省 1.25；readOnly 不发
  光标/下划线。caret/selection/placeholder/mutedText 内置令牌
  缺省（亮暗），库令牌覆盖。
- root：insets 发 RootInsets 命令（首发）；keyboardHeight
  （behavior_state.root.keyboardHeight 优先于
  EvalOptions.root_keyboard_height）>0 时 pan 平移内容（root
  命令不移）、resize 发 RootResize、none 不动。
- BehaviorInitialState textEdit：{text,caret,selStart,selEnd,
  composing:null}。
- designer_page DrawSceneCmds 实际绘制新命令（选区/光标/下划线
  填 rect、inset 虚线框、resize 框+键盘区阴影），textEdit 文本
  左上对齐；行为面板 cycle-text 按钮循环
  placeholder→文本+选区→组词中驱动 behavior_state。

## root 设置面（声明驱动）
`RootSettings()` 6 项：insets.top/bottom/left/right(number)、
keyboardAvoidance(enum resize/pan/none)、darkMode(enum
follow/light/dark)。`DrawnEditor::RootSettingValue/
SetRootSetting` 读写 library.root（负 inset/坏枚举拒绝具名、
未知 root 字段保留、library_dirty 随 Save 写回）。面板根容器行
全由声明渲染（设置循环+文本改值）+键盘预览开关
（keyboardHeight 0/240）。

## 校验 code（对齐 drawlib A 路定版名）
missing-text-edit-layer/unknown-text-edit-layer/
bad-text-edit-layer/missing-text-edit-property/
missing-text-edit-event/missing-text-placeholder(warning)/
missing-textbox-label/missing-textbox-value(warning)/
missing-textbox-role(warning)/negative-root-inset/
unknown-keyboard-avoidance/unknown-root-dark-mode；
编辑器侧另具名 unknown-input-type/unknown-text-action/
invalid-max-length/invalid-validate，submitEvent 未声明走
unknown-behavior-event（同 drawlib）。能力推断新增 textEdit/
imeComposition/clipboard（textEdit 时）、rootInsets（insets
声明时）、keyboardAvoidance（显式非 none 时）、dialog modal
→focusTraversal。legacy input/textInput 不再 unwired-behavior。

## 计数
- drawn **359/0**（基线 295，新增 64；带 minilib 392/0）。
  P2 四条旧断言按 P3 更新（表 13 条、input 已接线可添加、
  坏 fixture unwired 改用未知原语 fly）。
- designer 136/0（任务基线写 133，host-src-p1 的
  designer_tests.cpp 比工作树新、实测 136，未改该文件）、
  designer_ui 190/0 不回归。
- designer_page.cpp 构建 include 集 host g++ -fsyntax-only 通过
  （宿主整包未构建、未真机判定）。

## 残差
- 光标口径与 drawlib 差一处：编辑器 behavior_state 有条目即发
  caret（面板预览需要），drawlib 仅 focused/组词时发；协调者
  定版后可对齐。
- 几何为 EstimateTextWidth 估宽（ASCII 0.58em/CJK 1em），宿主
  真实字体度量不同，选区/光标与字形为近似对齐；textEdit 只
  作用组件顶层图层（group/instance 内不参与，同 P2 残差）。
- apply_behavior_event 等运行时纯函数不在本路（drawlib/内核
  面）；编辑器只有求值+数据面。overlay modal 焦点陷阱为运行时
  事，编辑器只推断 focusTraversal 能力。
- host-src-p1 与 TieHuxer 工作树的 drawn/designer 5 文件现为
  P3 态 vs P2 态，合并回工作树待协调者安排（E 路宿主 checks
  在此树上跑）。
