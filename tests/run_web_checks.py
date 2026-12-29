#!/usr/bin/env python3
"""P4 Web 适配器一致性：Node 跑生成库 evaluate/行为，与参考求值逐命令
对照（坐标容差 0.01、颜色精确）；另跑假 Canvas mount 交互探针。
一键：python3 tests/run_web_checks.py（先生成 web-adapter/minilib-web）
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import adapter_web  # noqa: E402
import drawlib  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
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


def build_cases(package):
    cases = []
    for cid in package["library"]["components"]:
        comp = package["components"][cid]
        for state in ("normal", "pressed", "focused", "disabled",
                      "selected", "expanded", "hover"):
            cases.append({"id": cid, "opts": {"state": state}})
        cases.append({"id": cid, "opts": {"theme": "dark"}})
        w, h = comp["designSize"]
        cases.append({"id": cid, "opts": {"size": [w * 1.5, h * 0.75]}})
        for anim in comp.get("animations") or []:
            for progress in (0, 0.5, 1):
                cases.append({"id": cid, "opts": {
                    "animation": anim["id"], "progress": progress}})
    cases += [
        {"id": "cloud-button", "opts": {"variants": {"size": "large",
                                                     "tone": "quiet"}}},
        {"id": "cloud-button", "opts": {"variants": {"size": "compact"}}},
        {"id": "badge", "opts": {"variants": {"tone": "accent"},
                                 "state": "selected"}},
        {"id": "expand-panel", "opts": {"behaviorState":
                                        {"overlay": {"open": True},
                                         "select": {"selected": True,
                                                    "value": True}}}},
        {"id": "dialog-panel", "opts": {"behaviorState":
                                        {"overlay": {"open": True},
                                         "textEdit": {"text": "名称",
                                                      "caret": 2,
                                                      "selStart": 0,
                                                      "selEnd": 2}}}},
        {"id": "scroll-list", "opts": {"behaviorState":
                                       {"scroll": {"offset": [0, 120]}}}},
        {"id": "value-slider", "opts": {"properties": {"value": 73}}},
        {"id": "toggle-switch", "opts": {"properties": {"selected": True,
                                                        "onAmount": 1}}},
        {"id": "text-field", "opts": {"state": "focused",
                                      "behaviorState": {"textEdit": {
                                          "text": "nihao", "caret": 5,
                                          "selStart": 5, "selEnd": 5,
                                          "composing": {"start": 0,
                                                        "end": 5,
                                                        "text": "nihao"}}}}},
        {"id": "text-area", "opts": {"behaviorState": {"textEdit": {
            "text": "第一行\n第二行", "caret": 7, "selStart": 4,
            "selEnd": 7}}}},
        {"id": "cloud-button", "opts": {"behaviorState":
                                        {"root": {"keyboardHeight": 200}}}},
        {"id": "card", "opts": {"properties": {"title": "新标题"}}},
    ]
    return cases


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
 // fake canvas mount probe: toggle-switch tap + value-slider drag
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
 const handle=lib.mount(canvas,"toggle-switch",
   {autoplay:false,onEvent:e=>seen.push(e.event)});
 listeners.pointerdown({clientX:160,clientY:28,pointerId:1});
 listeners.pointerup({clientX:160,clientY:28,pointerId:1});
 out.mount={calls:calls.length,seen,
   selected:handle.behaviorState.select.selected};
 console.log(JSON.stringify(out));
});
"""


def main():
    out_dir = os.path.join(ROOT, "web-adapter", "minilib-web")
    adapter_web.generate(os.path.join(ROOT, "minilib"), out_dir)
    package = drawlib.load_library(os.path.join(ROOT, "minilib"))
    cases = build_cases(package)
    events = [
        {"id": "toggle-switch", "sequence": [{"type": "tap"},
                                             {"type": "select"}]},
        {"id": "badge", "sequence": [{"type": "select"}]},
        {"id": "value-slider", "sequence": [{"type": "value", "value": 73},
                                            {"type": "value",
                                             "point": [160, 36]}]},
        {"id": "scroll-list", "sequence": [{"type": "scroll",
                                            "offset": [0, 120]}]},
        {"id": "expand-panel", "sequence": [{"type": "overlayOpen"},
                                            {"type": "transition",
                                             "trigger": "toggle"}]},
        {"id": "list-row", "sequence": [{"type": "focusNext"},
                                        {"type": "gesture",
                                         "kind": "longPress"}]},
        {"id": "text-field", "sequence": [
            {"type": "compositionStart", "text": "ni"},
            {"type": "compositionUpdate", "text": "nihao"},
            {"type": "compositionCommit", "text": "你好"},
            {"type": "textInsert", "text": "世界"},
            {"type": "undo"}, {"type": "submit"}]},
        {"id": "text-area", "sequence": [
            {"type": "textInsert", "text": "abcd"},
            {"type": "setSelection", "start": 1, "end": 3},
            {"type": "clipboard", "op": "copy"},
            {"type": "clipboard", "op": "paste", "text": "XY"}]},
    ]
    index_url = json.dumps("file://" + os.path.join(
        out_dir, "src", "index.js"))
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_RUNNER % index_url],
        input=json.dumps({"cases": cases, "events": events}),
        capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        check("node 运行生成库", False, proc.stderr[-2000:])
        print(f"{sum(ok for _, ok in RESULTS)}/{len(RESULTS)}")
        return 1
    result = json.loads(proc.stdout)

    for case, got in zip(cases, result["evaluates"]):
        cid, opts = case["id"], dict(case["opts"])
        py_opts = {}
        if "state" in opts:
            py_opts["state"] = opts["state"]
        if "theme" in opts:
            py_opts["theme"] = opts["theme"]
        if "size" in opts:
            py_opts["size"] = tuple(opts["size"])
        if "animation" in opts:
            py_opts["animation"] = opts["animation"]
            py_opts["progress"] = opts["progress"]
        if "variants" in opts:
            py_opts["variants"] = opts["variants"]
        if "properties" in opts:
            py_opts["properties"] = opts["properties"]
        if "behaviorState" in opts:
            py_opts["behavior_state"] = opts["behaviorState"]
        expected = drawlib.evaluate_package(package, cid, **py_opts)
        if "error" in got:
            check(f"evaluate {cid} {opts}", False, got["error"])
            continue
        ok, detail = match(expected, got["commands"])
        check(f"evaluate {cid} {json.dumps(opts, ensure_ascii=False)}",
              ok, detail)

    for spec, got in zip(events, result["events"]):
        comp = package["components"][spec["id"]]
        state = drawlib.behavior_initial_state(comp)
        emitted = []
        for event in spec["sequence"]:
            state, em, _ann = drawlib.apply_behavior_event(
                comp, state, event)
            emitted.extend(em)
        ok, detail = match(state, got["state"])
        check(f"behavior state {spec['id']}", ok, detail)
        ok, detail = match(emitted, got["emitted"])
        check(f"behavior emitted {spec['id']}", ok, detail)

    mount = result["mount"]
    check("mount 假 Canvas 绘制调用", mount["calls"] > 20,
          str(mount))
    check("mount 点按切换开关", mount["selected"] is True, str(mount))
    check("mount 事件回调", "clicked" in mount["seen"], str(mount))

    report = adapter_web.capability_report(package["library"])
    check("能力矩阵 required 无缺失", not report["missingRequired"],
          str(report["missingRequired"]))
    check("能力矩阵 optional 无缺失", not report["missingOptional"],
          str(report["missingOptional"]))
    completeness = drawlib.completeness(
        package["library"], package["components"],
        target_capabilities=set(adapter_web.CAPABILITIES),
        target_primitives=set(adapter_web.PRIMITIVES),
        migrated_escape_hatches=set())
    blocking = [i for i in completeness if i["severity"] == "blocking"]
    check("完整性 blocking=0", not blocking, str(blocking))
    check("完整性 warning 具名（逃生口未迁移）",
          all(i["code"] == "unmigrated-escape-hatch"
              for i in completeness), str(completeness))

    passed = sum(ok for _, ok in RESULTS)
    print(f"\n{passed}/{len(RESULTS)} PASS")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
