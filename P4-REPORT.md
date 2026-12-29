# P4 第二真实适配器报告（Web Canvas/JS）

日期：2026-12-29。DC-12 落地：首个非 aster 真实目标适配器。

## 选型

**Web Canvas/JS**，理由：真跑验证可复现——Node 直接跑生成库的一致性
套件（evaluate/行为纯函数与参考求值逐命令对照），浏览器打开 demo
即真渲染/真交互；IME 组词、剪贴板、无障碍走平台原生面（hidden
textarea composition 事件、aria 属性）。Kotlin/Android View 需
Gradle/真机判定链，验证成本高且与 aster-t 同在安卓面，区分度低。

## 交付物

- `tools/adapter_web.py`（203 行）：只读中立模型目录包，校验 +
  能力协商（required 缺失具名阻断）+ 完整性（blocking 阻断）后
  生成 ESM 包。
- `tools/web/runtime.js`（1300 行）：L2 运行时。evaluate 全命令面
  （路径 64 点重采样、渐变线/径向、阴影、毛玻璃 backdrop、混合、
  画笔盖印确定性 LCG、嵌套实例、图标、变体/状态覆盖、种子动画、
  layout/scroll 虚拟化/overlay、positionBinding/progressBinding、
  textEdit 光标/选区/组词下划线、rootInsets/键盘避让）；行为纯
  函数（tap/press/select/valueDrag 沿路径 scrub/scroll/overlay/
  focus/gesture/stateMachine/textEdit 全事件）；Canvas2D 渲染
  （渐变/虚线描边/毛玻璃离屏模糊/混合/文字溢出省略·换行）；
  mount（指针/滚轮/键盘 Tab·方向键·Esc、长按、IME、aria、
  prefers-color-scheme/reduced-motion、动画时钟、inspect 语义桥）。
- `web-adapter/minilib-web/`（122,958 B）：minilib 十二组件生成库
  v0.4.0，含 `package.json`（版本/依赖锁定/组件与示例清单）、
  `capability.json`、`completeness.json`、`demo/index.html`
  （十二组件可交互演示）、README。
- `tests/run_web_checks.py`：一致性套件。
- `tools/render_web_frames.py` + `judge-frames/p4-web/`：对照帧。

## 验证（主机实测）

- 一致性 **155/155 PASS**：12 组件 × 7 状态 + 深色 + 非等比尺寸 +
  动画进度 0/0.5/1 + 变体 + overlay/scroll/value/textEdit 组词选区/
  键盘避让等行为态，Web evaluate 与参考求值逐命令对照（坐标容差
  0.01、颜色精确，含 alpha 半偶舍入口径）；8 组行为事件序列状态与
  emitted 与参考实现一致；假 Canvas mount 点按切换开关 + 事件回调。
- 能力矩阵：required/optional **无缺失**（37 能力全支持声明，
  含 imeComposition/textEdit/clipboard/backdropBlur/brushStamp）。
- 完整性：blocking 0；warning 1 具名——cloud-button 逃生口
  `count-logic` 未迁移到 Web 目标（手写逻辑须在目标侧重写，
  不静默兜底）。
- 对照帧：参考命令（aster-t 内核同口径）与 Web 命令同光栅器并排
  渲染 12 组件，像素差 **0**（`contact-web-vs-ref.png`，diff.json）。
  注：这是命令级对照；aster-t 真机帧与 Web 浏览器帧的跨渲染器
  像素对照未做（字体/AA 口径不同，具名残差）。
- demo 服务探活：http 200，12 组件 canvas 齐全。
- 既有主机套件 `tests/run_checks.py` **308/308**，无回退。
- 中立性：模型与运行时无 aster/.t/绳包概念（run_checks 中立项过）。

## 残差（如实）

- 浏览器真渲染/真手指 IME 未亲测：mount 以假 Canvas 探针 + Node
  纯函数为据，demo 需用户浏览器打开亲测（点按/拖动/滚动/输入法）。
- hitTest 对 instance/icon 跟随层以 rect 近似（minilib 点击区均为
  path/rect，未触发）；path 层跟随形状精确。
- 逃生口 `count-logic` 未迁移（warning 具名，见上）。
- drawImage 需调用方传 images 映射，未传画占位框（minilib 无图片层）。
- 未合 main、未推送。
