# 水墨UI库（Web Canvas 生成库）

- 来源：drawlib 中立模型 `ink-lib` v1.0.0
  （schema drawlib/1.3），适配器 `web-canvas/1` 生成，勿手改。
- 组件（13）：ink-title-bar, ink-search, ink-button, ink-card, ink-switch, ink-slider, ink-progress, ink-radio, ink-dialog, ink-list, ink-bottom-bar, seal-badge, ink-dropdown
- 依赖：{}
- 示例：`demo/index.html`（需经 http 服务打开，ESM+JSON import）
- 能力矩阵：`capability.json`；完整性报告：`completeness.json`
  （blocking 0 / warning 0）

```js
import lib from "./src/index.js";
lib.mount(document.querySelector("canvas"), "ink-title-bar",
  { onEvent: e => console.log(e.event, e.value) });
const commands = lib.evaluate("ink-title-bar",
  { state: "pressed", theme: "dark" });
```
