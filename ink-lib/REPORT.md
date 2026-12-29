# 水墨 UI 库报告（2026-12-29）

效果图 -> drawlib/1.3 中立模型 `ink-lib/`，13 组件：
ink-title-bar 标题栏 / ink-search 搜索框 / ink-button 墨团按钮
（tone: ink/cinnabar/quiet）/ ink-card 卡片（嵌套印章实例）/
ink-switch 墨滴开关 / ink-slider 笔锋滑杆 / ink-progress
墨晕进度（tone: ink/cinnabar）/ ink-radio 单选 / ink-dialog
对话框（overlay modal 焦点陷阱+状态机）/ ink-list 列表
（scroll+layout）/ ink-bottom-bar 底栏 / seal-badge 印章徽标
（tone: cinnabar/ink/outline）/ ink-dropdown 下拉框（收起显
选中+笔锋箭头、展开选项浮层、单选组回写 value、closeOnEvents
点选收起、dismissOnOutside 外点收起）。全组件七状态长相、语义角色/
stableId、焦点序、示例与预览声明齐。

令牌：墨分五色焦/浓/重/淡/清 + 宣纸底 + 朱砂，亮暗两套齐；
飞白=dash 断续描边+纸色叠层+飞白枯笔，墨晕=半透明叠墨+
渐变，笔锋收尖=tapered 路径+毛笔 taper。画笔两支
（水墨毛笔/飞白枯笔）进 library.brushes。

验证（主机，未真机，minilib 未动）：
- validate []；completeness []（含 Web 目标能力/原语面，
  零 blocking 零 warning）
- 一致性：假适配器 167 例、Web Node 167 例逐命令对照参考
  求值全过（七状态/暗色/变体/动画/行为状态面）；行为冒烟
  6 项（开关/滑杆/搜索组词提交/对话框/单选/下拉展开点选收起）
  全过，verify 10/10
- 导出：rope/水墨UI库（--embed-kernel 单包，glyphs 177）；
  web/（missingRequired/Optional 均空，completeness 0）
- 样本双载体（aster main 123c03a 载荷树）：activity
  192,417 B sha256 622e5689…、native 216,596 B sha256
  7db1548e…，build+verify-apk 均 PASS

对照：frames/compare.png（效果图|渲染帧）、showcase.png、
各组件 frames/<id>.png。残差（具名）：山峦为几何剪影叠墨，
非效果图的绘画笔触；文字宋体非书法体（模型 textStyles 无
字体族字段，渲染帧用 Noto Serif CJK）；图标为简化形；
对话框样本默认展开（配置 展开=真）待真机判浮层长相；下拉
选项选中墨滴/行底为默认项静态长相（模型无按值条件图层），
指针点选经 option0-3 命中区事件回写值（样本已接），适配器
不按选项派发 select 行为。
