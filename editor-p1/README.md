# editor-p1 副本（路 C）

来源（2026-12-25 复制，TieHuxer 树无 git 且编辑器 P1 并行线在跑，
严禁改 TieHuxer 工作树，故在副本上做）：

- `src/designer/drawn_editor.{h,cpp}` ←
  `~/workspace/tiecode-huxerui/TieHuxer/src/designer/drawn_editor.{h,cpp}`
- `tests/drawn_editor_tests.cpp` ←
  `~/workspace/tiecode-huxerui/TieHuxer/tests/drawn_editor_tests.cpp`

目录结构与 TieHuxer 内相对路径一致（tests 以
`../src/designer/drawn_editor.h` 引用），合并回时整文件覆盖同路径即可。

主机验证：`g++ -std=c++17 -Wall -Wextra -O1
tests/drawn_editor_tests.cpp src/designer/drawn_editor.cpp -o /tmp/drawn_p1
&& /tmp/drawn_p1 ~/workspace/drawn-component/minilib`
→ 149 checks / 0 failures（P0 基线 65/0 不回退；无 minilib 参数 134/0）。

合并回 TieHuxer 待办见 P1-REPORT.md §3。
