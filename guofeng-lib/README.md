# 国风UI库（guofeng-lib）

按效果图（国风 UI 组件库规范展示板）做的真 UI 库：中立模型
drawlib/1.3 为真相，绳包与 Web 库为适配器生成物。未改 minilib/
与既有 tools/。

## 组件（13）

| id | 名 | 母题 | 行为原语 |
|---|---|---|---|
| guofeng-topbar | 国风标题栏 | 祥云+印章+铃铛红点 | tap/focus |
| guofeng-search | 国风搜索框 | 描金胶囊搜索钮 | textEdit(search)/focus/tap |
| guofeng-button | 云纹按钮 | 朱砂渐变+云纹，tone=primary/teal/quiet | tap/focus/gesture |
| guofeng-scroll-card | 卷轴卡片 | 卷轴轴杆+山水+松+竖排签+嵌套徽标 | tap/focus |
| guofeng-switch | 祥云开关 | 朱砂轨道+云纹行 | select(toggle)/focus/tap |
| guofeng-slider | 玉佩滑杆 | 玉环+流苏沿路径 scrub | valueDrag(path)/gesture/focus/tap |
| guofeng-progress | 竹节进度 | 8 竹节分段点亮，tone=bamboo/cinnabar/gold | tap/focus（progressBinding） |
| guofeng-radio | 梅花单选 | 五瓣梅花，选中朱砂实瓣 | select(single)/focus/tap |
| guofeng-dialog | 窗棂对话框 | 窗棂四角+印章，modal 焦点陷阱 | select/overlay(dialog)/focus/tap |
| guofeng-list-row | 国风列表行 | 山水头像+「新」徽 | select(single)/gesture/focus/tap |
| guofeng-tabbar | 山水底栏 | 山峦剪影+朱砂创作圆钮+消息角标 | select(single)/focus/tap |
| guofeng-badge | 国风徽标 | 梅花+胶囊，tone=plain/accent | tap/select(toggle)/focus |
| guofeng-dropdown | 国风下拉列表框 | 收起显选中+云纹箭头，窗棂浮层四选项（西湖/乌镇/苏州园林/黄山云海） | select(toggle+single)/overlay(popup)/focus/tap |

全组件 7 状态（normal/hover/focused/pressed/selected/expanded/
disabled）均有长相覆盖；令牌 47 个亮暗齐全（宣纸 #F7F2E7、
墨 #2B2B2B、朱砂 #C73E2E、黛青 #2F4F4F、描金 #C9A86A 为锚，
暗色为黛青墨底）；图标 9 个；图层共 240。

## 产物

- 中立模型：`library.json` + `components/*.json`
  （`gen_model.py` 为可复现作者工具，改母题后重跑生成模型）
- 绳包：`rope/国风UI库/`（adapter_aster --embed-kernel 单包自含，
  内核/字形/组件/初始代码 + 组件元数据.json，字形 115）
- Web 库：`web/`（adapter_web 生成，demo/index.html 需 http 打开）
- 样本 app：`sample-app/main.t`（13 组件全上屏接线，下拉点选回写值+标题）+
  `sample-app/build/guofeng-sample-{activity,native}.apk`
- 渲染帧：`frames/guofeng-sheet.png`（展示板+暗色行）、
  `frames/compare-mockup-vs-render.png`（左效果图右渲染帧）、
  `frames/guofeng-*.png`（单组件帧）

## 验证（主机侧，未真机）

```sh
python3 ../tools/drawlib.py validate .        # []
python3 ../tools/drawlib.py completeness .    # [] 零 blocking/warning
python3 check_guofeng.py   # 参考/假适配器求值 294 例 + 行为事件 21 例 + 下拉实证 4 项，39/39
python3 check_web.py       # Node Web 运行时求值对照 125 例
python3 build_sample.py    # 双载体 build-t-apk + verify-apk
python3 render_frames.py   # 重出渲染帧/对照图
```

样本包：activity 141,330 B sha256 2aac46270f245204…；
native 162,348 B sha256 5ea5f60d114424c3…；verify-apk 均 OK
（签名+哈希）。真机判定待父级统一排（判定锁）。

## 残差（具名）

- 效果图水墨山水/书法字为矢量母题近似（山峦剪影+松+云纹带），
  非位图复刻；标题字形靠运行时系统字体，样本帧用 Noto Serif CJK。
- 玉佩流苏为同包围盒中心三角穗（positionBinding 按图层中心定位，
  多层相对偏移不可表达）；滑杆填充为种子形变，右端略收细。
- 竹节进度只读展示（值由属性/progressBinding 驱动），不可拖；
  底栏五 tab 为单组件内固定五项，选中态固定首页长相，
  切 tab 只发选择变化事件不换选中长相。
- 对话框默认展开上屏（expanded=true），点标题行收起。
- 下拉选项为固定四项（模型无动态选项集原语）；绳包点选经
  option* 点击区事件回写值、closeOnEvents 收起（样本已接线），
  Web mount 点选只发 option* 事件并收起、值由宿主回写；
  展开区占布局高 258（同对话框口径），收起时点占位区亦展开，
  外点指组件框外（dismissOnOutside）。
