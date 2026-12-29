# 画笔系统报告

三面：模型面 BRUSH-MODEL.md、导出面 BRUSH-EXPORT.md、编辑器面本文。
未合 main、未推送、载荷 aster=59bf96a。

## 实现面

- 矢量画笔引擎：笔尖路径沿笔画盖印，间距/散布/角度跟随/大小
  抖动/起收笔渐细/速度与压感调宽，LCG 确定性随机、FNV 种子派生，
  模型/假适配器/编辑器预览/生成内核同算法。
- 内置 13 预设：毛笔（尖头渐细飞白口径）、马克笔（扁头斜切）、
  铅笔（颗粒）、钢笔针管笔、水彩、喷枪、粉笔、蜡笔、霓虹发光、
  图案链条/缝线/藤蔓/星点（motif 沿路径重复）。
- 自制画笔：小画布画笔尖归一化+调参，存工程 library.brushes
  或全局 /sdcard/AsterIDE/brushes/ 包；画笔包 drawbrush/1
  加载/导出分享，id 冲突具名。
- 模型：path 图层加 brush{ref/definition,size,params,seed,
  samples}，中立加性扩展；导出器同步，5 模型×5 文件逐字节一致，
  无画笔模型生成物不变 diff 实证；双载体同算法渲染，
  softness/grain/glow 参数生效（近似像素呈现）。
- 编辑器：画笔面板预设横排/size/参数步进，笔画落 brush 图层
  带速度采样，预览盖印渲染。

## 计数

- 一致性 280/280（画笔新增 30 项）；编辑器单测 562/0。
- 样本盖印毛笔 61 印+图案链条 11 印，brushStamp 72。
- 判定包 TieHuxer-brush-debug.apk sha256
  2b58bda60693219ac02dff573b355922708c9abab50fbc6c71b616bb940c7181。

## 残差

- grain/softness/glow 近似呈现非像素规范，真机呈现判定为准。
- 运行时覆盖画笔几何参数不重盖印（具名警告）；种子动画为盖印点
  插值不等同重盖印；fill 只 token/color 墨色。
- 压感真手指、画笔手感亲测未判。

## 真机判定（2026-12-27）

画笔面板 PASS（预设 maobi/marker/pencil/fineliner/watercolor、
画笔大小 24），毛笔笔画落 brush 图层 PASS（同上 19/19 判定包）。
自制画笔小画布、画笔包加载/导出、盖印像素呈现未真机判定，具名残差。
