# 水墨UI库（ink-lib）

据水墨 UI 组件库效果图落成的 drawlib/1.3 中立模型真 UI 库：
13 组件（标题栏/搜索框/墨团按钮/卡片/墨滴开关/笔锋滑杆/
墨晕进度/单选/对话框/列表/底栏/印章徽标/下拉框），墨分五色
（焦 #1A1A1A / 浓 #33332F / 重 #59594F / 淡 #8A8A8A /
清 #C9C4B8）+ 宣纸底 #F5F1E8 + 朱砂 #C73E2C 点缀，
含暗色（夜宣纸）令牌全集。

风格落点：飞白 = dash 断续描边 + 纸色半透明叠层 + 飞白枯笔
画笔盖印；墨晕 = 多层半透明叠墨（washLight/Mid/Deep）+
线性/径向渐变；笔锋收尖 = 两端尖 tapered 路径 + 水墨毛笔
taperStart/taperEnd。行为原语：tap/select/valueDrag(path)/
textEdit(search)/overlay(dialog 焦点陷阱)/scroll/layout/
focus/gesture/stateMachine/progressBinding/positionBinding。
下拉框（ink-dropdown）：收起显选中值+飞白笔锋箭头（展开翻朱砂
上箭头），展开选项浮层（山水/花鸟/人物/书法，单选组回写 value、
选项命中区 closeOnEvents 点选收起、dismissOnOutside 外点收起）。

## 文件

- `library.json` + `components/*.json`：中立模型（真相）
- `gen_model.py`：模型生成器（改风格改这里再重跑）
- `rope/水墨UI库/`：adapter_aster 导出绳包（内核内嵌单包，
  `--embed-kernel`，字形含模型全部中文字符）
- `web/`：adapter_web 导出 Web Canvas 库（demo/index.html）
- `sample-app/main.t` + `build_sample.py`：样本双载体构建
- `verify.py`：validate/completeness + 假适配器/Web 一致性
- `render_frames.py` + `frames/`：渲染帧、showcase、compare
  （效果图 | 渲染帧并排）

## 复跑

```sh
python3 gen_model.py
python3 ../tools/drawlib.py validate .
python3 ../tools/drawlib.py completeness .
python3 ../tools/adapter_aster.py . rope/水墨UI库 --embed-kernel --glyphs <模型中文字符>
python3 ../tools/adapter_web.py . web
python3 verify.py && python3 build_sample.py && python3 render_frames.py
```
