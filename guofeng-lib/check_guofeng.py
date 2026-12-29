#!/usr/bin/env python3
"""国风库一致性检查：validate/completeness 零 blocking +
参考求值 vs 假适配器逐命令对照（全组件×状态×亮暗×变体）+
行为事件对照（点按/开关/滑杆 scrub/单选/浮层/搜索输入）。"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "..", "tools"))
import adapter_fake  # noqa: E402
import drawlib  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}"
          + (f"  {detail}" if detail and not ok else ""))


def match(a, b, tol=0.01, path="cmd"):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol, f"{path}: {a} != {b}"
    if type(a) is not type(b) and not (isinstance(a, (int, float))
                                       and isinstance(b, (int, float))):
        return False, f"{path}: {a!r} != {b!r}"
    if isinstance(a, dict):
        if set(a) != set(b):
            return False, f"{path} keys {sorted(a)} != {sorted(b)}"
        for k in a:
            ok, d = match(a[k], b[k], tol, f"{path}.{k}")
            if not ok:
                return ok, d
        return True, ""
    if isinstance(a, list):
        if len(a) != len(b):
            return False, f"{path} len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            ok, d = match(x, y, tol, f"{path}[{i}]")
            if not ok:
                return ok, d
        return True, ""
    return a == b, f"{path}: {a!r} != {b!r}"


def main():
    pkg = drawlib.load_library(ROOT)
    lib, comps = pkg["library"], pkg["components"]
    check("validate 零错误", drawlib.validate(lib, comps) == [],
          str(drawlib.validate(lib, comps)))
    issues = drawlib.completeness(
        lib, comps, target_capabilities=adapter_fake.CAPABILITIES,
        target_primitives={"tap", "press", "focus", "layout", "scroll",
                           "select", "valueDrag", "gesture", "overlay",
                           "rootContainer", "textEdit"},
        migrated_escape_hatches=set())
    blocking = [i for i in issues if i["severity"] == "blocking"]
    check(f"completeness 零 blocking（warning {len(issues) - len(blocking)}）",
          not blocking, str(blocking))
    check("13 组件", len(lib["components"]) == 13, str(lib["components"]))

    cases = 0
    for cid in lib["components"]:
        comp = comps[cid]
        variant_sets = [None]
        for axis in comp.get("variantAxes") or []:
            variant_sets += [{axis["id"]: v} for v in axis["values"]]
        for theme in ("light", "dark"):
            for state in comp["states"]:
                for variants in variant_sets:
                    kw = {"theme": theme, "state": state}
                    if variants:
                        kw["variants"] = variants
                    ref = drawlib.evaluate_package(pkg, cid, **kw)
                    fake = adapter_fake.evaluate_fake(
                        lib, comp, components=comps, **kw)
                    ok, detail = match(ref, fake)
                    cases += 1
                    if not ok:
                        check(f"求值一致 {cid} {kw}", False, detail)
                        print(f"\n{sum(RESULTS)}/{len(RESULTS)} 通过"
                              f"（求值用例 {cases}）")
                        return 1
    check(f"参考/假适配器求值一致 {cases} 例"
          "（13 组件×7 状态×亮暗×变体）", True)

    # 行为事件对照：同一事件序列喂参考与假适配器，状态+emitted 全等
    scenarios = {
        "guofeng-button": [{"type": "tap"}],
        "guofeng-switch": [{"type": "tap"}, {"type": "tap"}],
        "guofeng-slider": [{"type": "value", "value": 42},
                           {"type": "value", "point": [180, 41]}],
        "guofeng-radio": [{"type": "select", "item": "乌镇"},
                          {"type": "select", "item": "西湖"}],
        "guofeng-dialog": [{"type": "overlayClose"},
                           {"type": "overlayOpen"},
                           {"type": "key", "key": "back"}],
        "guofeng-search": [{"type": "textInsert", "text": "西湖"},
                           {"type": "submit"}],
        "guofeng-tabbar": [{"type": "select", "item": "发现"}],
        "guofeng-badge": [{"type": "tap"}],
        "guofeng-list-row": [{"type": "tap"},
                             {"type": "gesture", "kind": "longPress"}],
        "guofeng-dropdown": [{"type": "overlayOpen"},
                             {"type": "select", "behavior": "optionSelect",
                              "item": "乌镇"},
                             {"type": "overlayClose"},
                             {"type": "overlayOpen"},
                             {"type": "key", "key": "back"}],
    }
    event_cases = 0
    for cid, events in scenarios.items():
        comp = comps[cid]
        ref_state = drawlib.behavior_initial_state(comp)
        fake_state = adapter_fake.behavior_initial_state(comp)
        ok, detail = match(ref_state, fake_state)
        check(f"行为初始状态一致 {cid}", ok, detail)
        for event in events:
            ref = drawlib.apply_behavior_event(
                comp, copy.deepcopy(ref_state), copy.deepcopy(event))
            fake = adapter_fake.apply_behavior_event(
                comp, copy.deepcopy(fake_state), copy.deepcopy(event))
            ok, detail = match(ref, fake)
            event_cases += 1
            check(f"行为事件一致 {cid} {event['type']}", ok, detail)
            ref_state, fake_state = ref[0], fake[0]
    # 下拉实证：展开见选项、点选更新收起值、收起后浮层不发命令
    dd = comps["guofeng-dropdown"]
    st = drawlib.behavior_initial_state(dd)

    def dd_texts(state):
        cmds = drawlib.evaluate_package(
            pkg, "guofeng-dropdown", behavior_state=copy.deepcopy(state))
        return [c["text"] for c in cmds if c["op"] == "drawText"]

    check("下拉收起只显选中", dd_texts(st) == ["目的地", "西湖"],
          str(dd_texts(st)))
    st, _em, ann = drawlib.apply_behavior_event(
        dd, st, {"type": "overlayOpen"})
    check("下拉展开见四选项",
          all(t in dd_texts(st)
              for t in ("西湖", "乌镇", "苏州园林", "黄山云海"))
          and ann["state"] == "expanded", str(dd_texts(st)))
    st, em, ann = drawlib.apply_behavior_event(
        dd, st, {"type": "select", "behavior": "optionSelect",
                 "item": "乌镇"})
    st, _em, _ann = drawlib.apply_behavior_event(
        dd, st, {"type": "overlayClose"})
    check("下拉点选更新收起值",
          dd_texts(st) == ["目的地", "乌镇"]
          and em[0]["event"] == "selectionChanged"
          and ann["value"] == "乌镇", str(dd_texts(st)))
    hit = drawlib.hit_test(lib, dd, [100, 130])
    check("下拉选项点击区", hit == {"hit": True, "event": "optionWuzhen"},
          str(hit))
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} 通过"
          f"（求值 {cases} 例 / 行为事件 {event_cases} 例）")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
