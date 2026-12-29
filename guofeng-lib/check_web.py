#!/usr/bin/env python3
"""国风 Web 库一致性：Node 跑 web/src/runtime.js evaluate，
与参考求值逐命令对照（全组件×状态 + 暗色 + 变体）。"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "..", "tools"))
import drawlib  # noqa: E402
from check_guofeng import match  # noqa: E402

NODE_SCRIPT = """
import { readFileSync } from "node:fs";
import { createLibrary } from %s;
const model = JSON.parse(readFileSync(%s, "utf8"));
const lib = createLibrary(model);
const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = cases.map(c => lib.evaluate(c.id, c.opts));
process.stdout.write(JSON.stringify(out));
"""


def main():
    pkg = drawlib.load_library(ROOT)
    lib, comps = pkg["library"], pkg["components"]
    cases = []
    for cid in lib["components"]:
        comp = comps[cid]
        for state in comp["states"]:
            cases.append({"id": cid, "opts": {"state": state}})
        cases.append({"id": cid, "opts": {"theme": "dark"}})
        cases.append({"id": cid, "opts": {"theme": "dark",
                                          "state": "selected"}})
        for axis in comp.get("variantAxes") or []:
            for value in axis["values"]:
                cases.append({"id": cid,
                              "opts": {"variants": {axis["id"]: value}}})
    runtime = os.path.join(ROOT, "web", "src", "runtime.js")
    model = os.path.join(ROOT, "web", "src", "model.json")
    with tempfile.TemporaryDirectory() as td:
        script = os.path.join(td, "run.mjs")
        cases_path = os.path.join(td, "cases.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NODE_SCRIPT % (json.dumps("file://" + runtime),
                                   json.dumps(model)))
        with open(cases_path, "w", encoding="utf-8") as f:
            json.dump(cases, f)
        r = subprocess.run(["node", script, cases_path],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL  node 运行", r.stderr[-2000:])
            return 1
        web_out = json.loads(r.stdout)
    for case, web_cmds in zip(cases, web_out):
        opts = dict(case["opts"])
        ref = drawlib.evaluate_package(pkg, case["id"], **opts)
        ok, detail = match(ref, web_cmds)
        if not ok:
            print(f"FAIL  web 求值一致 {case}  {detail}")
            return 1
    print(f"PASS  web 参考/运行时求值一致 {len(cases)} 例"
          "（13 组件×7 状态+暗色+变体）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
