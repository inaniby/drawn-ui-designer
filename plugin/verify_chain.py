#!/usr/bin/env python3
"""UI设计工程插件全链主机验证（任务 B）。

按插件清单模板 files 声明模拟宿主创建工程（{{key}} 替换，口径同
宿主 CopyTemplateFiles：未知键原样保留）→ 模型过 tools/drawlib.py
validate+completeness → tools/adapter_aster.py 导出绳包（带
lib.json，核 绳包.json 清单哈希）→ 绳包被引用工程构建（aster
build-t-apk，示例档双载体、空白档安卓窗口）→ 一致性套件抽跑
（tests/run_checks.py 全量）。计数如实报，任一失败退出码非零。

用法: python3 verify_chain.py [--keep]   产物在 plugin/chain-out/
aster 口径同 judge-bundle-p1/build-sample.sh（drawn-p0 worktree）。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugin", "tiehuxer.ui-designer")
OUT = os.path.join(ROOT, "plugin", "chain-out")
WT = os.path.expanduser("~/workspace/worktrees/drawn-p0-20261225")
ASTER = os.path.join(WT, "build", "aster")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail else ""))


def subst(text, fields):
    return re.sub(r"\{\{([^{}]+)\}\}",
                  lambda m: fields.get(m.group(1), m.group(0)), text)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def create_project(template, fields, dest):
    """模拟宿主创建：模板 files 拷贝 + {{key}} 替换（内容与 target）。"""
    written = []
    for f in template["files"]:
        src = os.path.join(PLUGIN, f["source"])
        target = subst(f["target"], fields)
        data = open(src, "rb").read()
        if f.get("substitute", True) and b"\0" not in data:
            data = subst(data.decode("utf-8"), fields).encode("utf-8")
        path = os.path.join(dest, target)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(data)
        written.append(target)
    return written


def build_apk(carrier, main_t, extra_t, rope_dir, out_apk):
    lib = sorted(
        os.path.join(dp, n)
        for dp, _, ns in os.walk(os.path.join(WT, "stdlib-t"))
        for n in ns if n.endswith(".t"))
    rope = [os.path.join(rope_dir, "源代码", n)
            for n in ("内核.t", "字形.t", "组件.t")]
    cmd = [ASTER, "build-t-apk", "--carrier", carrier,
           "--placeholder-externals", "--runtime-dir",
           os.path.join(WT, "src", "runtime"),
           "--package", "com.example.ui_design_chain",
           *lib, *rope, main_t, *extra_t, "-o", out_apk]
    r = run(cmd)
    return r, len(lib)


def main():
    keep = "--keep" in sys.argv
    manifest = json.load(open(os.path.join(
        PLUGIN, "META-INF", "program.json"), encoding="utf-8"))
    mgr = next(e for e in manifest["extension"]
               if e["point"] == "project.manager")
    ptype = mgr["project_type"]
    check("清单 project_type", ptype["identifier"] == "tiehuxer.ui-design"
          and ptype["category"] == "library", ptype["identifier"])
    check("清单 designer_surface",
          mgr.get("designer_surface") == {"kind": "drawlib",
                                          "title": "设计组件",
                                          "model_dir": "模型"})
    defaults = {f["key"]: f.get("default", "")
                for f in ptype["create_fields"] if f["kind"] == "text"}

    if os.path.isdir(OUT) and not keep:
        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)

    for template in ptype["templates"]:
        tid = template["id"]
        fields = dict(defaults)
        fields.update({
            "project_name": f"链路验证-{tid}",
            "library_name": "链路验证库" if tid == "example" else "空白链路库",
            "library_id": "chainlib" if tid == "example" else "blanklib",
            "template_id": tid,
            "project_type": ptype["identifier"],
        })
        proj = os.path.join(OUT, tid)
        written = create_project(template, fields, proj)
        leftover = [w for w in written
                    if "{{" in open(os.path.join(proj, w),
                                    encoding="utf-8").read()]
        check(f"{tid}: 创建工程 {len(written)} 文件无残留占位",
              not leftover, f"leftover={leftover}")
        model = os.path.join(proj, "模型")
        lib = json.load(open(os.path.join(model, "library.json"),
                             encoding="utf-8"))
        check(f"{tid}: 库名/标识替换生效",
              lib["name"] == fields["library_name"]
              and lib["id"] == fields["library_id"],
              f"{lib['name']}/{lib['id']}")

        for sub in ("validate", "completeness"):
            r = run([sys.executable,
                     os.path.join(ROOT, "tools", "drawlib.py"), sub, model])
            issues = json.loads(r.stdout) if r.stdout.strip() else []
            blocking = [i for i in issues
                        if i.get("severity") == "blocking"]
            if sub == "validate":
                check(f"{tid}: drawlib validate {len(issues)} 问题",
                      r.returncode == 0 and not issues,
                      json.dumps(issues, ensure_ascii=False)[:300])
            else:
                check(f"{tid}: completeness blocking={len(blocking)} "
                      f"warning={len(issues) - len(blocking)}",
                      r.returncode == 0 and not blocking,
                      json.dumps(blocking, ensure_ascii=False)[:300])

        rope = os.path.join(proj, "导出", "绳包", fields["library_name"])
        r = run([sys.executable,
                 os.path.join(ROOT, "tools", "adapter_aster.py"),
                 model, rope])
        check(f"{tid}: adapter_aster 导出", r.returncode == 0,
              (r.stdout + r.stderr).strip()[:300])
        need = ["lib.json", "绳包.json", "组件元数据.json", "README.md",
                "源代码/内核.t", "源代码/字形.t", "源代码/组件.t",
                "源代码/初始代码.t"]  # 测试入口，制作绳包打包排除
        missing = [n for n in need
                   if not os.path.isfile(os.path.join(rope, n))]
        check(f"{tid}: 绳包文件齐 {len(need) - len(missing)}/{len(need)}",
              not missing, f"missing={missing}")
        rope_manifest = json.load(open(os.path.join(rope, "绳包.json"),
                                       encoding="utf-8"))
        bad_hash = []
        for entry in rope_manifest["files"]:
            data = open(os.path.join(rope, entry["path"]), "rb").read()
            if hashlib.sha256(data).hexdigest() != entry["sha256"] \
                    or len(data) != entry["bytes"]:
                bad_hash.append(entry["path"])
        check(f"{tid}: 绳包.json 清单哈希 "
              f"{len(rope_manifest['files']) - len(bad_hash)}/"
              f"{len(rope_manifest['files'])}", not bad_hash,
              f"bad={bad_hash}")
        lib_json = json.load(open(os.path.join(rope, "lib.json"),
                                  encoding="utf-8"))
        check(f"{tid}: lib.json 引用标记",
              lib_json["name"] == fields["library_name"]
              and lib_json["project"] == "绘制." + fields["library_id"],
              json.dumps(lib_json, ensure_ascii=False))

        # 引用工程构建：示例档复用 sample-app 口径（main+逃生口），
        # 空白档最小引用（根容器+起始按钮+被单击）。
        if tid == "example":
            main_t = os.path.join(ROOT, "sample-app", "main.t")
            extra = [os.path.join(ROOT, "sample-app", "逃生口.t")]
            carriers = ("activity", "native")
        else:
            main_t = os.path.join(proj, "引用样本.t")
            open(main_t, "w", encoding="utf-8").write(
                "包名 示例.空白链路\n\n"
                "类 启动窗口 : 绘制窗口\n"
                "\t@组件配置({宽度=-1, 高度=-1}, 根布局=真)\n"
                "\t变量 主布局 : 根容器\n\n"
                "\t@组件配置({文字=[[点我]]}, 父布局=主布局)\n"
                "\t变量 起始钮 : 起始按钮\n\n"
                "\t事件 起始钮:被单击()\n"
                "\t\t起始钮.文字 = [[已点]]\n"
                "\t结束 事件\n"
                "结束 类\n")
            extra = []
            carriers = ("activity",)
        for carrier in carriers:
            apk = os.path.join(OUT, f"{tid}-{carrier}.apk")
            r, nlib = build_apk(carrier, main_t, extra, rope, apk)
            if r.returncode == 0 and os.path.isfile(apk):
                data = open(apk, "rb").read()
                digest = hashlib.sha256(data).hexdigest()
                named = os.path.join(
                    OUT, f"{tid}-{carrier}-{digest[:8]}.apk")
                shutil.copyfile(apk, named)
                check(f"{tid}: aster 构建 {carrier}（基本库 {nlib} 文件）",
                      True, f"{os.path.basename(named)} "
                            f"{len(data)} B sha256={digest}")
            else:
                check(f"{tid}: aster 构建 {carrier}", False,
                      (r.stdout + r.stderr).strip()[-500:])

    r = run([sys.executable, os.path.join(ROOT, "tests", "run_checks.py")])
    tail = [ln for ln in r.stdout.splitlines() if "通过" in ln]
    check("一致性套件 tests/run_checks.py", r.returncode == 0,
          tail[-1].strip() if tail else (r.stdout + r.stderr)[-300:])

    passed = sum(1 for _, ok in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} 通过")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
