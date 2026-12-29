# 手绘风 UI 库（handdrawn-lib）

效果图（`imagine_media/media-generation-ui-0-…webp`）落成的真 UI 库：
中立模型 drawlib/1.3 为真相，绳包与 Web 库均为适配器生成物。
未改 minilib；真机判定由父级统一排（本目录只出主机证据 + 样本 APK）。

## 组件（13）

| id | 名 | 行为原语 | 变体 |
|---|---|---|---|
| title-bar | 手绘标题栏 | tap/focus/gesture | tone: plain/sky |
| search-box | 手绘搜索框 | textEdit(search)/focus/tap | — |
| hand-button | 手绘按钮 | tap/focus/gesture | tone: primary/warm/mint/sky/outline/dashed/ghost/danger |
| hand-card | 手绘卡片 | tap/layout(stack)/focus，嵌套徽标+按钮实例 | — |
| hand-switch | 手绘开关 | select(toggle)/focus/tap + 状态机 off/on | — |
| hand-slider | 手绘滑杆 | valueDrag(path)/gesture/focus/tap | — |
| hand-progress | 手绘进度条 | tap/focus/gesture | tone: coral/warm/mint |
| choice-group | 手绘单选复选 | select(single)+select(toggle)/focus/tap | — |
| hand-dialog | 手绘对话框 | select/overlay(dialog,modal,focusTrap)/focus/tap + 状态机 | — |
| hand-list | 手绘列表 | scroll/select/gesture/focus/tap | — |
| bottom-nav | 手绘底部导航 | select(single)/focus/tap | — |
| hand-badge | 手绘徽标 | select(toggle)/focus/tap | tone: coral/warm/mint/sky/outline |
| dropdown | 手绘下拉列表框 | overlay(popup,外点/返回关)+select(single)/focus/tap，选项区事件 option1..4 | — |

全组件 7 状态（normal/hover/focused/pressed/selected/expanded/disabled）
均有长相覆盖；语义角色/stableId/focusOrder 齐全；令牌 light/dark 各 29 个。

## 风格口径（模型内真几何）

- 令牌：暖黄 `#FFD66B`、珊瑚 `#FF7A6B`、薄荷 `#8FE3C0`、天蓝 `#8ECDF0`、
  铅笔灰 `#5A5A5A`、素描纸底 `#FBF6E9`（深色为暖灰纸面，色板不变）。
- 歪扭线：稀疏控制点（边距 ~62、逐角半径/中心各异、圆角放大 1.3 倍）
  沿周长低频正弦位移（amp 1.9 长波弯曲，小件按尺寸收）+ Catmull-Rom
  样条采样（种子由图层 id 派生，重生成逐字节稳定）；双线描边 = 主轮廓
  + 内缩 2 并错位 (0.9,0.7) 的粗采样半透明第二轮廓（时合时分）。
- 马克笔涂色：半透明令牌填充（alpha C9 透纸）+ 近水平笔触带（宽 ~9.5、
  两端收尖、逐带 opacity 0.13–0.30、带端溢出轮廓）；纸纹短纹 +
  底边涂鸦线 + 投影 blur 5。锚点 3431（旧 3697）、图层 259（旧 325）。
- 涂鸦：星/心/箭头/对勾/波浪下划线/胶带条均为闭合路径或细带多边形
  （开放路径求值闭合重采样，故线条细带化）。
- 滑杆/进度填充：progressBinding(value) + 种子帧线性生长（linear 动效，
  缓动会扭曲值映射），斜纹层同步种子帧。

## 重生成 / 验证

```bash
python3 handdrawn-lib/build_model.py          # 模型 library.json+components/
python3 tools/drawlib.py validate handdrawn-lib
python3 tools/drawlib.py completeness handdrawn-lib
python3 handdrawn-lib/verify.py               # 一致性 388 项 + 生成 web/
python3 tools/adapter_aster.py handdrawn-lib handdrawn-lib/rope --project
python3 handdrawn-lib/render_frames.py        # 对照帧 frames/
bash handdrawn-lib/sample/build.sh            # 样本双载体 APK
```

## 产物

- `library.json` + `components/*.json`：中立模型（13 组件 / 259 图层 / 3431 锚点）。
- `rope/`：aster-t 绳包（工程模式单包，内核并入源代码；
  源代码/{内核,字形,组件,初始代码}.t + 组件元数据.json，字形 119）。
- `web/`：Web Canvas ESM 库（src/index.js+runtime.js+model.json，
  demo/index.html 十三组件可交互演示）。
- `sample/main.t` + `sample/build/*.apk`：13 组件全上屏样本（事件联动，下拉点选回填选中项），
  activity/native 双载体。
- `compare-look.png`：效果图 / 旧 / 新三联对照（观感修轮）；
- `frames/handdrawn-sheet.png`：真组件渲染版面；
  `frames/effect-vs-render.png`：与效果图并排对照；
  `frames/<组件>.png` 单组件帧，`frames/dark-check.png` 深色抽查。
