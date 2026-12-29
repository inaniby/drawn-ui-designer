# P3 路 B：minilib 验收组件 + aster 参考适配器内核双载体 IME + 样本

范围：只改 `minilib/`、`tools/adapter_aster.py`、`sample-app/`
（绳包为适配器生成物随样本重生成）、本报告。未碰
drawlib/adapter_fake/tests/编辑器/exporter（并行路）。
未合 main、未推送、真机未判（判定备包等批准拿锁）。

## 1. minilib（drawlib/1.3，v0.4.0，12 组件）

旧 9 保留升 1.3。新增 3（长相全画出，行为靠 behaviors 组合）：

| 组件 | 设计尺寸 | behaviors | 语义 |
|---|---|---|---|
| text-field 输入框 | 320×64 | textEdit（placeholder/请输入内容、action done、validate required、submitEvent submitted）+ focus + tap；外框+下划线+标签 | textbox，valueFrom=text |
| text-area 多行文本区 | 320×132 | textEdit multiline、maxLength 200、action none、validate minLength 4 + focus + tap | textbox，valueFrom=text |
| dialog-panel 对话面板 | 320×264 | select toggle(expanded) + overlay dialog modal+focusTrap+dismissOnBack、dismissOnOutside=false（content 含内嵌 text-field instance+确认/取消绘制按钮 rect hitAreas）+ textEdit（dialogInput 图层）+ focus + tap；expand 动画 progressBinding | textbox，valueFrom=text |

注：中文名用「对话面板」（「对话框」与基本库类重名，构建实证，
同 P2「切换开关」教训）。令牌亮暗各新增 5（caret/selection/
placeholder/inputSurface/error），文字样式加 input-label/
input-text；focusOrder/examples 12 组件同步；capabilities
required 加 textEdit/clipboard/rootInsets/keyboardAvoidance/
imeComposition（optional 移除 imeComposition）；root 扩
insets{0,0,0,0}/keyboardAvoidance=resize/darkMode=follow。
validate `[]`、completeness `[]`（blocking=0、warning=0），
一致性套件 **245/245**（含 minilib 全组件参考/假适配器求值一致）。

## 2. adapter_aster 内核（4589→6637 行，接受 1/1.1/1.2/1.3）

文本编辑状态机（纯 .t 双载体同口径，基类字段+方法）：
光标/选区/组词区间（组词含在编辑文本内显示、commit 替换、
组词中退格先改组词串、组词不进 undo 不发变化事件、commit
进 undo 并存组词前快照）、剪贴板（系统 ClipboardManager，
密码框拒复制/剪切）、撤销/重做（各 64 有界）、校验
required/minLength/maxLength（错误线+文本错误信息；
**pattern 内核未实现，具名残差**，minilib 未用）、maxLength
截断具名 truncated、readOnly 具名 readOnlyRejected、单行
滤换行、password 掩码 •（语义值亦掩码）、placeholder 令牌色、
选区/光标/组词下划线绘制（等宽估算几何双载体同口径：
宽字符全角、其余 0.55 字号，**真文字度量差异具名残差**）、
点按定位光标、按键 backspace/delete/left/right/home/end/
上下行/全选/复制剪切粘贴/撤销重做（Ctrl 码点 1/3/24/22/
26/25）/回车（单行提交、多行换行）/可打印码点。索引为
Unicode 码点，IME 桥 UTF-16 双向转换在纯 .t 文本工具。
legacy `input` 映射 textEdit。hitAreas rect 区域事件生成
（对话框确认/取消先关浮层再触发，closeOnEvents 可声明）。

双载体 IME（分载体不变，照 HUI 平台桥已趟路径）：
- **安卓窗口**：自有宿主 View 子类 DrawnHostView 作 content
  view（经画板 peer 回真载体），接绘制/触摸/按键，
  `onCheckIsTextEditor=true`，`onCreateInputConnection`
  返回真 BaseInputConnection（commitText/setComposingText/
  finishComposingText/deleteSurroundingText[InCodePoints]/
  setSelection/performEditorAction/sendKeyEvent/
  performContextMenuAction，Editable 镜像供 IME 查上下文，
  非 dummy）。EditorInfo inputType（text/number/password/
  email/phone/search+multiline）/imeOptions（done/next/
  search/send/none+NO_EXTRACT_UI）按原语参数，焦点切换
  同步镜像（文本+UTF-16 选区）后 restartInput+SHOW_IMPLICIT，
  350ms 无条件 SHOW_FORCED，代次防旧任务；失焦/点空白收键盘。
- **安卓原生窗口**：最小 IME view DrawnImeView（1x1 透明、
  可聚焦、alpha0、不进无障碍树）懒安装到 decor 首位只接
  输入法连接，绘制/触摸/布局仍原生表面；显隐拆纯 @code
  静态方法（执行显示输入法），.t 包装只做懒安装序，不重踩
  混合段静默占位。DEX 证据：activity 包有 DrawnHostView 无
  DrawnImeView、native 包反之，双包均有 onCreateInputConnection/
  commitText/setComposingText/showSoftInput/ClipboardManager 串。
- 键盘避让：WindowInsets ime 高（具名变量+setter 监听形，
  80ms 稳定值去抖、收起立即恢复）→ root keyboardHeight；
  resize 扣根高、pan 上移保焦点可见（一帧滞后校正）、none
  不动。返回键先收键盘（键盘高>0）再关顶层浮层再平台默认
  退出（默认事件不砍）。modal 浮层外点消费不穿透，焦点
  陷阱 Tab 只在浮层子树内环，打开移焦点到浮层组件。
- root inset/darkMode：声明 insets 与系统边距（status/nav/
  cutout，status 防双扣按宿主位置修正）取大（安卓载体；
  原生内容矩形已含系统边距只用声明值）；darkMode
  follow/light/dark 跟随配置变化（宿主/IME view
  onConfigurationChanged + 原生配置变化）。
- TalkBack：焦点变化播报 role|label|value|state（textbox
  值含文本、密码掩码），停靠序=focusOrder；原生无 TalkBack
  通道具名残差（P2 已登记）。
- 顺手修：flatten handles=None 旧模型生成崩溃（p0 fixture
  实证）；`否则 <裸布尔>` else-if 静默 S-04 教训已避。
- 元数据：注册表 13 项（根+12）、属性 200、事件 40，预览
  标记 textEdit/overlay，预览形态 textbox=输入框，绘制库
  元数据带 root 声明。旧 1.2 synth/1.1 p0 模型生成不回归。

## 3. 样本与包

main/debug 同布局：输入框 64 + 状态钮 52 + 多行框 96 +
对话面板 240 + 毛玻璃卡 72 + 开关 48 + 滑杆 56 + 展开
面板 100（宽 320，间隔 8）。事件：输入框/对话框回车提交
计数写状态钮（提交 n 次：文本）、多行字数、对话框确认/
取消、开关/滑杆/展开同 P2；debug 另有点状态钮循环焦点
（输入框/多行框/对话框焦点播报）。逃生口 sha256
409bcd74… 生成前后不变。构建口径照 P2 路 B（worktree
drawn-p0-20261225 aster、基本库 79 文件、
--placeholder-externals --runtime-dir、debug=--debuggable
--debug-log、正式无 debug 标志；绳包字形 288 含样本
main/debug/逃生口用字）。四包 verify-apk 全过（v1+v2+v3
同证书）、正式双包 strings 10 串 UTF-8+UTF-16LE 全 0、
TD-F-301 占位 0：

| 包 | 字节 | sha256 |
|---|---|---|
| sample-app/build/drawn-p3-sample-activity-17e4be7e.apk | 133,025 | 17e4be7e80fedb5b… |
| sample-app/build/drawn-p3-sample-native-a9d2fe19.apk | 166,851 | a9d2fe19a54e8b54… |
| sample-app/build/drawn-p3-debug-activity-4db9943b.apk | 136,788 | 4db9943ba9373320… |
| sample-app/build/drawn-p3-debug-native-aa23275a.apk | 170,232 | aa23275a5144f45c… |

## 残差（真机未判具名）

- 真机未判：中文候选上屏（双载体）、键盘避让 resize/pan、
  返回键收键盘/关对话框、modal 焦点陷阱 Tab、TalkBack
  停靠序与播报、真手指 IME 手感（单列亲测）。判定须拿锁。
- validate pattern 内核未实现（只 required/minLength/
  maxLength）；caret/选区几何等宽估算（真度量差异）、
  光标无闪烁（常亮）、单行长文本横移保光标但文字区裁剪。
- deleteSurroundingText 按 UTF-16 单位逐个删（代理对可能
  删两码点，InCodePoints 形已分开）；IME setSelection 与
  组词并发未真机证；原生载体无 TalkBack 通道（既有）。
- 对话框内嵌 text-field instance 为烘焙绘制，编辑状态在
  对话面板自身 textEdit（焦点陷阱内单焦点环，确认/取消
  靠点按区域，键盘 Enter=提交）；样本总高约 784dp，键盘
  resize 后下部组件可能被推挤裁切（输入区在顶部）。
- .t 导出器未同步（并行路 D）：内核模板/生成面跟随本路
  内核后五文件逐字节一致须其重跑。
