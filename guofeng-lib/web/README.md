# 国风UI库（Web Canvas 生成库）

- 来源：drawlib 中立模型 `guofeng-lib` v1.0.0
  （schema drawlib/1.3），适配器 `web-canvas/1` 生成，勿手改。
- 组件（13）：guofeng-topbar, guofeng-search, guofeng-button, guofeng-scroll-card, guofeng-switch, guofeng-slider, guofeng-progress, guofeng-radio, guofeng-dialog, guofeng-list-row, guofeng-tabbar, guofeng-badge, guofeng-dropdown
- 依赖：{}
- 示例：`demo/index.html`（需经 http 服务打开，ESM+JSON import）
- 能力矩阵：`capability.json`；完整性报告：`completeness.json`
  （blocking 0 / warning 0）

```js
import lib from "./src/index.js";
lib.mount(document.querySelector("canvas"), "guofeng-topbar",
  { onEvent: e => console.log(e.event, e.value) });
const commands = lib.evaluate("guofeng-topbar",
  { state: "pressed", theme: "dark" });
```
