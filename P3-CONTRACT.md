# P3 契约冻结（协调者定版，2026-12-26）

用户 2026-12-26 11:22 批准开 P3。范围 DESIGN §11 P3：输入框类组件
（光标/选区/组合输入/键盘避让经 L2 输入接口）、根容器 inset、
对话框/抽屉族。验收：中文候选上屏、键盘避让、返回键、TalkBack
停靠序与播报，真手指 IME 亲测单列。主机轮先行，判定备包等批准。
不合 main、不推送、不改载荷；并行线保护同 P2。

## schema drawlib/1.3（接受 1/1.1/1.2/1.3；迁移链显式报告幂等）
- 能力 id 加：textEdit/clipboard/rootInsets/keyboardAvoidance；
  imeComposition 由可选转可实现（假适配器转真实现，能力矩阵无缺失
  或具名残差写清）。
- behaviors primitive 加 `textEdit`（legacy `input` 映射到 textEdit，
  不再 unwired blocking）。params：
  - multiline(bool 缺省 false)、placeholder(文本)、maxLength(正整数?)
  - inputType: text|number|password|email|phone|search（缺省 text）
  - action: done|next|search|send|none（缺省 done；multiline 缺省 none）
  - readOnly(bool)、textLayer(图层 id，必填)、initialText?
  - validate: {required?, minLength?, pattern?}（pattern 为正则字符串，
    求值面校验；内核只做 required/minLength/maxLength，pattern 具名
    残差或同口径实现，二选一写清）
  - property=文本属性、event=change 事件（顶层，同 select 口径；
    submit 事件名 params.submitEvent?）
- 组件 semantics role 加 textbox；valueFrom 指向文本属性。
- library.root 扩：{id,name,insets?{top,bottom,left,right},
  keyboardAvoidance: resize|pan|none（缺省 resize）,
  darkMode: follow|light|dark（缺省 follow）}。未知字段保留。
- overlay kind 已有 dialog/drawer（P2），P3 补语义：dialog modal
  焦点陷阱（Tab 只在浮层内环）、drawer dismissOnBack 缺省 true。

## 文本状态面（drawlib 与假适配器独立同口径）
- behavior_state[bid] = {text, caret, selStart, selEnd,
  composing: null|{start,end,text}, undo:[], redo:[], valid, error}
  索引为 Unicode 码点（IME 桥负责 UTF-16 转换，具名）。
- 事件（apply_behavior_event 扩）：textInsert{text}、textDelete{dir:
  backward|forward}、setSelection{start,end}、compositionStart、
  compositionUpdate{text}、compositionCommit{text?}、
  compositionCancel、clipboard{op:copy|cut|paste, text?}（copy/cut
  经 emitted 回传选中文本）、undo、redo、submit；key 事件扩
  backspace/delete/left/right/home/end/selectAll/copy/cut/paste/
  undo/redo/enter（单行 enter=submit、多行 enter=换行）。
  组词中 backspace 先改组词串不删正文；commit 替换组词区间；
  maxLength 截断具名（emitted truncated）；readOnly 拒改具名。
  undo 栈有界（如 64），组词不进 undo、commit 进。
- evaluate：textLayer 文本由 behavior_state 覆盖（缺省 initialText/
  属性值）；空文本发 placeholder（muted 令牌或图层色降 alpha）；
  password 掩码 •；发 selectionRect/caretRect/compositionUnderline
  命令（坐标按等宽估算或文字度量桩，口径两实现一致、具名）；
  root pan 模式 behavior_state.root.keyboardHeight>0 时内容上移，
  resize 模式发 rootResize 命令；insets 发 rootInsets 命令。
- 完整性：textEdit 缺 textLayer/property/event、textLayer 不存在、
  placeholder 缺失 warning、textbox role 缺 label、root inset 负值、
  keyboardAvoidance 未知值，逐项具名 code。
- 迁移 1.2->1.3：只显式写 schema 与 textEdit behaviors id，幂等、
  未知字段保留、迁移前后求值一致。

## 验收组件（minilib 扩至 12，schema 1.3，完整性 blocking=0）
- text-field 单行输入框：绘制外框/下划线+textEdit+focus+tap，
  placeholder、action done、validate required。
- text-area 多行文本区：multiline、maxLength、validate minLength。
- dialog-panel 对话框：overlay dialog modal+焦点陷阱，内嵌
  text-field instance + 确认/取消绘制按钮（select/tap）。
旧 9 组件保留。focusOrder/examples/capabilities 同步，令牌亮暗齐
（caret/selection/placeholder 令牌按需加）。

## 双载体 IME（内核，纯 .t，分载体不变）
- 安卓窗口：宿主 View onCreateInputConnection 返回真 InputConnection
  （commitText/setComposingText/finishComposingText/deleteSurrounding
  Text/getTextBeforeCursor 等），EditorInfo inputType/imeOptions 按
  原语参数；焦点进 textEdit 请求键盘、失焦收键盘；剪贴板走系统
  ClipboardManager。生成面接线，extra_java 只许最小桥（如需）。
- 安卓原生窗口：最小 IME view 路线对照 HUI HUIImeView 已趟做法：
  NativeContentView 非文本编辑器、IMM 只给 dummy InputConnection
  吞 commitText，须挂最小可聚焦 IME view 接输入法；显隐方法混合段
  会静默占位、键盘从未被请求，显隐须拆纯 @code。不重踩。
- 键盘避让：WindowInsets ime 高度 -> root keyboardHeight；
  resize 改根高、pan 平移；返回键先收键盘/关浮层再默认退出
  （不砍默认事件，P2 口径延续）。
- TalkBack：textbox 角色/标签/值播报、停靠序=focusOrder；原生无
  TalkBack 通道残差具名（P2 已登记）。
- 样本：sample-app 加输入框/多行/对话框演示与提交计数，逃生口
  哈希不变；四包 verify、正式零注入。

## 编辑器（插件面内，宿主最小通用面）
原语表加 textEdit（含参数 schema），input 未接线具名消除；行为
面板可添加/改参/保存 textEdit；预览求值支持 placeholder/caret/
selection/composition 命令实际渲染；root inset/键盘避让设置面
（声明驱动）。宿主不硬编码原语表。

## 导出器
.t 导出器同步 1.3 生成逻辑（内核模板重生成+生成/展开/元数据面），
四模型（1.3 十二组件/1.1 模板/合成/旧）五文件与 Python 逐字节
一致，字形具名差异不变；插件重打包，探针复跑。

## 分路
A 模型+假适配器+套件（tools/drawlib.py、adapter_fake.py、
tests/run_checks.py、model/schema.md、p3-a.md）；
B minilib+adapter_aster 内核双载体 IME+样本（minilib/、
tools/adapter_aster.py、sample-app/、p3-b.md）；
C 编辑器+宿主面（host-src-p1 内 drawn/designer 面、p3-c.md，
备份先行、只动 drawn 相关文件）；
D 导出器同步+插件重打包（exporter-t/、plugin-native/、p3-d.md，
A/B 后）；
E 宿主 checks+双包（p3-e.md，C 后）。
各路只改自己文件面，报告写 p3-<路>.md，计数与残差具名。
