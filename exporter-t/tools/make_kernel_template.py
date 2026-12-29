#!/usr/bin/env python3
"""把 adapter_aster.py 的 KERNEL 模板嵌入为 .t 分段长文本常量。

仅作者期工具（生成 源代码/内核模板.t 后提交产物），导出器运行时
不依赖 Python。KERNEL 变更后重跑本脚本并复核 diff。
分段规则：按 __PKG__、能力段 token 与 [[ ]] 切分，段间以包名
参数 / 能力段（画笔仅含画笔模型拼接；编辑/毛玻璃段无对应能力
时拼同签名桩）/ 字面量拼接。
"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ADAPTER = os.path.join(HERE, "..", "..", "tools", "adapter_aster.py")
OUT = os.path.join(HERE, "..", "源代码", "内核模板.t")

spec = importlib.util.spec_from_file_location("adapter_aster", ADAPTER)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
kernel = mod.KERNEL
assert kernel.count("__PKG__") == 1

# token -> (flag var, full text or None, stub text or None)
SECTIONS = {
    "__BRUSH_CANVAS__": ("含画笔", mod.BRUSH_CANVAS_KERNEL, None),
    "__BRUSH_HIT__": ("含画笔", mod.BRUSH_HIT_KERNEL, None),
}
for name in ("EDIT_PLATFORM", "EDIT_BASE", "EDIT_WINDOW_A",
             "EDIT_WINDOW_B", "EDIT_WINDOW_C"):
    SECTIONS["__" + name + "__"] = (
        "含编辑", getattr(mod, name + "_KERNEL").rstrip("\n"),
        getattr(mod, name + "_STUB").rstrip("\n"))
for name in ("GLASS_COLOR", "GLASS_ANDROID", "GLASS_RASTER"):
    SECTIONS["__" + name + "__"] = (
        "含毛玻璃", getattr(mod, name + "_KERNEL").rstrip("\n"),
        getattr(mod, name + "_STUB").rstrip("\n"))
for token in SECTIONS:
    assert kernel.count(token) == 1, token

TOKENS = [("__PKG__", "pkg")] + [(t, t) for t in SECTIONS] + \
         [("]]", "close"), ("[[", "open")]

def split_parts(text):
    parts = []
    rest = text
    while rest:
        cands = []
        for token, kind in TOKENS:
            i = rest.find(token)
            if i >= 0:
                cands.append((i, kind, token))
        if not cands:
            parts.append(("lit", rest))
            break
        i, kind, token = min(cands)
        if i > 0:
            parts.append(("lit", rest[:i]))
        parts.append((kind, ""))
        rest = rest[i + len(token):]
    return parts

def emit(lines, parts, indent):
    pad = " " * indent
    for kind, text in parts:
        if kind == "pkg":
            lines.append(pad + "结果 = 结果 + 包名文本")
        elif kind == "close":
            lines.append(pad + '结果 = 结果 + "]]"')
        elif kind == "open":
            lines.append(pad + '结果 = 结果 + "[["')
        elif kind in SECTIONS:
            flag, full, stub = SECTIONS[kind]
            lines.append(pad + f"如果 {flag} 则")
            emit(lines, split_parts(full), indent + 4)
            if stub is not None:
                lines.append(pad + "否则")
                emit(lines, split_parts(stub), indent + 4)
            lines.append(pad + "结束 如果")
        else:
            assert "]]" not in text and "[[" not in text
            lines.append(pad + "结果 = 结果 + [[" + text + "]]")

parts = split_parts(kernel)
lines = [
    "// 绘制内核模板（纯 .t 内嵌）：与 tools/adapter_aster.py 的",
    "// KERNEL 常量逐字节一致，包名一处替换，能力段按模型拼接",
    "// （画笔/编辑/毛玻璃，无能力拼同签名桩）。",
    f"// 模板含 ]] 共 {kernel.count(chr(93)*2)} 处，故分段长文本拼接。",
    "// 由 exporter-t/tools/make_kernel_template.py 作者期生成，",
    "// KERNEL 变更后重跑该脚本。",
    "",
    "类 绘制内核模板",
    "    @静态",
    "    方法 生成(包名文本 : 文本, 含画笔 : 逻辑型,",
    "            含编辑 : 逻辑型, 含毛玻璃 : 逻辑型) : 文本",
    "        变量 结果 : 文本 = [[]]",
]
emit(lines, parts, 8)
lines += ["        返回 结果", "    结束 方法", "结束 类", ""]
with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print(f"wrote {OUT}: {len(parts)} parts, kernel {len(kernel.encode())} B")
