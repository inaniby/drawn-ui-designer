# UI库绘制设计器（TieHuxer 插件，脚本档）

新增「UI设计工程」项目类型（`tiehuxer.ui-design`，library 类），
专用于从空白绘制自绘 UI 组件/布局：画成什么样、实际渲染就是
什么样，动画在编辑器里定义（如组件从一个点变成其他形状）。
中立模型（drawlib/1.1，`模型/library.json` + `模型/components/*.json`）
是唯一真相，导出的绳包是生成物；核心模型/格式与具体编译器无关，
aster-t 只是首个参考适配器。

## 形态

- 脚本档（engine=script，minSupport=3）：声明面全在
  `META-INF/program.json`——项目类型/两档模板（空白组件库、
  示例组件库，`resources/templates/` 下，创建时 `{{key}}` 替换）/
  创建字段/运行配置/设置/菜单/打开方式。脚本入口 `main.t`
  只做子集内可实现面：读模型做基本检查并诊断上报、如实说明
  导出/预览状态，不假装生成绳包。
- 设计器面：清单 `designer_surface: {kind: drawlib, title: 设计组件,
  model_dir: 模型}` 声明，由宿主新扩展点渲染（不在插件内画界面）。
- 导出：脚本档无文件枚举/无数组，不能生成绳包；导出走参考
  适配器（主机 `tools/adapter_aster.py`）或待移植的 .t 原生档
  工具链（具名缺口，见 PLUGIN-PACKAGE.md）。

## 运行配置

设计组件（designer）/ 完整性校验（custom）/ 导出绳包（custom，
如实报告工具链状态）/ 预览运行（custom，说明预览在设计器面内）。
菜单另有三项可精确分发（custom 运行配置当前宿主分发不带配置
标识，脚本合并报告并具名）。

打包：`python3 <plugin-sdk>/tools/pack-plugin.py .` 出 `.rmx`，
插件页导入 → inspect → 批准 → 启用。
