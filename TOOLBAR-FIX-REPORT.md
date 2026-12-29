# 工具条翻页 + 放大镜重叠修复报告（2026-12-28）

## 根因
- ①文字工具不可达：定长 336 条内 ScrollView 真机不滚动（条内滑动拖整条），
  scroll_len=290 只容 6 个 44+4 cell，文字第 7 个恒溢出条外（残差 A 实证）。
- ②左停竖条与放大镜重叠 40×40：障碍矩形按 `drawn_canvas_h` 算，该值只在
  canvas paint 时更新；样式面板开（340dp）使 canvas 变矮后，首帧布局仍用
  stale 高度算障碍，工具条按旧几何停左、底边越出 canvas 盖住放大镜图标，
  且 paint 更新尺寸后无重建，错误布局一直保留。主机探针证：新鲜高度
  411×442 下旧 LayoutToolbar 本可避开（x=52,y=46），重叠纯 stale 所致。

## 修复（最小可靠方案：翻页替代条内滚动）
- 工具条改翻页：把手 + 每页 5 cell + 翻页 cell（语义「工具翻页 x/y」，
  probe `drawn_toolbar_page`），15 工具 3 页每项恰一页；重排常用工具，
  文字进第 1 页（选择/画笔/移动/橡皮/文字）。横条把手改 30×44 防溢出。
- canvas paint 检出尺寸变化（>1dp）后延迟 40ms 重建一次（去重标志），
  面板开闭/放大镜展开收起后障碍按新鲜尺寸重算，工具条自动让开。
- LayoutToolbar 无清位时逐级缩短（每步少一 cell，翻页数自适应，
  下限 144），短 canvas 左停也不回退到重叠位。
- 改动文件：designer_page.cpp/.h、drawn_editor.cpp/.h、drawn_editor_tests.cpp；
  原件备份 drawn-component/backup-toolbarfix/。未合 main、未推送（无 git 仓）。

## 主机证（旧 FAIL / 新 PASS）
- 旧探针（备份旧 core）：visible=6、text_idx=6 reachable=0。
- drawn_editor_tests 646 checks 0 failures（新增翻页覆盖/钳制、短 canvas
  左停避收起/展开放大镜）；designer_ui_tests 219/0。

## 包
- TieHuxer-toolbarfix-debug.apk（md5 7a9c2cc6…，34,599,011 B）
  sha256 `0529650476fb1fc8ee82ca929f69832d85771a2257fe2832588c6ed141741e75`
- 隔离构建 build-android-toolbarfix + SKIP_PAYLOAD，载荷从 c4occ2 原包
  抽取注入重签（libaster sha256 5db71849… 与 c4occ2 逐字节一致，
  aster=59bf96a 未动；309 文件与 c4occ2 同数）。构建期 hpk 需 clang，
  用 /tmp/llvmroot 符号链接根绕过（系统 llvm-18 bin 缺失）。

## 真机判定（12/12 PASS）
- 锁 owner drawn 公平排队（两轮均排 HUI device150 后）；虚拟屏坐标点按
  + 语义 bounds + probe，不开文字输入行、不读剪贴板。
- 第 1 轮 0/12 脚本侧：建工程流程 create 页回落主页、设计器未打开
  （产品未判）；第 2 轮克隆既有 UI 设计工程为判定工程（源工程未动）重判。
- 文字第 1 页条内：tb(350,166,405,502)、文字 cell(355,397,400,441)、
  翻页「工具翻页 1/3」；坐标点按切换成功，语义「当前工具 文字」+
  probe `drawn_tool 文字`。
- 翻页循环 1/3→2/3（填充）→3/3（取色）→1/3（文字），每页目标在条内、
  上页工具消失。
- 左停+样式面板开：tb(52,134,106,470)、canvas 高 530、与放大镜图标/
  把手/下拉/缩放零重叠（bad=[]，旧包同场景重叠 40×40 且底边越出 canvas）。
- 放大镜展开 tb 移至 x=144 零重叠；收起回 x=52 零重叠。
- 拖四边（上/左/下/右）零重叠不回退；拖后文字再点按切换成功。
- 帧拉回 8 张（部分 md5 相同为帧标记陈旧），结论以语义+probe 为准。
- 清理：判定工程 UIJudgeToolbarFix/UIJudgeResidualA 已删，HandDrawTest
  starter-button sha256 前后不变 131044b6…，night=no、adbd tcp -1；
  record-install 登记 + check-installed 三方核对 OK（声称=台账=手机回读
  05296504…），现装主屏即 toolbarfix 包。未合 main、未推送。
