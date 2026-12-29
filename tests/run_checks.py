#!/usr/bin/env python3
"""主机检查：L0 模型 + 参考求值 + 假适配器一致性 + 完整性 11 项 + 迁移。

P0 旧项跑自建 drawlib/1 fixture（tests/fixtures/p0），P1 新项跑自建
drawlib/1.1 fixture、P2 新项跑自建 drawlib/1.2 fixture、P3 新项跑
自建 drawlib/1.3 fixture（本文件构造），
迷你库只做 validate/completeness
无阻断与求值一致性断言（不硬编码组件数/令牌值；未就绪具名跳过）。
一键运行：python3 tests/run_checks.py
打印通过/总数，失败具名，任一失败退出码非零。
"""
import copy
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import adapter_aster  # noqa: E402
import adapter_fake  # noqa: E402
import drawlib  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  {detail}" if detail and not ok else ""))


def codes(issues):
    return {i["code"] for i in issues}


def fill_points(commands):
    return next(c["points"] for c in commands
                if c["op"] in ("fillPath", "fillGradient"))


def _match_value(a, b, tol, path):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return (True, "") if abs(a - b) <= tol else (False, f"{path} 差超 {tol}：{a} vs {b}")
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False, f"{path} 长度 {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            ok, detail = _match_value(x, y, tol, f"{path}[{i}]")
            if not ok:
                return ok, detail
        return True, ""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return False, f"{path} 键 {sorted(a)} != {sorted(b)}"
        for key in a:
            ok, detail = _match_value(a[key], b[key], tol, f"{path}.{key}")
            if not ok:
                return ok, detail
        return True, ""
    return (True, "") if a == b else (False, f"{path}：{a!r} != {b!r}")


def commands_match(a, b, tol=0.01):
    if len(a) != len(b):
        return False, f"命令数 {len(a)} != {len(b)}"
    for i, (ca, cb) in enumerate(zip(a, b)):
        ok, detail = _match_value(ca, cb, tol, f"cmd[{i}]")
        if not ok:
            return ok, detail
    return True, ""


# ---------------------------------------------------------- P1 fixture

def lib11():
    tokens = {
        "primary": "#2F6FEDFF", "accent": "#7C3AEDFF",
        "onPrimary": "#FFFFFFFF", "surface": "#F5F7FAFF",
        "onSurface": "#14213DFF", "outline": "#1D4FB8FF",
        "shadow": "#14213DFF", "pressed": "#1D4FB8FF",
        "disabled": "#9DB8E8FF", "focus": "#F59E0BFF",
    }
    dark = {name: "#101826FF" for name in tokens}
    dark.update({"primary": "#7AA5F5FF", "accent": "#B79CFFFF",
                 "onPrimary": "#0B1526FF", "onSurface": "#E6EDF7FF"})
    return {
        "schema": "drawlib/1.1", "id": "fixture-lib", "name": "夹具库",
        "version": "1.1.0", "author": "drawlib contributors",
        "tokens": {"light": tokens, "dark": dark},
        "textStyles": {
            "body": {"fontSize": 16, "fontWeight": 600, "lineHeight": 1.25,
                     "colorToken": "onPrimary", "letterSpacing": 0.5},
            "small": {"fontSize": 13, "colorToken": "onSurface",
                      "letterSpacing": 0},
            "title": {"fontSize": 18, "colorToken": "onSurface",
                      "letterSpacing": 0.2},
        },
        "motions": {"easeOut": {"type": "bezier", "points": [0, 0, 0.58, 1]}},
        "capabilities": {
            "required": ["pathFill", "pathStroke", "textDraw", "hitShape",
                         "animationKeyframe", "semantics", "gradientFill",
                         "shadow", "nestedInstance", "variantAxis",
                         "iconDraw", "focusOrder", "semanticBridge"],
            "optional": ["backdropBlur", "imeComposition"]},
        "components": ["btn", "badge", "card", "chip"],
        "root": {"id": "root", "name": "根容器"},
        "icons": {"check": {"viewBox": [24, 24], "layers": [
            {"id": "mark", "kind": "path",
             "shape": {"type": "path", "closed": True,
                       "anchors": [[4, 13], [10, 19], [20, 5], [22, 7],
                                   [10, 22], [2, 15]]},
             "fill": {"token": "accent"}}]}},
        "dependencies": [{"id": "base", "version": "1.2.3"}],
        "examples": ["btn"], "focusOrder": ["btn", "badge"],
        "budgets": {"maxLayers": 64, "maxVertices": 4096,
                    "maxShadowArea": 100000},
        "preview": {"themes": True, "states": True, "scrub": True,
                    "sizes": True, "longText": True},
    }


def comps11():
    btn = {
        "schema": "drawlib/1.1", "id": "btn", "name": "按钮",
        "designSize": [160, 72],
        "properties": [{"id": "text", "type": "text", "default": "确定"}],
        "events": [{"id": "clicked"}],
        "states": ["normal", "hover", "focused", "pressed", "selected",
                   "disabled"],
        "layers": [
            {"id": "shape", "kind": "path",
             "shape": {"type": "roundRect", "rect": [10, 14, 140, 44],
                       "radius": 12},
             "fill": {"gradient": {"type": "linear", "angle": 90, "stops": [
                 {"at": 0, "token": "primary"},
                 {"at": 1, "token": "accent"}]}},
             "stroke": {"token": "outline", "width": 1.5},
             "shadow": {"dx": 0, "dy": 3, "blur": 6, "token": "shadow",
                        "opacity": 0.35}},
            {"id": "label", "kind": "text", "slot": "text", "bind": "text",
             "style": "body", "align": "center", "rect": [30, 24, 100, 24],
             "overflow": "ellipsis", "maxLines": 1}],
        "stateOverrides": {
            "hover": {"shape": {"stroke": {"token": "focus", "width": 2}}},
            "focused": {"shape": {"stroke": {"token": "focus", "width": 2.5}}},
            "pressed": {"shape": {"fill": {"token": "pressed"}}},
            "selected": {"shape": {"fill": {"token": "accent"}}},
            "disabled": {"shape": {"fill": {"token": "disabled"}},
                         "label": {"opacity": 0.6}}},
        "variantAxes": [{"id": "size", "values": ["regular", "large"],
                         "default": "regular"}],
        "variantOverrides": {"size": {"large": {
            "label": {"fontSize": 19},
            "shape": {"fill": {"gradient": {"type": "linear", "angle": 0,
                                            "stops": [
                                                {"at": 0, "token": "accent"},
                                                {"at": 1, "token": "primary"}]}}}}}},
        "hitAreas": [{"follow": "shape", "event": "clicked"}],
        "animations": [{"id": "appear", "trigger": "appear",
                        "durationMs": 360, "motion": "easeOut",
                        "layoutMode": "finalSize", "loop": {"count": 1},
                        "reducedMotion": "final",
                        "keyframes": [
                            {"at": 0, "layers": {
                                "shape": {"seed": [80, 36], "born": "seed"},
                                "label": {"opacity": 0}}},
                            {"at": 1, "layers": {
                                "shape": {"rest": True},
                                "label": {"opacity": 1}}}]}],
        "behaviors": [{"primitive": "tap"}, {"primitive": "focus"}],
        "escapeHatches": [{"id": "custom-draw",
                           "description": "手写绘制挂点"}],
        "semantics": {"role": "button", "labelFrom": "text",
                      "focusable": True, "stableId": "btn"},
    }
    badge = {
        "schema": "drawlib/1.1", "id": "badge", "name": "徽标",
        "designSize": [120, 48],
        "properties": [{"id": "text", "type": "text", "default": "新品"}],
        "events": [{"id": "clicked"}],
        "states": ["normal", "hover", "focused", "pressed", "selected",
                   "disabled"],
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "roundRect", "rect": [2, 2, 116, 44],
                       "radius": 10},
             "fill": {"token": "surface"},
             "stroke": {"token": "outline", "width": 1}},
            {"id": "glyph", "kind": "icon", "icon": "check",
             "rect": [12, 12, 24, 24], "fill": {"token": "accent"}},
            {"id": "label", "kind": "text", "bind": "text", "style": "small",
             "align": "left", "rect": [44, 14, 68, 20],
             "overflow": "ellipsis", "maxLines": 1}],
        "stateOverrides": {
            "hover": {"bg": {"stroke": {"token": "focus", "width": 1.5}}},
            "focused": {"bg": {"stroke": {"token": "focus", "width": 2}}},
            "pressed": {"bg": {"fill": {"token": "pressed"}}},
            "selected": {"glyph": {"fill": {"token": "primary"}}},
            "disabled": {"label": {"opacity": 0.6}}},
        "variantAxes": [{"id": "tone", "values": ["plain", "accent"],
                         "default": "plain"}],
        "variantOverrides": {"tone": {"accent": {
            "bg": {"fill": {"token": "accent"}}}}},
        "hitAreas": [{"follow": "bg", "event": "clicked"}],
        "behaviors": [{"primitive": "tap"}, {"primitive": "select"}],
        "escapeHatches": [],
        "semantics": {"role": "checkbox", "labelFrom": "text",
                      "focusable": True, "stableId": "badge"},
    }
    card = {
        "schema": "drawlib/1.1", "id": "card", "name": "卡片",
        "designSize": [300, 190],
        "properties": [{"id": "title", "type": "text", "default": "卡片标题"}],
        "events": [{"id": "clicked"}],
        "states": ["normal", "hover", "disabled"],
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "roundRect", "rect": [4, 4, 292, 182],
                       "radius": 16},
             "fill": {"token": "surface"},
             "stroke": {"token": "outline", "width": 1},
             "shadow": {"dx": 0, "dy": 4, "blur": 10, "token": "shadow",
                        "opacity": 0.3},
             "constraints": {"anchor": {"left": True, "right": True,
                                        "top": True, "bottom": True},
                             "stretchX": [24, 276], "stretchY": [24, 166]}},
            {"id": "title", "kind": "text", "bind": "title", "style": "title",
             "align": "left", "rect": [20, 16, 240, 28],
             "overflow": "ellipsis", "maxLines": 1,
             "constraints": {"anchor": {"left": True, "top": True}}},
            {"id": "inner", "kind": "instance", "component": "btn",
             "rect": [20, 118, 160, 56], "properties": {"text": "卡片按钮"},
             "variants": {"size": "large"}, "state": "pressed",
             "overrides": {"label": {"opacity": 0.8}}},
            {"id": "tag", "kind": "instance", "component": "badge",
             "rect": [196, 128, 88, 44], "properties": {"text": "已选"},
             "state": "selected",
             "constraints": {"anchor": {"right": True, "bottom": True}}}],
        "stateOverrides": {
            "hover": {"bg": {"stroke": {"token": "focus", "width": 1.5}}},
            "disabled": {"bg": {"fill": {"token": "disabled"}}}},
        "hitAreas": [{"follow": "inner", "event": "clicked"}],
        "behaviors": [{"primitive": "tap"}],
        "escapeHatches": [],
        "semantics": {"role": "container", "labelFrom": "title",
                      "focusable": False, "stableId": "card"},
    }
    chip = {
        "schema": "drawlib/1.1", "id": "chip", "name": "标签",
        "designSize": [80, 32], "properties": [], "events": [],
        "states": ["normal"],
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "ellipse", "rect": [4, 4, 72, 24]},
             "fill": {"token": "accent"},
             "constraints": {"anchor": {"right": True, "bottom": True}}},
            {"id": "label", "kind": "text", "text": "标签", "style": "small",
             "align": "center", "rect": [10, 6, 60, 20],
             "overflow": "clip", "maxLines": 1}],
        "behaviors": [], "escapeHatches": [],
        "semantics": {"role": "text", "label": "标签", "focusable": False,
                      "stableId": "chip"},
    }
    return {c["id"]: c for c in (btn, badge, card, chip)}



# ---------------------------------------------------------- P2 fixture

def lib12():
    lib = lib11()
    lib["schema"] = "drawlib/1.2"
    lib["version"] = "1.2.0"
    lib["components"] = ["list-row", "toggle", "slider", "panel",
                         "glass", "scroller"]
    lib["examples"] = ["list-row"]
    lib["focusOrder"] = ["list-row", "toggle", "slider", "panel", "glass"]
    lib["capabilities"] = {
        "required": ["pathFill", "pathStroke", "textDraw", "hitShape",
                     "animationKeyframe", "semantics", "gradientFill",
                     "shadow", "nestedInstance", "variantAxis", "iconDraw",
                     "focusOrder", "semanticBridge", "backdropBlur",
                     "layoutContainer", "scroll", "focusTraversal",
                     "selection", "valueDrag", "pathScrub", "gesture",
                     "overlay", "stateMachine", "progressBinding"],
        "optional": ["imeComposition"]}
    lib["budgets"] = {"maxLayers": 64, "maxVertices": 4096,
                      "maxShadowArea": 100000, "maxBackdropArea": 100000}
    return lib


def _states12(overrides):
    return {
        "states": ["normal", "hover", "focused", "pressed", "selected",
                   "expanded", "disabled"],
        "stateOverrides": overrides,
    }


def comps12():
    row_over = {state: {"bg": {"fill": {"token": token}}}
                for state, token in (("hover", "surface"),
                                     ("focused", "focus"),
                                     ("pressed", "pressed"),
                                     ("selected", "accent"),
                                     ("expanded", "accent"),
                                     ("disabled", "disabled"))}
    list_row = {
        "schema": "drawlib/1.2", "id": "list-row", "name": "列表行",
        "designSize": [200, 56],
        "properties": [{"id": "text", "type": "text", "default": "行标题"},
                       {"id": "choice", "type": "text", "default": "a"}],
        "events": [{"id": "changed"}, {"id": "clicked"}],
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "roundRect", "rect": [0, 0, 200, 56],
                       "radius": 8},
             "fill": {"token": "surface"}},
            {"id": "glyph", "kind": "path",
             "shape": {"type": "ellipse", "rect": [0, 0, 24, 24]},
             "fill": {"token": "primary"}},
            {"id": "title", "kind": "text", "bind": "text", "style": "small",
             "align": "left", "rect": [0, 0, 100, 20],
             "overflow": "ellipsis", "maxLines": 1},
            {"id": "chevron", "kind": "path",
             "shape": {"type": "ellipse", "rect": [0, 0, 16, 16]},
             "fill": {"token": "accent"}}],
        "hitAreas": [{"follow": "bg", "event": "clicked"}],
        "behaviors": [
            {"primitive": "layout", "params": {
                "direction": "row", "gap": 10, "padding": [8, 12, 8, 12],
                "align": "center", "justify": "spaceBetween",
                "items": ["glyph", "title", "chevron"]}},
            {"primitive": "select", "property": "choice", "event": "changed",
             "params": {"mode": "single", "group": "rows", "value": "a"}},
            {"id": "pick-b", "primitive": "select", "property": "choice",
             "event": "changed",
             "params": {"mode": "single", "group": "rows", "value": "b"}},
            {"primitive": "focus", "params": {
                "order": ["glyph", "title", "chevron"], "group": "rows",
                "wrap": True}},
            {"primitive": "gesture", "params": {
                "kinds": ["tap", "longPress", "swipe"],
                "longPressMs": 450, "swipeThreshold": 48}},
            {"primitive": "tap"}],
        "escapeHatches": [],
        "semantics": {"role": "listItem", "labelFrom": "text",
                      "valueFrom": "choice", "focusable": True,
                      "stableId": "list-row"},
        **_states12(row_over),
    }
    toggle = {
        "schema": "drawlib/1.2", "id": "toggle", "name": "开关",
        "designSize": [64, 32],
        "properties": [{"id": "on", "type": "boolean", "default": False}],
        "events": [{"id": "changed"}],
        "layers": [
            {"id": "track", "kind": "path",
             "shape": {"type": "roundRect", "rect": [2, 6, 60, 20],
                       "radius": 10},
             "fill": {"token": "disabled"}},
            {"id": "thumb-path", "kind": "path",
             "shape": {"type": "path", "closed": False,
                       "anchors": [[16, 16], [48, 16]]},
             "stroke": {"token": "outline", "width": 1}},
            {"id": "thumb", "kind": "path",
             "shape": {"type": "ellipse", "rect": [6, 6, 20, 20]},
             "fill": {"token": "onPrimary"},
             "positionBinding": {"property": "on", "min": 0, "max": 1,
                                 "pathLayer": "thumb-path"}}],
        "hitAreas": [{"follow": "track", "event": "changed"}],
        "behaviors": [
            {"primitive": "select", "property": "on", "event": "changed",
             "params": {"mode": "toggle"}},
            {"primitive": "focus", "params": {"order": ["track"],
                                              "wrap": True}}],
        "escapeHatches": [],
        "semantics": {"role": "switch", "label": "开关", "valueFrom": "on",
                      "focusable": True, "stableId": "toggle"},
        **_states12({state: {"track": {"fill": {"token": token}}}
                     for state, token in (("hover", "surface"),
                                          ("focused", "focus"),
                                          ("pressed", "pressed"),
                                          ("selected", "primary"),
                                          ("expanded", "primary"),
                                          ("disabled", "disabled"))}),
    }
    slider = {
        "schema": "drawlib/1.2", "id": "slider", "name": "滑杆",
        "designSize": [200, 80],
        "properties": [{"id": "value", "type": "number", "default": 25}],
        "events": [{"id": "changed"}],
        "layers": [
            {"id": "track", "kind": "path",
             "shape": {"type": "roundRect", "rect": [10, 44, 180, 8],
                       "radius": 4},
             "fill": {"token": "disabled"}},
            {"id": "arc", "kind": "path",
             "shape": {"type": "path", "closed": False,
                       "anchors": [[10, 48], [100, 8], [190, 48]]},
             "stroke": {"token": "outline", "width": 1}},
            {"id": "thumb", "kind": "path",
             "shape": {"type": "ellipse", "rect": [0, 38, 20, 20]},
             "fill": {"token": "primary"},
             "positionBinding": {"property": "value", "min": 0, "max": 100,
                                 "pathLayer": "arc"}}],
        "hitAreas": [{"follow": "track", "event": "changed"}],
        "behaviors": [
            {"primitive": "valueDrag", "property": "value",
             "event": "changed",
             "params": {"min": 0, "max": 100, "step": 5, "axis": "path",
                        "pathLayer": "arc", "trackLayer": "track"}},
            {"primitive": "focus", "params": {"order": ["thumb"],
                                              "wrap": False}}],
        "escapeHatches": [],
        "semantics": {"role": "slider", "label": "数值", "valueFrom": "value",
                      "valueText": "{value}%",
                      "focusable": True, "stableId": "slider"},
        **_states12({state: {"thumb": {"fill": {"token": token}}}
                     for state, token in (("hover", "accent"),
                                          ("focused", "focus"),
                                          ("pressed", "pressed"),
                                          ("selected", "accent"),
                                          ("expanded", "accent"),
                                          ("disabled", "disabled"))}),
    }
    panel = {
        "schema": "drawlib/1.2", "id": "panel", "name": "展开面板",
        "designSize": [200, 160],
        "properties": [{"id": "title", "type": "text", "default": "面板"},
                       {"id": "expanded", "type": "boolean",
                        "default": False},
                       {"id": "progress", "type": "number", "default": 0}],
        "events": [{"id": "changed"}, {"id": "overlay-changed"}],
        "layers": [
            {"id": "header", "kind": "path",
             "shape": {"type": "roundRect", "rect": [0, 0, 200, 48],
                       "radius": 8},
             "fill": {"token": "surface"}},
            {"id": "label", "kind": "text", "bind": "title", "style": "small",
             "align": "left", "rect": [12, 14, 120, 20],
             "overflow": "ellipsis", "maxLines": 1},
            {"id": "pop", "kind": "path",
             "shape": {"type": "roundRect", "rect": [8, 56, 184, 96],
                       "radius": 8},
             "fill": {"token": "accent"}}],
        "hitAreas": [{"follow": "header", "event": "changed"}],
        "animations": [{"id": "expand", "trigger": "toggle",
                        "durationMs": 240, "motion": "easeOut",
                        "layoutMode": "finalSize", "loop": {"count": 1},
                        "reducedMotion": "final",
                        "progressBinding": {"property": "progress",
                                            "min": 0, "max": 1},
                        "keyframes": [
                            {"at": 0, "layers": {
                                "pop": {"seed": [100, 56], "born": "seed"}}},
                            {"at": 1, "layers": {
                                "pop": {"rest": True}}}]}],
        "behaviors": [
            {"primitive": "select", "property": "expanded",
             "event": "changed", "params": {"mode": "toggle"}},
            {"primitive": "overlay", "property": "expanded",
             "event": "overlay-changed",
             "params": {"kind": "popup", "anchor": "header",
                        "modal": False, "dismissOnOutside": True,
                        "dismissOnBack": True, "content": ["pop"]}},
            {"primitive": "focus", "params": {"order": ["header"],
                                              "wrap": True}}],
        "stateMachine": {"initial": "collapsed", "transitions": [
            {"from": "collapsed", "to": "expanded", "trigger": "toggle",
             "animation": "expand"},
            {"from": "expanded", "to": "collapsed", "trigger": "toggle",
             "animation": "expand"}]},
        "escapeHatches": [],
        "semantics": {"role": "button", "labelFrom": "title",
                      "valueFrom": "expanded", "focusable": True,
                      "stableId": "panel"},
        **_states12({state: {"header": {"fill": {"token": token}}}
                     for state, token in (("hover", "surface"),
                                          ("focused", "focus"),
                                          ("pressed", "pressed"),
                                          ("selected", "accent"),
                                          ("expanded", "primary"),
                                          ("disabled", "disabled"))}),
    }
    glass = {
        "schema": "drawlib/1.2", "id": "glass", "name": "毛玻璃卡",
        "designSize": [200, 120],
        "properties": [{"id": "title", "type": "text", "default": "玻璃"}],
        "events": [{"id": "clicked"}],
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "roundRect", "rect": [0, 0, 200, 120],
                       "radius": 12},
             "fill": {"gradient": {"type": "linear", "angle": 90, "stops": [
                 {"at": 0, "token": "primary"},
                 {"at": 1, "token": "accent"}]}}},
            {"id": "pane", "kind": "path",
             "shape": {"type": "roundRect", "rect": [16, 16, 168, 88],
                       "radius": 12},
             "fill": {"backdrop": {"blur": 18, "token": "surface",
                                   "opacity": 0.5}},
             "stroke": {"token": "outline", "width": 1}},
            {"id": "label", "kind": "text", "bind": "title", "style": "small",
             "align": "left", "rect": [28, 28, 120, 20],
             "overflow": "ellipsis", "maxLines": 1}],
        "hitAreas": [{"follow": "pane", "event": "clicked"}],
        "behaviors": [{"primitive": "tap"},
                      {"primitive": "focus",
                       "params": {"order": ["pane"], "wrap": True}}],
        "escapeHatches": [],
        "semantics": {"role": "button", "labelFrom": "title",
                      "focusable": True, "stableId": "glass"},
        **_states12({state: {"pane": {"stroke": {"token": token,
                                                 "width": 2}}}
                     for state, token in (("hover", "focus"),
                                          ("focused", "focus"),
                                          ("pressed", "pressed"),
                                          ("selected", "accent"),
                                          ("expanded", "accent"),
                                          ("disabled", "disabled"))}),
    }
    rows = [{"id": f"row{i}", "kind": "path",
             "shape": {"type": "roundRect",
                       "rect": [0, i * 40, 200, 40], "radius": 4},
             "fill": {"token": "surface" if i % 2 == 0 else "primary"}}
            for i in range(8)]
    scroller = {
        "schema": "drawlib/1.2", "id": "scroller", "name": "滚动列表",
        "designSize": [200, 120],
        "properties": [{"id": "title", "type": "text", "default": "列表"},
                       {"id": "offset", "type": "number", "default": 0}],
        "events": [{"id": "scrolled"}],
        "layers": rows,
        "hitAreas": [],
        "behaviors": [
            {"primitive": "layout", "params": {
                "direction": "column", "gap": 0, "padding": 0,
                "align": "stretch", "justify": "start",
                "items": [f"row{i}" for i in range(8)]}},
            {"primitive": "scroll", "property": "offset",
             "event": "scrolled",
             "params": {"axis": "vertical", "viewport": [0, 0, 200, 120],
                        "contentSize": [200, 320], "itemSize": 40,
                        "itemCount": 8, "overscan": 40,
                        "items": [f"row{i}" for i in range(8)]}},
            {"primitive": "gesture",
             "params": {"kinds": ["drag", "swipe"],
                        "swipeThreshold": 48}}],
        "escapeHatches": [],
        "semantics": {"role": "list", "labelFrom": "title",
                      "valueFrom": "offset", "focusable": False,
                      "stableId": "scroller"},
        **_states12({state: {"row0": {"fill": {"token": token}}}
                     for state, token in (("hover", "surface"),
                                          ("focused", "focus"),
                                          ("pressed", "pressed"),
                                          ("selected", "accent"),
                                          ("expanded", "accent"),
                                          ("disabled", "disabled"))}),
    }
    return {c["id"]: c for c in (list_row, toggle, slider, panel, glass,
                                 scroller)}



# ---------------------------------------------------------- P3 fixture

def lib13():
    lib = lib12()
    lib["schema"] = "drawlib/1.3"
    lib["version"] = "1.3.0"
    for family in ("light", "dark"):
        lib["tokens"][family].update({
            "muted": "#8A99B5FF", "placeholder": "#8A99B5FF",
            "caret": "#2F6FEDFF", "selection": "#BFD4FBFF"})
    lib["components"] = ["field", "area", "password", "dialog"]
    lib["examples"] = ["field"]
    lib["focusOrder"] = ["field", "area", "password", "dialog"]
    lib["root"] = {"id": "root", "name": "根容器",
                   "insets": {"top": 24, "bottom": 16, "left": 8,
                              "right": 8},
                   "keyboardAvoidance": "resize", "darkMode": "follow",
                   "futureRootField": "保留"}
    lib["capabilities"] = {
        "required": lib["capabilities"]["required"] + [
            "textEdit", "imeComposition", "clipboard", "rootInsets",
            "keyboardAvoidance"],
        "optional": []}
    return lib


def _field_comp(cid, name, params, design=(240, 56), text_rect=None,
                default=""):
    overrides = {state: {"bg": {"fill": {"token": token}}}
                 for state, token in (("hover", "surface"),
                                      ("focused", "focus"),
                                      ("pressed", "pressed"),
                                      ("selected", "accent"),
                                      ("expanded", "accent"),
                                      ("disabled", "disabled"))}
    return {
        "schema": "drawlib/1.3", "id": cid, "name": name,
        "designSize": list(design),
        "properties": [{"id": "text", "type": "text", "default": default}],
        "events": [{"id": "clicked"}, {"id": "change"},
                   {"id": "submitted"}],
        "states": ["normal", "hover", "focused", "pressed", "selected",
                   "expanded", "disabled"],
        "stateOverrides": overrides,
        "layers": [
            {"id": "bg", "kind": "path",
             "shape": {"type": "roundRect",
                       "rect": [4, 4, design[0] - 8, design[1] - 8],
                       "radius": 10},
             "fill": {"token": "surface"},
             "stroke": {"token": "outline", "width": 1}},
            {"id": "input", "kind": "text", "bind": "text",
             "style": "small", "align": "left",
             "rect": text_rect or [16, 16, design[0] - 32, 24],
             "fill": {"token": "onSurface"},
             "overflow": "wrap" if params.get("multiline") else "ellipsis",
             "maxLines": 4 if params.get("multiline") else 1}],
        "hitAreas": [{"follow": "bg", "event": "clicked"}],
        "behaviors": [
            {"primitive": "textEdit", "property": "text",
             "event": "change", "params": params},
            {"primitive": "focus", "params": {"order": ["input"]}},
            {"primitive": "tap"}],
        "escapeHatches": [],
        "semantics": {"role": "textbox", "label": name, "valueFrom": "text",
                      "focusable": True, "stableId": cid},
    }


def comps13():
    field = _field_comp("field", "姓名", {
        "textLayer": "input", "placeholder": "请输入姓名",
        "submitEvent": "submitted", "validate": {"required": True}})
    area = _field_comp("area", "备注", {
        "textLayer": "input", "placeholder": "请输入备注",
        "multiline": True, "maxLength": 10, "submitEvent": "submitted",
        "validate": {"minLength": 3}},
        design=(240, 120), text_rect=[16, 16, 208, 72])
    password = _field_comp("password", "密码", {
        "textLayer": "input", "placeholder": "请输入密码",
        "inputType": "password", "submitEvent": "submitted",
        "validate": {"pattern": "[A-Za-z0-9]{6,}"}}, default="secret")
    dialog = {
        "schema": "drawlib/1.3", "id": "dialog", "name": "对话框",
        "designSize": [280, 200],
        "properties": [{"id": "expanded", "type": "boolean",
                        "default": False}],
        "events": [{"id": "clicked"}, {"id": "overlayChanged"}],
        "states": ["normal", "expanded", "disabled"],
        "stateOverrides": {"expanded": {"panel": {"fill": {"token": "surface"}}},
                           "disabled": {"panel": {"fill": {"token": "disabled"}}}},
        "layers": [
            {"id": lid, "kind": "path",
             "shape": {"type": "roundRect", "rect": rect, "radius": 8},
             "fill": {"token": "surface"},
             "stroke": {"token": "outline", "width": 1}}
            for lid, rect in (("outside", [8, 8, 80, 44]),
                              ("panel", [40, 64, 200, 120]),
                              ("ok", [140, 128, 84, 44]),
                              ("cancel", [52, 128, 84, 44]))],
        "hitAreas": [{"follow": "outside", "event": "clicked"}],
        "behaviors": [
            {"primitive": "overlay", "property": "expanded",
             "event": "overlayChanged",
             "params": {"kind": "dialog", "modal": True,
                        "focusTrap": True, "dismissOnBack": True,
                        "content": ["panel", "ok", "cancel"]}},
            {"primitive": "focus",
             "params": {"order": ["outside", "ok", "cancel"]}},
            {"primitive": "tap"}],
        "escapeHatches": [],
        "semantics": {"role": "container", "label": "对话框",
                      "focusable": True, "stableId": "dialog"},
    }
    return {c["id"]: c for c in (field, area, password, dialog)}


def main():
    package = drawlib.load_library(os.path.join(ROOT, "tests", "fixtures", "p0"))
    library, components = package["library"], package["components"]
    comp = components["cloud-button"]
    lib1, comps1 = lib11(), comps11()

    # ---- schema 校验正/负样本（P0 fixture） ----
    check("validate: P0 fixture 通过", drawlib.validate(library, components) == [])
    bad = copy.deepcopy(library)
    bad["schema"] = "drawlib/99"
    check("validate: 坏 schema 具名", "bad-schema" in codes(drawlib.validate(bad, components)))
    bad_comp = copy.deepcopy(comp)
    bad_comp["layers"][0]["kind"] = "blob"
    check("validate: 未知图层 kind 具名",
          "unknown-layer-kind" in codes(drawlib.validate(library, {"cloud-button": bad_comp})))
    bad_comp = copy.deepcopy(comp)
    bad_comp["layers"][0]["shape"]["handles"] = bad_comp["layers"][0]["shape"]["handles"][:-1]
    check("validate: handles 不等长具名",
          "bad-handles" in codes(drawlib.validate(library, {"cloud-button": bad_comp})))
    bad_lib = copy.deepcopy(library)
    bad_lib["capabilities"]["required"].append("teleport")
    check("validate: 未知能力 id 具名",
          "unknown-capability" in codes(drawlib.validate(bad_lib, components)))
    img_comp = copy.deepcopy(comp)
    img_comp["layers"].append({"id": "pic", "kind": "image", "asset": "assets/a.png",
                               "fit": "cover", "rect": [0, 0, 32, 32]})
    check("validate: image 图层 schema 可用",
          drawlib.validate(library, {"cloud-button": img_comp}) == [])
    param_comp = copy.deepcopy(comp)
    param_comp["layers"][0] = {"id": "shape", "kind": "path",
                               "shape": {"type": "roundRect", "rect": [10, 10, 100, 44],
                                         "radius": 12},
                               "fill": {"token": "primary"}}
    param_cmds = drawlib.evaluate(library, param_comp)
    check("evaluate: roundRect 参数形求值",
          len(fill_points(param_cmds)) == 64
          and drawlib.polygon_area(fill_points(param_cmds)) > 3000)
    param_comp["layers"][0]["shape"] = {"type": "ellipse", "rect": [10, 10, 100, 44]}
    check("evaluate: ellipse 参数形求值",
          drawlib.polygon_area(fill_points(drawlib.evaluate(library, param_comp))) > 3000)

    # ---- 模型往返 ----
    for label, obj in (("library", library), ("cloud-button", comp)):
        once = drawlib.canonicalize(obj)
        twice = drawlib.canonicalize(json.loads(once))
        check(f"canonicalize: {label} 幂等", once == twice)
    with_unknown = copy.deepcopy(comp)
    with_unknown["futureField"] = {"x": 1.23456, "note": "未知字段"}
    round_tripped = json.loads(drawlib.canonicalize(with_unknown))
    check("canonicalize: 未知字段保留且浮点 3 位",
          round_tripped["futureField"] == {"x": 1.235, "note": "未知字段"})
    on_disk = open(os.path.join(ROOT, "tests", "fixtures", "p0", "library.json"),
                   encoding="utf-8").read()
    check("canonicalize: P0 fixture 文件已规范化",
          on_disk.strip() == drawlib.canonicalize(library))

    # ---- C2 anchorTypes（编辑语义，几何真相仍是 handles） ----
    typed_comp = copy.deepcopy(comp)
    typed_shape = typed_comp["layers"][0]["shape"]
    typed_shape["anchors"] = [[80, 10], [140, 37], [80, 64], [20, 37]]
    typed_shape["handles"] = [[[50, 10], [110, 10]],
                              [[140, 20], [140, 54]],
                              [[110, 64], [50, 64]],
                              [[20, 54], [20, 20]]]
    typed_shape["anchorTypes"] = ["smooth", "symmetric", "smooth",
                                  "corner"]
    check("anchorTypes: smooth/symmetric/corner 模型 validate 通过",
          drawlib.validate(library, {"cloud-button": typed_comp}) == [],
          f"{drawlib.validate(library, {'cloud-button': typed_comp})}")
    untyped_comp = copy.deepcopy(typed_comp)
    del untyped_comp["layers"][0]["shape"]["anchorTypes"]
    typed_cmds = drawlib.evaluate(library, typed_comp)
    ok, detail = commands_match(
        typed_cmds,
        adapter_fake.evaluate_fake(library, typed_comp))
    check("anchorTypes: 求值与无 anchorTypes 同 handles 模型一致",
          typed_cmds == drawlib.evaluate(library, untyped_comp) and ok,
          detail)
    typed_once = drawlib.canonicalize(typed_comp)
    check("anchorTypes: canonicalize 往返保留且幂等",
          json.loads(typed_once)["layers"][0]["shape"]["anchorTypes"]
          == typed_shape["anchorTypes"]
          and drawlib.canonicalize(json.loads(typed_once)) == typed_once)
    bad_typed = copy.deepcopy(typed_comp)
    bad_typed["layers"][0]["shape"]["anchorTypes"][1] = "round"
    check("anchorTypes: 非法值具名拒绝",
          "bad-anchor-types" in codes(
              drawlib.validate(library, {"cloud-button": bad_typed})))
    bad_typed = copy.deepcopy(typed_comp)
    bad_typed["layers"][0]["shape"]["anchorTypes"] = \
        bad_typed["layers"][0]["shape"]["anchorTypes"][:-1]
    check("anchorTypes: 与 anchors 不等长具名拒绝",
          "bad-anchor-types" in codes(
              drawlib.validate(library, {"cloud-button": bad_typed})))

    # ---- 完整性校验（P0 口径项，fixture 样本） ----
    check("completeness: 完整 1.1 fixture 干净",
          drawlib.completeness(
              lib1, comps1,
              target_capabilities=adapter_fake.CAPABILITIES
              | {"backdropBlur", "imeComposition"},
              target_primitives={"tap", "focus", "select"},
              migrated_escape_hatches={"custom-draw"}) == [])
    no_pressed = copy.deepcopy(comp)
    del no_pressed["stateOverrides"]["pressed"]
    issues = drawlib.completeness(library, {"cloud-button": no_pressed})
    check("completeness: 删按下态具名阻断",
          any(i["code"] == "missing-pressed-state" and i["severity"] == "blocking"
              for i in issues))
    no_dark = copy.deepcopy(library)
    del no_dark["tokens"]["dark"]["primary"]
    issues = drawlib.completeness(no_dark, components)
    check("completeness: 删暗色令牌具名阻断",
          any(i["code"] == "missing-dark-token" and "primary" in i["message"]
              for i in issues))
    hardcoded = copy.deepcopy(comp)
    hardcoded["layers"][0]["fill"] = {"color": "#FF0000FF"}
    issues = drawlib.completeness(library, {"cloud-button": hardcoded})
    check("completeness: 写死颜色警告",
          any(i["code"] == "hardcoded-color" and i["severity"] == "warning"
              for i in issues))
    no_sem = copy.deepcopy(comp)
    del no_sem["semantics"]
    issues = drawlib.completeness(library, {"cloud-button": no_sem})
    check("completeness: 缺语义角色/标签具名",
          {"missing-semantics-role", "missing-semantics-label"} <= codes(issues))
    no_root = copy.deepcopy(library)
    del no_root["root"]
    check("completeness: 无根容器阻断",
          "missing-root-container" in codes(drawlib.completeness(no_root, components)))
    small = copy.deepcopy(comp)
    small["hitAreas"] = [{"rect": [0, 0, 30, 30], "event": "clicked"}]
    check("completeness: 点击区<44dp 警告",
          "hit-area-too-small" in codes(
              drawlib.completeness(library, {"cloud-button": small})))
    issues = drawlib.completeness(lib1, comps1, target_capabilities={"pathFill"})
    check("completeness: 目标必需能力缺失阻断具名",
          any(i["code"] == "target-capability-missing" and "textDraw" in i["message"]
              for i in issues))
    issues = drawlib.completeness(lib1, comps1,
                                  target_capabilities=adapter_fake.CAPABILITIES)
    # P3 期望更新：imeComposition 转真实现，假适配器无降级
    check("completeness: 假适配器可选能力无降级（imeComposition 已实现）",
          not any(i["code"] == "target-capability-downgrade"
                  for i in issues)
          and not any(i["severity"] == "blocking" for i in issues))

    # ---- 求值五档进度（P0 fixture） ----
    progresses = [0, 0.25, 0.5, 0.75, 1.0]
    frames = [drawlib.evaluate(library, comp, progress=p) for p in progresses]
    areas = [drawlib.polygon_area(fill_points(f)) for f in frames]
    check("evaluate: 种子帧面积≈0", areas[0] < 1e-9, f"area={areas[0]}")
    check("evaluate: 五档单调展开",
          all(a < b for a, b in zip(areas, areas[1:])), f"areas={areas}")
    rest = drawlib.evaluate(library, comp)
    check("evaluate: 终帧=静止形", frames[-1] == rest)
    seed_pts = fill_points(frames[0])
    check("evaluate: 种子帧所有点=seed",
          all(p == [80.0, 37.0] for p in seed_pts))
    label_alpha = [next(c for c in f if c["op"] == "drawText")["color"][-2:]
                   for f in frames]
    check("evaluate: 文字不透明度随进度 0→FF",
          label_alpha[0] == "00" and label_alpha[-1] == "FF"
          and label_alpha == sorted(label_alpha), f"{label_alpha}")
    check("evaluate: 命令序列形态",
          [c["op"] for c in rest] == ["fillPath", "strokePath", "drawText"]
          and len(fill_points(rest)) == 64)

    # ---- 状态/主题/属性/缩放（P0 fixture） ----
    pressed = drawlib.evaluate(library, comp, state="pressed")
    check("evaluate: 按下态覆盖填充令牌",
          next(c for c in pressed if c["op"] == "fillPath")["fill"]
          == library["tokens"]["light"]["primaryPressed"])
    disabled = drawlib.evaluate(library, comp, state="disabled")
    check("evaluate: 禁用态填充+文字透明",
          next(c for c in disabled if c["op"] == "fillPath")["fill"]
          == library["tokens"]["light"]["primaryDisabled"]
          and next(c for c in disabled if c["op"] == "drawText")["color"].endswith("99"))
    dark = drawlib.evaluate(library, comp, theme="dark")
    check("evaluate: 暗色令牌解析",
          next(c for c in dark if c["op"] == "fillPath")["fill"]
          == library["tokens"]["dark"]["primary"]
          and next(c for c in dark if c["op"] == "drawText")["color"]
          == library["tokens"]["dark"]["onPrimary"])
    try:
        drawlib.evaluate(no_dark, comp, theme="dark")
        check("evaluate: 缺失令牌具名报错", False, "未报错")
    except drawlib.DrawlibError as e:
        check("evaluate: 缺失令牌具名报错",
              e.code == "missing-token" and "primary" in e.message)
    custom = drawlib.evaluate(library, comp, props={"text": "取消"})
    check("evaluate: 属性值绑定文字",
          next(c for c in custom if c["op"] == "drawText")["text"] == "取消")
    stretched = drawlib.evaluate(library, comp, size=(320, 72))
    base_pts, wide_pts = fill_points(rest), fill_points(stretched)
    check("evaluate: 拉长尺寸 x 非等比缩放",
          all(abs(w[0] - 2 * b[0]) < 2e-6 and abs(w[1] - b[1]) < 2e-6
              for b, w in zip(base_pts, wide_pts)))
    tall = drawlib.evaluate(library, comp, size=(160, 144))
    check("evaluate: 拉高尺寸字号随 y 缩放",
          next(c for c in tall if c["op"] == "drawText")["fontSize"] == 32.0)

    # ---- 命中（P0 fixture） ----
    check("hit: 形状内命中且事件 clicked",
          drawlib.hit_test(library, comp, (80, 37), progress=1.0)
          == {"hit": True, "event": "clicked"})
    check("hit: 形状外不命中",
          not drawlib.hit(library, comp, (2, 2), progress=1.0))
    check("hit: 种子帧远处不命中",
          not drawlib.hit(library, comp, (80, 37), progress=0.0))
    edge_point = (138, 44)
    check("hit: 变形中途跟随当前形状",
          drawlib.hit(library, comp, edge_point, progress=1.0)
          and not drawlib.hit(library, comp, edge_point, progress=0.25))
    check("hit: 拉长尺寸下命中跟随缩放",
          drawlib.hit(library, comp, (276, 44), progress=1.0, size=(320, 72)))

    # ---- 假适配器一致性（P0 fixture） ----
    for p in progresses:
        ok, detail = commands_match(
            drawlib.evaluate(library, comp, progress=p),
            adapter_fake.evaluate_fake(library, comp, progress=p))
        check(f"fake: 进度 {p} 命令逐条一致（容差 0.01）", ok, detail)
    for label, kwargs in (("暗色+按下", {"theme": "dark", "state": "pressed"}),
                          ("拉长", {"size": (320, 72), "progress": 0.5}),
                          ("禁用", {"state": "disabled"})):
        ok, detail = commands_match(
            drawlib.evaluate(library, comp, **kwargs),
            adapter_fake.evaluate_fake(library, comp, **kwargs))
        check(f"fake: {label} 命令逐条一致", ok, detail)
    report = adapter_fake.capability_report(library)
    check("fake: 能力报告无缺失（imeComposition 已实现）",
          report["missingOptional"] == []
          and report["missingRequired"] == [] and not report["blocked"]
          and report["downgrades"] == [])
    check("fake: 能力矩阵含 backdropBlur 与 imeComposition",
          {"backdropBlur", "imeComposition", "textEdit", "clipboard",
           "rootInsets", "keyboardAvoidance"}
          <= adapter_fake.CAPABILITIES)
    fake_source = open(os.path.join(ROOT, "tools", "adapter_fake.py"),
                       encoding="utf-8").read()
    import_lines = [ln for ln in fake_source.splitlines()
                    if ln.startswith(("import ", "from "))]
    check("fake: 只共用模型加载不 import 参考求值",
          import_lines and all("evaluate" not in ln and "hit" not in ln
                               for ln in import_lines)
          and "from drawlib import load_library" in fake_source)

    # ============================================================ P1 新项
    # ---- validate 1.1 新字段 ----
    check("validate11: 1.1 fixture 通过", drawlib.validate(lib1, comps1) == [],
          f"{drawlib.validate(lib1, comps1)}")
    check("validate11: drawlib/1 与 1.1 均接受",
          drawlib.validate(library, components) == []
          and drawlib.validate(lib1, comps1) == [])

    def mutated(fn):
        lib, comps = lib11(), comps11()
        fn(lib, comps)
        return codes(drawlib.validate(lib, comps))

    check("validate11: 渐变 stops 非升序具名", "gradient-stops-not-ascending" in mutated(
        lambda l, c: c["btn"]["layers"][0]["fill"]["gradient"]["stops"].reverse()))
    check("validate11: 渐变停靠点 token+color 并存具名",
          "gradient-stop-token-xor-color" in mutated(
              lambda l, c: c["btn"]["layers"][0]["fill"]["gradient"]["stops"][0].update(color="#FF0000FF")))
    check("validate11: 渐变 angle 非数值具名", "bad-gradient-angle" in mutated(
        lambda l, c: c["btn"]["layers"][0]["fill"]["gradient"].update(angle="90")))
    check("validate11: 阴影 blur 负数具名", "bad-shadow-blur" in mutated(
        lambda l, c: c["btn"]["layers"][0]["shadow"].update(blur=-1)))
    check("validate11: 阴影 token+color 并存具名", "shadow-token-xor-color" in mutated(
        lambda l, c: c["btn"]["layers"][0]["shadow"].update(color="#000000FF")))
    check("validate11: 未知状态具名", "unknown-state" in mutated(
        lambda l, c: c["btn"]["states"].append("sleeping")))
    check("validate11: 变体轴 default 不在 values 具名",
          "bad-variant-axis-default" in mutated(
              lambda l, c: c["btn"]["variantAxes"][0].update(default="huge")))
    check("validate11: 变体覆盖未知轴/值/图层具名",
          {"unknown-variant-axis", "unknown-variant-value",
           "unknown-variant-override-layer"} <= mutated(
              lambda l, c: c["btn"].update(variantOverrides={
                  "nope": {"x": {"shape": {}}},
                  "size": {"huge": {"shape": {}}, "large": {"ghost": {}}}})))
    check("validate11: instance 引用未知组件具名",
          "unknown-instance-component" in mutated(
              lambda l, c: c["card"]["layers"][2].update(component="ghost")))
    check("validate11: instance 引用成环具名", "instance-cycle" in mutated(
        lambda l, c: c["btn"]["layers"].append(
            {"id": "loop", "kind": "instance", "component": "card",
             "rect": [0, 0, 80, 40]})))
    check("validate11: instance 未知属性/变体/状态/覆盖图层具名",
          {"unknown-instance-property", "unknown-instance-variant-value",
           "unknown-instance-state", "unknown-instance-override-layer"}
          <= mutated(lambda l, c: c["card"]["layers"][2].update(
              properties={"ghost": 1}, variants={"size": "huge"},
              state="sleeping", overrides={"ghost": {}})))
    check("validate11: 未知图标具名", "unknown-icon" in mutated(
        lambda l, c: c["badge"]["layers"][1].update(icon="ghost")))
    check("validate11: 图标 viewBox 坏具名", "bad-icon-view-box" in mutated(
        lambda l, c: l["icons"]["check"].update(viewBox=[0, 24])))
    check("validate11: constraints 拉伸区倒置/越界/未知锚边具名",
          {"bad-constraints-stretch", "constraints-stretch-out-of-bounds",
           "bad-constraints-anchor"} <= mutated(
              lambda l, c: c["card"]["layers"][0].update(constraints={
                  "anchor": {"middle": True}, "stretchX": [200, 100],
                  "stretchY": [0, 999]})))
    check("validate11: 文字 overflow/maxLines 坏具名",
          {"bad-text-overflow", "bad-text-max-lines"} <= mutated(
              lambda l, c: c["btn"]["layers"][1].update(
                  overflow="fade", maxLines=0)))
    check("validate11: 文字样式 colorToken/letterSpacing 坏具名",
          {"bad-text-style-color-token", "bad-text-style-letter-spacing"}
          <= mutated(lambda l, c: l["textStyles"]["body"].update(
              colorToken="", letterSpacing="wide")))
    check("validate11: loop/reducedMotion/born 坏具名",
          {"bad-animation-loop", "bad-reduced-motion", "bad-born"} <= mutated(
              lambda l, c: c["btn"]["animations"][0].update(
                  loop={"count": 0}, reducedMotion="slow",
                  keyframes=[{"at": 0, "layers": {
                      "shape": {"seed": [1, 1], "born": "pop"}}},
                      {"at": 1, "layers": {"shape": {"rest": True}}}])))
    check("validate11: motion 引用不存在具名", "unknown-motion" in mutated(
        lambda l, c: c["btn"]["animations"][0].update(motion="ghost")))
    check("validate11: dependencies/examples/focusOrder/budgets/preview 坏具名",
          {"bad-dependency", "unknown-example", "duplicate-focus-order",
           "unknown-focus-order-component", "bad-budget", "bad-preview"}
          <= mutated(lambda l, c: l.update(
              dependencies=[{"version": "1.0.0"}], examples=["ghost"],
              focusOrder=["btn", "btn", "ghost"],
              budgets={"maxLayers": -1}, preview={"themes": "yes"})))
    check("validate11: behaviors/escapeHatches 坏具名",
          {"bad-behavior", "duplicate-escape-hatch"} <= mutated(
              lambda l, c: c["btn"].update(
                  behaviors=[{"params": {}}],
                  escapeHatches=[{"id": "x"}, {"id": "x"}])))
    check("validate11: semantics focusable/stableId 坏具名",
          {"bad-semantics-focusable", "bad-semantics-stable-id"} <= mutated(
              lambda l, c: c["btn"]["semantics"].update(
                  focusable="yes", stableId="not stable!")))
    unknown_lib, unknown_comps = lib11(), comps11()
    unknown_lib["futureLibField"] = {"a": 1}
    unknown_comps["btn"]["futureCompField"] = [1, 2]
    check("validate11: 未知字段允许且往返保留",
          drawlib.validate(unknown_lib, unknown_comps) == []
          and json.loads(drawlib.canonicalize(unknown_lib))["futureLibField"] == {"a": 1}
          and json.loads(drawlib.canonicalize(unknown_comps["btn"]))["futureCompField"] == [1, 2])

    # ---- evaluate 1.1 新口径 ----
    btn_cmds = drawlib.evaluate(lib1, comps1["btn"], components=comps1)
    check("evaluate11: 命令序 shadow→fillGradient→stroke→text",
          [c["op"] for c in btn_cmds]
          == ["shadowPath", "fillGradient", "strokePath", "drawText"])
    gradient = btn_cmds[1]
    check("evaluate11: 渐变 angle/stops 令牌解析精确",
          gradient["angle"] == 90
          and gradient["stops"] == [
              {"at": 0, "color": lib1["tokens"]["light"]["primary"]},
              {"at": 1, "color": lib1["tokens"]["light"]["accent"]}])
    shadow = btn_cmds[0]
    check("evaluate11: 阴影 dx/dy/blur/色（opacity 乘入）",
          (shadow["dx"], shadow["dy"], shadow["blur"]) == (0, 3, 6)
          and shadow["color"].endswith("59")  # 0xFF*0.35≈89=0x59
          and shadow["points"] == gradient["points"])
    big_shadow = drawlib.evaluate(lib1, comps1["btn"], size=(320, 144),
                                  components=comps1)[0]
    check("evaluate11: 阴影随尺寸缩放",
          (big_shadow["dy"], big_shadow["blur"]) == (6, 12))
    text_cmd = btn_cmds[-1]
    check("evaluate11: 文字样式 colorToken/letterSpacing/overflow 跟随",
          text_cmd["color"] == lib1["tokens"]["light"]["onPrimary"]
          and text_cmd["letterSpacing"] == 0.5
          and text_cmd["overflow"] == "ellipsis" and text_cmd["maxLines"] == 1)
    retoken = copy.deepcopy(lib1)
    retoken["tokens"]["light"]["onPrimary"] = "#112233FF"
    retoken["textStyles"]["body"]["letterSpacing"] = 2
    check("evaluate11: 改令牌/样式引用处跟随",
          drawlib.evaluate(retoken, comps1["btn"], components=comps1)[-1]["color"]
          == "#112233FF"
          and drawlib.evaluate(retoken, comps1["btn"], components=comps1)[-1]["letterSpacing"] == 2)
    both = drawlib.evaluate(lib1, comps1["btn"], state=["pressed", "disabled"],
                            components=comps1)
    check("evaluate11: 状态列表合并序 disabled 胜 pressed",
          next(c for c in both if c["op"] == "fillPath")["fill"]
          == lib1["tokens"]["light"]["disabled"])
    both2 = drawlib.evaluate(lib1, comps1["btn"], state=["hover", "focused"],
                             components=comps1)
    check("evaluate11: 状态列表合并序 focused 胜 hover",
          next(c for c in both2 if c["op"] == "strokePath")["width"] == 2.5)
    large = drawlib.evaluate(lib1, comps1["btn"], variants={"size": "large"},
                             components=comps1)
    check("evaluate11: 变体覆盖（字号+渐变角）",
          large[-1]["fontSize"] == 19
          and next(c for c in large if c["op"] == "fillGradient")["angle"] == 0)
    large_pressed = drawlib.evaluate(lib1, comps1["btn"],
                                     variants={"size": "large"},
                                     state="pressed", components=comps1)
    check("evaluate11: 覆盖序 基础<变体<状态",
          any(c["op"] == "fillPath" and c["fill"]
              == lib1["tokens"]["light"]["pressed"] for c in large_pressed)
          and large_pressed[-1]["fontSize"] == 19)
    try:
        drawlib.evaluate(lib1, comps1["btn"], variants={"size": "huge"},
                         components=comps1)
        check("evaluate11: 未知变体取值具名报错", False, "未报错")
    except drawlib.DrawlibError as e:
        check("evaluate11: 未知变体取值具名报错",
              e.code == "unknown-variant-value")
    card_cmds = drawlib.evaluate(lib1, comps1["card"], components=comps1)
    card_texts = [c["text"] for c in card_cmds if c["op"] == "drawText"]
    check("evaluate11: instance 递归展开+properties 传参",
          card_texts == ["卡片标题", "卡片按钮", "已选"])
    inner_label = next(c for c in card_cmds
                       if c["op"] == "drawText" and c["text"] == "卡片按钮")
    check("evaluate11: instance variants/state/overrides 生效",
          abs(inner_label["fontSize"] - 19 * 56 / 72) < 1e-6
          and inner_label["color"].endswith("CC")  # opacity 0.8 覆盖
          and any(c["op"] == "fillPath" and c["fill"]
                  == lib1["tokens"]["light"]["pressed"] for c in card_cmds))
    inner_fill = next(c for c in card_cmds if c["op"] == "fillPath"
                      and c["fill"] == lib1["tokens"]["light"]["pressed"])
    check("evaluate11: instance 变换到 rect（平移+非等比缩放）",
          abs(min(p[0] for p in inner_fill["points"]) - (20 + 10)) < 0.01
          and abs(max(p[0] for p in inner_fill["points"]) - (20 + 150)) < 0.01)
    master_changed = comps11()
    master_changed["btn"]["layers"][0]["fill"] = {"token": "focus"}
    master_changed["btn"]["stateOverrides"]["pressed"]["shape"]["fill"] = \
        {"token": "focus"}
    followed = drawlib.evaluate(lib1, master_changed["card"],
                                components=master_changed)
    check("evaluate11: 改母版实例跟随、实例 override 不被冲",
          any(c["op"] == "fillPath" and c["fill"]
              == lib1["tokens"]["light"]["focus"] for c in followed)
          and next(c for c in followed if c["op"] == "drawText"
                   and c["text"] == "卡片按钮")["color"].endswith("CC"))
    badge_cmds = drawlib.evaluate(lib1, comps1["badge"], components=comps1)
    icon_fill = [c for c in badge_cmds if c["op"] == "fillPath"][1]
    check("evaluate11: icon 按 viewBox→rect 展开+fill 覆盖",
          icon_fill["fill"] == lib1["tokens"]["light"]["accent"]
          and abs(min(p[0] for p in icon_fill["points"]) - 14) < 0.2
          and abs(max(p[0] for p in icon_fill["points"]) - 34) < 0.2)
    selected_badge = drawlib.evaluate(lib1, comps1["badge"], state="selected",
                                      components=comps1)
    check("evaluate11: icon 选中态覆盖填充",
          [c for c in selected_badge if c["op"] == "fillPath"][1]["fill"]
          == lib1["tokens"]["light"]["primary"])
    # constraints：卡片拉长 300→600，拉伸区 [24,276] 内拉伸、区外保形
    wide_card = drawlib.evaluate(lib1, comps1["card"], size=(600, 190),
                                 components=comps1)
    bg_pts = fill_points(wide_card)
    check("evaluate11: constraints 拉伸区外保形区内拉伸",
          abs(min(p[0] for p in bg_pts) - 4) < 0.01
          and abs(max(p[0] for p in bg_pts) - 596) < 0.01)
    title_wide = next(c for c in wide_card if c["op"] == "drawText")
    check("evaluate11: constraints 锚左上文字保偏移与尺寸",
          title_wide["rect"] == [20, 16, 240, 28])
    tag_label = next(c for c in wide_card
                     if c["op"] == "drawText" and c["text"] == "已选")
    check("evaluate11: constraints 锚右下实例跟随平移",
          tag_label["rect"][0] > 400)
    chip_wide = drawlib.evaluate(lib1, comps1["chip"], size=(160, 64),
                                 components=comps1)
    chip_pts = fill_points(chip_wide)
    check("evaluate11: constraints 锚右下保尺寸平移（不缩放）",
          abs((max(p[0] for p in chip_pts) - min(p[0] for p in chip_pts)) - 72) < 0.01
          and abs(min(p[0] for p in chip_pts) - 84) < 0.01
          and abs(min(p[1] for p in chip_pts) - 36) < 0.01)
    reduced = drawlib.evaluate(lib1, comps1["btn"], progress=0,
                               reduced_motion=True, components=comps1)
    check("evaluate11: reducedMotion=final 直接终态",
          reduced == drawlib.evaluate(lib1, comps1["btn"], components=comps1))
    # hit 新图层
    check("hit11: 渐变层跟随形状命中",
          drawlib.hit(lib1, comps1["btn"], (80, 36), components=comps1)
          and not drawlib.hit(lib1, comps1["btn"], (2, 2), components=comps1))
    icon_hit_comp = copy.deepcopy(comps1["badge"])
    icon_hit_comp["hitAreas"] = [{"follow": "glyph", "event": "clicked"}]
    check("hit11: icon 层跟随图标形状命中",
          drawlib.hit(lib1, icon_hit_comp, (20, 30), components=comps1)
          and not drawlib.hit(lib1, icon_hit_comp, (14, 14),
                              components=comps1))
    check("hit11: instance 层跟随子组件形状命中",
          drawlib.hit(lib1, comps1["card"], (100, 146), components=comps1)
          and not drawlib.hit(lib1, comps1["card"], (24, 122),
                              components=comps1))

    # ---- 假适配器 1.1 一致性 ----
    for label, cid, kwargs in (
            ("渐变+阴影", "btn", {}),
            ("状态列表+变体", "btn", {"state": ["hover", "pressed"],
                                    "variants": {"size": "large"}}),
            ("暗色", "btn", {"theme": "dark"}),
            ("图标+选中", "badge", {"state": "selected"}),
            ("嵌套实例", "card", {}),
            ("拉伸锚点", "card", {"size": (600, 380)}),
            ("锚右下", "chip", {"size": (160, 64)}),
            ("进度中途", "btn", {"progress": 0.5})):
        ok, detail = commands_match(
            drawlib.evaluate(lib1, comps1[cid], components=comps1, **kwargs),
            adapter_fake.evaluate_fake(lib1, comps1[cid],
                                       components=comps1, **kwargs))
        check(f"fake11: {label} 命令逐条一致", ok, detail)
    fake_report = adapter_fake.capability_report(lib1)
    check("fake11: 新能力实现、无缺失降级（P3 ime 转真）",
          {"gradientFill", "shadow", "nestedInstance", "variantAxis",
           "iconDraw", "semanticBridge", "backdropBlur",
           "imeComposition"}
          <= adapter_fake.CAPABILITIES
          and fake_report["missingRequired"] == []
          and fake_report["missingOptional"] == [])

    # ---- 完整性 §8.6 全 11 项逐项缺项命中 ----
    def comp_issues(fn, **kwargs):
        lib, comps = lib11(), comps11()
        fn(lib, comps)
        return drawlib.completeness(lib, comps, **kwargs)

    check("completeness11 项1: 缺聚焦/悬停/选中态具名",
          {"missing-focused-state", "missing-hover-state",
           "missing-selected-state"} <= codes(comp_issues(
               lambda l, c: [c["btn"]["stateOverrides"].pop(s)
                             for s in ("focused", "hover", "selected")])))
    check("completeness11 项2: 渐变停靠点写死色+缺暗令牌具名",
          {"hardcoded-color", "missing-dark-token"} <= codes(comp_issues(
              lambda l, c: (c["btn"]["layers"][0]["fill"]["gradient"]["stops"][0].update(color="#FF0000FF"),
                            l["tokens"]["dark"].pop("accent")))))
    check("completeness11 项3: 文字无溢出策略具名",
          "missing-text-overflow-policy" in codes(comp_issues(
              lambda l, c: c["btn"]["layers"][1].pop("overflow"))))
    check("completeness11 项4: 细描边/小字号密度具名",
          {"density-stroke-too-thin", "density-text-too-small"} <= codes(
              comp_issues(lambda l, c: (
                  c["btn"]["layers"][0]["stroke"].update(width=0.5),
                  l["textStyles"]["body"].update(fontSize=8)))))
    check("completeness11 项5: 点击区小/焦点顺序漏组件具名",
          {"hit-area-too-small", "focus-order-missing-component"} <= codes(
              comp_issues(lambda l, c: (
                  c["btn"].update(hitAreas=[{"rect": [0, 0, 30, 30],
                                             "event": "clicked"}]),
                  l.update(focusOrder=["badge"])))))
    check("completeness11 项6: 焦点顺序未声明/重复成环/未知具名",
          {"missing-focus-order", "duplicate-focus-order",
           "unknown-focus-order-component"} <= codes(comp_issues(
               lambda l, c: l.pop("focusOrder")))
          | codes(comp_issues(lambda l, c: l.update(
              focusOrder=["btn", "btn", "ghost"]))))
    check("completeness11 项7: 无限循环/大幅位移无减少动效具名",
          "missing-reduced-motion" in codes(comp_issues(
              lambda l, c: c["btn"]["animations"][0].update(
                  loop={"count": "infinite"}, reducedMotion=None)))
          and "missing-reduced-motion" in codes(comp_issues(
              lambda l, c: c["btn"]["animations"][0].update(
                  reducedMotion=None,
                  keyframes=[{"at": 0, "layers": {
                      "shape": {"seed": [500, 500], "born": "seed"}}},
                      {"at": 1, "layers": {"shape": {"rest": True}}}]))))
    check("completeness11 项8: 图层/顶点/阴影面积超预算具名",
          {"budget-layers-exceeded", "budget-vertices-exceeded",
           "budget-shadow-area-exceeded"} <= codes(comp_issues(
              lambda l, c: l.update(budgets={"maxLayers": 2,
                                             "maxVertices": 3,
                                             "maxShadowArea": 10}))))
    check("completeness11 项9: 缺 stableId/重复 stableId 具名",
          {"missing-stable-id", "duplicate-stable-id"} <= codes(comp_issues(
              lambda l, c: (c["btn"]["semantics"].pop("stableId"),
                            c["badge"]["semantics"].update(stableId="card")))))
    check("completeness11 项10: 无示例/依赖未锁/逃生口无说明/未接线原语具名",
          {"missing-examples", "dependency-version-unlocked",
           "escape-hatch-undocumented", "unwired-behavior-primitive"}
          <= codes(comp_issues(
              lambda l, c: (l.update(examples=[],
                                     dependencies=[{"id": "base",
                                                    "version": "^1.0.0"}]),
                            c["btn"].update(escapeHatches=[{"id": "x"}])),
              target_primitives={"tap"})))
    check("completeness11 项11: 目标能力缺失/降级/未迁移逃生口具名",
          {"target-capability-missing", "target-capability-downgrade",
           "unmigrated-escape-hatch"} <= codes(comp_issues(
              lambda l, c: None,
              target_capabilities={"pathFill"},
              migrated_escape_hatches=set())))

    # ---- 迁移 ----
    migrated = drawlib.migrate(library, components)
    report = migrated["report"]
    check("migrate: drawlib/1→1.3 报告逐项列默认值",
          report["from"] == "drawlib/1" and report["to"] == "drawlib/1.3"
          and len(report["changes"]) >= 10
          and all({"path", "field", "default", "reason"} <= set(ch)
                  for ch in report["changes"])
          and migrated["library"]["schema"] == "drawlib/1.3"
          and migrated["components"]["cloud-button"]["schema"] == "drawlib/1.3")
    check("migrate: 迁移后 validate 通过",
          drawlib.validate(migrated["library"], migrated["components"]) == [])
    check("migrate: 迁移前后求值一致",
          drawlib.evaluate(library, comp, progress=0.5)
          == drawlib.evaluate(migrated["library"],
                              migrated["components"]["cloud-button"],
                              progress=0.5))
    check("migrate: 幂等（再迁移无变更）",
          drawlib.migrate(migrated["library"],
                          migrated["components"])["report"]["changes"] == [])
    unknown_old_lib, unknown_old_comps = copy.deepcopy(library), copy.deepcopy(components)
    unknown_old_lib["futureLibField"] = {"keep": [1, 2, 3]}
    unknown_old_comps["cloud-button"]["futureCompField"] = "保留"
    migrated_unknown = drawlib.migrate(unknown_old_lib, unknown_old_comps)
    check("migrate: 未知字段原样保留",
          migrated_unknown["library"]["futureLibField"] == {"keep": [1, 2, 3]}
          and migrated_unknown["components"]["cloud-button"]["futureCompField"] == "保留")
    check("migrate: 1.1 升 1.3 报告 from/to",
          drawlib.migrate(lib1, comps1)["report"]["from"] == "drawlib/1.1"
          and drawlib.migrate(lib1, comps1)["report"]["to"] == "drawlib/1.3")

    # ============================================================ P2 新项
    lib2, comps2 = lib12(), comps12()

    def mutated12(fn):
        lib, comps = lib12(), comps12()
        fn(lib, comps)
        return codes(drawlib.validate(lib, comps))

    def parity12(label, cid, **kwargs):
        ok, detail = commands_match(
            drawlib.evaluate(lib2, comps2[cid], components=comps2, **kwargs),
            adapter_fake.evaluate_fake(lib2, comps2[cid],
                                       components=comps2, **kwargs))
        check(f"fake12: {label} 命令逐条一致", ok, detail)

    check("validate12: 1.2 fixture 通过（expanded/list/backdrop/原语参数）",
          drawlib.validate(lib2, comps2) == [],
          f"{drawlib.validate(lib2, comps2)}")
    check("validate12: 行为参数坏值逐原语具名",
          mutated12(lambda l, c: c["list-row"]["behaviors"][0]["params"].update(
              direction="diagonal", align="middle", padding=[1, 2]))
          == {"bad-behavior-params"}
          and "bad-behavior-params" in mutated12(
              lambda l, c: c["scroller"]["behaviors"][1]["params"].update(
                  axis="diagonal", overscan=-1, itemCount=-1))
          and "bad-behavior-params" in mutated12(
              lambda l, c: c["slider"]["behaviors"][0]["params"].update(
                  min=100, max=0, axis="path", pathLayer=None))
          and "bad-behavior-params" in mutated12(
              lambda l, c: c["list-row"]["behaviors"][4]["params"].update(
                  kinds=["tap", "shake"], longPressMs=0))
          and "bad-behavior-params" in mutated12(
              lambda l, c: c["panel"]["behaviors"][1]["params"].update(
                  kind="sheet", modal="yes")))
    check("validate12: 行为 id 重复/未知原语/未知属性事件/未知图层具名",
          {"duplicate-behavior-id", "unknown-behavior-primitive",
           "unknown-behavior-property", "unknown-behavior-event",
           "unknown-behavior-layer"} <= mutated12(
              lambda l, c: c["toggle"]["behaviors"].extend([
                  {"primitive": "select", "property": "ghost",
                   "event": "ghost"},
                  {"primitive": "teleport"},
                  {"primitive": "focus",
                   "params": {"order": ["ghost"]}}])))
    check("validate12: stateMachine 未知动画/空转移具名",
          {"unknown-state-machine-animation",
           "unknown-state-machine-state"} <= mutated12(
              lambda l, c: c["panel"]["stateMachine"]["transitions"].append(
                  {"from": "", "to": "expanded", "trigger": "x",
                   "animation": "ghost"})))
    check("validate12: progressBinding/positionBinding 未知引用具名",
          {"unknown-progress-property", "unknown-position-property",
           "unknown-position-path-layer"} <= mutated12(
              lambda l, c: (
                  c["panel"]["animations"][0]["progressBinding"].update(
                      property="ghost"),
                  c["toggle"]["layers"][2]["positionBinding"].update(
                      property="ghost", pathLayer="ghost"))))
    check("validate12: backdrop paint 互斥/blur/opacity 具名",
          {"paint-token-xor-color", "bad-backdrop-blur",
           "bad-backdrop-opacity"} <= mutated12(
              lambda l, c: c["glass"]["layers"][1].update(fill={
                  "token": "surface",
                  "backdrop": {"blur": -1, "token": "surface",
                               "opacity": 2}})))
    check("validate12: semantics valueFrom 未知属性具名",
          "unknown-semantics-value-from" in mutated12(
              lambda l, c: c["slider"]["semantics"].update(
                  valueFrom="ghost")))

    # layout
    row_rects = drawlib.layout_rects(comps2["list-row"])
    check("layout12: row spaceBetween+center+padding rect 精确",
          row_rects == {"glyph": [12, 16, 24, 24],
                        "title": [54, 18, 100, 20],
                        "chevron": [172, 20, 16, 16]}, f"{row_rects}")
    col_rects = drawlib.layout_rects(comps2["scroller"])
    check("layout12: column stretch rect 精确",
          col_rects["row0"] == [0, 0, 200, 40]
          and col_rects["row7"] == [0, 280, 200, 40])
    grid_comp = copy.deepcopy(comps2["list-row"])
    grid_rects = drawlib.layout_rects(grid_comp, {"primitive": "layout",
        "params": {"direction": "grid", "columns": 2, "gap": 10,
                   "padding": 10, "align": "stretch", "justify": "start",
                   "items": ["glyph", "title", "chevron"]}})
    check("layout12: grid 两列均分 stretch 填格",
          grid_rects["glyph"] == [10, 10, 85, 13]
          and grid_rects["chevron"] == [10, 33, 85, 13],
          f"{grid_rects}")
    stack_rects = drawlib.layout_rects(grid_comp, {"primitive": "layout",
        "params": {"direction": "stack", "align": "start",
                   "justify": "start", "items": ["glyph", "title"]}})
    check("layout12: stack start 保留设计位置",
          stack_rects == {"glyph": [0, 0, 24, 24],
                          "title": [0, 0, 100, 20]})
    row_cmds = drawlib.evaluate(lib2, comps2["list-row"], components=comps2)
    glyph_pts = [c["points"] for c in row_cmds if c["op"] == "fillPath"][1]
    check("evaluate12: layout 变换图层（path 包围盒映射 cell）",
          abs(min(p[0] for p in glyph_pts) - 12) < 0.01
          and abs(min(p[1] for p in glyph_pts) - 16) < 0.01
          and next(c for c in row_cmds if c["op"] == "drawText")["rect"]
          == [54, 18, 100, 20])

    # scroll
    check("scroll12: 虚拟窗口区间（含 overscan 逻辑单位）",
          drawlib.scroll_visible_range(comps2["scroller"], offset=[0, 0])
          == (0, 4)
          and drawlib.scroll_visible_range(comps2["scroller"],
                                           offset=[0, 80]) == (1, 6)
          and drawlib.scroll_visible_range(comps2["scroller"],
                                           offset=[0, 9999]) == (4, 8))
    scroll_cmds = drawlib.evaluate(lib2, comps2["scroller"],
                                   components=comps2)
    check("evaluate12: scroll clip 包围+虚拟窗口只发可见行",
          [c["op"] for c in scroll_cmds]
          == ["clipRect"] + ["fillPath"] * 4 + ["clipEnd"]
          and scroll_cmds[0]["rect"] == [0, 0, 200, 120])
    scrolled = drawlib.evaluate(
        lib2, comps2["scroller"], components=comps2,
        behavior_state={"scroll": {"offset": [0, 80]}})
    row1_pts = scrolled[1]["points"]
    check("evaluate12: scroll 偏移平移 items",
          abs(min(p[1] for p in row1_pts) - (-40)) < 0.01
          and len([c for c in scrolled if c["op"] == "fillPath"]) == 5)

    # select / value / focus / gesture / overlay / transition 纯函数
    initial = drawlib.behavior_initial_state(comps2["list-row"])
    check("behavior12: 初始状态（单选本项标识/焦点/手势）",
          initial["select"]["selected"] == "a"
          and initial["pick-b"]["selected"] is None
          and initial["focus"]["focused"] == "glyph"
          and initial["gesture"]["last"] is None)
    state2, emitted, announce = drawlib.apply_behavior_event(
        comps2["list-row"], initial,
        {"type": "select", "behavior": "pick-b", "item": "b"})
    check("behavior12: 单选组互斥+emitted+播报",
          state2["pick-b"]["selected"] == "b"
          and state2["select"]["selected"] is None
          and emitted == [{"event": "changed", "behavior": "pick-b",
                           "value": "b", "property": "choice"}]
          and announce == {"role": "listItem", "label": "行标题",
                           "value": "b", "state": "selected"}
          and initial["select"]["selected"] == "a")  # 入参不被修改
    toggle_state, toggle_emitted, toggle_announce = \
        drawlib.apply_behavior_event(comps2["toggle"], None,
                                     {"type": "select"})
    check("behavior12: toggle 选择翻转+expanded 播报",
          toggle_state["select"]["selected"] is True
          and toggle_emitted[0]["value"] is True
          and toggle_announce["state"] == "expanded"
          and toggle_announce["value"] is True)
    multi_comp = copy.deepcopy(comps2["list-row"])
    multi_comp["behaviors"][1]["params"] = {"mode": "multiple"}
    multi_comp["properties"][1]["default"] = []
    multi_state, _, _ = drawlib.apply_behavior_event(
        multi_comp, None, {"type": "select", "item": "x"})
    multi_state, _, _ = drawlib.apply_behavior_event(
        multi_comp, multi_state, {"type": "select", "item": "y"})
    multi_state, _, _ = drawlib.apply_behavior_event(
        multi_comp, multi_state, {"type": "select", "item": "x"})
    check("behavior12: multiple 选择增删",
          multi_state["select"]["selected"] == ["y"])
    check("value12: 直线拖动值映射+step 吸附",
          drawlib.value_from_point(
              {**comps2["slider"], "behaviors": [
                  {"primitive": "valueDrag", "property": "value",
                   "event": "changed",
                   "params": {"min": 0, "max": 100, "step": 5,
                              "axis": "horizontal",
                              "trackLayer": "track"}}]},
              point=[100, 48]) == 50
          and drawlib.value_from_point(
              {**comps2["slider"], "behaviors": [
                  {"primitive": "valueDrag", "property": "value",
                   "event": "changed",
                   "params": {"min": 0, "max": 100, "step": 5,
                              "axis": "horizontal",
                              "trackLayer": "track"}}]},
              point=[103, 48]) == 50)
    check("value12: 沿路径弧长值映射（顶点/起点/终点）",
          drawlib.value_from_point(comps2["slider"], point=[100, 8]) == 50
          and drawlib.value_from_point(comps2["slider"], point=[10, 48]) == 0
          and drawlib.value_from_point(comps2["slider"],
                                       point=[190, 48]) == 100)
    value_state, value_emitted, value_announce = \
        drawlib.apply_behavior_event(
            comps2["slider"], None, {"type": "value", "point": [100, 8]})
    check("behavior12: value 事件沿路径+valueText 播报",
          value_state["valueDrag"]["value"] == 50
          and value_emitted[0]["event"] == "changed"
          and value_announce == {"role": "slider", "label": "数值",
                                 "value": "50%", "state": "focused"})
    check("focus12: 遍历序+next wrap/不回绕",
          drawlib.focus_traversal(comps2["list-row"])
          == ["glyph", "title", "chevron"]
          and drawlib.next_focus(comps2["list-row"], "chevron", 1) == "glyph"
          and drawlib.next_focus(comps2["list-row"], "glyph", -1)
          == "chevron"
          and drawlib.next_focus(comps2["slider"], "thumb", 1) == "thumb")
    focus_state, _, _ = drawlib.apply_behavior_event(
        comps2["list-row"], None, {"type": "focusNext"})
    focus_state, _, _ = drawlib.apply_behavior_event(
        comps2["list-row"], focus_state, {"type": "focusPrev"})
    check("behavior12: focusNext/Prev 事件",
          focus_state["focus"] == {"focused": "glyph", "index": 0})
    gesture_state, gesture_emitted, _ = drawlib.apply_behavior_event(
        comps2["list-row"], None,
        {"type": "gesture", "kind": "longPress", "durationMs": 500})
    check("behavior12: gesture 事件记录",
          gesture_state["gesture"]["last"]
          == {"kind": "longPress", "durationMs": 500}
          and gesture_emitted[0]["value"] == "longPress")
    scroll_state, _, _ = drawlib.apply_behavior_event(
        comps2["scroller"], None, {"type": "scroll", "delta": [0, 9999]})
    check("behavior12: scroll 事件偏移钳制到内容末",
          scroll_state["scroll"]["offset"] == [0, 200])

    # overlay / stateMachine / progressBinding / positionBinding 求值
    panel_closed = drawlib.evaluate(lib2, comps2["panel"], components=comps2)
    panel_open_state, _, panel_announce = drawlib.apply_behavior_event(
        comps2["panel"], None, {"type": "overlayOpen"})
    panel_open = drawlib.evaluate(
        lib2, comps2["panel"], components=comps2,
        behavior_state=panel_open_state, properties={"progress": 1})
    check("evaluate12: overlay 关闭不发 content、打开 content 最后发",
          all(c.get("fill") != lib2["tokens"]["light"]["accent"]
              for c in panel_closed)
          and panel_open[-1]["op"] == "fillPath"
          and panel_open[-1]["fill"] == lib2["tokens"]["light"]["accent"]
          and panel_announce["state"] == "expanded")
    trans_state, trans_emitted, trans_announce = \
        drawlib.apply_behavior_event(
            comps2["panel"], None,
            {"type": "transition", "trigger": "toggle"})
    check("behavior12: 状态机转移+动画具名+播报",
          trans_state["stateMachine"]["current"] == "expanded"
          and trans_emitted == [{"event": "toggle",
                                 "behavior": "stateMachine",
                                 "value": "expanded",
                                 "animation": "expand"}]
          and trans_announce["state"] == "expanded")

    # key 事件：返回/焦点/方向/激活（未消费=emitted 空+state 不变）
    def key_event(comp, state, key):
        return drawlib.apply_behavior_event(
            comp, state, {"type": "key", "key": key})

    panel_key_state, _, _ = key_event(comps2["panel"], None, "enter")
    panel_key_state, back_emitted, back_announce = key_event(
        comps2["panel"], panel_key_state, "back")
    check("key12: back 关浮层+select 同步+emitted/播报",
          panel_key_state["overlay"]["open"] is False
          and panel_key_state["select"] == {"selected": False,
                                            "value": False}
          and back_emitted == [{"event": "overlay-changed",
                                "behavior": "overlay", "value": False,
                                "property": "expanded"}]
          and back_announce["value"] is False
          and back_announce["state"] == "collapsed")
    panel_initial = drawlib.behavior_initial_state(comps2["panel"])
    unconsumed_state, unconsumed_emitted, _ = key_event(
        comps2["panel"], None, "back")
    check("key12: back 无浮层未消费（平台默认退出）",
          unconsumed_emitted == [] and unconsumed_state == panel_initial)
    no_dismiss = copy.deepcopy(comps2["panel"])
    for behavior in no_dismiss["behaviors"]:
        if behavior["primitive"] == "overlay":
            behavior["params"]["dismissOnBack"] = False
    no_dismiss_open, _, _ = key_event(no_dismiss, None, "enter")
    no_dismiss_state, no_dismiss_emitted, _ = key_event(
        no_dismiss, no_dismiss_open, "back")
    check("key12: dismissOnBack=False 时 back 未消费",
          no_dismiss_emitted == []
          and no_dismiss_state == no_dismiss_open
          and no_dismiss_state["overlay"]["open"] is True)
    escape_state, _, _ = key_event(comps2["panel"], None, "enter")
    escape_state, escape_emitted, escape_announce = key_event(
        comps2["panel"], escape_state, "escape")
    check("key12: escape 关浮层+select 同步",
          escape_state["overlay"]["open"] is False
          and escape_state["select"]["selected"] is False
          and escape_emitted[0]["value"] is False
          and escape_announce["value"] is False)
    tab_state, tab_emitted, _ = key_event(comps2["list-row"], None, "tab")
    tab_state, _, _ = key_event(comps2["list-row"], tab_state, "tab")
    tab_state, _, _ = key_event(comps2["list-row"], tab_state, "tab")
    wrapped = tab_state["focus"] == {"focused": "glyph", "index": 0}
    tab_state, shift_emitted, _ = key_event(
        comps2["list-row"], tab_state, "shiftTab")
    no_focus_state, no_focus_emitted, _ = key_event(
        comps2["scroller"], None, "tab")
    _, _, glass_tab_announce = key_event(comps2["glass"], None, "tab")
    check("key12: tab/shiftTab 环绕+无 focus 未消费+播报 focused",
          tab_emitted[0]["event"] == "focusNext"
          and tab_emitted[0]["value"] == "title" and wrapped
          and tab_state["focus"] == {"focused": "chevron", "index": 2}
          and shift_emitted[0]["event"] == "focusPrev"
          and no_focus_emitted == []
          and no_focus_state
          == drawlib.behavior_initial_state(comps2["scroller"])
          and glass_tab_announce["state"] == "focused")
    arrow_state, arrow_emitted, arrow_announce = key_event(
        comps2["slider"], None, "right")
    arrow_state, _, _ = key_event(comps2["slider"], arrow_state, "up")
    arrow_state, _, _ = key_event(comps2["slider"], arrow_state, "left")
    arrow_state, _, _ = key_event(comps2["slider"], arrow_state, "down")
    clamp_hi, clamp_hi_emitted, _ = key_event(
        comps2["slider"], {"valueDrag": {"value": 100}}, "right")
    clamp_lo, _, _ = key_event(
        comps2["slider"], {"valueDrag": {"value": 0}}, "left")
    no_step = copy.deepcopy(comps2["slider"])
    no_step["behaviors"][0]["params"] = {
        "min": 0, "max": 200, "axis": "path", "pathLayer": "arc"}
    no_step_state, _, _ = key_event(no_step, None, "right")
    check("key12: 方向键滑杆 step 步进+钳制+缺省 (max-min)/20",
          arrow_emitted[0]["value"] == 30
          and arrow_announce["value"] == "30%"
          and arrow_state["valueDrag"]["value"] == 25
          and clamp_hi["valueDrag"]["value"] == 100
          and clamp_hi_emitted[0]["value"] == 100
          and clamp_lo["valueDrag"]["value"] == 0
          and no_step_state["valueDrag"]["value"] == 35)
    scroll_key_state, scroll_key_emitted, _ = key_event(
        comps2["scroller"], None, "down")
    scroll_key_state, _, _ = key_event(
        comps2["scroller"], scroll_key_state, "down")
    scroll_key_state, _, _ = key_event(
        comps2["scroller"], scroll_key_state, "up")
    for _ in range(10):
        scroll_key_state, _, _ = key_event(
            comps2["scroller"], scroll_key_state, "down")
    no_item = copy.deepcopy(comps2["scroller"])
    del no_item["behaviors"][1]["params"]["itemSize"]
    no_item_state, _, _ = key_event(no_item, None, "down")
    check("key12: 方向键滚动 itemSize 步进+钳制+缺省视口一半",
          scroll_key_emitted[0]["value"] == [0, 40]
          and scroll_key_state["scroll"]["offset"] == [0, 200]
          and no_item_state["scroll"]["offset"] == [0, 60])
    enter_state, enter_emitted, enter_announce = key_event(
        comps2["panel"], None, "enter")
    enter_state, enter_emitted2, enter_announce2 = key_event(
        comps2["panel"], enter_state, "enter")
    check("key12: enter 开关展开面板+select 同步+播报",
          enter_emitted[0]["value"] is True
          and enter_announce["state"] == "expanded"
          and enter_announce["value"] is True
          and enter_state["overlay"]["open"] is False
          and enter_state["select"] == {"selected": False, "value": False}
          and enter_emitted2[0]["value"] is False
          and enter_announce2["value"] is False)
    space_state, space_emitted, space_announce = key_event(
        comps2["toggle"], None, "space")
    space_state, _, space_announce2 = key_event(
        comps2["toggle"], space_state, "space")
    check("key12: space 切开关+播报",
          space_emitted[0]["value"] is True
          and space_announce["state"] == "expanded"
          and space_state["select"]["selected"] is False
          and space_announce2["value"] is False
          and space_announce2["state"] == "focused")
    tap_key_state, tap_key_emitted, _ = key_event(
        comps2["glass"], None, "enter")
    single_key_state, single_key_emitted, _ = key_event(
        comps2["list-row"],
        {"select": {"selected": None, "value": "b"},
         "pick-b": {"selected": "b", "value": "b"}}, "enter")
    idle_state, idle_emitted, _ = key_event(comps2["scroller"], None,
                                            "enter")
    _, arrow_idle_emitted, _ = key_event(comps2["glass"], None, "right")
    check("key12: enter 激活 tap/single 组互斥+无行为未消费",
          tap_key_emitted == [{"event": "tap", "behavior": "tap",
                               "value": True}]
          and tap_key_state["tap"]["pressed"] is False
          and single_key_state["select"]["selected"] == "a"
          and single_key_state["pick-b"]["selected"] is None
          and single_key_emitted[0]["value"] == "a"
          and idle_emitted == []
          and idle_state
          == drawlib.behavior_initial_state(comps2["scroller"])
          and arrow_idle_emitted == [])
    try:
        key_event(comps2["glass"], None, "f1")
        unknown_key_ok = False
    except drawlib.DrawlibError as e:
        unknown_key_ok = e.code == "unknown-key" and "f1" in e.message
    try:
        adapter_fake.apply_behavior_event(
            comps2["glass"], None, {"type": "key", "key": "f1"})
        unknown_key_ok = False
    except adapter_fake.FakeAdapterError as e:
        unknown_key_ok = unknown_key_ok and "unknown-key" in str(e)
    check("key12: 未知 key 具名报错（参考+假适配器）", unknown_key_ok)
    key_parity_ok, key_parity_detail = True, ""
    for cid, keys in (
            ("panel", ["enter", "back", "back", "enter", "escape",
                       "space", "space"]),
            ("list-row", ["tab", "tab", "tab", "shiftTab", "enter"]),
            ("slider", ["right", "up", "left", "down", "tab"]),
            ("scroller", ["down", "down", "up", "tab", "enter", "back"]),
            ("toggle", ["space", "space", "tab"]),
            ("glass", ["enter", "tab", "right", "back"])):
        ref_state = fake_state = None
        for key in keys:
            ref_result = drawlib.apply_behavior_event(
                comps2[cid], ref_state, {"type": "key", "key": key})
            fake_result = adapter_fake.apply_behavior_event(
                comps2[cid], fake_state, {"type": "key", "key": key})
            if ref_result != fake_result:
                key_parity_ok = False
                key_parity_detail = f"{cid} {key}: {ref_result} vs {fake_result}"
            ref_state, fake_state = ref_result[0], fake_result[0]
    check("key12: drawlib 与假适配器同 key 序列结果一致",
          key_parity_ok, key_parity_detail)
    seed_cmds = drawlib.evaluate(
        lib2, comps2["panel"], components=comps2,
        behavior_state=panel_open_state, properties={"progress": 0})
    check("evaluate12: progressBinding 属性归一化 scrub（0 种子/1 静止）",
          drawlib.polygon_area(seed_cmds[-1]["points"]) < 1e-9
          and drawlib.polygon_area(panel_open[-1]["points"]) > 10000)
    behavior_bound = copy.deepcopy(comps2["panel"])
    behavior_bound["animations"][0]["progressBinding"] = {
        "behavior": "select"}
    bound_open = drawlib.evaluate(
        lib2, behavior_bound, components={**comps2, "panel": behavior_bound},
        behavior_state={"select": {"selected": True, "value": True},
                        "overlay": {"open": True}})
    check("evaluate12: progressBinding 行为形归一化",
          drawlib.polygon_area(bound_open[-1]["points"]) > 10000)
    thumb_off = drawlib.evaluate(lib2, comps2["toggle"], components=comps2)
    thumb_on = drawlib.evaluate(lib2, comps2["toggle"], components=comps2,
                                properties={"on": True})
    def thumb_center(cmds):
        pts = cmds[-1]["points"]
        return ((min(p[0] for p in pts) + max(p[0] for p in pts)) / 2,
                (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2)
    check("evaluate12: positionBinding 开关拇指沿路径两端",
          thumb_center(thumb_off) == (16, 16)
          and thumb_center(thumb_on) == (48, 16),
          f"{thumb_center(thumb_off)} {thumb_center(thumb_on)}")
    slider_cmds = drawlib.evaluate(lib2, comps2["slider"],
                                   components=comps2)
    check("evaluate12: positionBinding 滑杆拇指弧长定位（25%）",
          thumb_center(slider_cmds) == (55, 28),
          f"{thumb_center(slider_cmds)}")
    expanded_cmds = drawlib.evaluate(
        lib2, comps2["panel"], components=comps2, state="expanded")
    check("evaluate12: expanded 状态覆盖合并",
          expanded_cmds[0]["fill"] == lib2["tokens"]["light"]["primary"])

    # backdrop
    glass_cmds = drawlib.evaluate(lib2, comps2["glass"], components=comps2)
    backdrop_cmd = next(c for c in glass_cmds if c["op"] == "backdropBlur")
    check("evaluate12: backdropBlur 命令 blur/tint（opacity 乘入）",
          backdrop_cmd["blur"] == 18
          and backdrop_cmd["tint"]
          == lib2["tokens"]["light"]["surface"][:7] + "80"
          and [c["op"] for c in glass_cmds]
          == ["fillGradient", "backdropBlur", "strokePath", "drawText"])

    # 完整性新 code
    def comp12_issues(fn, **kwargs):
        lib, comps = lib12(), comps12()
        fn(lib, comps)
        return drawlib.completeness(lib, comps, **kwargs)

    check("completeness12: 1.2 fixture 无 blocking",
          not any(i["severity"] == "blocking"
                  for i in drawlib.completeness(
                      lib2, comps2,
                      target_capabilities=adapter_fake.CAPABILITIES)),
          f"{drawlib.completeness(lib2, comps2, target_capabilities=adapter_fake.CAPABILITIES)}")
    check("completeness12: select/valueDrag/overlay 缺 property/event 具名",
          {"missing-behavior-property", "missing-behavior-event"}
          <= codes(comp12_issues(
              lambda l, c: [b.pop(k) for cid in ("toggle", "slider", "panel")
                            for b in c[cid]["behaviors"]
                            for k in ("property", "event") if k in b])))
    check("completeness12: backdrop 面积预算/能力声明具名",
          {"budget-backdrop-area-exceeded",
           "missing-backdrop-capability"} <= codes(comp12_issues(
              lambda l, c: (l["budgets"].update(maxBackdropArea=100),
                            l["capabilities"].update(
                                required=[cap for cap in
                                          l["capabilities"]["required"]
                                          if cap != "backdropBlur"])))) )
    # P3 期望更新：legacy input 映射 textEdit，不再 unwired blocking
    input_issues = comp12_issues(
        lambda l, c: (
            c["panel"]["stateMachine"]["transitions"][0].update(
                animation="ghost"),
            c["panel"]["animations"][0]["progressBinding"].update(
                property="ghost"),
            c["toggle"]["behaviors"].append({"primitive": "input"})))
    check("completeness12: 状态机未知动画/进度未知属性具名、input 不再未接线",
          {"unknown-state-machine-animation", "unknown-progress-property"}
          <= codes(input_issues)
          and "unwired-behavior-primitive" not in codes(input_issues))
    check("completeness12: expanded 声明无长相警告",
          "missing-expanded-state" in codes(comp12_issues(
              lambda l, c: c["toggle"]["stateOverrides"].pop("expanded"))))

    # 迁移 1->1.1->1.2 / 1.1->1.2
    migrated12 = drawlib.migrate(library, components)
    check("migrate12: drawlib/1→1.1→1.2→1.3 步骤与报告",
          migrated12["report"]["from"] == "drawlib/1"
          and migrated12["report"]["to"] == "drawlib/1.3"
          and migrated12["report"]["steps"]
          == ["drawlib/1 -> drawlib/1.1", "drawlib/1.1 -> drawlib/1.2",
              "drawlib/1.2 -> drawlib/1.3"]
          and migrated12["library"]["schema"] == "drawlib/1.3"
          and migrated12["components"]["cloud-button"]["behaviors"][0]["id"]
          == "tap"
          and drawlib.validate(migrated12["library"],
                               migrated12["components"]) == []
          and drawlib.evaluate(library, comp, progress=0.5)
          == drawlib.evaluate(migrated12["library"],
                              migrated12["components"]["cloud-button"],
                              progress=0.5)
          and drawlib.migrate(migrated12["library"],
                              migrated12["components"])["report"]["changes"]
          == [])
    migrated_from11 = drawlib.migrate(lib1, comps1)
    check("migrate12: drawlib/1.1→1.2→1.3 补行为 id",
          migrated_from11["report"]["steps"]
          == ["drawlib/1.1 -> drawlib/1.2", "drawlib/1.2 -> drawlib/1.3"]
          and migrated_from11["library"]["schema"] == "drawlib/1.3"
          and all(b.get("id") for c in migrated_from11["components"].values()
                  for b in c.get("behaviors") or [])
          and drawlib.validate(migrated_from11["library"],
                               migrated_from11["components"]) == [])

    # 假适配器同口径：求值场景 + 行为函数逐条
    parity12("layout row", "list-row")
    parity12("toggle 关", "toggle")
    parity12("toggle 开 properties", "toggle", properties={"on": True})
    parity12("slider 弧长定位", "slider")
    parity12("slider 值 80", "slider", properties={"value": 80})
    parity12("panel 关闭", "panel")
    parity12("panel 打开+进度绑定", "panel",
             behavior_state=panel_open_state, properties={"progress": 0.5})
    parity12("glass backdrop", "glass")
    parity12("glass 暗色", "glass", theme="dark")
    parity12("scroll 虚拟窗口", "scroller")
    parity12("scroll 偏移 80", "scroller",
             behavior_state={"scroll": {"offset": [0, 80]}})
    parity12("expanded 状态", "panel", state="expanded")
    fake_behavior_ok = True
    fake_behavior_detail = ""
    for cid in comps2:
        if drawlib.behavior_initial_state(comps2[cid]) != \
                adapter_fake.behavior_initial_state(comps2[cid]):
            fake_behavior_ok = False
            fake_behavior_detail = f"{cid} initial"
    for cid, event in (
            ("list-row", {"type": "select", "behavior": "pick-b",
                          "item": "b"}),
            ("list-row", {"type": "focusNext"}),
            ("list-row", {"type": "gesture", "kind": "swipe",
                          "delta": [60, 0]}),
            ("toggle", {"type": "select"}),
            ("slider", {"type": "value", "point": [100, 8]}),
            ("scroller", {"type": "scroll", "delta": [0, 90]}),
            ("panel", {"type": "overlayOpen"}),
            ("panel", {"type": "transition", "trigger": "toggle"})):
        if drawlib.apply_behavior_event(comps2[cid], None, event) != \
                adapter_fake.apply_behavior_event(comps2[cid], None, event):
            fake_behavior_ok = False
            fake_behavior_detail = f"{cid} {event}"
    if drawlib.layout_rects(comps2["list-row"]) != \
            adapter_fake.layout_rects(comps2["list-row"]) \
            or drawlib.scroll_visible_range(comps2["scroller"],
                                            offset=[0, 80]) != \
            adapter_fake.scroll_visible_range(comps2["scroller"],
                                              offset=[0, 80]) \
            or drawlib.value_from_point(comps2["slider"], point=[60, 20]) != \
            adapter_fake.value_from_point(comps2["slider"], point=[60, 20]) \
            or drawlib.focus_traversal(comps2["list-row"]) != \
            adapter_fake.focus_traversal(comps2["list-row"]) \
            or drawlib.next_focus(comps2["list-row"], "chevron", 1) != \
            adapter_fake.next_focus(comps2["list-row"], "chevron", 1):
        fake_behavior_ok = False
        fake_behavior_detail = "pure functions"
    check("fake12: 行为函数逐条一致（initial/apply/layout/scroll/value/focus）",
          fake_behavior_ok, fake_behavior_detail)
    check("fake12: 能力矩阵含 backdropBlur 与新原语、无缺失（P3）",
          {"backdropBlur", "layoutContainer", "scroll", "focusTraversal",
           "selection", "valueDrag", "pathScrub", "gesture", "overlay",
           "stateMachine", "progressBinding", "imeComposition",
           "textEdit", "clipboard", "rootInsets", "keyboardAvoidance"}
          <= adapter_fake.CAPABILITIES
          and adapter_fake.capability_report(lib2)["missingOptional"] == []
          and adapter_fake.capability_report(lib2)["missingRequired"] == [])

    # ============================================================ P3 新项
    lib3, comps3 = lib13(), comps13()
    field, area, password, dialog = (comps3[c] for c in
                                     ("field", "area", "password", "dialog"))

    def apply13(comp, state, event):
        return drawlib.apply_behavior_event(comp, state, event)

    def chain13(comp, events, state=None):
        emitted_all, announce = [], None
        for event in events:
            state, emitted, announce = apply13(comp, state, event)
            emitted_all.extend(emitted)
        return state, emitted_all, announce

    check("validate13: 1.3 fixture 通过（textbox/root/textEdit）",
          drawlib.validate(lib3, comps3) == [],
          f"{drawlib.validate(lib3, comps3)}")
    check("validate13: 四版本 schema 均接受",
          drawlib.validate(library, components) == []
          and drawlib.validate(lib1, comps1) == []
          and drawlib.validate(lib2, comps2) == []
          and drawlib.validate(lib3, comps3) == [])

    def mutated13(fn):
        lib, comps = lib13(), comps13()
        fn(lib, comps)
        return drawlib.validate(lib, comps)

    bad_params = mutated13(lambda l, c: c["field"]["behaviors"][0][
        "params"].update(multiline="yes", placeholder=3, maxLength=0,
                         inputType="date", action="go", readOnly=1,
                         initialText=5, submitEvent="ghost",
                         validate={"required": 1, "minLength": -1,
                                   "pattern": "["}))
    check("validate13: textEdit 参数坏值逐字段具名",
          {"bad-behavior-params", "unknown-behavior-event"}
          <= codes(bad_params)
          and all(any(field in i["path"] for i in bad_params)
                  for field in ("multiline", "placeholder", "maxLength",
                                "inputType", "action", "readOnly",
                                "initialText", "validate.required",
                                "validate.minLength", "validate.pattern")))
    check("validate13: textLayer 缺失/未知/非文本层具名",
          "bad-behavior-params" in codes(mutated13(
              lambda l, c: c["field"]["behaviors"][0]["params"].pop(
                  "textLayer")))
          and "unknown-behavior-layer" in codes(mutated13(
              lambda l, c: c["field"]["behaviors"][0]["params"].update(
                  textLayer="ghost")))
          and "bad-behavior-params" in codes(mutated13(
              lambda l, c: c["field"]["behaviors"][0]["params"].update(
                  textLayer="bg"))))
    check("validate13: root inset 负值/避让与深色未知值具名",
          {"negative-root-inset", "unknown-keyboard-avoidance",
           "unknown-root-dark-mode"} <= codes(mutated13(
               lambda l, c: l["root"].update(
                   insets={"top": -1}, keyboardAvoidance="float",
                   darkMode="auto"))))
    check("completeness13: 1.3 fixture 干净",
          drawlib.completeness(lib3, comps3,
                               target_capabilities=adapter_fake.CAPABILITIES,
                               target_primitives={"textEdit", "focus", "tap",
                                                  "overlay"}) == [],
          f"{drawlib.completeness(lib3, comps3)}")

    def comp13_issues(fn, **kwargs):
        lib, comps = lib13(), comps13()
        fn(lib, comps)
        return drawlib.completeness(lib, comps, **kwargs)

    check("completeness13: textEdit 缺层/属性/事件/placeholder 具名",
          {"missing-text-edit-layer", "missing-text-edit-property",
           "missing-text-edit-event", "missing-text-placeholder"}
          <= codes(comp13_issues(lambda l, c: (
              c["field"]["behaviors"][0]["params"].pop("textLayer"),
              c["field"]["behaviors"][0]["params"].pop("placeholder"),
              c["field"]["behaviors"][0].pop("property"),
              c["field"]["behaviors"][0].pop("event"))))
          and "unknown-text-edit-layer" in codes(comp13_issues(
              lambda l, c: c["field"]["behaviors"][0]["params"].update(
                  textLayer="ghost"))))
    check("completeness13: textbox 缺标签/值指向/root 坏值具名",
          {"missing-textbox-label", "missing-textbox-value",
           "negative-root-inset", "unknown-keyboard-avoidance"}
          <= codes(comp13_issues(lambda l, c: (
              c["field"]["semantics"].pop("label"),
              c["field"]["semantics"].pop("valueFrom"),
              l["root"].update(insets={"bottom": -2},
                               keyboardAvoidance="float")))))

    # 文本状态面
    initial13 = drawlib.behavior_initial_state(field)
    check("text13: 初始状态（required 校验/光标选区/空组词）",
          initial13["textEdit"] == {
              "text": "", "caret": 0, "selStart": 0, "selEnd": 0,
              "composing": None, "undo": [], "redo": [],
              "valid": False, "error": "required"})
    state13, emitted13, announce13 = chain13(field, [
        {"type": "textInsert", "text": "张三"},
        {"type": "submit"}])
    check("text13: 插入+提交 emitted/播报 textbox",
          state13["textEdit"]["text"] == "张三"
          and state13["textEdit"]["valid"] is True
          and emitted13[0] == {"event": "change", "behavior": "textEdit",
                               "value": "张三", "property": "text"}
          and emitted13[1]["event"] == "submitted"
          and emitted13[1]["valid"] is True
          and emitted13[1]["action"] == "done"
          and announce13 == {"role": "textbox", "label": "姓名",
                             "value": "张三", "state": "focused"})
    state13, emitted13, _ = chain13(field, [
        {"type": "textInsert", "text": "hello"},
        {"type": "setSelection", "start": 4, "end": 1},
        {"type": "textInsert", "text": "ELL"},
        {"type": "textDelete", "dir": "backward"},
        {"type": "key", "key": "home"},
        {"type": "key", "key": "delete"}])
    check("text13: 选区归一化/替换/前后删/home",
          state13["textEdit"]["text"] == "ELo"
          and state13["textEdit"]["caret"] == 0
          and any(e["event"] == "selectionChange" for e in emitted13))
    state13, _, _ = chain13(field, [
        {"type": "textInsert", "text": "ab"},
        {"type": "key", "key": "selectAll"},
        {"type": "key", "key": "left"},
        {"type": "key", "key": "right"},
        {"type": "key", "key": "end"}])
    check("text13: selectAll/方向键折叠选区/end",
          state13["textEdit"]["caret"] == 2
          and state13["textEdit"]["selStart"] == 2)
    state13, _, _ = chain13(field, [
        {"type": "textInsert", "text": "😀a"},
        {"type": "key", "key": "backspace"},
        {"type": "key", "key": "backspace"}])
    check("text13: 码点索引（emoji 一码点删除）",
          state13["textEdit"]["text"] == ""
          and state13["textEdit"]["caret"] == 0)
    state13, emitted13, _ = chain13(field, [
        {"type": "compositionStart"},
        {"type": "compositionUpdate", "text": "ni"},
        {"type": "key", "key": "backspace"}])
    check("text13: 组词中 backspace 先改组词串",
          state13["textEdit"]["text"] == "n"
          and state13["textEdit"]["composing"]
          == {"start": 0, "end": 1, "text": "n"}
          and state13["textEdit"]["undo"] == [])
    state13, emitted13, _ = chain13(field, [
        {"type": "compositionStart"},
        {"type": "compositionUpdate", "text": "ni"},
        {"type": "compositionUpdate", "text": "你"},
        {"type": "compositionCommit"},
        {"type": "undo"},
        {"type": "redo"}])
    check("text13: 组词 commit 替换区间进 undo/redo",
          state13["textEdit"]["text"] == "你"
          and state13["textEdit"]["composing"] is None
          and len(state13["textEdit"]["undo"]) == 1
          and any(e.get("composition") == "commit" for e in emitted13))
    state13, _, _ = chain13(field, [
        {"type": "compositionUpdate", "text": "ni"},
        {"type": "compositionCommit", "text": "你好"}])
    check("text13: commit 带文本替换组词区间",
          state13["textEdit"]["text"] == "你好"
          and state13["textEdit"]["caret"] == 2)
    state13, _, _ = chain13(field, [
        {"type": "textInsert", "text": "x"},
        {"type": "compositionUpdate", "text": "hao"},
        {"type": "compositionCancel"}])
    check("text13: 组词 cancel 删组词串不进 undo",
          state13["textEdit"]["text"] == "x"
          and len(state13["textEdit"]["undo"]) == 1)
    state13, emitted13, _ = chain13(field, [
        {"type": "compositionUpdate", "text": "ni"},
        {"type": "key", "key": "back"}])
    check("text13: back 先取消组词",
          state13["textEdit"]["text"] == ""
          and state13["textEdit"]["composing"] is None
          and emitted13[-1].get("composition") == "cancel")
    state13, emitted13, _ = apply13(
        area, None, {"type": "textInsert", "text": "一二三四五六七八九十甲乙"})
    check("text13: maxLength 码点截断具名",
          len(state13["textEdit"]["text"]) == 10
          and emitted13[0].get("truncated") is True)
    state13, _, _ = chain13(area, [{"type": "textInsert", "text": "ab"}])
    check("text13: minLength 校验与空可选口径",
          state13["textEdit"]["valid"] is False
          and state13["textEdit"]["error"] == "minLength"
          and drawlib.behavior_initial_state(area)["textEdit"]["valid"]
          is True)
    state13, _, announce13 = chain13(password, [
        {"type": "textInsert", "text": "!"},
        {"type": "submit"}])
    check("text13: pattern fullmatch 校验+密码播报掩码",
          state13["textEdit"]["error"] == "pattern"
          and announce13["value"] == "•" * 7)
    readonly = copy.deepcopy(field)
    readonly["behaviors"][0]["params"]["readOnly"] = True
    readonly["properties"][0]["default"] = "只读"
    state13, emitted13, _ = chain13(readonly, [
        {"type": "textInsert", "text": "改"},
        {"type": "key", "key": "backspace"},
        {"type": "clipboard", "op": "cut"}])
    check("text13: readOnly 拒改具名",
          state13["textEdit"]["text"] == "只读"
          and all(e.get("rejected") == "readOnly" for e in emitted13))
    state13, emitted13, _ = chain13(field, [
        {"type": "textInsert", "text": "hello"},
        {"type": "setSelection", "start": 1, "end": 4},
        {"type": "clipboard", "op": "copy"},
        {"type": "clipboard", "op": "cut"},
        {"type": "clipboard", "op": "paste", "text": "XYZ"}])
    check("text13: 剪贴板 copy/cut 回传+paste 插入",
          [e["value"] for e in emitted13 if e["event"] == "clipboard"]
          == ["ell", "ell"]
          and state13["textEdit"]["text"] == "hXYZo")
    state13, emitted13, _ = apply13(
        field, None, {"type": "clipboard", "op": "paste"})
    check("text13: paste 无文本具名拒绝",
          emitted13[0].get("rejected") == "emptyClipboard")
    undo_state = None
    for _ in range(70):
        undo_state, _, _ = apply13(
            field, undo_state, {"type": "textInsert", "text": "x"})
    check("text13: undo 栈有界 64",
          len(undo_state["textEdit"]["undo"]) == 64
          and len(undo_state["textEdit"]["text"]) == 70)
    state13, emitted13, _ = chain13(field, [
        {"type": "textInsert", "text": "a\nb"},
        {"type": "key", "key": "enter"}])
    check("text13: 单行剥换行+enter 提交",
          state13["textEdit"]["text"] == "ab"
          and emitted13[-1]["event"] == "submitted")
    state13, emitted13, _ = chain13(area, [
        {"type": "textInsert", "text": "甲\n乙丙"},
        {"type": "key", "key": "up"},
        {"type": "key", "key": "enter"},
        {"type": "submit"}])
    check("text13: 多行 up 移行+enter 换行+action none",
          state13["textEdit"]["text"] == "甲\n\n乙丙"
          and emitted13[-1]["action"] == "none")
    # modal 焦点陷阱与 drawer 返回
    dialog_open = {"overlay": {"open": True},
                   "focus": {"focused": "outside", "index": 0}}
    trap_state, trap_emitted, _ = chain13(dialog, [
        {"type": "key", "key": "tab"},
        {"type": "key", "key": "tab"},
        {"type": "key", "key": "tab"},
        {"type": "key", "key": "shiftTab"}], state=dialog_open)
    check("overlay13: modal dialog Tab 焦点陷阱环",
          [e["value"] for e in trap_emitted] == ["ok", "cancel", "ok",
                                                  "cancel"]
          and trap_state["focus"]["focused"] == "cancel")
    drawer = copy.deepcopy(dialog)
    drawer["behaviors"][0]["params"].update(
        kind="drawer", modal=False)
    drawer["behaviors"][0]["params"].pop("dismissOnBack")
    drawer_state, drawer_emitted, _ = apply13(
        drawer, {"overlay": {"open": True}}, {"type": "key", "key": "back"})
    check("overlay13: drawer dismissOnBack 缺省 true",
          drawer_state["overlay"]["open"] is False
          and drawer_emitted[0]["event"] == "overlayChanged")

    # 求值面
    cmds13 = drawlib.evaluate(lib3, field, state="focused")
    check("evaluate13: rootInsets+placeholder+caret 命令",
          cmds13[0]["op"] == "rootInsets"
          and cmds13[0]["insets"] == {"top": 24, "bottom": 16,
                                      "left": 8, "right": 8}
          and any(c["op"] == "drawText" and c["text"] == "请输入姓名"
                  and c.get("placeholder") is True
                  and c["color"] == lib3["tokens"]["light"]["placeholder"]
                  for c in cmds13)
          and next(c for c in cmds13 if c["op"] == "caretRect")["rect"]
          == [16.0, 16.0, 1.04, 16.25])
    text_state13 = {"textEdit": {"text": "你好a", "caret": 2,
                                 "selStart": 0, "selEnd": 2,
                                 "composing": None, "undo": [], "redo": []}}
    cmds13 = drawlib.evaluate(lib3, field, state="focused",
                              behavior_state=text_state13)
    check("evaluate13: 文本覆盖+selection/caret 度量桩 rect",
          any(c["op"] == "drawText" and c["text"] == "你好a"
              for c in cmds13)
          and next(c for c in cmds13
                   if c["op"] == "selectionRect")["rect"]
          == [16.0, 16.0, 26.0, 16.25]
          and next(c for c in cmds13 if c["op"] == "caretRect")["rect"][0]
          == 42.0)
    comp_state13 = {"textEdit": {
        "text": "你ni", "caret": 3, "selStart": 3, "selEnd": 3,
        "composing": {"start": 1, "end": 3, "text": "ni"},
        "undo": [], "redo": []}}
    cmds13 = drawlib.evaluate(lib3, field, behavior_state=comp_state13)
    check("evaluate13: compositionUnderline rect",
          next(c for c in cmds13
               if c["op"] == "compositionUnderline")["rect"]
          == [29.0, 30.25, 15.6, 2])
    cmds13 = drawlib.evaluate(lib3, password)
    check("evaluate13: password 掩码",
          any(c["op"] == "drawText" and c["text"] == "••••••"
              for c in cmds13))
    check("evaluate13: properties 覆盖初始文本、显式 state 最优先",
          any(c["op"] == "drawText" and c["text"] == "李四"
              for c in drawlib.evaluate(lib3, field,
                                        properties={"text": "李四"}))
          and any(c["op"] == "drawText" and c["text"] == "王五"
                  for c in drawlib.evaluate(
                      lib3, field, properties={"text": "李四"},
                      behavior_state={"textEdit": {"text": "王五"}})))
    cmds13 = drawlib.evaluate(
        lib3, field, size=(240, 400),
        behavior_state={"root": {"keyboardHeight": 100}})
    check("evaluate13: resize 键盘避让 rootResize",
          any(c["op"] == "rootResize" and c["height"] == 300
              and c["keyboardHeight"] == 100 for c in cmds13))
    pan_lib = copy.deepcopy(lib3)
    pan_lib["root"]["keyboardAvoidance"] = "pan"
    cmds13 = drawlib.evaluate(
        pan_lib, field, behavior_state={"root": {"keyboardHeight": 30}})
    check("evaluate13: pan 键盘避让内容上移",
          any(c["op"] == "rootPan" and c["dy"] == -30 for c in cmds13)
          and next(c for c in cmds13 if c["op"] == "drawText")["rect"][1]
          == -14.0)
    none_lib = copy.deepcopy(lib3)
    none_lib["root"]["keyboardAvoidance"] = "none"
    cmds13 = drawlib.evaluate(
        none_lib, field, behavior_state={"root": {"keyboardHeight": 30}})
    check("evaluate13: none 不避让只发 rootInsets",
          not any(c["op"] in ("rootPan", "rootResize") for c in cmds13)
          and cmds13[0]["op"] == "rootInsets")

    # legacy input 与迁移
    legacy = copy.deepcopy(field)
    legacy["behaviors"][0] = {"primitive": "input", "property": "text",
                              "event": "change",
                              "params": field["behaviors"][0]["params"]}
    legacy_state, _, _ = apply13(
        legacy, None, {"type": "textInsert", "text": "旧"})
    check("legacy13: input 映射 textEdit 状态面",
          "textEdit" in drawlib.behavior_initial_state(legacy)
          and legacy_state["textEdit"]["text"] == "旧"
          and drawlib.validate(lib3, {**comps3, "field": legacy}) == [])
    mig_lib, mig_comps = copy.deepcopy(lib3), copy.deepcopy(comps3)
    mig_lib["schema"] = "drawlib/1.2"
    mig_lib["futureField"] = {"keep": [1, 2]}
    for comp in mig_comps.values():
        comp["schema"] = "drawlib/1.2"
        comp["futureCompField"] = "保留"
        for behavior in comp["behaviors"]:
            behavior.pop("id", None)
    mig_comps["field"]["behaviors"][0]["primitive"] = "input"
    before_cmds = drawlib.evaluate(mig_lib, mig_comps["field"],
                                   state="focused")
    migrated13 = drawlib.migrate(mig_lib, mig_comps)
    check("migrate13: 1.2→1.3 只写 schema/textEdit id/input 映射",
          migrated13["report"]["steps"] == ["drawlib/1.2 -> drawlib/1.3"]
          and migrated13["library"]["schema"] == "drawlib/1.3"
          and migrated13["components"]["field"]["behaviors"][0][
              "primitive"] == "textEdit"
          and migrated13["components"]["field"]["behaviors"][0]["id"]
          == "textEdit"
          and all(ch["field"] in ("schema", "id", "primitive")
                  for ch in migrated13["report"]["changes"])
          and migrated13["library"]["futureField"] == {"keep": [1, 2]}
          and migrated13["components"]["field"]["futureCompField"] == "保留")
    check("migrate13: 迁移前后求值一致+幂等+validate",
          before_cmds == drawlib.evaluate(
              migrated13["library"], migrated13["components"]["field"],
              state="focused")
          and drawlib.migrate(migrated13["library"],
                              migrated13["components"])["report"][
                                  "changes"] == []
          and drawlib.validate(migrated13["library"],
                               migrated13["components"]) == [])

    # 假适配器同口径
    parity13_ok, parity13_detail = True, ""
    for cid in comps3:
        if drawlib.behavior_initial_state(comps3[cid]) != \
                adapter_fake.behavior_initial_state(comps3[cid]):
            parity13_ok, parity13_detail = False, f"{cid} initial"
    seq13 = [
        {"type": "compositionStart"},
        {"type": "compositionUpdate", "text": "ni"},
        {"type": "key", "key": "backspace"},
        {"type": "compositionUpdate", "text": "你"},
        {"type": "compositionCommit"},
        {"type": "textInsert", "text": "好"},
        {"type": "setSelection", "start": 0, "end": 1},
        {"type": "clipboard", "op": "copy"},
        {"type": "clipboard", "op": "cut"},
        {"type": "clipboard", "op": "paste", "text": "他"},
        {"type": "undo"}, {"type": "redo"},
        {"type": "key", "key": "selectAll"},
        {"type": "key", "key": "left"},
        {"type": "submit"}]
    ref_state, fake_state = None, None
    for event in seq13:
        ref = drawlib.apply_behavior_event(field, ref_state, event)
        fake = adapter_fake.apply_behavior_event(field, fake_state, event)
        if ref != fake:
            parity13_ok, parity13_detail = False, f"seq {event}"
        ref_state, fake_state = ref[0], fake[0]
    check("fake13: 文本/组词/剪贴板/撤销序列逐条一致",
          parity13_ok, parity13_detail)
    for label, cid, kwargs in (
            ("placeholder+caret", "field", {"state": "focused"}),
            ("selection", "field", {"state": "focused",
                                    "behavior_state": text_state13}),
            ("composition", "field", {"behavior_state": comp_state13}),
            ("password", "password", {}),
            ("area", "area", {"state": "focused"}),
            ("root resize", "field",
             {"size": (240, 400),
              "behavior_state": {"root": {"keyboardHeight": 100}}})):
        ok, detail = commands_match(
            drawlib.evaluate(lib3, comps3[cid], components=comps3, **kwargs),
            adapter_fake.evaluate_fake(lib3, comps3[cid],
                                       components=comps3, **kwargs))
        check(f"fake13: {label} 命令逐条一致", ok, detail)
    ok, detail = commands_match(
        drawlib.evaluate(pan_lib, field,
                         behavior_state={"root": {"keyboardHeight": 30}}),
        adapter_fake.evaluate_fake(
            pan_lib, field, behavior_state={"root": {"keyboardHeight": 30}}))
    check("fake13: root pan 命令逐条一致", ok, detail)
    check("fake13: 能力矩阵无缺失（imeComposition 转真）",
          adapter_fake.capability_report(lib3)["missingRequired"] == []
          and adapter_fake.capability_report(lib3)["missingOptional"] == []
          and adapter_fake.KNOWN_CAPABILITIES
          == adapter_fake.CAPABILITIES)

    # ---- 画笔系统（加性扩展：path 图层 brush 字段 + 库级 brushes） ----
    brush_pack = drawlib.load_brush_pack(
        os.path.join(ROOT, "brushes", "presets.json"))
    preset_ids = [b["id"] for b in brush_pack["brushes"]]
    check("brush: 内置预设画笔包校验通过且预设齐全",
          drawlib.validate_brush_pack(brush_pack) == []
          and preset_ids == ["maobi", "marker", "pencil", "fineliner",
                             "watercolor", "airbrush", "chalk", "crayon",
                             "neon", "pattern-chain", "pattern-stitch",
                             "pattern-vine", "pattern-stars"],
          f"{preset_ids}")
    brush_lib = {
        "schema": "drawlib/1.3", "id": "brush-lib", "name": "画笔库",
        "version": "1.0.0",
        "tokens": {"light": {"ink": "#1A1A2EFF"},
                   "dark": {"ink": "#F5F5F5FF"}},
        "capabilities": {"required": ["brushStamp"]},
        "components": ["stroke"], "root": {"id": "root"}}
    brush_lib = drawlib.merge_brush_pack(brush_lib, brush_pack)

    def stroke_comp(ref="maobi", **brush_kw):
        layer = {"id": "s1", "kind": "path",
                 "shape": {"type": "path",
                           "anchors": [[10, 60], [90, 20], [170, 90],
                                       [230, 40]],
                           "handles": [None, [[60, 10], [120, 30]],
                                       [[140, 110], [200, 70]], None],
                           "closed": False},
                 "fill": {"token": "ink"},
                 "brush": {"ref": ref, "size": 24}}
        layer["brush"].update(brush_kw)
        return {"schema": "drawlib/1.3", "id": "stroke", "name": "笔画",
                "designSize": [240, 120], "states": ["normal", "pressed"],
                "layers": [layer]}

    check("brush: 笔画图层 validate 通过",
          drawlib.validate(brush_lib, {"stroke": stroke_comp()}) == [])
    bad = stroke_comp("no-such-brush")
    check("brush: 未知画笔引用具名",
          "unknown-brush" in codes(
              drawlib.validate(brush_lib, {"stroke": bad})))
    bad = stroke_comp(params={"spacing": 0, "bogus": 1})
    bad_codes = codes(drawlib.validate(brush_lib, {"stroke": bad}))
    check("brush: 参数越界与未知参数具名",
          "bad-brush-param" in bad_codes
          and "unknown-brush-param" in bad_codes, f"{bad_codes}")
    bad = stroke_comp(params={"taperStart": 0.8, "taperEnd": 0.8})
    check("brush: 渐细比例和超 1 具名",
          "bad-brush-taper" in codes(
              drawlib.validate(brush_lib, {"stroke": bad})))
    bad = stroke_comp(samples=[{"at": 0.5, "pressure": 2},
                               {"at": 0.2, "speed": -1}])
    check("brush: 采样乱序/越界具名",
          "bad-brush-samples" in codes(
              drawlib.validate(brush_lib, {"stroke": bad}))
          and "bad-brush-sample" in codes(
              drawlib.validate(brush_lib, {"stroke": bad})))
    bad = stroke_comp()
    bad["layers"][0]["stroke"] = {"token": "ink", "width": 2}
    check("brush: 笔画带 stroke 具名拒绝",
          "brush-stroke-unsupported" in codes(
              drawlib.validate(brush_lib, {"stroke": bad})))
    bad_pack = copy.deepcopy(brush_pack)
    bad_pack["brushes"][0]["motif"] = {"paths": [
        {"type": "ellipse", "rect": [-0.5, -0.5, 1, 1]}]}
    bad_pack["brushes"][1]["tipPath"]["closed"] = False
    bad_codes = codes(drawlib.validate_brush_pack(bad_pack))
    check("brush: 笔尖与图案并存/笔尖未闭合具名",
          "bad-brush-tip" in bad_codes, f"{bad_codes}")
    parity_ok, parity_detail = True, ""
    for ref in preset_ids:
        comp_b = stroke_comp(ref)
        ok, detail = commands_match(
            drawlib.evaluate(brush_lib, comp_b),
            adapter_fake.evaluate_fake(brush_lib, comp_b))
        if not ok:
            parity_ok, parity_detail = False, f"{ref}: {detail}"
    check("brush: 全部预设求值与假适配器逐命令一致",
          parity_ok, parity_detail)
    counts = [len(drawlib.evaluate(
        brush_lib, stroke_comp("fineliner", params={"spacing": sp})))
        for sp in (0.05, 0.2, 0.8)]
    check("brush: 盖印数量随间距单调递减",
          counts[0] > counts[1] > counts[2], f"{counts}")
    maobi_cmds = drawlib.evaluate(brush_lib, stroke_comp("maobi"))
    mid_size = maobi_cmds[len(maobi_cmds) // 2]["size"]
    check("brush: 起收笔渐细首尾宽度小于中段",
          maobi_cmds[0]["size"] < mid_size * 0.2
          and maobi_cmds[-1]["size"] < mid_size * 0.2,
          f"{maobi_cmds[0]['size']}/{mid_size}/{maobi_cmds[-1]['size']}")
    pencil_a = drawlib.evaluate(brush_lib, stroke_comp("pencil", seed=7))
    pencil_b = drawlib.evaluate(
        brush_lib, copy.deepcopy(stroke_comp("pencil", seed=7)))
    pencil_c = drawlib.evaluate(brush_lib, stroke_comp("pencil", seed=8))
    check("brush: 确定性同输入同输出且种子改散布",
          pencil_a == pencil_b
          and [c["center"] for c in pencil_a]
          != [c["center"] for c in pencil_c])
    dyn = drawlib.evaluate(brush_lib, stroke_comp(
        "fineliner", params={"speedWidth": 1, "pressureWidth": 1},
        samples=[{"at": 0, "pressure": 0.5, "speed": 800},
                 {"at": 1, "pressure": 0.5, "speed": 800}]))
    check("brush: 速度/压感宽度公式（24*0.3*0.5=3.6）",
          all(abs(c["size"] - 3.6) < 1e-6 for c in dyn),
          f"{dyn[0]['size']}")
    flat = stroke_comp("fineliner", params={"angleFollow": 0,
                                            "baseAngle": 30})
    check("brush: angleFollow 为 0 时角度固定 baseAngle",
          all(c["angle"] == 30
              for c in drawlib.evaluate(brush_lib, flat)))
    chain_cmds = drawlib.evaluate(brush_lib, stroke_comp("pattern-chain"))
    check("brush: 图案笔每印含全部 motif 子形",
          chain_cmds and all(len(c["paths"]) == 4 for c in chain_cmds)
          and all(len(sub) == 32 for c in chain_cmds
                  for sub in c["paths"]))
    custom = stroke_comp()
    custom["layers"][0]["brush"] = {
        "definition": {"id": "my-brush", "name": "自制笔",
                       "tipPath": {"type": "ellipse",
                                   "rect": [-0.5, -0.25, 1, 0.5]},
                       "params": {"spacing": 0.3, "scatter": 0.1,
                                  "sizeJitter": 0.2}},
        "size": 18}
    ok, detail = commands_match(
        drawlib.evaluate(brush_lib, custom),
        adapter_fake.evaluate_fake(brush_lib, custom))
    check("brush: 自制画笔内嵌定义 validate 通过且双实现一致",
          drawlib.validate(brush_lib, {"stroke": custom}) == [] and ok,
          detail)
    exported = drawlib.make_brush_pack(
        brush_pack["brushes"], "shared", "分享包")
    round_tripped = json.loads(drawlib.canonicalize(exported))
    fresh_lib = drawlib.merge_brush_pack(
        {k: v for k, v in brush_lib.items() if k != "brushes"},
        round_tripped)
    check("brush: 画笔包往返（导出/规范化/加载/合并）求值不变",
          drawlib.validate_brush_pack(round_tripped) == []
          and commands_match(
              drawlib.evaluate(fresh_lib, stroke_comp("neon")),
              drawlib.evaluate(brush_lib, stroke_comp("neon")))[0])
    try:
        drawlib.merge_brush_pack(brush_lib, brush_pack)
        dup_code = ""
    except drawlib.DrawlibError as exc:
        dup_code = exc.code
    replaced = drawlib.merge_brush_pack(brush_lib, brush_pack,
                                        replace=True)
    check("brush: 画笔包合并 id 冲突具名且 replace 可替换",
          dup_code == "duplicate-brush"
          and len(replaced["brushes"]) == len(preset_ids))
    overflow_code = ""
    try:
        drawlib.evaluate(brush_lib, stroke_comp(
            "airbrush", size=4, params={"spacing": 0.02,
                                        "stampCount": 16}))
    except drawlib.DrawlibError as exc:
        overflow_code = exc.code
    check("brush: 盖印超上限具名拒绝",
          overflow_code == "brush-stamp-overflow", overflow_code)
    plain = stroke_comp()
    del plain["layers"][0]["brush"]
    plain["layers"][0]["shape"]["closed"] = True
    plain_cmds = drawlib.evaluate(brush_lib, plain)
    check("brush: 无画笔旧模型行为不变（无 brushStamp 命令）",
          all(c["op"] != "brushStamp" for c in plain_cmds)
          and plain_cmds == adapter_fake.evaluate_fake(brush_lib, plain))
    hit_comp = stroke_comp("fineliner")
    hit_comp["hitAreas"] = [{"follow": "s1", "event": "tap"}]
    hit_comp["events"] = [{"id": "tap"}]
    check("brush: 笔画命中跟随盖印形状",
          drawlib.hit_test(brush_lib, hit_comp, (10, 60))["hit"]
          and not drawlib.hit_test(brush_lib, hit_comp, (10, 5))["hit"])
    no_cap_lib = copy.deepcopy(brush_lib)
    no_cap_lib["capabilities"] = {"required": []}
    check("brush: 完整性未声明 brushStamp 能力具名警告",
          "missing-brush-capability" in codes(drawlib.completeness(
              no_cap_lib, {"stroke": stroke_comp()}))
          and "missing-brush-capability" not in codes(
              drawlib.completeness(brush_lib, {"stroke": stroke_comp()})))
    pressed = stroke_comp("fineliner")
    pressed["stateOverrides"] = {
        "pressed": {"s1": {"brush": {"params": {"spacing": 1.0}}}}}
    check("brush: 状态覆盖可改画笔参数",
          len(drawlib.evaluate(brush_lib, pressed, state="pressed"))
          < len(drawlib.evaluate(brush_lib, pressed)))

    # ---- 迷你库（只断言不报错，不硬编码内容） ----
    mini = drawlib.load_library(os.path.join(ROOT, "minilib"))
    mini_lib, mini_comps = mini["library"], mini["components"]
    check("minilib: validate 无错误",
          drawlib.validate(mini_lib, mini_comps) == [],
          f"{drawlib.validate(mini_lib, mini_comps)}")
    mini_ready = mini_lib.get("schema") in (
        "drawlib/1.1", "drawlib/1.2", "drawlib/1.3") \
        and len(mini_lib.get("components") or []) >= 3
    if mini_ready:
        mini_issues = drawlib.completeness(
            mini_lib, mini_comps,
            target_capabilities=adapter_fake.CAPABILITIES)
        check("minilib: completeness 无 blocking",
              not any(i["severity"] == "blocking" for i in mini_issues),
              f"{mini_issues}")
        parity_ok, parity_detail = True, ""
        for cid in mini_lib["components"]:
            ok, detail = commands_match(
                drawlib.evaluate_package(mini, cid),
                adapter_fake.evaluate_fake(mini_lib, mini_comps[cid],
                                           components=mini_comps))
            if not ok:
                parity_ok, parity_detail = False, f"{cid}: {detail}"
        check("minilib: 全组件参考/假适配器求值一致", parity_ok, parity_detail)
    else:
        check("minilib: 未就绪具名跳过 completeness/求值一致性"
              "（schema 非 1.1/1.2/1.3 或组件少于 3）", True)


    # ---- 画笔样本与 aster 导出器 ----
    brush_pkg = drawlib.load_library(os.path.join(ROOT, "brush-sample"))
    brush_lib = brush_pkg["library"]
    brush_comps = brush_pkg["components"]
    brush_issues = drawlib.completeness(
        brush_lib, brush_comps,
        target_capabilities=adapter_fake.CAPABILITIES)
    check("brush-sample: validate 空且 completeness 无 blocking",
          drawlib.validate(brush_lib, brush_comps) == []
          and not any(i["severity"] == "blocking"
                      for i in brush_issues),
          f"{drawlib.validate(brush_lib, brush_comps)} {brush_issues}")
    brush_cmds = drawlib.evaluate_package(brush_pkg, "brush-stroke")
    stamps = [c for c in brush_cmds if c["op"] == "brushStamp"]
    ok, detail = commands_match(
        brush_cmds,
        adapter_fake.evaluate_fake(brush_lib,
                                   brush_comps["brush-stroke"],
                                   components=brush_comps))
    check("brush-sample: 参考/假适配器求值一致且毛笔+图案笔盖印",
          ok and len(stamps) == 72
          and {c["brush"] for c in stamps} == {"maobi", "pattern-chain"},
          f"{detail} stamps={len(stamps)}")
    ctx = {"top": True, "fixed_state": [], "fixed_variants": {},
           "prop_values": {}, "overrides": {}, "constraints": None}
    brush_ops = [op for op in adapter_aster.expand_ops(
        brush_lib, brush_comps, brush_comps["brush-stroke"],
        0, 0, 1, 1, ctx, "") if op["kind"] == "brush"]
    flat = []
    for op in brush_ops:
        for si, stamp in enumerate(op["stamps"]):
            paths = []
            for sub in range(op["sub_count"]):
                base = (si * op["sub_count"] + sub) * 32
                paths.append([[round(op["verts"][base + k][0], 6),
                               round(op["verts"][base + k][1], 6)]
                              for k in range(32)])
            flat.append({"brush": op["brush_id"],
                         "center": [round(stamp["center"][0], 6),
                                    round(stamp["center"][1], 6)],
                         "size": round(stamp["size"], 6),
                         "angle": round(stamp["angle"], 6),
                         "paths": paths})
    ok, detail = commands_match(
        [{k: c[k] for k in ("brush", "center", "size", "angle",
                            "paths")} for c in stamps], flat)
    check("brush-export: 适配器盖印与 brushStamp 命令逐印一致",
          ok, detail)
    kernel_brush = adapter_aster.render_kernel("x.y", True)
    kernel_plain = adapter_aster.render_kernel("x.y", False)
    comp_text = "\n".join(adapter_aster.gen_one_component(
        brush_lib, brush_comps["brush-stroke"], brush_comps))
    scene = adapter_aster.preview_scene(
        brush_lib, brush_comps["brush-stroke"], brush_comps)
    check("brush-export: 内核画笔段/盖印绘制/命中/预览印层",
          "画笔盖印多边形" in kernel_brush
          and "画笔颗粒填充" in kernel_brush
          and "画笔命中" in kernel_brush
          and "描述绘制画笔(" in comp_text
          and "画布.画笔盖印多边形" in kernel_brush
          and "返回 本对象.画笔命中" in comp_text
          and "brush" in scene["markers"]
          and sum(1 for layer in scene["layers"]
                  if "brush" in layer) == 105)
    check("brush-export: 无画笔内核不注入画笔段",
          "画笔盖印多边形" not in kernel_plain
          and "画笔命中" not in kernel_plain
          and "__BRUSH" not in kernel_plain
          and "__BRUSH" not in kernel_brush)
    try:
        adapter_aster.brush_stamps(
            brush_lib, {"id": "x", "shape": {"kind": "line",
                                             "from": [0, 0],
                                             "to": [10, 0]}},
            {"ref": "no-such-brush"})
        unknown_code = ""
    except adapter_aster.BrushError as exc:
        unknown_code = exc.code
    check("brush-export: 未知画笔具名错误",
          unknown_code == "unknown-brush", unknown_code)
    import contextlib
    import io
    geo_comp = copy.deepcopy(brush_comps["brush-stroke"])
    geo_comp["stateOverrides"]["pressed"]["maobi-stroke"] = {
        "brush": {"params": {"spacing": 0.5, "softness": 0.9}}}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), \
            contextlib.redirect_stderr(buf):
        geo_text = "\n".join(adapter_aster.gen_one_component(
            brush_lib, geo_comp, brush_comps))
    check("brush-export: 几何覆盖具名警告且渲染参数生效",
          "brush-geometry-override-not-restamped" in buf.getvalue()
          and "b=0.92,0.9,0.0,0.9,0.0" in geo_text)


    # ---- 图层 name/locked/blend（C3 模型面） ----
    blend_lib = lib11()
    blend_comps = comps11()
    blend_comp = copy.deepcopy(blend_comps["btn"])
    blend_comp["id"] = "blendbtn"
    blend_comp["layers"][0].update(
        {"name": "混合形状层", "locked": True, "blend": "multiply"})
    blend_comp["layers"][1]["blend"] = "screen"
    blend_comp["layers"].extend([
        {"id": "glass", "kind": "path", "blend": "multiply",
         "shape": {"type": "roundRect", "rect": [10, 50, 60, 18],
                   "radius": 6},
         "fill": {"backdrop": {"blur": 8, "token": "surface",
                               "opacity": 0.4}}},
        {"id": "pic", "kind": "image", "asset": "a.png",
         "fit": "cover", "rect": [80, 50, 30, 18], "blend": "overlay"},
        {"id": "glyph", "kind": "icon", "icon": "check",
         "rect": [118, 48, 20, 20], "blend": "overlay"},
        {"id": "inner", "kind": "instance", "component": "badge",
         "rect": [10, 72, 88, 32], "blend": "overlay"},
        {"id": "hid", "kind": "path", "visible": False,
         "blend": "screen",
         "shape": {"type": "ellipse", "rect": [0, 0, 10, 10]},
         "fill": {"token": "accent"}}])
    blend_comp["designSize"] = [160, 110]
    blend_comp["stateOverrides"]["pressed"]["shape"] = {
        "blend": "normal"}
    blend_comp["stateOverrides"]["selected"]["shape"] = {
        "blend": "screen"}
    blend_all = dict(blend_comps)
    blend_all["blendbtn"] = blend_comp
    check("blend: 合法 name/locked/blend 校验无具名错误",
          not ({"bad-name", "bad-locked", "bad-blend"}
               & codes(drawlib.validate(blend_lib, blend_all))))
    bad_blend = copy.deepcopy(blend_comp)
    bad_blend["layers"][0]["blend"] = "darken"
    bad_blend["layers"][0]["locked"] = "yes"
    bad_blend["layers"][0]["name"] = ""
    bad_blend["stateOverrides"]["hover"]["shape"] = {"blend": 3}
    bad_lib = copy.deepcopy(blend_lib)
    bad_lib["icons"]["check"]["layers"][0]["blend"] = "hue"
    bad_codes = codes(drawlib.validate(
        bad_lib, {**blend_all, "blendbtn": bad_blend}))
    fake_bad = ""
    try:
        adapter_fake.evaluate_fake(bad_lib, bad_blend,
                                   components=blend_all)
    except adapter_fake.FakeAdapterError as exc:
        fake_bad = str(exc)
    check("blend: 校验具名 bad-blend/bad-locked/bad-name"
          "（图层/覆盖/图标层，假适配器同具名）",
          {"bad-name", "bad-locked", "bad-blend"} <= bad_codes
          and fake_bad.startswith("bad-name"), f"{bad_codes} {fake_bad}")
    blend_parity, blend_detail = True, ""
    for state in ("normal", "pressed", "selected"):
        ok, detail = commands_match(
            drawlib.evaluate(blend_lib, blend_comp, state=state,
                             components=blend_all),
            adapter_fake.evaluate_fake(blend_lib, blend_comp,
                                       state=state,
                                       components=blend_all))
        if not ok:
            blend_parity, blend_detail = False, f"{state}: {detail}"
    check("blend: evaluate 双实现 blend 命令一致"
          "（normal/pressed 复位/selected 改屏）",
          blend_parity, blend_detail)
    blend_cmds = drawlib.evaluate(blend_lib, blend_comp,
                                  components=blend_all)
    by_op = {}
    for cmd in blend_cmds:
        by_op.setdefault(cmd["op"], []).append(cmd.get("blend"))
    check("blend: 命令 blend 键口径（阴影/backdrop 不带、"
          "隐藏层无命令、instance/icon 外层作用子命令）",
          by_op.get("shadowPath") == [None]
          and by_op.get("backdropBlur") == [None]
          and by_op.get("drawText") == ["screen", "overlay"]
          and by_op.get("drawImage") == ["overlay"]
          and "multiply" in by_op.get("fillGradient", [])
          and by_op.get("fillPath", []).count("overlay") >= 3
          and all(c.get("blend") != "screen"
                  or c["op"] in ("drawText", "fillGradient",
                                 "strokePath")
                  for c in blend_cmds),
          f"{by_op}")
    blend_text = "\n".join(adapter_aster.gen_one_component(
        blend_lib, blend_comp, blend_all))
    plain_text = "\n".join(adapter_aster.gen_one_component(
        blend_lib, blend_comps["chip"], blend_comps))
    ctx_blend = {"top": True, "fixed_state": [], "fixed_variants": {},
                 "prop_values": {}, "overrides": {},
                 "constraints": None}
    blend_ops = adapter_aster.expand_ops(
        blend_lib, blend_all, blend_comp, 0, 0, 1, 1, ctx_blend, "")
    check("blend: 导出描述 m= 码（基础 multiply/覆盖 screen/"
          "pressed 复位 m=0/instance 子 op overlay，normal 无 m=）",
          "m=1" in blend_text and "m=2" in blend_text
          and "m=3" in blend_text and "m=0" in blend_text
          and "m=" not in plain_text
          and any(op["base"].get("blend") == "overlay"
                  for op in blend_ops if "/" in op["id"]),
          blend_text[:400])
    round_blend = json.loads(drawlib.canonicalize(blend_comp))
    check("blend: locked/name 往返保留且导出忽略",
          round_blend["layers"][0]["name"] == "混合形状层"
          and round_blend["layers"][0]["locked"] is True
          and round_blend["layers"][0]["blend"] == "multiply"
          and "混合形状层" not in blend_text
          and "locked" not in blend_text)
    kernel_blend = adapter_aster.render_kernel("x.y", True)
    check("blend: 内核混合状态（安卓 PorterDuff 三模式、"
          "原生公式、描述设置/复位、字形快路绕开）",
          "PorterDuff.Mode.MULTIPLY" in kernel_blend
          and "PorterDuff.Mode.SCREEN" in kernel_blend
          and "PorterDuff.Mode.OVERLAY" in kernel_blend
          and "setXfermode(null)" in kernel_blend
          and "源红 = 源红 * 底红 / 255" in kernel_blend
          and "255 - (255 - 源红)" in kernel_blend
          and "2 * 源红 * 底红 / 255" in kernel_blend
          and kernel_blend.count("画布.设置混合模式(描述混合模式)") >= 3
          and kernel_blend.count("画布.设置混合模式(0)") >= 3
          and "混合模式 == 0 且 原生字形混合" in kernel_blend)
    blend_scene = adapter_aster.preview_scene(
        blend_lib, blend_comp, blend_all)
    check("blend: 预览场景带 blend 与 markers",
          "blend" in blend_scene["markers"]
          and any(layer.get("blend") == "multiply"
                  for layer in blend_scene["layers"])
          and any(layer.get("blend") == "overlay"
                  for layer in blend_scene["layers"]))

    # ---- C4 颜色/渐变/描边样式/取色模型面 ----
    c4_lib = copy.deepcopy(lib11())
    c4_lib["palette"] = ["#FF7043FF", "#283593FF"]
    c4_lib["recentColors"] = ["#00ACC1FF"]
    c4_lib["capabilities"]["required"] += ["radialGradient",
                                           "strokeStyle"]
    c4_lib["components"] = ["c4style"]
    c4_lib["examples"] = ["c4style"]
    c4_lib["focusOrder"] = ["c4style"]
    c4_lib["icons"]["ring"] = {"viewBox": [24, 24], "layers": [
        {"id": "ring", "kind": "path",
         "shape": {"type": "ellipse", "rect": [3, 3, 18, 18]},
         "fill": {"token": "surface"},
         "stroke": {"gradient": {"type": "linear", "angle": 45,
                                 "stops": [
                                     {"at": 0, "color": "#FF0000FF"},
                                     {"at": 1,
                                      "color": "#0000FFFF"}]},
                    "width": 2, "cap": "round"}}]}
    c4_comp = {
        "schema": "drawlib/1.1", "id": "c4style", "name": "样式",
        "designSize": [200, 120], "properties": [], "events": [],
        "states": ["normal", "pressed"],
        "layers": [
            {"id": "disc", "kind": "path",
             "shape": {"type": "ellipse",
                       "rect": [20, 20, 90, 70]},
             "fill": {"gradient": {
                 "type": "radial", "center": [0.35, 0.4],
                 "radius": 0.75, "stops": [
                     {"at": 0, "color": "#FF7043FF"},
                     {"at": 0.6, "color": "#AB47BCFF"},
                     {"at": 1, "color": "#283593FF"}]}},
             "stroke": {"gradient": {
                 "type": "linear", "angle": 30, "stops": [
                     {"at": 0, "color": "#00ACC1FF"},
                     {"at": 1, "color": "#00897BFF"}]},
                 "width": 3,
                 "dash": {"on": 8, "off": 5, "offset": 2},
                 "cap": "round", "join": "bevel",
                 "align": "outside"}},
            {"id": "plain", "kind": "path",
             "shape": {"type": "roundRect",
                       "rect": [130, 30, 50, 40], "radius": 8},
             "fill": {"token": "accent"},
             "stroke": {"token": "outline", "width": 2}},
            {"id": "glyph", "kind": "icon", "icon": "ring",
             "rect": [140, 80, 24, 24]}],
        "stateOverrides": {"pressed": {
            "disc": {"stroke": {"color": "#111111FF"}}}},
        "behaviors": [], "escapeHatches": [],
        "semantics": {"role": "container", "label": "样式",
                      "focusable": False, "stableId": "c4style"},
    }
    c4_comps = {"c4style": c4_comp}
    c4_issues = drawlib.validate(c4_lib, c4_comps)
    check("c4: 径向/渐变描边/虚线/色板校验无 error",
          not [i for i in c4_issues
               if i.get("severity") == "error"],
          f"{c4_issues}")
    c4_cmds = drawlib.evaluate(c4_lib, c4_comp,
                               components=c4_comps)
    c4_fake = adapter_fake.evaluate_fake(c4_lib, c4_comp,
                                         components=c4_comps)
    ok, detail = commands_match(c4_cmds, c4_fake)
    check("c4: 求值 drawlib/假适配器逐命令一致", ok, detail)
    radial_cmd = next((c for c in c4_cmds
                       if c["op"] == "fillGradient"), {})
    check("c4: 径向填充命令 center/radius 实际值",
          radial_cmd.get("type") == "radial"
          and abs(radial_cmd["center"][0] - 51.5) < 0.01
          and abs(radial_cmd["center"][1] - 48.0) < 0.01
          and abs(radial_cmd["radius"] - 67.5) < 0.01
          and "angle" not in radial_cmd,
          f"{radial_cmd}")
    grad_stroke = next((c for c in c4_cmds
                        if c["op"] == "strokeGradient"), {})
    check("c4: 渐变描边命令带 dash/cap/join/align",
          grad_stroke.get("dash") == {"on": 8, "off": 5,
                                      "offset": 2}
          and grad_stroke.get("cap") == "round"
          and grad_stroke.get("join") == "bevel"
          and grad_stroke.get("align") == "outside"
          and grad_stroke.get("angle") == 30,
          f"{grad_stroke}")
    plain_stroke = next((c for c in c4_cmds
                         if c["op"] == "strokePath"), {})
    check("c4: 缺省描边命令不带样式键（旧形不变）",
          plain_stroke
          and not ({"dash", "cap", "join", "align"}
                   & set(plain_stroke)),
          f"{plain_stroke}")
    icon_grad = [c for c in c4_cmds
                 if c["op"] == "strokeGradient"
                 and c.get("cap") == "round"
                 and "dash" not in c]
    check("c4: 图标描边渐变不丢弃", len(icon_grad) == 1,
          f"{c4_cmds}")
    c4_big = drawlib.evaluate(c4_lib, c4_comp, size=[400, 240],
                              components=c4_comps)
    big_stroke = next((c for c in c4_big
                       if c["op"] == "strokeGradient"), {})
    check("c4: 虚线长度随描边缩放比缩放",
          big_stroke.get("dash", {}).get("on") == 16
          and big_stroke.get("dash", {}).get("off") == 10,
          f"{big_stroke}")
    c4_pressed = drawlib.evaluate(c4_lib, c4_comp,
                                  state="pressed",
                                  components=c4_comps)
    pressed_stroke = next(
        (c for c in c4_pressed
         if c["op"] in ("strokePath", "strokeGradient")
         and c.get("dash")), {})
    check("c4: 覆盖实色描边保留 width/虚线/端点/连接/对齐",
          pressed_stroke.get("op") == "strokePath"
          and pressed_stroke.get("width") == 3
          and pressed_stroke.get("cap") == "round"
          and pressed_stroke.get("join") == "bevel"
          and pressed_stroke.get("align") == "outside",
          f"{pressed_stroke}")
    ok, detail = commands_match(
        c4_pressed,
        adapter_fake.evaluate_fake(c4_lib, c4_comp,
                                   state="pressed",
                                   components=c4_comps))
    check("c4: pressed 求值双适配器一致", ok, detail)

    def c4_bad(mutate):
        lib = copy.deepcopy(c4_lib)
        comp = copy.deepcopy(c4_comp)
        mutate(lib, comp)
        return codes(drawlib.validate(lib, {"c4style": comp}))

    check("c4: 校验具名 bad-gradient-type/center/radius",
          "bad-gradient-type" in c4_bad(lambda l, c: c["layers"][0]
              ["fill"]["gradient"].update(type="conic"))
          and "bad-gradient-center" in c4_bad(
              lambda l, c: c["layers"][0]["fill"]["gradient"]
              .update(center=[1.5, 0.5]))
          and "bad-gradient-radius" in c4_bad(
              lambda l, c: c["layers"][0]["fill"]["gradient"]
              .update(radius=0)))
    check("c4: 校验具名 gradient-stops-too-many",
          "gradient-stops-too-many" in c4_bad(
              lambda l, c: c["layers"][0]["fill"]["gradient"]
              .update(stops=[{"at": i / 8, "color": "#FF0000FF"}
                             for i in range(9)])))
    check("c4: 校验具名 bad-stroke-dash/cap/join/align",
          "bad-stroke-dash" in c4_bad(lambda l, c: c["layers"][0]
              ["stroke"].update(dash={"on": 0, "off": 5}))
          and "bad-stroke-cap" in c4_bad(
              lambda l, c: c["layers"][0]["stroke"]
              .update(cap="pointy"))
          and "bad-stroke-join" in c4_bad(
              lambda l, c: c["layers"][0]["stroke"]
              .update(join="sharp"))
          and "bad-stroke-align" in c4_bad(
              lambda l, c: c["layers"][0]["stroke"]
              .update(align="middle")))
    check("c4: 校验具名 stroke-style-on-fill",
          "stroke-style-on-fill" in c4_bad(
              lambda l, c: c["layers"][1]["fill"]
              .update(cap="round")))
    check("c4: 校验具名 bad-palette/bad-recent-colors",
          "bad-palette" in c4_bad(
              lambda l, c: l.update(palette=["red"]))
          and "bad-recent-colors" in c4_bad(
              lambda l, c: l.update(recentColors=[42])))
    check("c4: 能力 radialGradient/strokeStyle 已知且假适配器具备",
          {"radialGradient", "strokeStyle"}
          <= drawlib.CAPABILITY_IDS
          and {"radialGradient", "strokeStyle"}
          <= adapter_fake.CAPABILITIES)
    c4_nocap_lib = copy.deepcopy(c4_lib)
    c4_nocap_lib["capabilities"]["required"] = [
        cap for cap in c4_nocap_lib["capabilities"]["required"]
        if cap not in ("radialGradient", "strokeStyle")]
    c4_report = drawlib.completeness(
        c4_nocap_lib, c4_comps,
        target_capabilities=adapter_fake.CAPABILITIES)
    c4_warn = codes(c4_report.get("issues", [])
                    if isinstance(c4_report, dict) else c4_report)
    check("c4: completeness 缺能力警告两码",
          {"missing-radial-gradient-capability",
           "missing-stroke-style-capability"} <= c4_warn,
          f"{c4_report}")
    c4_text = "\n".join(adapter_aster.gen_one_component(
        c4_lib, c4_comp, c4_comps))
    check("c4: 描述编码 f=4 径向/s=2 渐变描边+样式后缀/覆盖保留",
          "f=4,0.35,0.4,0.75,3," in c4_text
          and "s=2,0.866,0.5,2," in c4_text
          and ",3.0,8.0,5.0,2.0,1,2,2" in c4_text
          and "s=1,c:-15658735,3.0,8.0,5.0,2.0,1,2,2"
          in c4_text,
          c4_text[:600])
    check("c4: 描述全缺省描边旧形不变",
          adapter_aster.desc_stroke(
              {"color": "#FF0000FF", "width": 2})
          .startswith("1,c:")
          and adapter_aster.desc_stroke(
              {"color": "#FF0000FF", "width": 2}).count(",") == 2
          and adapter_aster.desc_stroke(None) == "0")
    kernel_c4 = adapter_aster.render_kernel("x.y", True)
    check("c4: 内核径向/渐变描边/样式描边/安卓画笔样式",
          "填充径向渐变多边形" in kernel_c4
          and "描边渐变多边形" in kernel_c4
          and "描边样式多边形" in kernel_c4
          and "设置画笔描边" in kernel_c4
          and "DashPathEffect" in kernel_c4
          and "clipOutPath" in kernel_c4
          and "setStrokeCap" in kernel_c4
          and "setStrokeJoin" in kernel_c4)
    check("c4: 色板/最近往返保留且导出忽略",
          json.loads(drawlib.canonicalize(c4_lib))["palette"]
          == ["#FF7043FF", "#283593FF"]
          and "palette" not in c4_text
          and "recentColors" not in c4_text)

    # ---- 中立 grep ----
    banned = re.compile(r"aster|\.t|绳包|hui|tiedirect", re.IGNORECASE)
    offenders = []
    for base_dir in ("minilib", "brushes", "brush-sample", os.path.join("tests", "fixtures")):
        for dirpath, _, files in os.walk(os.path.join(ROOT, base_dir)):
            for name in files:
                path = os.path.join(dirpath, name)
                text = open(path, encoding="utf-8").read()
                if banned.search(text):
                    offenders.append(os.path.relpath(path, ROOT))
    schema_text = open(os.path.join(ROOT, "model", "schema.md"),
                       encoding="utf-8").read()
    if banned.search(schema_text):
        offenders.append("model/schema.md")
    brush_doc = open(os.path.join(ROOT, "BRUSH-MODEL.md"),
                     encoding="utf-8").read()
    if banned.search(brush_doc):
        offenders.append("BRUSH-MODEL.md")
    check("neutral: 模型文件无目标专属词", not offenders, f"{offenders}")

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} 通过")
    failed = [name for name, ok, _ in RESULTS if not ok]
    if failed:
        print("失败具名：" + "；".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
