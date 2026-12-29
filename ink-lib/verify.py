#!/usr/bin/env python3
"""水墨 UI 库一致性验证（主机侧，不碰真机）。

1) validate + completeness（带 Web 目标能力/原语面）零问题；
2) 假适配器独立求值 vs 参考求值逐命令对照（容差 0.01，颜色精确）：
   全组件 × 七状态 + 暗色 + 变体 + 动画进度 + 行为状态面；
3) Web 生成库 Node evaluate vs 参考求值同口径对照；
4) 行为事件冒烟：开关切换/滑杆拖值/搜索组词提交/对话框浮层/单选/下拉展开点选收起。
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "tools"))
import adapter_fake  # noqa: E402
import adapter_web  # noqa: E402
import drawlib  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  {detail}" if detail and not ok else ""))


def match(a, b, tol=0.01, path=""):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        return (True, "") if abs(a - b) <= tol else \
            (False, f"{path}: {a} vs {b}")
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False, f"{path} 长度 {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            ok, d = match(x, y, tol, f"{path}[{i}]")
            if not ok:
                return ok, d
        return True, ""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return False, f"{path} 键 {sorted(a)} != {sorted(b)}"
        for k in a:
            ok, d = match(a[k], b[k], tol, f"{path}.{k}")
            if not ok:
                return ok, d
        return True, ""
    return (True, "") if a == b else (False, f"{path}: {a!r} != {b!r}")


def build_cases(pkg):
    cases = []
    for cid in pkg["library"]["components"]:
        comp = pkg["components"][cid]
        for state in ("normal", "hover", "focused", "pressed", "selected",
                      "expanded", "disabled"):
            cases.append((cid, {"state": state}))
        cases.append((cid, {"theme": "dark"}))
        cases.append((cid, {"state": ["selected", "expanded"],
                            "theme": "dark"}))
        w, h = comp["designSize"]
        cases.append((cid, {"size": [w * 1.5, h * 0.75]}))
        for axis in comp.get("variantAxes") or []:
            for value in axis["values"]:
                cases.append((cid, {"variants": {axis["id"]: value}}))
        for anim in comp.get("animations") or []:
            for progress in (0, 0.5, 1):
                cases.append((cid, {"animation": anim["id"],
                                    "progress": progress}))
    cases += [
        ("ink-switch", {"state": ["selected", "expanded"],
                        "properties": {"onAmount": 1, "selected": True}}),
        ("ink-slider", {"properties": {"value": 73}}),
        ("ink-progress", {"properties": {"value": 30}}),
        ("ink-dialog", {"behavior_state": {"overlay": {"open": True}},
                        "properties": {"expanded": True,
                                       "expandProgress": 1}}),
        ("ink-list", {"behavior_state": {"scroll": {"offset": [0, 56]}}}),
        ("ink-search", {"state": "focused",
                        "behavior_state": {"textEdit": {
                            "text": "shanshui", "caret": 8, "selStart": 0,
                            "selEnd": 8,
                            "composing": {"start": 0, "end": 8,
                                          "text": "shanshui"}}}}),
        ("ink-button", {"behavior_state": {"root": {"keyboardHeight": 200}}}),
        ("ink-card", {"properties": {"title": "墨竹图"}}),
        ("ink-dropdown", {"state": ["selected", "expanded"],
                          "behavior_state": {"overlay": {"open": True}},
                          "properties": {"expanded": True,
                                         "expandProgress": 1,
                                         "value": "人物"}}),
    ]
    return cases


def web_cases(cases):
    """参考 kwargs -> Web runtime opts（camelCase）。"""
    out = []
    for cid, kw in cases:
        opts = {}
        if "state" in kw:
            opts["state"] = kw["state"]
        if "theme" in kw:
            opts["theme"] = kw["theme"]
        if "size" in kw:
            opts["size"] = kw["size"]
        if "variants" in kw:
            opts["variants"] = kw["variants"]
        if "animation" in kw:
            opts["animation"] = kw["animation"]
        if "progress" in kw:
            opts["progress"] = kw["progress"]
        if "properties" in kw:
            opts["properties"] = kw["properties"]
        if "behavior_state" in kw:
            opts["behaviorState"] = kw["behavior_state"]
        out.append({"id": cid, "opts": opts})
    return out


NODE_RUNNER = """
import lib from %s;
let input="";process.stdin.on("data",d=>input+=d);
process.stdin.on("end",()=>{
 const req=JSON.parse(input),out=[];
 for(const c of req){
   try{out.push({commands:lib.evaluate(c.id,c.opts)});}
   catch(e){out.push({error:String(e.message||e)});}}
 console.log(JSON.stringify(out));});
"""


def main():
    pkg = drawlib.load_library(ROOT)
    lib, comps = pkg["library"], pkg["components"]
    check("validate 零问题", drawlib.validate(lib, comps) == [])
    issues = drawlib.completeness(
        lib, comps, target_capabilities=set(adapter_web.CAPABILITIES),
        target_primitives=set(adapter_web.PRIMITIVES),
        migrated_escape_hatches=set())
    check("completeness 零 blocking/warning", issues == [],
          json.dumps(issues, ensure_ascii=False)[:400])

    cases = build_cases(pkg)
    refs = []
    fake_ok, fake_detail = True, ""
    for cid, kw in cases:
        ref = drawlib.evaluate_package(pkg, cid, **kw)
        refs.append(ref)
        got = adapter_fake.evaluate_fake(lib, comps[cid],
                                         components=comps, **kw)
        ok, detail = match(ref, got)
        if not ok:
            fake_ok, fake_detail = False, f"{cid} {kw}: {detail}"
            break
    check(f"假适配器一致性 {len(cases)} 例", fake_ok, fake_detail)

    web_index = os.path.join(ROOT, "web", "src", "index.js")
    if os.path.isfile(web_index):
        runner = NODE_RUNNER % json.dumps("file://" + web_index)
        r = subprocess.run(["node", "--input-type=module", "-e", runner],
                           input=json.dumps(web_cases(cases)),
                           capture_output=True, text=True)
        if r.returncode != 0:
            check("Web Node 一致性", False, r.stderr[-400:])
        else:
            outs = json.loads(r.stdout)
            web_ok, web_detail = True, ""
            for (cid, kw), ref, got in zip(cases, refs, outs):
                if "error" in got:
                    web_ok, web_detail = False, f"{cid} {kw}: {got['error']}"
                    break
                ok, detail = match(ref, got["commands"])
                if not ok:
                    web_ok, web_detail = False, f"{cid} {kw}: {detail}"
                    break
            check(f"Web Node 一致性 {len(cases)} 例", web_ok, web_detail)
    else:
        check("Web Node 一致性（web/ 未导出）", False)

    # 行为事件冒烟（参考纯函数）
    def run_events(cid, events):
        state = drawlib.behavior_initial_state(comps[cid])
        emitted = []
        for ev in events:
            state, em, _ann = drawlib.apply_behavior_event(
                comps[cid], state, ev)
            emitted += em
        return state, emitted

    state, em = run_events("ink-switch", [{"type": "select"}])
    check("开关切换事件", bool(em) and
          state.get("select", {}).get("selected") in (True, 1),
          json.dumps(state, ensure_ascii=False)[:200])
    state, em = run_events("ink-slider",
                           [{"type": "value", "value": 73}])
    check("滑杆拖值事件", bool(em), json.dumps(em, ensure_ascii=False)[:200])
    state, em = run_events("ink-search", [
        {"type": "compositionStart"},
        {"type": "compositionUpdate", "text": "shanshui"},
        {"type": "compositionCommit", "text": "山水"},
        {"type": "submit"}])
    check("搜索组词上屏+提交",
          state.get("textEdit", {}).get("text") == "山水"
          and any(e.get("event") == "submitted" for e in em),
          json.dumps([state, em], ensure_ascii=False)[:300])
    state, em = run_events("ink-dialog", [{"type": "overlayOpen"}])
    check("对话框浮层打开",
          state.get("overlay", {}).get("open") is True,
          json.dumps(state, ensure_ascii=False)[:200])
    state, em = run_events("ink-radio", [{"type": "select"}])
    check("单选选中事件", bool(em), json.dumps(em, ensure_ascii=False)[:200])
    # 下拉：展开 -> 点选人物（单选组回写 value）-> 外点/返回收起
    state, em = run_events("ink-dropdown", [
        {"type": "overlayOpen"},
        {"type": "select", "behavior": "opt2"},
        {"type": "key", "key": "escape"}])
    check("下拉展开点选收起",
          state.get("opt2", {}).get("value") == "人物"
          and state.get("overlay", {}).get("open") is False
          and any(e.get("event") == "valueChanged" for e in em),
          json.dumps([state, em], ensure_ascii=False)[:300])

    print(f"{sum(RESULTS)}/{len(RESULTS)} PASS")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
