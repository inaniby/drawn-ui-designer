# UI 库绘制设计器 P3 报告（主机轮，2026-12-26）

用户 2026-12-26 11:22 批准开 P3 文本编辑与输入法。范围 DESIGN
§11 P3；契约冻结 `P3-CONTRACT.md`，分路报告 p3-a..p3-e.md。
未合 main、未推送、未改载荷、真机未判（备包等批准拿锁，IME
判定串行，亲测项单列）。

## 1. 模型 drawlib/1.3（路A，p3-a.md）
接受 1/1.1/1.2/1.3，迁移链显式 steps 幂等、未知字段保留、
迁移前后求值一致；legacy input→textEdit 不再 unwired。
能力加 textEdit/clipboard/rootInsets/keyboardAvoidance，
imeComposition 转真实现（假适配器能力矩阵无缺失）；role 加
textbox；root insets/keyboardAvoidance(resize|pan|none)/
darkMode(follow|light|dark)；dialog modal 焦点陷阱、drawer
dismissOnBack 缺省 true。textEdit 参数：multiline/placeholder/
maxLength/inputType(text|number|password|email|phone|search)/
action(done|next|search|send|none)/readOnly/textLayer/
initialText/validate{required,minLength,pattern}/submitEvent。
文本状态面双实现同口径：码点索引、光标/选区/组词（backspace
先改组词、commit 进 undo 栈上限 64）/剪贴板（copy/cut 经
emitted 回传）/撤销重做/校验（pattern fullmatch）/maxLength
截断具名/readOnly 拒改具名/单行 enter=submit、多行换行。
evaluate：placeholder、password 掩码、caret/selection/
compositionUnderline 命令（度量桩 ASCII 0.6em/非 ASCII 1.0em
具名）、rootInsets/rootResize/rootPan。完整性新 code 全具名。
一致性套件 **245/245**（旧 196 不回归，新增 49）。

## 2. 验收组件与双载体 IME（路B，p3-b.md）
minilib 1.3 v0.4.0 十二组件：旧 9 + text-field 输入框（单行、
required、done）、text-area 多行文本区（maxLength 200、
minLength 4）、dialog-panel 对话面板（modal+focusTrap+
dismissOnBack、内嵌 text-field instance、确认/取消区域事件；
中文名避基本库「对话框」重名）。validate/completeness 均 []。
内核文本状态机纯 .t 双载体同口径（密码掩码含语义值）。
- 安卓窗口：自有 DrawnHostView 作 content view，真
  BaseInputConnection（commit/composing/finish/
  deleteSurrounding[InCodePoints]/setSelection/EditorAction/
  ContextMenu，Editable 镜像），EditorInfo 按 inputType/action，
  焦点同步 restartInput+SHOW_IMPLICIT+350ms SHOW_FORCED（代次
  防旧任务），失焦/点空白收键盘，系统剪贴板。
- 安卓原生窗口：DrawnImeView 最小 1×1 透明可聚焦 view 懒装
  decor 首位只接输入法，显隐拆纯 @code 静态段防静默占位
  （对照 HUI HUIImeView 已趟做法）；绘制/触摸/布局仍原生表面。
  DEX 证据双包 IME 串齐、view 类互斥。
- 键盘避让：ime inset 80ms 去抖→root，resize 扣高/pan 上移
  保焦点；返回键先收键盘再关浮层再默认退出（不砍默认事件）；
  modal 外点不穿透、Tab 陷阱环；root inset 声明与系统取大
  （status 防双扣）、darkMode 三档。
样本四包 verify 4/4、正式零注入、逃生口哈希不变：正式安卓
17e4be7e 133,025 B / 原生 a9d2fe19 166,851 B；debug 安卓
4db9943b 136,788 B / 原生 aa23275a 170,232 B。

## 3. 编辑器组合 UI（路C，p3-c.md）
原语表 13 条加 textEdit（参数 schema 10 项，legacy input 转
接线、未接线具名消除）；行为面板添加/改参/保存未知字段保留；
预览 placeholder/掩码/选区/光标/组词下划线/root insets/键盘
pan 实际渲染，面板 cycle-text 循环；root 设置面 6 项声明驱动，
宿主不硬编码。单测 drawn **359/0**（基线 295+64，带 minilib
392/0）、designer 133/0、designer_ui 190/0。

## 4. 导出器同步与插件（路D，p3-d.md）
.t 导出器核心 11 文件 13,229 行同步 1.3（内核模板 5,221 行
重生成）；等价 harness 四模型（minilib 1.3 十二组件/example
1.1/blank 旧 1.1/synth 含 textEdit）五文件与 Python 逐字节
IDENTICAL，字形具名差异不变；一致性 245/245 复跑。插件
example 模板升 1.3 十二组件、导出前检查通用 1.x 识别；
重打包 tiehuxer.ui-designer.rmx 152,111 B sha b2286a11…，
plugin.so 546,160 B 三符号零 DT_NEEDED，qemu 探针 11/11。

## 5. 宿主双包（路E，p3-e.md）
P3 编辑器 5 文件三方合并进 TieHuxer 工作树（备份 backup-p3-e/，
差异全为 P3 增量、主色 #1763EB 一致、无冲突，载荷 dddf945
未改）。checks plugin 412/0、drawn 359/0、designer 133/0、
designer_ui 190/0。debug TieHuxer-p3drawn1226-debug-0e5836e8.apk
33,493,926 B；noribbon 7951227d 30,086,054 B。签名 v2/v3
true、v1 false 如实。

## 6. 待批准真机判定（拿锁虚拟屏，IME 串行）
样本双载体：中文拼音组词候选上屏、组词下划线/光标/选区、
键盘避让 resize/pan、返回键收键盘/关对话框、modal Tab 陷阱、
剪贴板/撤销、多行换行与 maxLength、TalkBack 停靠序播报；
宿主行为面板 textEdit 改参保存、手机导出 1.3 对照主机产物；
清理恢复。亲测项单列：真手指拼音组词手感。虚拟屏键盘问题
具名（键盘可能不出虚拟屏，判定口径先探针）。

## 7. 残差
真机全未判；validate pattern 内核未实现（模型面已实现，
minilib 未用）；caret/选区等宽估算非真度量、光标常亮无闪烁、
无自动换行；deleteSurroundingText UTF-16 单位代理对残差；
原生无 TalkBack 通道；对话框 instance 烘焙绘制、编辑在面板
自身；编辑器 caret 口径（有 state 即发）与 drawlib（focused
才发）待对齐；inputType 不过滤字符；darkMode 不改求值主题；
字形方框占位不变。未合 main、未推送、未改载荷。

## 8. 真机判定（2026-12-26 12:20–13:36 CST，拿锁虚拟屏）

六轮（样本单轮×4、整轮×2），锁 class=ime 整轮包锁，虚拟屏
1080×2400@420dpi，百度拼音 IME。帧 judge-frames/p3-device/
（日志三份；帧图因误触剪贴板面板含用户剪贴板内容已全删，
不留存、不记录内容）。脚本 judge-bundle-p3/。

### 8.1 探针口径
键盘出虚拟屏实证：点姓名框 mInputShown=true、mImeWindowVis=3、
served view 本包（安卓 DrawnHostView / 原生 DrawnImeView）、
display 为虚拟屏 id，帧见百度 26 键。硬件 keyevent 组词证伪
（IME 未 served 时 ascii 直插、无候选）；组词改点虚拟屏键盘键
真 IME 路径。轮2/轮6 用户在用主屏（QQ/Telegram），IME 单例被
抢、uiautomator dump 回主屏树，相关 FAIL 具名污染不作产品定论。

### 8.2 产品 bug 两修（旧包 FAIL / 新包 PASS 对照）
1. 安卓启动自动弹键盘：DrawnHostView 可编辑+requestFocus、
   softInputMode 未设 STATE_HIDDEN。修：内核模板两处
   SOFT_INPUT_STATE_HIDDEN|ADJUST_RESIZE。新包 launch
   mInputShown=false 双载体 PASS（旧包轮1 帧键盘已弹）。
2. resize 居中溢出把姓名框推出屏外（旧包轮1 帧姓名 y<0）：
   justify center/end 溢出钳制主起≥0，四处同步
   （adapter_aster KERNEL、drawlib layout_rects、
   adapter_fake、编辑器预览源码；宿主 APK 未重建，预览钳制
   未进宿主包具名）。新包安卓 avoidance PASS：shift=-38dp、
   姓名顶 27dp 焦点可见。
同步：内核模板重生成、一致性 245/245、等价 harness 四模型
五文件 IDENTICAL、插件重打包 152,484B sha 08a0ab8e…、样本
debug 安卓 08e7a3dd / 原生 dc3629ce。字形集 286（原 288，
差 2 未追）。

### 8.3 逐项（最佳轮次合并，脚本侧/污染侧具名）
安卓窗口 9/21 PASS：vd/启动无键盘/校准/非空/IME 探针/
避让 resize/多行换行/对话框确认/默认退出。原生 9/21：
vd/启动/校准/非空/IME 探针/多行换行/Tab 陷阱/返回关对话/
默认退出。未证或 FAIL：中文组词上屏（键盘键路径候选栏变化
实证，但上屏文字多次被剪贴板面板误触/英文模式残留污染，
墨迹宽口径不可信，未证）、退格先改组词（候选变化有、姓名
墨迹判据未过）、提交计数（安卓轮4 PASS、原生未过）、剪贴板
粘贴（安卓轮3 工具栏路径 paste 变化有、撤销 ctrl+Z 被 IME
吞未证）、maxLength（帧见状态「多行200字」封顶，像素判据
未过）、返回先收键盘（mInputShown=false 实证、shift 恢复
判据未过）、modal 外点/取消/返回关框安卓未完整证、TalkBack
停靠序 FAIL（无虚拟语义树、仅播报；原生无通道具名）。
pan 样本未配置未判。宿主：导入批准页 PASS（轮1，插件
0.2.0 原生档 20 文件）、bundle 在场 PASS；十二组件/设计面
预览/textEdit 改参保存 reload/手机导出五文件对照/引用调色板/
停用拒绝均未证（轮1 批准后 SSH 断线、轮6 主屏占用 dump
回主屏树中止）。

### 8.4 清理恢复核实
样本已卸载（pm path 无）、UIJudgeP3/Ref 不存在、插件目录与
Download rmx 删净、Projects 恢复原五项、宿主恢复判定前
sha d7a2b37c…一致、night=no 原值、adbd tcp=-1、锁 free。
主屏轮6 为用户自用 Telegram，未抢占判定（虚拟屏作业）。

### 8.5 残差
组词上屏/撤销/宿主十二组件与导出对照未证（见 8.3）；亲测
真手指 IME 手感单列未判；TalkBack 无虚拟语义树；编辑器
预览溢出钳制未进宿主包；§7 残差不变。未合 main、未推送、
未改载荷。

## 9. 字形/对话框/遮罩修复轮（2026-12-26 13:42–17:04 CST）

### 9.1 原生字形
安卓原生窗口内核移植 HUI 纯 .t 系统字体光栅（运行时只读
/system/fonts 字体文件、不经 Java、不链字体库；.t 内解析
TrueType sfnt/TTC、cmap 4/12、glyf 轮廓、hmtx 步进，扫描线
非零环绕填充+4 子行覆盖率，位图按码点/字号/粗体缓存）。
候选 HYZhengYuan→NotoSansCJK(glyf)→Roboto→DroidSansFallback。
32×32 子集点阵保留回退，系统字体缺字回退点阵、再缺才方框。
安卓窗口 Java/Canvas 未动。具名差异：字形.t 仅点阵骨架
（手机无 PIL），系统字体光栅在内核.t 双端一致；绳包.json
仅字形条目 bytes/sha。判定：旧原生集外字 interior ink 全 0
FAIL，新原生「测试用例才认识麒麟」集外字 ink=[106,69,122,
63,153,142] PASS（轮5；轮3 [131,145,193,110,219,204]）。
旧安卓 Paint 本可显任意字，陈帧误 FAIL 属脚本侧。

### 9.2 对话框（用户视频：输入消失/确认取消无反应/崩溃）
根因一：follow 命中形状覆写为仅 header 多边形，内容区点按
落根容器，确认/取消事件永不触发、点名称框扰动焦点致输入
消失。根因二：处理触摸抬起段形状门挡掉 rect 区抬起。
修复（内核基类，Python/.t 导出器同步）：bounds 内浮层/rect
命中回本组件、编辑区命中才聚焦、rect 事件优先、浮层内容
区不切换展开、modal 顶层直派、形状门放行浮层内容区。
崩溃 logcat：SIGABRT 主线程、libgreeting 栈帧，与命中根因
同路径（反复点确认/取消落根容器）；指令级根因未单独定论。
判定：旧双载体 ime/retained/confirm FAIL 复现；新双载体
ime_commit/retained PASS（轮5 双载体，ink 增量真「那」）；
confirm/reopen_cancel 轮3 新安卓 confirm PASS(blue=0)、
轮5 两项 FAIL（blue 残留/帧污染，脚本判据与位移未分离，
未定性为产品未关——帧含外部污染已删，不作证据）；
no_crash 全轮 PASS。

### 9.3 遮罩形状（用户截图：直角灰盒溢出）
根因：scrim 按 bounds 矩形填充。修复：按包围盒面积≥15%
设计面积的路径 op 并集逐个填充多边形（对话框 header/
panel/field 三 op），双载体一致、导出器同步等价；阴影本
为本体多边形偏移无溢出未改。判定：旧原生角部亮度
[126,109,251,248] FAIL，新原生 [232,242,248,248] PASS
（轮3）；轮5 新原生 FAIL 为 shift 估偏采样点落 header 内，
脚本侧。

### 9.4 计数与宿主面
一致性 245/245；导出器等价四模型×五文件 IDENTICAL（字形/
绳包具名差异），导出器核心 14,544 行；编辑器单测 392→
420 checks 0 failures（含手绘 28）；插件 162,060 B sha
89403058…，探针 11 PASS；样本四包 verify 过、正式包零注入。
宿主轮3：十二组件/设计面预览实际(blue=45760)/行为面板/
导出七文件/引用调色板十二组件/停用 均 PASS；
textEdit 改参保存 reload FAIL 未证（param cycler stuck，
脚本或产品未定论）；手机导出五文件对照轮7（手绘模型）
五文件 SAME、字形/绳包具名 DIFF，补齐对照证据。

### 9.5 清理与残差
样本/亲测包 act/nat 已卸载（pm path 无）、判定工程/插件/
Download rmx 删净、Projects 恢复原六项（含用户「测试」）、
宿主恢复判定前 sha f9e5b26f…一致（TieHuxer 线应装版，未退
旧）、night=no、adbd tcp=-1、主屏用户自用未抢占、锁 free。
含剪贴板/外部污染帧已删不存。残差：confirm/cancel 干净
PASS 未齐、textEdit 改参未证、崩溃指令级根因未定论、
亲测真手指手感单列未判；§7 残差不变。未合 main、未推送、
未改 TieHuxer 载荷、宿主改动仅手绘工具面（见
HANDDRAW-REPORT.md）。
