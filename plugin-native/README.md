# UI库绘制设计器（TieHuxer 插件，.t 原生档）

新增「UI设计工程」项目类型（`tiehuxer.ui-design`，library 类），
专用于从空白绘制自绘 UI 组件/布局：画成什么样、实际渲染就是
什么样，动画在编辑器里定义。中立模型（drawlib/1.3，兼容 1/1.1/1.2，
`模型/library.json` + `模型/components/*.json`）是唯一真相，
导出的绳包是生成物。

## 形态（2026-12-25 转原生档）

- 一个 `.rmx`：`engine=native` + `plugin.so`（.t 源码在
  `源代码/`，宿主内插件工程打包走载荷 aster 同命令构建，
  源码不进包）+ 现有声明面/模板原样（项目类型/两档模板/
  创建字段/设置/菜单/打开方式/designer_surface）。
- 设计器面：清单 `designer_surface: {kind: drawlib, title: 设计组件,
  model_dir: 模型}`，宿主通用 drawn 面渲染，不在插件内画界面。
- 导出：运行配置「导出绳包」`action=build_only` +
  `build_target=library` + `toolchain=drawlib-export`，宿主分发到
  本插件 `project.toolchain` 入口（`绳包导出工具链`），调导出器
  核心（`绳包导出器.导出到工程(模型目录, 工程目录, 是否校验)`，
  核心在 `../exporter-t/源代码/`，构建时同步进
  `源代码/导出核心/`）。工程本身即绳包工程（2026-12-28 用户
  纠正）：生成物直写工程根 `源代码/{组件,字形,初始代码}.t` +
  根元数据，共享内核写 `绳包/绘制内核/`，不新建 `导出/`
  目录；已有同名非生成文件备份到 `.生成备份/`。
  `validate_on_export` 开时先做基本检查，
  问题具名阻断。缺工具链/导出失败具名报告，不假装成功。
- 完整性校验/预览说明：custom 运行配置与菜单走原生
  `menu_action`（按 qualified_id 分发）；校验直读模型文件
  （无 16KiB 工作区截断）做结构抽查，组件级全量校验在设计器面
  与导出器核心里做。预览在设计器面内。
- 信任边界：原生档批准即完全信任（worker 同 UID、4 槽共享
  进程崩溃连带），批准卡文案随档位变化；无脚本热重载，
  改源码重打包。

## 运行配置

设计组件（designer，宿主 drawn 面）/ 完整性校验（custom）/
导出绳包（build_only 工具链）/ 预览运行（custom 说明）。
菜单三项：完整性校验/导出绳包说明/预览运行说明。

桌面打包：`sh build.sh`（`ASTER=`/`ASTER_ROPE=` 可指）出
`tiehuxer.ui-designer.rmx`，插件页导入 → 批准（完全信任）→ 启用。
