#!/usr/bin/env python3
"""导出绳包×制作绳包主机验证（2026-12-26，工程模式 2026-12-28）。

minilib+brush-sample 工程模式导出结构断言（工程根即绳包根：
源代码/{内核,组件,字形,初始代码}.t + 根元数据、无 导出/、
无 绳包/绘制内核（旧目录预置保留+日志提示）、用户手写
初始代码备份 .生成备份/、无依赖声明）→ 初始代码.t
双载体 build-t-apk 编译（载荷树 aster，单包源）→ 宿主
MakeTieLibPackage 单包打包（.tlb 含内核/组件/字形+元数据、
不含初始代码.t/备份/模型）→ InstallPackage 安装 → 引用工程
只导入 绳包/<库名> 发现模拟 → 引用工程构建 → minilib 内嵌回退
（--embed-kernel 单绳包自含编译）。任一失败退出码非零。
"""
import json
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WT = os.path.expanduser("~/workspace/worktrees/merge-argorder-main-20261224")
ASTER = os.environ.get("ASTER", os.path.join(WT, "build", "aster"))
HOST = os.path.expanduser("~/workspace/tiecode-huxerui/TieHuxer")
WORK = os.environ.get("ROPE_VERIFY_WORK", "/tmp/rope-export-verify")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail else ""))


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def build_apk(carrier, rope_srcs, entry, out_apk):
    lib = sorted(os.path.join(dp, n)
                 for dp, _, ns in os.walk(os.path.join(WT, "stdlib-t"))
                 for n in ns if n.endswith(".t"))
    if isinstance(rope_srcs, str):
        rope_srcs = [rope_srcs]
    rope = [os.path.join(d, n) for d in rope_srcs
            for n in ("内核.t", "字形.t", "组件.t")
            if os.path.isfile(os.path.join(d, n))]
    return run([ASTER, "build-t-apk", "--carrier", carrier,
                "--placeholder-externals", "--runtime-dir",
                os.path.join(WT, "src", "runtime"),
                "--package", "com.example.rope_export_test",
                *lib, *rope, entry, "-o", out_apk])


EXPECTED = {"lib.json", "绳包.json", "README.md", "组件元数据.json",
            "源代码/内核.t", "源代码/字形.t", "源代码/组件.t",
            "源代码/初始代码.t"}

HARNESS = r"""
#include <cstdio>
#include <string>
#include "tie_lib.h"
using namespace tiehuxer::core;
int main(int argc, char** argv) {
  // argv: <export_dir> <tlb_out> <store_root> <name> <version>
  TieLibManifest m;
  m.name = argv[4];
  m.description = "绘制绳包";
  m.version = argv[5];
  auto made = MakeTieLibPackage(argv[1], m, argv[2]);
  if (!made.ok) { std::printf("MAKE-FAIL %s\n", made.error.c_str()); return 1; }
  std::printf("made files=%d\n", made.files);
  TieLibManager mgr(argv[3]);
  auto inst = mgr.InstallPackage(argv[2], TieLibManager::ConflictPolicy::Overwrite);
  if (!inst.ok) { std::printf("INSTALL-FAIL %s\n", inst.error.c_str()); return 1; }
  std::printf("installed %s dir=%s\n", inst.installed_name.c_str(),
              mgr.FindLibDir(argv[4]).c_str());
  return 0;
}
"""


def main():
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK)
    # host harness: real MakeTieLibPackage/InstallPackage
    src = os.path.join(WORK, "harness.cpp")
    open(src, "w").write(HARNESS)
    harness = os.path.join(WORK, "harness")
    r = run(["g++", "-std=c++20", "-O1", "-I", os.path.join(HOST, "src/core"),
             "-o", harness, src,
             os.path.join(HOST, "src/core/tie_lib.cpp"),
             os.path.join(HOST, "src/core/plugin_json.cpp"),
             os.path.join(HOST, "src/core/zip_import.cpp"), "-lz"])
    check("宿主 harness 编译", r.returncode == 0, r.stderr[-300:])

    for model, carriers in (("minilib", ("activity", "native")),
                            ("brush-sample", ("activity",))):
        lib = json.load(open(os.path.join(ROOT, model, "library.json"),
                             encoding="utf-8"))
        name = lib["name"]
        # 工程模式（插件口径）：工程根即绳包根。预置用户文件：
        # 手写初始代码.t（须备份不静默覆盖）+ 说明/project/模型。
        proj = os.path.join(WORK, model + "-proj")
        out = proj
        os.makedirs(os.path.join(proj, "源代码"))
        os.makedirs(os.path.join(proj, "模型"))
        user_initial = "// 用户手写初始代码 MARKER-USER-INITIAL\n"
        open(os.path.join(proj, "源代码/初始代码.t"), "w",
             encoding="utf-8").write(user_initial)
        open(os.path.join(proj, "说明.md"), "w", encoding="utf-8").write("说明\n")
        open(os.path.join(proj, "project.json"), "w").write("{}\n")
        open(os.path.join(proj, "模型/占位.txt"), "w").write("model\n")
        os.makedirs(os.path.join(proj, "绳包/绘制内核/源代码"))
        open(os.path.join(proj, "绳包/绘制内核/源代码/内核.t"), "w",
             encoding="utf-8").write("// 旧内核 MARKER-OLD-KERNEL\n")
        r = run([sys.executable, os.path.join(ROOT, "tools/adapter_aster.py"),
                 os.path.join(ROOT, model), out, "--project"])
        check(f"{model}: 导出 rc=0", r.returncode == 0, r.stdout.strip()[-120:])
        files = {os.path.relpath(os.path.join(dp, n), out)
                 for dp, _, ns in os.walk(out) for n in ns}
        seeded = {"说明.md", "project.json", "模型/占位.txt",
                  ".生成备份/源代码/初始代码.t.handedit.bak",
                  "绳包/绘制内核/源代码/内核.t"}
        check(f"{model}: 工程根结构（内核并入源代码+旧内核目录保留）",
              files == EXPECTED | seeded, f"{sorted(files)}")
        check(f"{model}: 旧绳包/绘制内核日志提示不自动删",
              "旧 绳包/绘制内核" in r.stderr
              and "MARKER-OLD-KERNEL" in open(os.path.join(
                  proj, "绳包/绘制内核/源代码/内核.t"),
                  encoding="utf-8").read(), r.stderr.strip()[-200:])
        check(f"{model}: 无导出目录",
              not os.path.exists(os.path.join(proj, "导出")))
        bak = open(os.path.join(
            proj, ".生成备份/源代码/初始代码.t.handedit.bak"),
            encoding="utf-8").read()
        check(f"{model}: 手写初始代码已备份+具名警告",
              bak == user_initial and "已备份差异到" in r.stderr,
              r.stderr.strip()[-200:])
        # 重导出：生成物 unchanged，备份不被生成物覆盖。
        r2 = run([sys.executable, os.path.join(ROOT, "tools/adapter_aster.py"),
                  os.path.join(ROOT, model), out, "--project"])
        bak2 = open(os.path.join(
            proj, ".生成备份/源代码/初始代码.t.handedit.bak"),
            encoding="utf-8").read()
        check(f"{model}: 重导出 unchanged 且备份保留",
              r2.returncode == 0 and "unchanged" in r2.stdout
              and bak2 == user_initial)
        manifest = json.load(open(os.path.join(out, "绳包.json"), encoding="utf-8"))
        check(f"{model}: 绳包.json 清单含内核+初始代码+testEntry",
              {"源代码/内核.t", "源代码/初始代码.t"} <=
              {f["path"] for f in manifest["files"]}
              and "初始代码" in manifest.get("testEntry", ""))
        deps = manifest.get("dependencies", [])
        check(f"{model}: 无依赖声明（内核并入单包）", deps == [],
              f"{deps}")
        initial = open(os.path.join(out, "源代码/初始代码.t"),
                       encoding="utf-8").read()
        comps = [json.load(open(os.path.join(ROOT, model, "components",
                                             cid + ".json"), encoding="utf-8"))
                 for cid in lib["components"]]
        check(f"{model}: 初始代码展示全部 {len(comps)} 组件+点按计数",
              all(f": {c['name']}" in initial for c in comps)
              and "点按计数" in initial and "被单击" in initial)
        for carrier in carriers:
            apk = os.path.join(WORK, f"{model}-{carrier}.apk")
            r = build_apk(carrier, os.path.join(out, "源代码"),
                          os.path.join(out, "源代码/初始代码.t"), apk)
            check(f"{model}: 初始代码 {carrier} 编译",
                  r.returncode == 0 and os.path.getsize(apk) > 0,
                  f"{os.path.getsize(apk) if os.path.exists(apk) else 0} B")
        # 制作绳包：导出目录作工程根打包
        tlb = os.path.join(WORK, name + ".tlb")
        store = os.path.join(WORK, model + "-store")
        r = run([harness, out, tlb, store, name, lib["version"]])
        check(f"{model}: MakeTieLibPackage+InstallPackage",
              r.returncode == 0, r.stdout.strip().replace("\n", " "))
        entries = zipfile.ZipFile(tlb).namelist()
        check(f"{model}: .tlb 不含初始代码.t",
              "源代码/初始代码.t" not in entries, f"{sorted(entries)}")
        check(f"{model}: 单 .tlb 含内核+组件+字形+元数据",
              {"lib.json", "组件元数据.json", "绳包.json", "README.md",
               "源代码/内核.t", "源代码/字形.t",
               "源代码/组件.t"} <= set(entries), f"{sorted(entries)}")
        check(f"{model}: .tlb 不含备份/模型/说明/project.json",
              not any(e.startswith((".生成备份", "模型/", "绳包/"))
                      or e in ("说明.md", "project.json")
                      for e in entries), f"{sorted(entries)}")
        installed = os.path.join(store, "libs", name)
        if not os.path.isdir(installed):
            # FindLibDir 口径兜底：store 下找 lib.json 目录
            for dp, _, ns in os.walk(store):
                if "lib.json" in ns and os.path.basename(dp) == name:
                    installed = dp
        check(f"{model}: 安装目录无初始代码、有组件元数据",
              os.path.isfile(os.path.join(installed, "组件元数据.json"))
              and not os.path.exists(
                  os.path.join(installed, "源代码/初始代码.t")), installed)
        # 引用工程导入发现模拟（app.cpp: enabled ref + 组件元数据.json）
        ref_proj = os.path.join(WORK, model + "-ref")
        ref_lib = os.path.join(ref_proj, "绳包", name)
        shutil.copytree(installed, ref_lib)
        meta = json.load(open(os.path.join(ref_lib, "组件元数据.json"),
                              encoding="utf-8"))
        registry = meta.get("组件注册表", [])
        check(f"{model}: 调色板发现注册表 {len(registry)} 组件"
              f"（期望 {len(comps) + 1} 含根容器）",
              len(registry) == len(comps) + 1
              and os.path.isfile(os.path.join(ref_lib, "lib.json")))
        # 元数据瘦身（2026-12-26）：预览无顶点副本（顶点引用
        # 指组件.t）、通用属性抽公共表、场景库数据上提绘制库。
        slim_layers = [layer for entry in registry
                       for layer in entry.get("绘制预览", {})
                       .get("layers", [])]
        check(f"{model}: 元数据瘦身（顶点引用/公共属性/库数据上提）",
              bool(slim_layers)
              and all("points" not in layer for layer in slim_layers)
              and any("顶点引用" in layer for layer in slim_layers)
              and set(meta.get("公共属性schema", {})) == {"前段", "后段"}
              and all("公共属性段" in entry for entry in registry)
              and "tokens" in meta.get("绘制库", {})
              and all("tokens" not in entry.get("绘制预览", {})
                      for entry in registry))
        # 引用工程构建：入口引用首组件，绳包源不含初始代码
        first = comps[0]["name"]
        root_name = lib.get("root", {}).get("name", "根容器")
        entry = os.path.join(ref_proj, "源代码", "初始代码.t")
        os.makedirs(os.path.dirname(entry), exist_ok=True)
        open(entry, "w", encoding="utf-8").write(
            f"包名 示例.引用测试\n\n类 启动窗口 : 绘制窗口\n"
            f"\t@组件配置({{宽度=-1, 高度=-1}}, 根布局=真)\n"
            f"\t变量 主布局 : {root_name}\n\n"
            f"\t@组件配置({{宽度=240.0, 高度=64.0}}, 父布局=主布局)\n"
            f"\t变量 首组件 : {first}\n结束 类\n")
        apk = os.path.join(WORK, f"{model}-ref.apk")
        r = build_apk("activity", os.path.join(ref_lib, "源代码"),
                      entry, apk)
        check(f"{model}: 引用工程构建（只导入单包）",
              r.returncode == 0 and os.path.getsize(apk) > 0,
              f"{os.path.getsize(apk) if os.path.exists(apk) else 0} B")

    # 内嵌回退：--embed-kernel 单绳包自含（旧形态 8 文件）。
    embed_out = os.path.join(WORK, "embed", "minilib")
    r = run([sys.executable, os.path.join(ROOT, "tools/adapter_aster.py"),
             os.path.join(ROOT, "minilib"), embed_out, "--embed-kernel"])
    efiles = {os.path.relpath(os.path.join(dp, n), embed_out)
              for dp, _, ns in os.walk(embed_out) for n in ns}
    check("embed: 内嵌回退结构 8 文件（含内核.t）",
          r.returncode == 0 and efiles == EXPECTED | {"源代码/内核.t"},
          f"{sorted(efiles)}")
    apk = os.path.join(WORK, "embed-minilib.apk")
    r = build_apk("activity", os.path.join(embed_out, "源代码"),
                  os.path.join(embed_out, "源代码/初始代码.t"), apk)
    check("embed: 内嵌回退单绳包编译",
          r.returncode == 0 and os.path.getsize(apk) > 0,
          f"{os.path.getsize(apk) if os.path.exists(apk) else 0} B")

    print(f"\n{sum(RESULTS)}/{len(RESULTS)} 通过")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
