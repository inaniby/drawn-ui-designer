# P3 路A 报告：中立模型 + 假适配器 + 一致性套件（2026-12-26）

范围：只改 `tools/drawlib.py`、`tools/adapter_fake.py`、
`tests/run_checks.py`、`model/schema.md` 与本报告。未碰 minilib/
adapter_aster/编辑器/exporter（并行路）。

## 计数

`python3 tests/run_checks.py`：**245/245 通过**（旧 196 不回归，
新增 P3 49 项）。旧期望按契约更新具名：假适配器 imeComposition
转真实现（能力报告/降级期望改无缺失）、legacy input 不再
unwired blocking、迁移目标改 1.3（步骤 1→1.1→1.2→1.3）、
minilib schema 门含 1.3。minilib（并行路已升 1.3 十二组件）
validate/completeness 均 []，全组件参考/假适配器求值一致。

## 模型面（drawlib/1.3）

- schema 接受 1/1.1/1.2/1.3；迁移链显式 steps 报告，1.3 步只写
  schema 与 textEdit behaviors id、legacy input 映射 textEdit
  （id=input 同步改、自定义 id 保留），未知字段保留，幂等，
  迁移前后求值一致（套件实证）。
- 能力 id 加 textEdit/clipboard/rootInsets/keyboardAvoidance，
  imeComposition 转可实现；semantics role 加 textbox，
  valueFrom 指向文本属性。
- textEdit 全参数校验：multiline/placeholder/maxLength（正整数
  码点）/inputType/action（缺省单行 done、多行 none）/readOnly/
  textLayer（必填、须 text 图层）/initialText/validate
  {required,minLength,pattern}/submitEvent（须已声明）/property
  须 text 属性，坏值逐字段具名 `bad-behavior-params` 等。
- library.root 扩 insets/keyboardAvoidance（缺省 resize）/
  darkMode（缺省 follow），未知字段保留；overlay dialog modal
  焦点陷阱（Tab/focusNext 只在 content 内环，focusTrap 可关）、
  drawer dismissOnBack 缺省 true。
- 文本状态面纯函数（drawlib 与假适配器独立同口径）：
  `{text,caret,selStart,selEnd,composing,undo,redo,valid,error}`，
  码点索引，text 含组词串、composing 区间在 text 内。事件
  textInsert/textDelete/setSelection/compositionStart/Update/
  Commit/Cancel/clipboard(copy/cut 经 emitted 回传、paste)/
  undo/redo/submit；key 扩 backspace/delete/home/end/selectAll/
  copy/cut/paste/undo/redo 与方向键编辑（单行 enter=submit、
  多行 enter=换行、back 先取消组词）。组词中 backspace 先改
  组词串，commit 替换区间进 undo（组词不进、栈上限 64），
  maxLength 截断 emitted 带 truncated，readOnly 拒改带
  rejected:"readOnly"，校验 required/minLength/maxLength/
  pattern（fullmatch 同口径实现，无残差；空且非 required 跳过
  minLength/pattern）。password 播报掩码。
- evaluate：textLayer 由 behavior_state 覆盖（显式 props 属性
  优先于初始文本、显式 state 最优先），空文本 placeholder
  （placeholder/muted 令牌或图层色降 alpha，带 placeholder:true），
  password 掩码 •，聚焦/组词发 caretRect、选区 selectionRect、
  组词 compositionUnderline（度量桩：ASCII 0.6em/非 ASCII
  1.0em+字距、按换行分行、不自动换行，具名）；顶层发
  rootInsets，behavior_state.root.keyboardHeight>0 时 resize 发
  rootResize、pan 发 rootPan 且内容实际 y 上移（渲染方不得重复
  平移）、none 不发；instance 子求值不重复根命令。
- 完整性新 code：missing/unknown/bad-text-edit-layer、
  missing-text-edit-property/event、missing-text-placeholder
  (warning)、missing-textbox-label、missing-textbox-role/value
  (warning)、missing-text-edit-capability(warning)、
  negative-root-inset/bad-root-insets、
  unknown-keyboard-avoidance/unknown-root-dark-mode。
- 假适配器：能力矩阵无缺失（KNOWN=CAPABILITIES），文本/组词/
  剪贴板/撤销序列与求值场景逐条一致（套件实证）。

## 残差（具名）

- 文字度量为桩口径（上），真字体度量/自动换行/溢出裁剪不在
  模型面，内核与编辑器预览须同口径或具名差异。
- caret 仅聚焦（focused 状态/focus 行为指向文本层/组词中）时
  发；无焦点声明的组件靠 state=focused 或组词触发。
- enter 在同组件有 overlay 时先切换浮层（dialog 内嵌文本层
  同组件时提交走 submit 事件/行为 ref 指定 textEdit）。
- inputType 只定键盘形态与掩码，不做字符过滤（number 等靠
  validate.pattern）；darkMode 只声明不改求值主题（theme 参数
  仍由调用方定）。
- 真机 IME/键盘避让/TalkBack 属路B/判定轮，本路主机面未判。
