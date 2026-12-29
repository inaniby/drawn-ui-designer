#!/usr/bin/env python3
"""手绘库一致性验证：validate/completeness 零 blocking+warning；
参考求值 vs 假适配器独立求值 vs Web 生成库（Node）逐命令对照
（坐标容差 0.01、颜色精确）；行为事件序列三方对照；Web mount 探针。
一键：python3 handdrawn-lib/verify.py（先导出 web/ 与 rope/ 见 README）
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "handdrawn-lib")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import adapter_fake  # noqa: E402
import adapter_web  # noqa: E402
import drawlib  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    if not ok:
        print(f"FAIL  {name}  {detail}")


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


def build_cases(package):
    cases = []
    for cid in package["library"]["components"]:
        comp = package["components"][cid]
        for state in ("normal", "hover", "focused", "pressed", "selected",
                      "expanded", "disabled"):
            cases.append({"id": cid, "opts": {"state": state}})
        cases.append({"id": cid, "opts": {"theme": "dark"}})
        w, h = comp["designSize"]
        cases.append({"id": cid, "opts": {"size": [w * 1.5, h * 0.75]}})
        for anim in comp.get("animations") or []:
            for progress in (0, 0.5, 1):
                cases.append({"id": cid, "opts": {
                    "animation": anim["id"], "progress": progress}})
        for axis in comp.get("variantAxes") or []:
            for value in axis["values"]:
                cases.append({"id": cid, "opts": {
                    "variants": {axis["id"]: value}}})
    cases += [
        {"id": "hand-switch", "opts": {"state": "selected", "properties": {
            "selected": True, "onAmount": 1}}},
        {"id": "hand-slider", "opts": {"properties": {"value": 30,
                                                      "valueText": "30"}}},
        {"id": "hand-progress", "opts": {"properties": {"value": 45,
                                                        "valueText": "45%"}}},
        {"id": "hand-dialog", "opts": {"behaviorState": {
            "overlay": {"open": True},
            "select": {"selected": True, "value": True}},
            "properties": {"expanded": True, "expandProgress": 1}}},
        {"id": "hand-list", "opts": {"behaviorState": {
            "scroll": {"offset": [0, 16]}}}},
        {"id": "search-box", "opts": {"state": "focused", "behaviorState": {
            "textEdit": {"text": "shouhui", "caret": 7, "selStart": 7,
                         "selEnd": 7, "composing": {"start": 0, "end": 7,
                                                    "text": "shouhui"}}}}},
        {"id": "hand-card", "opts": {"properties": {"title": "新标题"}}},
        {"id": "bottom-nav", "opts": {"behaviorState": {
            "root": {"keyboardHeight": 200}}}},
        {"id": "dropdown", "opts": {"state": "expanded", "behaviorState": {
            "overlay": {"open": True},
            "select": {"selected": "纸飞机", "value": "纸飞机"}},
            "properties": {"text": "纸飞机", "value": "纸飞机",
                           "expanded": True, "expandProgress": 1}}},
    ]
    return cases


EVENTS = [
    {"id": "hand-switch", "sequence": [{"type": "tap"},
                                       {"type": "select"}]},
    {"id": "hand-button", "sequence": [{"type": "tap"},
                                       {"type": "focusNext"}]},
    {"id": "hand-slider", "sequence": [{"type": "value", "value": 30},
                                       {"type": "value",
                                        "point": [160, 52]}]},
    {"id": "hand-progress", "sequence": [{"type": "tap"}]},
    {"id": "choice-group", "sequence": [
        {"type": "select", "behavior": "checkSelect"},
        {"type": "focusNext"}]},
    {"id": "hand-dialog", "sequence": [{"type": "overlayOpen"},
                                       {"type": "transition",
                                        "trigger": "toggle"},
                                       {"type": "overlayClose"}]},
    {"id": "hand-list", "sequence": [{"type": "scroll", "offset": [0, 16]},
                                     {"type": "gesture",
                                      "kind": "longPress"}]},
    {"id": "search-box", "sequence": [
        {"type": "compositionStart", "text": "shou"},
        {"type": "compositionUpdate", "text": "shouhui"},
        {"type": "compositionCommit", "text": "手绘"},
        {"type": "textInsert", "text": "组件"},
        {"type": "undo"}, {"type": "submit"}]},
    {"id": "bottom-nav", "sequence": [{"type": "select", "value": "discover"},
                                       {"type": "focusNext"}]},
    {"id": "hand-badge", "sequence": [{"type": "select"}]},
    {"id": "dropdown", "sequence": [{"type": "overlayOpen"},
                                    {"type": "select", "value": "星星贴纸"},
                                    {"type": "overlayClose"},
                                    {"type": "focusNext"},
                                    {"type": "transition",
                                     "trigger": "toggle"}]},
]

NODE_RUNNER = """
import lib from %s;
let input="";process.stdin.on("data",d=>input+=d);
process.stdin.on("end",()=>{
 const req=JSON.parse(input),out={evaluates:[],events:[],mount:null};
 for(const c of req.cases){
   try{out.evaluates.push({commands:lib.evaluate(c.id,c.opts)});}
   catch(e){out.evaluates.push({error:String(e.message||e)});}}
 for(const ev of req.events){
   let state=lib.behaviorInitialState(ev.id);const emitted=[];
   for(const event of ev.sequence){
     const r=lib.applyEvent(ev.id,state,event);
     state=r.state;emitted.push(...r.emitted);}
   out.events.push({state,emitted});}
 const calls=[];
 const ctx=new Proxy({canvas:null,measureText:t=>({width:[...t].length*8}),
   createLinearGradient:()=>({addColorStop(){}}),
   createRadialGradient:()=>({addColorStop(){}})},
   {get:(o,k)=>k in o?o[k]:(...a)=>{calls.push(k);},
    set:(o,k,v)=>{o[k]=v;return true;}});
 const listeners={};
 const canvas={style:{},width:0,height:0,getContext:()=>ctx,
   setAttribute(){},addEventListener:(n,f)=>listeners[n]=f,
   removeEventListener(){},getBoundingClientRect:()=>({left:0,top:0,
   width:320,height:56}),setPointerCapture(){}};
 ctx.canvas=canvas;
 const seen=[];
 const handle=lib.mount(canvas,"hand-switch",
   {autoplay:false,onEvent:e=>seen.push(e.event)});
 listeners.pointerdown({clientX:160,clientY:28,pointerId:1});
 listeners.pointerup({clientX:160,clientY:28,pointerId:1});
 out.mount={calls:calls.length,seen,
   selected:handle.behaviorState.select.selected};
 console.log(JSON.stringify(out));
});
"""


def py_opts(opts):
    out = {}
    if "state" in opts:
        out["state"] = opts["state"]
    if "theme" in opts:
        out["theme"] = opts["theme"]
    if "size" in opts:
        out["size"] = tuple(opts["size"])
    if "animation" in opts:
        out["animation"] = opts["animation"]
        out["progress"] = opts["progress"]
    if "variants" in opts:
        out["variants"] = opts["variants"]
    if "properties" in opts:
        out["properties"] = opts["properties"]
    if "behaviorState" in opts:
        out["behavior_state"] = opts["behaviorState"]
    return out


def main():
    package = drawlib.load_library(LIB)
    library, components = package["library"], package["components"]
    issues = drawlib.validate(library, components)
    check("validate 零问题", not issues, str(issues[:3]))
    comp_issues = drawlib.completeness(library, components)
    check("completeness 零 blocking+warning", not comp_issues,
          str(comp_issues[:3]))
    web_issues = drawlib.completeness(
        library, components,
        target_capabilities=set(adapter_web.CAPABILITIES),
        target_primitives=set(adapter_web.PRIMITIVES),
        migrated_escape_hatches=set())
    check("completeness(Web 目标) 零问题", not web_issues,
          str(web_issues[:3]))

    cases = build_cases(package)
    # 参考 vs 假适配器
    for case in cases:
        cid, opts = case["id"], py_opts(case["opts"])
        expected = drawlib.evaluate_package(package, cid, **opts)
        got = adapter_fake.evaluate_fake(
            library, components[cid], components=components, **opts)
        ok, detail = match(expected, got)
        check(f"fake evaluate {cid} {case['opts']}", ok, detail)
    for spec in EVENTS:
        comp = components[spec["id"]]
        state = drawlib.behavior_initial_state(comp)
        fstate = adapter_fake.behavior_initial_state(comp)
        emitted, femitted = [], []
        for event in spec["sequence"]:
            state, em, _ = drawlib.apply_behavior_event(comp, state, event)
            fstate, fem, _ = adapter_fake.apply_behavior_event(
                comp, fstate, event)
            emitted.extend(em)
            femitted.extend(fem)
        ok, detail = match(state, fstate)
        check(f"fake behavior state {spec['id']}", ok, detail)
        ok, detail = match(emitted, femitted)
        check(f"fake behavior emitted {spec['id']}", ok, detail)

    # Web 生成库（Node）
    out_dir = os.path.join(LIB, "web")
    adapter_web.generate(LIB, out_dir)
    index_url = json.dumps("file://" + os.path.join(
        out_dir, "src", "index.js"))
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_RUNNER % index_url],
        input=json.dumps({"cases": cases, "events": EVENTS}),
        capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        check("node 运行 Web 生成库", False, proc.stderr[-2000:])
    else:
        result = json.loads(proc.stdout)
        for case, got in zip(cases, result["evaluates"]):
            cid = case["id"]
            expected = drawlib.evaluate_package(
                package, cid, **py_opts(case["opts"]))
            if "error" in got:
                check(f"web evaluate {cid}", False, got["error"])
                continue
            ok, detail = match(expected, got["commands"])
            check(f"web evaluate {cid} {case['opts']}", ok, detail)
        for spec, got in zip(EVENTS, result["events"]):
            comp = components[spec["id"]]
            state = drawlib.behavior_initial_state(comp)
            emitted = []
            for event in spec["sequence"]:
                state, em, _ = drawlib.apply_behavior_event(
                    comp, state, event)
                emitted.extend(em)
            ok, detail = match(state, got["state"])
            check(f"web behavior state {spec['id']}", ok, detail)
            ok, detail = match(emitted, got["emitted"])
            check(f"web behavior emitted {spec['id']}", ok, detail)
        mount = result["mount"]
        check("web mount 绘制调用", mount["calls"] > 20, str(mount))
        check("web mount 点按切换开关", mount["selected"] is True,
              str(mount))
        check("web mount 事件回调", "clicked" in mount["seen"], str(mount))
    report = adapter_web.capability_report(library)
    check("Web 能力 required 无缺失", not report["missingRequired"],
          str(report["missingRequired"]))
    check("Web 能力 optional 无缺失", not report["missingOptional"],
          str(report["missingOptional"]))

    passed = sum(RESULTS)
    print(f"{passed}/{len(RESULTS)} PASS "
          f"(cases={len(cases)} events={len(EVENTS)})")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
