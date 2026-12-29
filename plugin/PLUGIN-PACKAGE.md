# UI设计工程插件包 + 创建到导出全链主机验证（任务 B 报告素材）

2026-12-25。插件工程 `plugin/tiehuxer.ui-designer/`，包
`plugin/tiehuxer.ui-designer.rmx`（14,148 B，11 文件，
sha256=2237e95ea744f67e44dbf72eb8063f67561f011de8ee3e49adaf71699144ecc9）。
未改 TieHuxer 树（只读核校验规则），未装机。

## 形态定档依据

- **脚本档够声明面**：项目类型/模板文件拷贝/创建字段/运行配置/
  设置/菜单/打开方式全是清单数据声明（project.manager 等扩展点
  脚本档均允许），宿主从声明渲染，不需执行插件代码。脚本入口
  `main.t` 只做子集内可实现面：读 `模型/library.json` 基本检查
  （schema/components/tokens/light/dark/root 抽查）+ 诊断上报 +
  导出/预览状态如实说明。子集无数组/无文件枚举/32KiB 字节码/
  工作区读取 16KiB 截断，决定了它做不了组件级全量校验与绳包
  生成——不假装。
- **设计器面靠宿主扩展点**：清单 project.manager 扩展带已定
  schema `designer_surface: {kind: drawlib, title: 设计组件,
  model_dir: 模型}`，绘制面由宿主新扩展点渲染（另一路在做），
  插件不画界面。当前宿主 `plugin_manifest.cpp` 尚未认识该字段：
  解析为未知字段警告（已忽略并记录、不拒绝），清单其余部分
  0 错误；且指纹（ContractFingerprint）暂不覆盖 designer_surface
  ——宿主扩展点落地时须纳入指纹，否则批准绑定不覆盖设计器面声明。
- **导出工具链 .t 原生档移植为具名缺口**：导出绳包当前走参考
  适配器（主机 `tools/adapter_aster.py`，模型目录 → 带 lib.json
  的绳包）；插件内一键导出须把适配器移植为 .t 原生档插件
  （project.toolchain/buildTask 或原生菜单动作），未做。脚本
  「导出绳包」如实报告此状态并先做基本检查，不生成任何文件。
- 插件名「UI库绘制设计器」（id `tiehuxer.ui-designer`），项目
  类型名「UI设计工程」（identifier `tiehuxer.ui-design`，category
  library）——插件是设计器、类型是工程，分开命名不混。

## 声明面清单

- project.manager（类 UI设计工程管理）+ designer_surface（上）：
  - 创建字段 4：工程名称 project_name / 库名称 library_name
    （默认 我的组件库）/ 库标识 library_id（默认 myuilib，标签
    注明连字符导出包名不合法，见残差）/ 模板 template。
  - 模板 2 档（category ui-design/UI设计，files 在
    resources/templates/ 下，创建时 {{key}} 替换内容与 target）：
    空白组件库（模型/library.json + 模型/components/
    starter-button.json + 说明.md，drawlib/1.1 骨架：亮/暗令牌、
    文字样式、根容器、起始按钮含状态/点按/语义）；
    示例组件库（minilib 三组件原样：云朵按钮/徽标/卡片，
    库名/标识 {{library_name}}/{{library_id}} 替换 + 说明.md）。
  - run_configs 4：设计组件（designer/designer）、完整性校验
    （custom）、导出绳包（custom，如实报告）、预览运行
    （custom，说明预览在设计器面内、独立运行待导出后样本工程）。
- domain.menu 3 项（when.project_types=[tiehuxer.ui-design]）：
  完整性校验/导出绳包说明/预览运行说明——菜单分发带全限定动作
  标识，脚本可精确分发（见残差：custom 运行配置分发不带标识）。
- project.file.openWithEditor：editor drawlib-designer「用组件
  设计器打开」，file_extensions=[.json]，priority=-10。schema
  只支持扩展名匹配、无工程类型/路径作用域，负优先级只作备选
  打开方式、不劫持所有工程的 .json 默认打开；且宿主当前对
  editor 声明只有声明面、无分发消费（app.cpp/plugin_extension
  未见 has_editor 使用），实际打开靠 designer_surface 路由。
- settings 3：default_theme（enum 跟随系统/亮色/暗色）、
  export_dir（string，默认 导出）、validate_on_export
  （boolean，默认 true）；脚本真读后两项与主题并在报告中回显。
- services 3（最小授权）：diagnostics / workspace / project。
  未申请 designer 服务（那是 ViewSpec 只读，与 drawlib 模型无关）。

## 验证计数（如实）

- 宿主清单探针（`plugin/probe_manifest.cpp`，编译宿主
  plugin_manifest/plugin_json/plugin_sha256/plugin_script 源码，
  只读）：ParseManifest ok、errors=0、warnings=1（仅
  designer_surface 未知字段）；ValidateManifestAgainstFiles
  11 文件 0 错误；指纹
  efc4a4cd49f7dd7a04207826195a48a5063dfad4c2fdae5641b8ac3dc50a1ae9；
  extensions=5、services=3、settings=3。脚本 CompileScript ok、
  VerifyBytecode 0 错误；假宿主分发 4 路（菜单三项 + 空标识
  合并报告）全部 ok（步数 86/99/34/100），诊断文案如实。
- 打包：pack-plugin.py 自检过，.rmx 11 文件（清单/main.t/README/
  两档模板 8 文件），解包 testzip 无坏、清单可解析。
- 全链 `plugin/verify_chain.py`（产物 plugin/chain-out/）22/22：
  两档模板按 files 声明模拟创建（{{key}} 替换、无残留占位、
  库名/标识生效）→ drawlib validate 0 问题（两档）→
  completeness blocking=0（空白 warning=0；示例 warning=1，
  徽标点击区小于 44 最小触摸目标，minilib 既有）→
  adapter_aster 导出绳包文件 7/7、绳包.json 清单哈希 6/6、
  lib.json 引用标记正确 → 引用构建（aster drawn-p0 worktree，
  基本库 79 文件 + 绳包 3 文件）：示例档复用 sample-app 口径
  双载体 activity 54,594 B
  sha256=b0530c9705f993504dca11f96956cead93b71b7f1c3143fb90667358e738e848、
  native 66,745 B
  sha256=3a1e424c4bc2ada6d6c37ec4160925c900d306c7c08b7b3d567f3679db2d52c1；
  空白档最小引用（根容器+起始按钮+被单击改文字）activity
  43,522 B
  sha256=e19a22286e940e13f819129a7f5eed0533980e9e70bb527fab7eea1c2de4705c
  → 一致性套件 tests/run_checks.py 129/129。

## 残差 / 具名缺口

1. designer_surface 宿主扩展点未落地（另一路）：当前仅警告不
   拒绝、指纹不覆盖；「设计组件」运行配置在扩展点落地前会落到
   脚本合并报告（宿主对非内置 designer/custom 一律调脚本类）。
2. custom/designer 运行配置宿主分发不带配置标识（app.cpp
   RunScriptPluginAction 传空 context，宿主.取动作标识() 为空）：
   三个 custom 配置脚本无法区分，合并报告并具名；菜单三项可
   精确分发。宿主若给 run config 分发补 qualified_id
   （如 <插件id>/run/<config id>）即可精确。
3. 导出工具链未移植进插件（.t 原生档适配器为具名缺口）；
   预览独立运行同理，当前靠设计器面内预览 + 导出后样本工程。
4. drawlib 库 id 含连字符时适配器生成包名 `绘制.<id>` 非法
   （.t 包名段不认连字符），导出绳包编译报「期望包名声明或
   类声明」——全链首跑以 chain-lib 实证。插件侧已缓解（默认
   myuilib + 字段标签/模板说明注明）；适配器侧应映射 `-`→`_`
   或具名拒绝，未在本任务改 tools/。
5. editor 打开方式无作用域且宿主无分发消费（上）；脚本基本
   检查不能枚举组件文件、library.json 超 16KiB 截断抽查不完整
   （脚本内具名警告）。
6. 未装机判定：插件安装/创建表单/设计器面打开/真机预览均未判，
   待宿主扩展点落地后拿锁真机一轮。
