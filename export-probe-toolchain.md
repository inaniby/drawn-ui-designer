# 手机端导出工具链插件路线核实（探针，2026-12-25）

只读核实 + /tmp 小探针，未改产品代码。结论先行：**同插件整体转 .t 原生档**
（一个 .rmx：engine=native + plugin.so + 现有声明面/模板原样），导出走
`project.toolchain` 扩展点；宿主最小补面只有一处（build_target 枚举无
「绳包/库」形态，见 §4 缺口 1）。独立工具链插件可作不转档的备选，但有
双装/设置归属/版本偏斜代价（§4）。

## 1. .t 原生插件 / 工具链插件现状

### 工程与示例在哪

- 宿主：`~/workspace/tiecode-huxerui/TieHuxer/`（src/app.cpp 分发、
  src/core/plugin_manifest.cpp 清单校验、plugin_project.cpp 打包、
  plugin_kit_legacy.cpp 桥转换）；SDK：`~/workspace/tiecode-huxerui/plugin-sdk/`
  （README SDK v8、native/README.md .t 原版形态、native/原生接口.t 契约声明、
  native/example.t-native-hello/ 示例、native/build-t-native-hello.sh 桌面构建）。
- 编译器：`~/workspace/projects/Aster`（main 已含 --native-plugin，
  61bb93c 原版形态+构建任务、96e470a 契约模板；当前 checkout 分支
  fix-default-events-toast-context 不含该能力，探针用
  `~/workspace/worktrees/drawn-p0-20261225/build/aster`，尖 f1a6e52）。
  套件 `tools/check-t-native-plugin.sh`（1523 行，qemu dlopen C 宿主驱动
  query/call/set_host、typed 工具链/补全/菜单、旧包 FAIL 腿）。
- C 档工具链示例 example.native-hello（清单含 project.toolchain +
  自有工程类型 + build_only 配置）；.t 示例只有菜单/补全/构建任务，
  **无 .t 工具链入口示例**，但契约与分发齐全（本探针实证可构建，见下）。

### 怎么构建打包

- 产物形态：旧原生 `.rmx`（minSupport 3、engine:"native"、
  target:"android-arm64-v8a"、main:"plugin.so"、execution_modes
  ["worker_process"]），安装时宿主自动桥转换为 PluginKit 包
  （桥 plugin.so + resources/legacy.so + resources/tiehuxer.json，
  其余文件原样携入 resources/legacy-files/）。新 C++ 插件才用 .hpk；
  .t 直打原生包与后缀统一未做，.t 插件现行产物就是 .rmx。
- 桌面构建：`aster build-t --so --soname plugin.so --native-plugin <id>
  --rope <stdlib-t-linux 目录> 源代码/*.t -o plugin.so`，再 zip
  META-INF/program.json + plugin.so + resources/** 成 .rmx
  （build-t-native-hello.sh 即此形）。
- 宿主内构建：插件工程（engine=native + 源代码/*.t 递归多文件）走
  plugin_pack/plugin_dev，宿主调载荷 aster 同命令产 plugin.so 进 .rmx，
  源码不进包，resources/ 等其余工程文件照常进包（plugin_project.cpp
  只排除 build/.git/绳包/project.meta 与源代码/、旧 plugin.so）。
  载荷 aster 须支持 --native-plugin（当前 staged 载荷 VERSION
  aster=dddf945，含该能力；rope=载荷 stdlib-t-linux）。
- 信任边界：原生档批准即完全信任，worker 与宿主同 UID、4 槽共享进程，
  崩溃连带同槽包；故障隔离非沙箱。转档后批准卡文案随之变化。

### 宿主怎么分发 toolchain / buildTask

- toolchain：清单声明 `{"point":"project.toolchain","class":"<入口类>",
  "tool":"<小写ASCII id，非 aster>"}`（原生档专属，脚本档声明被清单
  校验拒绝）。运行配置或工程类型声明 `toolchain:"<id>"` + 构建类
  action（build_only 等）时，宿主在全部已启用插件中找提供者
  （无/多/停用具名拒绝、不回退 aster），以 op `toolchain_build`
  经 PluginKit worker 调用，deadline 10 分钟，进度/诊断流式进构建页，
  结果路径工程相对且校验存在后按 action 落地（build_only 只报产物）。
  **custom action 不调工具链**：custom/designer（无设计器面时）走
  menu_action op（deadline 5 秒，见协作方式）。
- buildTask：`project.buildTask` 原生档专属，只挂 aster 构建的
  before_compile/after_package 两锚点（inputs 哈希跳过、写文件限
  outputs、depends_on 定序）；UI设计工程不走 aster 构建，**用不上**，
  导出不是构建任务形态。
- 分发前置条件（关键约束）：构建类 action 先解析 build_target，
  配置与类型都未声明则具名拒绝；build_target 枚举只有
  apk_activity/apk_native/linux_elf/webpage/plugin_rmx
  （plugin_manifest.cpp CheckBuildDispatch + app.cpp run_compile）。
  导出绳包不属于任何一种——现行宿主下只能借声明一个（如 plugin_rmx）
  才能触发工具链分发，语义撒谎且可能触发按 target 的其他逻辑，
  属宿主缺口（§4 缺口 1）。

### 契约类型（.t 原版形态，SDK v7 作者面）

入口类继承 `工具链入口`，事件 `构建事件(参数: 工具链参数, 结果: 工具链结果)`，
注解 `@插件配置.扩展点(扩展点名称.工具链)` 只作校验、清单为准；
一扩展点一类、多类多文件、实例每次调用新建。

- 输入 `工具链参数`：工具标识/类名/构建目标/动作/配置类型/是否正式版/
  配置标识（qualified id）/配置标题/工程名称/工程类型/工程路径（绝对）/
  包名/输出目录（工程/build/toolchain-<tool>，宿主预建，绝对）/
  输出相对路径/入口文件/源文件列表（换行分隔工程相对路径，≤512，
  排除 build/.git/绳包，含 模型/*.json）+源文件数量/设置（插件设置，
  取文本/取整数/取逻辑值）。设置是**提供者插件自己的**生效快照
  （app.cpp EffectivePluginSettings(installed provider)）。
- 输出 `工具链结果`：置 是否成功/消息/输出路径/产物路径/可运行路径/
  包名，`添加日志(行)`、`添加诊断(级别,消息,文件,行,列)`；
  成功/消息都不置具名抛错。结果 JSON 上限 220KiB、params 128KiB、
  wire 8MiB（导出只回路径与日志，不受影响）。
- 文件读写权限：原生代码同 UID 全权限，可用 Linux 基本库文件操作
  按工程路径绝对路径直读直写（探针实证 plugin.so 零 DT_NEEDED、
  系统调用直达）。宿主词表 `插件工具.读取/写入工作区文本` 也可用
  （限工程内相对路径、原子写、建父目录），但**读取截断 16KiB**
  （app.cpp workspace.read_text），模型 library.json 可能超限，
  导出器必须直读文件、不要走工作区词表读模型。进度/诊断/通知走
  `插件工具.报告进度/上报诊断/通知`，逐次按批准 services 校验
  （须申请 progress+diagnostics+workspace+project；现脚本包缺 progress）。
- 工作目录：契约不保证 cwd，路径一律用 参数.工程路径/输出目录 拼绝对
  路径；导出目标目录由设置 export_dir（工程内相对）决定时自行校验
  不逃逸工程（宿主只校验结果路径，不校验插件直写位置——自律+具名报错）。

### 与脚本档插件协作方式

- **同插件加原生档不存在**：清单 engine 单值（script/native/component
  三选一），一个包一档。所谓「同插件」只能是整体转 native。
- 转 native 后现有声明面全部保留的依据（逐项核过宿主代码）：
  project.manager/domain.menu/project.file.openWithEditor 原生档均
  允许（ExtensionPoints 表）；designer_surface 解析与注册表不分档，
  designer action 命中声明面直接开宿主绘制面（app.cpp）；模板文件
  拷贝读安装快照 package_dir/resources/templates/**，与档位无关
  （原包快照独立于 PluginKit 桥转换包保留）；settings/create_fields
  纯声明。run_configs 中 validate/export/preview 三个 custom 转原生后
  分发到 menu_action（RunScriptPluginAction 内按 tier 分支
  RunNativePluginAction，qualified_id 带配置标识可区分），入口类须为
  菜单动作入口（清单 manager 的 class 名即分发类名）；菜单三项同理。
  脚本 main.t（112 行）逻辑移植为原生菜单事件，无热重载（改源码重打包）。
- 独立工具链插件：脚本包保留，导出 run_config 改
  action=build_only + toolchain:"<tool id>"（+借 build_target），
  宿主跨插件找提供者——现行分发本就全局查找，此路零宿主改动可走通
  （除 build_target 借名问题两路共有）。代价：用户装两个包、原生包
  单独完全信任批准；export_dir/validate_on_export 设置归提供者，
  脚本包设置页与实际导出设置分裂（或导出器写死 导出/ 忽略设置）；
  两包版本偏斜（模型 schema 升级须同步发两包）；停用/未装工具链包时
  导出具名拒绝（宿主已有文案，但用户体验是「装了设计器导不出」）。

## 2. .t 基本库能力现状（原生插件运行时能用什么）

原生插件以 **Linux 基本库绳包**（stdlib-t-linux 十文件：基本类型/
控制台/文件操作/工具类/数据结构/系统操作/时间操作/多线程/动态库/
网络操作，1637 行）为 --rope 构建；安卓基本库是 @code Java 实现
（结绳_JSON.t 530 行走 org.json、结绳_文件操作.t 走 Java），
进不了原生 .so，运行时不可用。以下均为 Linux 档 + 编译器内建原语。

- **JSON 解析/生成：基本库没有，但已有纯 .t 实现可直接用。**
  `examples/t-native-plugin/rope/JSON.t`（851 行，2026-12-22）：
  JSON对象/JSON数组 解析（嵌套、转义、\uXXXX 代理对合并、数字原文
  保存、键序保持、失败给具名错误+字节位置）与生成（紧凑形）；
  套件 check-t-native-plugin.sh 有 qemu 往返腿
  （`{"a":{"b":[1,2.5,true,null,"x\ny"]},"c":"结绳"}`）。
  缺口具名：无取小数（键/索引）、数组无添加小数/添加空、无缩进
  生成（Python 适配器 组件元数据.json/绳包.json 用 indent=1；
  紧凑形语义等价但字节不同）、无键枚举 API（首节点链表字段公开，
  可遍历）、对象删除无。导出器自带此文件（复制进插件源代码/ 并
  按需补小方法）即可，不依赖基本库补面。编译器 shim 内部 JSON
  不对外暴露，不可复用。
- **文件 IO：够。** 文件操作：文件是否存在/是否为目录/是否为普通
  文件/读入文本文件（UTF-8 原样、含空字节截断）/写出文本文件
  （覆盖、0644）/追加/删除/创建目录（单级）/重命名/取文件大小。
  缺：递归建目录（自写逐级）、复制文件（读+写）、二进制读写
  （导出全是文本，不需要）。套件 check-t-linux.sh api.t 全 API 自检。
- **目录遍历：够。** 取目录条目个数/取目录条目（字节序升序快照、
  不含 ./..、64 槽缓存）；check-t-linux-sys.sh 有腿。适配器实际
  按 library.json 的 components 列表读文件，不需枚举；枚举只作
  完整性校验可选。
- **字符串处理：薄但可自建。** 基本类型.文本只有取文本长度（字节）/
  是否为空/到整数/到长整数/到小数/查找文本/倒找文本/取字符（单字节）；
  无取子串/替换/分割/大小写。编译器原语 Linux文本取字节/
  Linux创建字节缓冲+置字节（字节级拼串，JSON.t 即此法）+
  文本拼接（标量自动转文本）够自建子串/替换/分割；探针实证
  UTF-8 码点解码重组与原文相等（注意 字符 为 U16，星平面字符
  须代理对处理，JSON.t 已有先例）。类型转换：文本到整数/长整数/
  小数（纯 .t，含指数）、小数到文本（%g 子集，至多 6 位小数）；
  适配器 fnum 是 %.4f 去尾零，须自写定点格式化（整数运算可做，
  不依赖小数到文本的舍入形态）。
- **容器：够用但无迭代/删除。** 数组模板类/集合模板类（添加成员/
  取成员/长度，继承实例化）、哈希表模板类（置入/取值，缺键插
  默认值；无迭代、无删除、无判存在——判存在靠哨兵值或自维护键表）。
  JSON 对象用自带链表，不受此限；导出器内部表（组件 by id 等）
  用平行数组或哈希+键数组自建。check-t-linux.sh 数据结构全 API 腿。
- **数学：无三角函数。** 适配器用 math.cos/sin/radians/hypot
  （roundRect/椭圆展平、渐变角度）。路一：@外部函数 声明 libm
  cos/sin（.t 既有机制、DT_NEEDED libm.so，动态库.t 有形态先例），
  但与「能用 .t 自己实现别用 C/C++」口径相 tension，须用户拍板；
  路二：纯 .t 实现 sin/cos（范围归约+多项式，fnum 只输出 4 位
  小数，1e-5 精度足够），约几十行，推荐此路、零外部依赖。
  hypot/开方同理（牛顿迭代或 ** 运算，语言有幂运算待实施时验）。
- **哈希：无 SHA-256。** 适配器用 hashlib.sha256 做生成物头哈希
  （手改检测）与 绳包.json 清单哈希。纯 .t 实现 SHA-256 可行
  （位运算 & | ^ 探针实证、长整数 64 位；无移位运算符见于基本库
  用例，移位可用乘除 2 的幂代替或实施时验 << >> 支持）。
  若放弃与 Python 产物字节一致，可改用自有哈希，但手改检测与
  主机/手机产物对照都依赖它，建议真实现 SHA-256。
- **排序/集合：无。** chars 排序、files 排序自写插入/归并即可
  （规模小）。
- **字形点阵：手机端无 PIL/字体光栅，现有回退即方框+具名警告。**
  gen_glyphs 主机靠 PIL+Noto CJK；手机导出 字形.t 将只有解码器、
  无字形行，原生载体文字走集外方框（安卓窗口载体走系统字体不受
  影响）。这是与主机产物最显著的行为差，须在导出日志具名警告
  （适配器已有 warn 通道）。补法（后续项）：预置常用字点阵表进
  插件、或复用 HUI 纯 .t TrueType 光栅读系统字体——都不在最小补面内。
- 适配器移植面定量：adapter_aster.py 2199 行中 KERNEL 模板
  1318 行/约 42KB 是逐字字符串（.t 侧作长文本常量，含 11 处 `]]`
  须分段拼接，探针实证多段 [[...]] 拼接可用）；真正逻辑约 880 行
  （几何展平/重采样、组件生成、元数据生成、写文件+手改检测）。
  drawlib.py（validate/completeness）适配器主流程**不调用**
  （只 assert schema），导出移植不含它；validate_on_export 若要
  真做完整性校验，是另一块移植面（drawlib 2147 行中的
  validate+completeness 约 1100 行），建议首版只做 schema/结构
  基本校验+具名说明，与现脚本档口径一致，完整校验后置。

## 3. 主机验证路径（同一 .t 源码主机先行）

先例：tools/check-t-linux.sh（--linux 结构校验 + --linux-static
qemu 直跑 + 显式库文件 ET_EXEC qemu 直跑三档）、
check-t-native-plugin.sh（.so + qemu dlopen C 宿主驱动契约 op）。

确切命令（aster 用含 --native-plugin 的构建，如
worktrees/drawn-p0-20261225/build/aster；qemu-aarch64 8.2.2 在
/usr/bin，勿用 ~/workspace/cross 的坏 stub）：

```sh
# A. 导出器核心（与入口分离：核心文件 + 主机 harness 启动类读命令行参数）
aster build-t --linux-static 导出核心/*.t harness.t -o /tmp/exporter
qemu-aarch64 /tmp/exporter <模型目录> <输出目录>   # 与 adapter_aster.py 同参对照产物 diff
# B. 插件 .so（入口类 + 核心，宿主内构建同命令、rope 换载荷目录）
aster build-t --so --soname plugin.so --native-plugin tiehuxer.ui-designer \
  --rope stdlib-t-linux 源代码/*.t -o plugin.so
# C. 契约驱动：仿 check-t-native-plugin.sh 的 qemu C 宿主 dlopen 后
#    call("toolchain_build", params_json) 验 ok/输出路径/诊断
```

- --linux 产物是 Android PIE（解释器 /system/bin/linker64），主机
  qemu 无 bionic 跑不了，只作结构校验；--linux-static 静态 PIE
  qemu 直跑，是主机语义验证档（本探针两程序均此档跑通）。
  --linux-static 自动定位 aster 同树 stdlib-t-linux 绳包。
- 结构建议：导出核心不引用插件契约类型（纯函数：模型目录+输出
  目录+选项 → 结果/诊断列表），工具链入口与主机 harness 各薄薄一层
  适配；这样主机 diff 对照 Python 参考适配器产物（除字形/JSON
  缩进等具名差异外字节一致）成立后，再上真机判分发与批准流。

本探针实证（/tmp/export-probe/，aster=f1a6e52 构建）：
1. --linux-static 程序：创建目录/写读 JSON 文件/目录条目/哈希表/
   数组模板/小数格式化/文本字节访问，qemu 跑通 rc=0。
2. 工具链入口插件（继承 工具链入口 + 文件操作直读模型）--so
   --native-plugin --rope stdlib-t-linux 构建成功，plugin.so
   56,536 B、零 DT_NEEDED、dynsym 恰契约三符号。
3. 位运算 & | ^、UTF-8 码点切片重组、多段长文本拼接，qemu 跑通。

## 4. 结论：定档建议与缺口清单

**定档：同插件整体转 .t 原生档 + project.toolchain 导出。**
一个包、一个批准、设置归属一致、模板/设计器面/菜单/运行配置声明
原样保留；导出走 10 分钟 deadline 的构建页（进度/诊断流式），
validate/preview 的 custom 走原生 menu_action（5 秒，够用）。
代价：批准从脚本沙箱变完全信任（文案明示）、失去脚本热重载、
main.t 移植为原生入口。独立工具链插件仅在「不愿转档」时备选，
代价见 §1 末。buildTask 与 custom 直调工具链两路均不成立
（前者只挂 aster 构建，后者宿主不分发）。

宿主缺口清单（最小补面）：
1. **build_target 无绳包/库形态**（唯一硬缺口）：导出配置须借声明
   plugin_rmx 等才能触发工具链分发。最小补：枚举加 `library`
   （或允许 action=build_only 且 toolchain 非 aster 时 build_target
   可空），清单校验+分发+构建页文案同步；旧包 FAIL/新包 PASS 腿。
   不补也能先借 plugin_rmx 跑通，但语义撒谎、不建议交付。
2. services 补 progress（清单改动，非宿主代码）。
3. openWithEditor 无分发消费（既有缺口，与导出无关，不在本轮补面）。

导出器（.t 侧）自带补面，不依赖宿主/基本库改动：
- JSON.t 复制进插件源代码并补取小数/数组添加小数/缩进生成（按需）；
- 纯 .t sin/cos（或用户批准 @外部函数 libm）、SHA-256、fnum 定点
  格式化、递归建目录、排序、子串/替换工具；
- KERNEL 模板分段长文本嵌入（11 处 `]]` 切分）；
- 字形回退方框+导出日志具名警告（与主机产物差异明示）；
- validate_on_export 首版只做结构基本校验并具名，完整
  validate/completeness 移植后置。

未核实项：转原生后 designer_surface+模板拷贝+custom 分发的真机
全链（代码路径逐项核过，未装机）；载荷 aster dddf945 构建含
KERNEL 量级长文本常量的插件 .so（主机 f1a6e52 构建已证小探针，
42KB 常量未实测）；星平面字符在导出文本中的代理对处理。
