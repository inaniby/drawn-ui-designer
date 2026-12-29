# 空白迷你库（Web Canvas 生成库）

- 来源：drawlib 中立模型 `minilib` v0.4.0
  （schema drawlib/1.3），适配器 `web-canvas/1` 生成，勿手改。
- 组件（12）：cloud-button, badge, card, list-row, toggle-switch, value-slider, expand-panel, glass-card, scroll-list, text-field, text-area, dialog-panel
- 依赖：{}
- 示例：`demo/index.html`（需经 http 服务打开，ESM+JSON import）
- 能力矩阵：`capability.json`；完整性报告：`completeness.json`
  （blocking 0 / warning 1）

```js
import lib from "./src/index.js";
lib.mount(document.querySelector("canvas"), "cloud-button",
  { onEvent: e => console.log(e.event, e.value) });
const commands = lib.evaluate("cloud-button",
  { state: "pressed", theme: "dark" });
```
