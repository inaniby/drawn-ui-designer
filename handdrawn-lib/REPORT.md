# 手绘风 UI 库报告（2026-12-29）

效果图 → 真 UI 库，未改 minilib，未真机（父级统一判）。

## 交付

- 中立模型 `handdrawn-lib/`（drawlib/1.3）：12 组件
  （标题栏/搜索框/按钮/卡片/开关/滑杆/进度条/单选复选/对话框/列表/
  底栏/徽标）、277 图层、令牌 light/dark 各 29（五色板+素描纸底）、
  全组件 7 状态长相、行为原语 tap/focus/gesture/textEdit/select/
  valueDrag(path)/scroll/overlay(dialog modal+focusTrap)/layout/
  stateMachine/progressBinding/positionBinding。
- 风格：歪扭线（周界采样+确定性顶点抖动）、双线描边、马克笔半透明
  填充+斜纹叠色、涂鸦星/心/箭头/波浪线/胶带条，均为模型真几何。
- 绳包 `rope/`（--project 单包）：源代码/{内核,字形,组件,初始代码}.t，
  组件.t 296KB、字形 115、组件元数据 13 项（含根容器）。
- Web 库 `web/`：ESM + Canvas 运行时 + demo，能力 required/optional 无缺失。
- 样本 `sample/main.t`：12 组件全上屏+事件联动，双载体 APK：
  activity 178,271 B sha256 9fd4a18c…、native 197,750 B sha256 9a8d8d6f…
  （merge152 树 aster v0.24.0-dev，主机构建，未装机）。
- 对照帧 `frames/effect-vs-render.png`（效果图 vs 真渲染并排）、
  `frames/handdrawn-sheet.png`、单组件帧、深色抽查帧。

## 验证（主机实测）

- validate `[]`、completeness `[]`（blocking 0、warning 0；
  Web 目标能力/原语口径亦 0）。
- 一致性 `verify.py` **358/358 PASS**：155 求值用例（12 组件×7 状态+
  深色+非等比尺寸+动画进度 0/0.5/1+全部变体取值+overlay/scroll/
  textEdit 组词/键盘避让等行为态）参考求值 vs 假适配器独立求值 vs
  Web 生成库（Node）逐命令对照（容差 0.01、颜色精确）；
  10 组行为事件序列三方状态/emitted 一致；Web mount 假 Canvas
  点按开关切换+事件回调过。
- 样本双载体 build-t-apk 均 rc=0，APK 含 manifest/dex/.so/签名。

## 残差（如实）

- 真机未判：双载体渲染/IME 组词/触摸手感待父级排判定轮；
  对照帧为参考命令 PIL 光栅（与内核同口径），非真机帧。
- 字体为系统无衬线（效果图手写体未引入字体资源，字形回退点阵 115 字）。
- 列表行内容为固定四行（scroll 非虚拟化：行子图层非整行单位，
  virtual 显式关；虚拟化需行组件实例化，列后续）。
- 底栏/列表 select 为整组件单选（值由事件带入）；单项再选取消的
  Web 运行时口径差未触发（choice-group 单选项同 minilib 形态）。
- 虚线按钮变体用独立虚线描边层（校验器不接受覆盖表内 dash）。
- 未合 main、未推送。

## 补：dropdown 下拉列表框（2026-12-29，第 13 组件）

- 收起态选中项（默认薄荷汽水）+ 手绘箭头（展开翻转上箭头）；
  overlay(popup，非模态，dismissOnOutside/dismissOnBack) 选项浮层
  四项（纸飞机/薄荷汽水/小熊软糖/星星贴纸，选中行马克笔涂色+对勾），
  select(single, group=handDropdown) 更新 value，closeOnEvents 点选收起；
  7 状态、语义 button/valueFrom、焦点序 bg→option1..4、状态机
  collapsed/expanded+expand 动效。歪扭双线+斜纹涂色同既有组件。
- 口径：.t 无参事件无法带值，选项行独立事件 option1..4，宿主回填
  文字/值（样本已接，联动徽标；同 bottom-nav/choice-group 单选口径）；
  Web 点选收起+发 optionN，选中文字由宿主 onEvent 回填。
- 证据：validate `[]`、completeness `[]`（选项区 296x44 触摸目标），
  verify **388/388 PASS**（168 求值用例+11 事件序列，含展开态与
  展开→点选→收起→焦点遍历），绳包重导出（13 组件、字形 119），
  Web 重生成（demo 含 dropdown），渲染帧 dropdown.png+版面更新，
  样本双载体 activity 193,305 B sha256 0b44890a…、native
  212,675 B sha256 69dc2565…（未装机、未真机）。
