# 绘制设计器残差补证 C 组报告（P3 残差，2026-12-28）

范围：textEdit 改参保存 reload、对话框 confirm/cancel 定性
（P3-REPORT §9.2/§9.4 未定性项）。主机先证 + 真机拿锁
class=ime（owner drawn，purpose 残差补证C-P3）多轮排队；
现装宿主 c4occ2 sha256 2bc15323…f719 全程不换包，样本
gd-new 双载体装后卸载，判定工程 UIJudgeP3C 用后删除，
用户工程/HandDrawTest 未动。脚本 judge-bundle-p3/
vd-residual-c-{sample,host,wrap}.py + run-residual-c.sh；
日志/帧 judge-frames/residual-c/。

## 1. 主机先证
- 一致性 tests/run_checks.py **308/308**（含 validate13/
  completeness13 textEdit、overlay13 modal Tab 陷阱、
  evaluate13 placeholder+caret、legacy13 input→textEdit）。
- 编辑器单测源 drawn_editor_tests.cpp P3 段：AddBehavior
  textEdit、SetBehaviorParam placeholder/inputType/validate、
  坏值拒绝、Save 后未知字段保留（源码核对，未重编 C++ 套件）。

## 2. 对话框 confirm/cancel 定性（样本双载体各两轮）
判定包 gd-new-activity-9054ae8d / gd-new-native-98b4b90d，
虚拟屏，坐标点按+probe（蓝按钮质心探针），帧 md5 入日志。
每载体 confirm/cancel 各两轮共 8 项 **全 PASS**：
- 安卓窗口：blue_open≈8750→blue_after=0（四轮），质心
  (276,472)，panel_px≈18.5k，status_px≈1.0–5.0k。
- 安卓原生窗口：blue_open≈6.5–6.7k→0/0/0/1856，质心
  (281,456)，panel_px≈54.6–66.9k，status_px≈1.1–2.8k。
- no_crash 双载体 PASS；启动无键盘原生 PASS（安卓启动帧
  为陈旧壁纸帧，calibrate/launch 两项脚本侧 FAIL，不作
  产品定论；对话框项帧均为样本帧+fg 核对）。

定性（区分帧污染/脚本侧/产品侧）：
- §9.2 轮5 confirm/cancel FAIL 定性为**脚本侧**：①固定
  点按 y=501 在安卓窗口键盘 resize 后偏离按钮中心
  y≈472（原生 y≈498），点空；②blue<200 门槛过严（关闭
  后残留蓝 648），超时后补点把已关对话框重新打开。
  本轮改质心点按+blue 降至 <40% 门槛+已关不补点后
  8/8 干净 PASS，非产品未关、非帧污染。
- 附带实证：对话框打开自动聚焦输入框弹键盘；confirm/
  cancel 首点多被焦点/键盘吞（taps=2，首点 blue 不变、
  次点关闭），原生一轮首点即关。真手指手感仍亲测项。

## 3. textEdit 改参保存 reload（宿主现装 c4occ2）
新 UI（收纳重构）路径：UI设计工程示例模板十二组件 →
设计组件 → 组件下拉切 text-field → 更多面板「行为」→
行为组合 · text-field → ○ textEdit · 文本编辑 → 参数
placeholder:string → 字段 P3PH → 改参 → 保存模型 →
返回编辑器 → 重开设计器 → 再切 text-field 核对。
**7/7 PASS**：host_launch_home、example_twelve_components、
design_surface_open、component_selected_text_field、
behavior_textedit_param_saved（模型文件 placeholder
请输入内容→P3PH）、behavior_textedit_reload（重开后
P3PH+当前组件 text-field）、behavior_panel_after_reload。
帧 md5：typed 0cab64e556dc、saved 2dc27b693e2e、
reload 23a1ab891cbf。
§9.4「param cycler stuck」定性为**脚本侧**：旧脚本认
设计组件·标题/组件轮巡/保存按钮，收纳 UI 已改为组件
下拉/更多面板行为/保存模型；且 adb 文本输入无键盘时
脚本按返回键会退出设计器。产品改参保存 reload 本身成立。

## 4. 清理核实
样本 pm path 空（已卸载）、UIJudgeP3C 删除、Projects 恢复
判定前列表（含 HandDrawTest/UIJudgeResidualA 等，未动）、
宿主回读 sha256=2bc15323…f719 与台账 check-installed
三方 OK（台账现条目 TieHuxer fix1228 恢复同 sha）、
night=no、adbd tcp=-1、主屏用户自用未抢占。判定中两次
VM 替换杀掉排队进程（锁自动释放、手机未动），重排后完成。

## 5. 残差
亲测项：真手指对话框 confirm/cancel 手感、拼音组词手感
（§9.5 不变）。崩溃指令级根因未定论（本轮 no_crash）。
未合 main、未推送、未改载荷。
