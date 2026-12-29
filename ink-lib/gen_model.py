#!/usr/bin/env python3
"""水墨 UI 库中立模型生成器（drawlib/1.3）。

据效果图（水墨 UI 组件库设计规范图）把风格落成真模型：
墨分五色（焦/浓/重/淡/清）+ 宣纸底 + 朱砂印章点缀；
飞白 = dash 断续描边 + 纸色半透明叠层 + 颗粒画笔；
墨晕 = 多层半透明叠墨 + 径向/线性渐变；笔锋收尖 = 两端尖的
tapered 路径 + 毛笔 taperStart/taperEnd。
产物 library.json + components/*.json（canonicalize 规范化）。
"""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "tools"))
import drawlib  # noqa: E402

STATES = ["normal", "hover", "focused", "pressed", "selected",
          "expanded", "disabled"]


# ---------- 几何助手 ----------
def smooth(pts, closed=True):
    """Catmull-Rom -> 三次贝塞尔 handles（绝对坐标）。"""
    n = len(pts)
    handles = []
    for i in range(n):
        prev = pts[i - 1] if (closed or i > 0) else pts[i]
        nxt = pts[(i + 1) % n] if (closed or i < n - 1) else pts[i]
        dx, dy = (nxt[0] - prev[0]) / 6.0, (nxt[1] - prev[1]) / 6.0
        handles.append([[round(pts[i][0] - dx, 3), round(pts[i][1] - dy, 3)],
                        [round(pts[i][0] + dx, 3), round(pts[i][1] + dy, 3)]])
    return {"type": "path", "closed": closed,
            "anchors": [[round(x, 3), round(y, 3)] for x, y in pts],
            "handles": handles}


def blob(x, y, w, h, irr=0.06, phase=0.0):
    """不规则墨团：圆角矩形轮廓逐点扰动（确定性正弦）。"""
    pts = []
    # 沿圆角矩形周界取 16 点
    r = min(w, h, 44) * 0.42
    corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
               (x + r, y + h - r, 90), (x + r, y + r, 180)]
    for cx, cy, a0 in corners:
        for k in range(6):
            a = math.radians(a0 + k * 18)
            px, py = cx + r * math.cos(a), cy + r * math.sin(a)
            d = 1 + irr * math.sin(phase + len(pts) * 2.399)
            pts.append([x + w / 2 + (px - x - w / 2) * d,
                        y + h / 2 + (py - y - h / 2) * d])
    return smooth(pts)


def ridge(x, y, w, h, peaks):
    """山峦剪影：peaks 为 [(相对x, 相对高)]，底边闭合。"""
    pts = [[x, y + h]] + [[x + px * w, y + h - ph * h] for px, ph in peaks] \
        + [[x + w, y + h]]
    return {"type": "path", "closed": True,
            "anchors": [[round(a, 3), round(b, 3)] for a, b in pts]}


def droplet(cx, cy, r):
    """墨滴：上尖下圆。"""
    pts = [[cx, cy - r * 1.55], [cx + r * 0.92, cy + r * 0.15],
           [cx, cy + r], [cx - r * 0.92, cy + r * 0.15]]
    return smooth(pts)


def tapered(x, y, w, h):
    """笔锋收尖：两端尖、中间厚的横笔形。"""
    pts = [[x, y + h / 2], [x + w * 0.04, y + h * 0.08],
           [x + w * 0.3, y], [x + w * 0.74, y + h * 0.1],
           [x + w, y + h / 2], [x + w * 0.74, y + h * 0.9],
           [x + w * 0.3, y + h], [x + w * 0.04, y + h * 0.92]]
    return smooth(pts)


def line(x1, y1, x2, y2, bow=0.0):
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2 + bow
    return smooth([[x1, y1], [mx, my], [x2, y2]], closed=False)


def rr(x, y, w, h, radius):
    return {"type": "roundRect", "rect": [x, y, w, h], "radius": radius}


def ell(x, y, w, h):
    return {"type": "ellipse", "rect": [x, y, w, h]}


# ---------- 图层助手 ----------
def P(lid, shape, fill=None, stroke=None, opacity=1, **kw):
    layer = {"id": lid, "kind": "path", "shape": shape, "opacity": opacity}
    if fill:
        layer["fill"] = fill
    if stroke:
        layer["stroke"] = stroke
    layer.update(kw)
    return layer


def T(lid, rect, style, bind=None, text=None, align="left", max_lines=1,
      fill=None, font_size=None):
    layer = {"id": lid, "kind": "text", "slot": lid, "style": style,
             "align": align, "rect": rect, "opacity": 1,
             "overflow": "ellipsis" if max_lines == 1 else "wrap",
             "maxLines": max_lines}
    if bind:
        layer["bind"] = bind
    if text is not None:
        layer["text"] = text
    if fill:
        layer["fill"] = fill
    if font_size:
        layer["fontSize"] = font_size
    return layer


def tok(name):
    return {"token": name}


def grad(angle, *stops):
    return {"gradient": {"type": "linear", "angle": angle,
                         "stops": [{"at": a, "token": t} for a, t in stops]}}


def rgrad(*stops, center=(0.5, 0.5), radius=0.75):
    return {"gradient": {"type": "radial", "center": list(center),
                         "radius": radius,
                         "stops": [{"at": a, "token": t} for a, t in stops]}}


def dash_stroke(token, width=1.5, on=7, off=4):
    return {"token": token, "width": width, "cap": "round",
            "dash": {"on": on, "off": off}}


def brush_layer(lid, shape, token, ref="ink-brush", size=10, opacity=1,
                params=None, seed=7):
    layer = {"id": lid, "kind": "path", "shape": shape, "opacity": opacity,
             "fill": tok(token),
             "brush": {"ref": ref, "size": size, "seed": seed}}
    if params:
        layer["brush"]["params"] = params
    return layer


def comp(cid, name, size, layers, properties, events, behaviors, hit,
         semantics, overrides, variants=None, variant_overrides=None,
         animations=None, state_machine=None):
    c = {"schema": "drawlib/1.3", "id": cid, "name": name,
         "designSize": size, "properties": properties, "events": events,
         "states": STATES, "layers": layers, "stateOverrides": overrides,
         "variantAxes": variants or [], "variantOverrides":
         variant_overrides or {}, "hitAreas": hit, "animations":
         animations or [], "behaviors": behaviors, "escapeHatches": [],
         "semantics": semantics}
    if state_machine:
        c["stateMachine"] = state_machine
    return c


def std_overrides(main, label=None, main_fill=None, pressed_fill=None,
                  selected_fill=None, extra=None):
    """七状态长相：hover 墨晕加深、focused 朱砂环、pressed 焦墨、
    selected/expanded 浓墨、disabled 淡墨半透明。"""
    ov = {
        "hover": {main: {"opacity": 0.92}},
        "focused": {main: {"stroke": {"token": "focusRing", "width": 2.5}}},
        "pressed": {main: {"opacity": 0.82}},
        "selected": {main: {"opacity": 1}},
        "expanded": {main: {"opacity": 1}},
        "disabled": {main: {"opacity": 0.45}},
    }
    if pressed_fill:
        ov["pressed"][main]["fill"] = pressed_fill
    if selected_fill:
        ov["selected"][main]["fill"] = selected_fill
        ov["expanded"][main]["fill"] = selected_fill
    if label:
        ov["disabled"][label] = {"opacity": 0.55}
    for state, spec in (extra or {}).items():
        for lid, fields in spec.items():
            ov.setdefault(state, {}).setdefault(lid, {}).update(fields)
    return ov


def appear_anim(layer_ids, seed_xy, dur=420):
    layers0 = {lid: {"opacity": 0} for lid in layer_ids}
    layers0[layer_ids[0]] = {"born": "seed", "seed": seed_xy}
    return {"id": "appear", "trigger": "appear", "durationMs": dur,
            "motion": "inkEase", "layoutMode": "finalSize",
            "loop": {"count": 1}, "reducedMotion": "final",
            "keyframes": [{"at": 0, "layers": layers0},
                          {"at": 1, "layers": {lid: {"rest": True}
                                               for lid in layer_ids}}]}


# ---------- 库头：令牌（墨分五色）/文字/动效/图标/画笔 ----------
LIGHT = {
    "paper": "#F5F1E8FF", "paperDeep": "#EDE6D6FF",
    "cardSurface": "#FBF8F0FF", "surface": "#F5F1E8FF",
    "inkJiao": "#1A1A1AFF", "inkNong": "#33332FFF",
    "inkZhong": "#59594FFF", "inkDan": "#8A8A8AFF",
    "inkQing": "#C9C4B8FF",
    "cinnabar": "#C73E2CFF", "cinnabarDeep": "#A52E1FFF",
    "onSurface": "#26261FFF", "mutedText": "#6E6A5EFF",
    "onPrimary": "#F5F1E8FF", "sealText": "#F8F3E6FF",
    "primary": "#1A1A1AFF", "outline": "#8A8574FF",
    "focusRing": "#C73E2CFF", "selected": "#1A1A1AFF",
    "error": "#C73E2CFF", "placeholder": "#9A9584FF",
    "caret": "#C73E2CFF", "selection": "#D8CFB8FF",
    "shadow": "#3A382CFF", "scrim": "#26261F40",
    "thumb": "#F5F1E8FF", "track": "#D9D5CEFF",
    "washLight": "#59594F2E", "washMid": "#33332F4D",
    "washDeep": "#1A1A1A73", "feibai": "#F5F1E8B3",
    "divider": "#C9C4B8FF", "badgeSurface": "#EDE6D6FF",
}
DARK = {
    "paper": "#17150FFF", "paperDeep": "#100E0AFF",
    "cardSurface": "#211E16FF", "surface": "#17150FFF",
    "inkJiao": "#F2ECDCFF", "inkNong": "#D8D0BCFF",
    "inkZhong": "#B4AC97FF", "inkDan": "#8A8474FF",
    "inkQing": "#4A463CFF",
    "cinnabar": "#E05A3AFF", "cinnabarDeep": "#C73E2CFF",
    "onSurface": "#EDE6D6FF", "mutedText": "#A39B86FF",
    "onPrimary": "#1C1A13FF", "sealText": "#FFF6E8FF",
    "primary": "#F2ECDCFF", "outline": "#6E6857FF",
    "focusRing": "#E05A3AFF", "selected": "#F2ECDCFF",
    "error": "#E05A3AFF", "placeholder": "#7A7462FF",
    "caret": "#E05A3AFF", "selection": "#4A4433FF",
    "shadow": "#000000FF", "scrim": "#0000008C",
    "thumb": "#211E16FF", "track": "#3A362BFF",
    "washLight": "#B4AC972E", "washMid": "#D8D0BC40",
    "washDeep": "#F2ECDC59", "feibai": "#17150FB3",
    "divider": "#3A362BFF", "badgeSurface": "#2A2619FF",
}

def _icon_fill(pts):
    return [{"id": "glyph", "kind": "path", "fill": tok("inkZhong"),
             "shape": {"type": "path", "closed": True, "anchors": pts}}]


def _icon_stroke(shape, width=2.0):
    return {"id": "glyph", "kind": "path",
            "stroke": {"token": "inkZhong", "width": width, "cap": "round"},
            "shape": shape}


ICONS = {
    "search": [_icon_stroke(ell(3.5, 3.5, 13, 13), 2.2),
               dict(_icon_stroke({"type": "path", "closed": False,
                                  "anchors": [[15, 15], [20.5, 20.5]]}, 2.6),
                    id="handle")],
    "bell": _icon_fill([[12, 3], [16, 7], [16.5, 14], [19, 17], [5, 17],
                        [7.5, 14], [8, 7]]),
    "mountain": _icon_fill([[2, 19], [8.5, 8], [12, 13], [15.5, 6],
                            [22, 19]]),
    "heart": _icon_fill([[12, 20], [4, 12.5], [5.5, 6], [9.5, 5], [12, 8],
                         [14.5, 5], [18.5, 6], [20, 12.5]]),
    "home": _icon_fill([[12, 3], [21, 11], [19, 11], [19, 20], [14.5, 20],
                        [14.5, 14.5], [9.5, 14.5], [9.5, 20], [5, 20],
                        [5, 11], [3, 11]]),
    "compass": [_icon_stroke(ell(3, 3, 18, 18), 1.8),
                {"id": "needle", "kind": "path", "fill": tok("inkZhong"),
                 "shape": {"type": "path", "closed": True,
                           "anchors": [[15.5, 8.5], [13, 13], [8.5, 15.5],
                                       [11, 11]]}}],
    "plus": _icon_fill([[10.8, 4], [13.2, 4], [13.2, 10.8], [20, 10.8],
                        [20, 13.2], [13.2, 13.2], [13.2, 20], [10.8, 20],
                        [10.8, 13.2], [4, 13.2], [4, 10.8], [10.8, 10.8]]),
    "chat": _icon_fill([[4, 4], [20, 4], [20, 16], [12, 16], [7, 20.5],
                        [7, 16], [4, 16]]),
    "user": [_icon_stroke(ell(8, 3.5, 8, 8), 1.9),
             dict(_icon_stroke({"type": "path", "closed": False,
                                "anchors": [[4.5, 20.5], [6, 15.5],
                                            [12, 13.5], [18, 15.5],
                                            [19.5, 20.5]]}, 1.9),
                  id="shoulders")],
    "eye": _icon_fill([[2, 12], [7, 6.5], [12, 5.5], [17, 6.5], [22, 12],
                       [17, 17.5], [12, 18.5], [7, 17.5]]),
}


def library(comp_ids):
    return {
        "schema": "drawlib/1.3", "id": "ink-lib", "name": "水墨UI库",
        "version": "1.0.0", "author": "drawlib contributors",
        "tokens": {"light": LIGHT, "dark": DARK},
        "textStyles": {
            "brand": {"fontSize": 24, "fontWeight": 700, "lineHeight": 1.25,
                      "colorToken": "inkJiao", "letterSpacing": 2},
            "title": {"fontSize": 19, "fontWeight": 700, "lineHeight": 1.3,
                      "colorToken": "onSurface", "letterSpacing": 1},
            "tab": {"fontSize": 14, "fontWeight": 500, "lineHeight": 1.3,
                    "colorToken": "inkZhong", "letterSpacing": 1},
            "button": {"fontSize": 16, "fontWeight": 600, "lineHeight": 1.25,
                       "colorToken": "onPrimary", "letterSpacing": 3},
            "body": {"fontSize": 14, "fontWeight": 400, "lineHeight": 1.45,
                     "colorToken": "onSurface", "letterSpacing": 0.5},
            "muted": {"fontSize": 12, "fontWeight": 400, "lineHeight": 1.35,
                      "colorToken": "mutedText", "letterSpacing": 0.5},
            "caption": {"fontSize": 11, "fontWeight": 400, "lineHeight": 1.3,
                        "colorToken": "mutedText", "letterSpacing": 0.5},
            "input": {"fontSize": 15, "fontWeight": 400, "lineHeight": 1.35,
                      "colorToken": "onSurface", "letterSpacing": 0.5},
            "label": {"fontSize": 15, "fontWeight": 500, "lineHeight": 1.3,
                      "colorToken": "onSurface", "letterSpacing": 1},
            "seal": {"fontSize": 21, "fontWeight": 700, "lineHeight": 1.2,
                     "colorToken": "sealText", "letterSpacing": 0},
        },
        "motions": {
            "inkEase": {"type": "bezier", "points": [0.22, 0.61, 0.21, 1]},
            "inkSpring": {"type": "spring", "stiffness": 150,
                          "damping": 0.86},
        },
        "icons": {name: {"viewBox": [24, 24], "layers": layers}
                  for name, layers in ICONS.items()},
        "brushes": [
            {"id": "ink-brush", "name": "水墨毛笔",
             "tipPath": smooth([[0.5, 0], [0.08, -0.43], [-0.5, 0],
                                [0.08, 0.43]]),
             "params": {"angleFollow": 0.9, "flow": 0.85, "opacity": 0.9,
                        "pressureWidth": 0.8, "softness": 0.45,
                        "spacing": 0.07, "speedWidth": 0.6, "grain": 0.35,
                        "taperEnd": 0.3, "taperStart": 0.25}},
            {"id": "feibai-brush", "name": "飞白枯笔",
             "tipPath": smooth([[0.5, 0], [0.1, -0.18], [-0.5, 0],
                                [0.1, 0.18]]),
             "params": {"angleFollow": 0.85, "flow": 0.7, "opacity": 0.75,
                        "softness": 0.2, "spacing": 0.16, "scatter": 0.08,
                        "grain": 0.9, "sizeJitter": 0.3, "angleJitter": 8,
                        "taperEnd": 0.35, "taperStart": 0.35}},
        ],
        "capabilities": {
            "required": ["pathFill", "pathStroke", "textDraw", "hitShape",
                         "animationKeyframe", "semantics", "gradientFill",
                         "radialGradient", "strokeStyle", "shadow",
                         "nestedInstance", "variantAxis", "iconDraw",
                         "focusOrder", "layoutContainer", "scroll",
                         "focusTraversal", "selection", "valueDrag",
                         "pathScrub", "gesture", "overlay", "stateMachine",
                         "progressBinding", "textEdit", "clipboard",
                         "rootInsets", "keyboardAvoidance", "imeComposition",
                         "brushStamp"],
            "optional": ["semanticBridge", "reducedMotionSignal",
                         "imageDraw"],
        },
        "components": comp_ids, "examples": comp_ids,
        "focusOrder": comp_ids, "dependencies": [],
        "root": {"id": "root", "name": "宣纸根容器",
                 "insets": {"top": 0, "bottom": 0, "left": 0, "right": 0},
                 "keyboardAvoidance": "resize", "darkMode": "follow"},
        "budgets": {"maxLayers": 160, "maxVertices": 16384,
                    "maxShadowArea": 240000, "maxBackdropArea": 240000},
        "preview": {"themes": True, "states": True, "scrub": True,
                    "sizes": True, "longText": True},
        "palette": ["#1A1A1AFF", "#33332FFF", "#59594FFF", "#8A8A8AFF",
                    "#C9C4B8FF", "#F5F1E8FF", "#C73E2CFF"],
    }


# ---------- 组件 ----------
def title_bar():
    layers = [
        P("bg", blob(2, 4, 356, 56, 0.012, 1.0),
          fill=grad(90, (0, "cardSurface"), (1, "paperDeep")),
          stroke=dash_stroke("inkDan", 1.2, 26, 5)),
        P("wash", ridge(196, 16, 158, 36,
                        [(0.12, 0.55), (0.34, 0.95), (0.55, 0.6),
                         (0.78, 1.0), (0.95, 0.5)]),
          fill=tok("washLight")),
        T("brand", [18, 15, 76, 34], "brand", bind="title"),
        T("tab0", [104, 21, 44, 22], "tab", text="首页", align="center",
          fill=tok("inkJiao")),
        T("tab1", [150, 21, 44, 22], "tab", text="探索", align="center"),
        T("tab2", [196, 21, 44, 22], "tab", text="作品", align="center"),
        T("tab3", [242, 21, 44, 22], "tab", text="关于", align="center"),
        brush_layer("tabInk", line(112, 47, 140, 46, -1), "cinnabar",
                    size=5, seed=11),
        {"id": "searchIcon", "kind": "icon", "icon": "search",
         "rect": [292, 20, 22, 22], "opacity": 1},
        {"id": "bellIcon", "kind": "icon", "icon": "bell",
         "rect": [320, 20, 22, 22], "opacity": 1, "fill": tok("inkZhong")},
        P("bellDot", ell(337, 17, 7, 7), fill=tok("cinnabar")),
    ]
    return comp(
        "ink-title-bar", "水墨标题栏", [360, 64], layers,
        [{"id": "title", "type": "text", "default": "水墨"},
         {"id": "tab", "type": "text", "default": "首页"}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "select", "property": "tab",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "inkTabs", "value": "首页"}},
         {"primitive": "focus",
          "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "gesture", "params": {"kinds": ["tap"]}}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "tab", "labelFrom": "title", "valueFrom": "tab",
         "focusable": True, "stableId": "ink-title-bar"},
        std_overrides("bg", "brand",
                      extra={"selected": {"tabInk": {"opacity": 1}},
                             "hover": {"wash": {"opacity": 0.7}}}))


def search_box():
    layers = [
        P("bg", blob(2, 5, 356, 46, 0.015, 2.0), fill=tok("cardSurface"),
          stroke=dash_stroke("inkDan", 1.2, 22, 5)),
        {"id": "searchIcon", "kind": "icon", "icon": "search",
         "rect": [14, 17, 20, 20], "opacity": 1},
        T("inputText", [42, 15, 238, 26], "input", bind="text"),
        P("chip", blob(292, 11, 56, 34, 0.04, 0.5),
          fill=grad(20, (0, "inkZhong"), (0.55, "inkNong"),
                    (1, "inkJiao"))),
        P("chipFeibai", blob(296, 14, 48, 28, 0.1, 2.2),
          stroke=dash_stroke("feibai", 1.4, 5, 6)),
        T("chipLabel", [292, 17, 56, 22], "button", text="搜索",
          align="center", font_size=14),
    ]
    return comp(
        "ink-search", "水墨搜索框", [360, 56], layers,
        [{"id": "text", "type": "text", "default": ""}],
        [{"id": "clicked"}, {"id": "textChanged"}, {"id": "submitted"},
         {"id": "focusChanged"}],
        [{"primitive": "textEdit", "property": "text",
          "event": "textChanged",
          "params": {"action": "search", "inputType": "search",
                     "placeholder": "搜索山水·诗词·作者",
                     "submitEvent": "submitted", "textLayer": "inputText",
                     "maxLength": 64}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        [{"rect": [0, 4, 360, 48], "event": "clicked"}],
        {"role": "textbox", "label": "搜索", "valueFrom": "text",
         "focusable": True, "stableId": "ink-search"},
        std_overrides("bg", "inputText",
                      extra={"focused": {"bg": {
                          "stroke": {"token": "cinnabar", "width": 1.8}}},
                          "pressed": {"chip": {"opacity": 0.8}}}))


def ink_button():
    layers = [
        P("washOuter", blob(0, 6, 168, 52, 0.03, 0.3),
          fill=rgrad((0, "washMid"), (1, "washLight"))),
        P("washInner", blob(5, 9, 158, 46, 0.028, 1.7),
          fill=tok("washDeep"), opacity=0.55),
        P("shape", blob(9, 10, 150, 44, 0.02, 3.1),
          fill=grad(15, (0, "inkZhong"), (0.45, "inkNong"),
                    (1, "inkJiao")),
          shadow={"dx": 0, "dy": 3, "blur": 7, "opacity": 0.3,
                  "token": "shadow"}),
        P("feibai", blob(13, 14, 142, 36, 0.09, 5.0),
          stroke=dash_stroke("feibai", 1.2, 4, 9)),
        brush_layer("tail", line(138, 50, 164, 55, 2), "inkNong",
                    ref="feibai-brush", size=6, seed=23),
        T("label", [24, 20, 120, 24], "button", bind="text",
          align="center"),
    ]
    variants = [{"id": "tone", "values": ["ink", "cinnabar", "quiet"],
                 "default": "ink"}]
    vo = {"tone": {
        "cinnabar": {"shape": {"fill": grad(15, (0, "cinnabar"),
                                            (1, "cinnabarDeep"))},
                     "washInner": {"fill": tok("cinnabar"), "opacity": 0.28}},
        "quiet": {"shape": {"fill": tok("cardSurface"),
                            "stroke": {"token": "inkZhong", "width": 1.5}},
                  "label": {"fill": tok("inkJiao")},
                  "feibai": {"stroke": {"token": "inkDan", "width": 1.4}}},
    }}
    return comp(
        "ink-button", "墨团按钮", [168, 64], layers,
        [{"id": "text", "type": "text", "default": "主要按钮"}],
        [{"id": "clicked"}, {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "focus",
          "params": {"order": ["shape"], "wrap": True}},
         {"primitive": "gesture", "params": {"kinds": ["tap", "longPress"],
                                             "longPressMs": 450}}],
        [{"follow": "shape", "event": "clicked"}],
        {"role": "button", "labelFrom": "text", "focusable": True,
         "stableId": "ink-button"},
        std_overrides("shape", "label",
                      pressed_fill=grad(15, (0, "inkNong"), (1, "inkJiao")),
                      selected_fill=grad(15, (0, "inkNong"),
                                         (1, "inkJiao")),
                      extra={"disabled": {"shape": {"fill": tok("inkQing")},
                                          "washOuter": {"opacity": 0.4}}}),
        variants=variants, variant_overrides=vo,
        animations=[appear_anim(["shape", "label"], [84, 32])])


def ink_card():
    layers = [
        P("bg", blob(3, 3, 334, 214, 0.008, 0.8), fill=tok("cardSurface"),
          stroke=dash_stroke("inkDan", 1.2, 30, 6),
          shadow={"dx": 0, "dy": 4, "blur": 10, "opacity": 0.22,
                  "token": "shadow"}),
        P("ridgeFar", ridge(14, 18, 312, 104,
                            [(0.08, 0.4), (0.2, 0.72), (0.32, 0.5), (0.46, 0.9),
                             (0.6, 0.58), (0.74, 0.95), (0.87, 0.62),
                             (0.96, 0.45)]),
          fill=tok("washLight")),
        P("ridgeMid", ridge(14, 42, 312, 80,
                            [(0.06, 0.4), (0.26, 0.8), (0.48, 0.5),
                             (0.7, 0.9), (0.9, 0.45)]),
          fill=tok("washMid")),
        P("ridgeNear", ridge(14, 70, 312, 52,
                             [(0.1, 0.45), (0.24, 0.8), (0.38, 0.52), (0.55, 0.92),
                              (0.7, 0.58), (0.86, 0.85), (0.97, 0.5)]),
          fill=grad(90, (0, "inkDan"), (1, "inkZhong")), opacity=0.85),
        brush_layer("mist", line(30, 96, 310, 88, -6), "feibai",
                    ref="feibai-brush", size=14, seed=31, opacity=0.55),
        T("title", [22, 130, 220, 28], "title", bind="title"),
        T("body", [22, 160, 240, 20], "muted", bind="body"),
        {"id": "heartIcon", "kind": "icon", "icon": "heart",
         "rect": [22, 188, 17, 17], "opacity": 1, "fill": tok("inkDan")},
        T("likes", [44, 187, 56, 19], "caption", text="256"),
        {"id": "eyeIcon", "kind": "icon", "icon": "eye",
         "rect": [104, 188, 19, 17], "opacity": 1, "fill": tok("inkDan")},
        T("views", [128, 187, 56, 19], "caption", text="1.2k"),
        {"id": "seal", "kind": "instance", "component": "seal-badge",
         "rect": [272, 138, 48, 48], "opacity": 1,
         "properties": {"text": "荐"}, "variants": {"tone": "cinnabar"}},
    ]
    return comp(
        "ink-card", "水墨卡片", [340, 220], layers,
        [{"id": "title", "type": "text", "default": "溪山行旅图"},
         {"id": "body", "type": "text", "default": "宋代·范宽·设色山水"}],
        [{"id": "clicked"}, {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "layout",
          "params": {"direction": "stack", "gap": 0, "padding": 0,
                     "align": "start", "justify": "start",
                     "items": ["bg", "title", "body", "seal"]}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "gesture", "params": {"kinds": ["tap", "swipe"],
                                             "swipeThreshold": 48}}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "button", "labelFrom": "title", "focusable": True,
         "stableId": "ink-card"},
        std_overrides("bg", "title",
                      extra={"hover": {"ridgeNear": {"opacity": 1}},
                             "pressed": {"bg": {"fill": tok("paperDeep")}}}),
        animations=[appear_anim(["bg", "title", "body"], [170, 110])])


def ink_switch():
    layers = [
        P("bg", blob(2, 4, 316, 48, 0.01, 1.3), fill=tok("cardSurface"),
          stroke=dash_stroke("inkQing", 1.2, 26, 6)),
        T("label", [18, 16, 180, 24], "label", bind="text"),
        P("trackWash", blob(240, 10, 68, 36, 0.05, 0.4),
          fill=tok("washLight")),
        P("track", blob(244, 13, 60, 30, 0.04, 2.6),
          fill=grad(0, (0, "inkDan"), (1, "inkQing"))),
        P("thumbPath", line(259, 28, 289, 28), fill=tok("inkDan"),
          visible=False),
        P("thumb", droplet(259, 29, 11), fill=tok("thumb"),
          stroke={"token": "inkDan", "width": 1.2},
          positionBinding={"property": "onAmount", "min": 0, "max": 1,
                           "pathLayer": "thumbPath"}),
        P("thumbCore", ell(255, 24, 5, 7), fill=tok("inkQing"),
          positionBinding={"property": "onAmount", "min": 0, "max": 1,
                           "pathLayer": "thumbPath"}),
    ]
    return comp(
        "ink-switch", "墨滴开关", [320, 56], layers,
        [{"id": "text", "type": "text", "default": "墨滴开关"},
         {"id": "selected", "type": "boolean", "default": False},
         {"id": "onAmount", "type": "number", "default": 0}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "focusChanged"}],
        [{"primitive": "select", "property": "selected",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "switch", "labelFrom": "text", "valueFrom": "selected",
         "focusable": True, "stableId": "ink-switch"},
        std_overrides(
            "bg", "label",
            extra={
                "selected": {"track": {"fill": grad(
                    0, (0, "inkZhong"), (1, "inkJiao"))},
                    "thumbCore": {"fill": tok("inkDan")},
                    "trackWash": {"fill": tok("washDeep")}},
                "expanded": {"track": {"fill": grad(
                    0, (0, "inkZhong"), (1, "inkJiao"))}},
                "disabled": {"track": {"opacity": 0.45},
                             "thumb": {"opacity": 0.6}}}),
        state_machine={"initial": "off", "transitions": [
            {"from": "off", "to": "on", "trigger": "toggle"},
            {"from": "on", "to": "off", "trigger": "toggle"}]})


def ink_slider():
    layers = [
        P("bg", blob(2, 4, 316, 64, 0.01, 0.9), fill=tok("cardSurface"),
          stroke=dash_stroke("inkQing", 1.2, 26, 6)),
        T("label", [18, 10, 180, 22], "label", bind="text"),
        T("valueLabel", [252, 10, 52, 22], "muted", bind="valueText",
          align="right"),
        P("trackWash", tapered(22, 40, 276, 18), fill=tok("washLight")),
        P("track", tapered(26, 43, 268, 12),
          fill=grad(0, (0, "inkQing"), (0.55, "inkDan"),
                    (1, "inkZhong"))),
        brush_layer("trackBrush", line(30, 49, 290, 48, -2), "inkZhong",
                    ref="feibai-brush", size=7, seed=41),
        P("thumbPath", line(28, 49, 292, 49), fill=tok("inkDan"),
          visible=False),
        P("thumb", droplet(28, 47, 12),
          fill=grad(90, (0, "inkZhong"), (1, "inkJiao")),
          positionBinding={"property": "value", "min": 0, "max": 100,
                           "pathLayer": "thumbPath"}),
        P("thumbGlint", ell(24, 42, 5, 7), fill=tok("feibai"),
          positionBinding={"property": "value", "min": 0, "max": 100,
                           "pathLayer": "thumbPath"}),
    ]
    return comp(
        "ink-slider", "笔锋滑杆", [320, 72], layers,
        [{"id": "text", "type": "text", "default": "墨色浓淡"},
         {"id": "value", "type": "number", "default": 60},
         {"id": "valueText", "type": "text", "default": "60"}],
        [{"id": "clicked"}, {"id": "valueChanged"}, {"id": "focusChanged"}],
        [{"primitive": "valueDrag", "property": "value",
          "event": "valueChanged",
          "params": {"axis": "path", "min": 0, "max": 100, "step": 1,
                     "pathLayer": "thumbPath", "trackLayer": "track"}},
         {"primitive": "gesture", "params": {"kinds": ["tap", "drag"]}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        [{"rect": [0, 4, 320, 64], "event": "clicked"}],
        {"role": "slider", "labelFrom": "text", "valueFrom": "value",
         "valueText": "{value}", "focusable": True,
         "stableId": "ink-slider"},
        std_overrides("bg", "label",
                      extra={"pressed": {"thumb": {"opacity": 0.85}},
                             "disabled": {"track": {"opacity": 0.4},
                                          "thumb": {"opacity": 0.45}}}))


def ink_progress():
    layers = [
        P("bg", blob(2, 4, 316, 56, 0.01, 2.1), fill=tok("cardSurface"),
          stroke=dash_stroke("inkQing", 1.2, 26, 6)),
        T("label", [18, 10, 180, 22], "label", bind="text"),
        T("valueLabel", [252, 10, 52, 22], "muted", bind="valueText",
          align="right"),
        P("track", tapered(24, 40, 272, 9), fill=tok("track")),
        P("halo", tapered(24, 35, 212, 19), fill=tok("washLight")),
        P("fill", tapered(24, 38, 204, 13),
          fill=grad(0, (0, "inkDan"), (0.5, "inkZhong"),
                    (0.85, "inkNong"), (1, "inkJiao"))),
        brush_layer("tip", line(196, 44, 238, 43, -1), "inkNong",
                    ref="feibai-brush", size=8, seed=53),
    ]
    anim = {"id": "scrub", "trigger": "stateChange", "durationMs": 600,
            "motion": "inkEase", "layoutMode": "finalSize",
            "loop": {"count": 1}, "reducedMotion": "final",
            "progressBinding": {"property": "value", "min": 0, "max": 100},
            "keyframes": [
                {"at": 0, "layers": {"fill": {"opacity": 0.35},
                                     "tip": {"opacity": 0.2}}},
                {"at": 1, "layers": {"fill": {"opacity": 1},
                                     "tip": {"opacity": 1}}}]}
    variants = [{"id": "tone", "values": ["ink", "cinnabar"],
                 "default": "ink"}]
    vo = {"tone": {"cinnabar": {
        "fill": {"fill": grad(0, (0, "cinnabar"), (1, "cinnabarDeep"))},
        "tip": {"fill": tok("cinnabar")}}}}
    return comp(
        "ink-progress", "墨晕进度", [320, 64], layers,
        [{"id": "text", "type": "text", "default": "墨色渐浓"},
         {"id": "value", "type": "number", "default": 75},
         {"id": "valueText", "type": "text", "default": "75%"}],
        [{"id": "clicked"}, {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "slider", "labelFrom": "text", "valueFrom": "value",
         "valueText": "{value}%", "focusable": True,
         "stableId": "ink-progress"},
        std_overrides("bg", "label",
                      extra={"disabled": {"fill": {"opacity": 0.4}}}),
        variants=variants, variant_overrides=vo, animations=[anim])


def ink_radio():
    layers = [
        P("bg", blob(2, 4, 316, 48, 0.01, 1.9), fill=tok("cardSurface"),
          stroke=dash_stroke("inkQing", 1.2, 26, 6)),
        P("ringWash", ell(15, 13, 30, 30), fill=tok("washLight")),
        P("ring", ell(18, 16, 24, 24), fill=tok("paper"),
          stroke={"token": "inkZhong", "width": 1.8}),
        P("dot", droplet(30, 29, 7),
          fill=grad(90, (0, "inkZhong"), (1, "inkJiao")), opacity=0),
        T("label", [56, 16, 200, 24], "label", bind="text"),
    ]
    variants = [{"id": "tone", "values": ["ink", "cinnabar"],
                 "default": "ink"}]
    vo = {"tone": {"cinnabar": {
        "dot": {"fill": grad(90, (0, "cinnabar"), (1, "cinnabarDeep"))},
        "ring": {"stroke": {"token": "cinnabar", "width": 1.8}}}}}
    return comp(
        "ink-radio", "水墨单选", [320, 56], layers,
        [{"id": "text", "type": "text", "default": "山水"},
         {"id": "selected", "type": "boolean", "default": False},
         {"id": "value", "type": "text", "default": "山水"}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "focusChanged"}],
        [{"primitive": "select", "property": "selected",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "inkTopic",
                     "value": "山水"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "radio", "labelFrom": "text", "valueFrom": "value",
         "focusable": True, "stableId": "ink-radio"},
        std_overrides("bg", "label",
                      extra={"selected": {"dot": {"opacity": 1},
                                          "ring": {"stroke": {
                                              "token": "inkJiao",
                                              "width": 2.2}}},
                             "expanded": {"dot": {"opacity": 1}},
                             "disabled": {"ring": {"opacity": 0.45}}}),
        variants=variants, variant_overrides=vo)


def ink_dialog():
    layers = [
        P("scrim", rr(0, 0, 340, 240, 10), fill=tok("scrim")),
        P("panel", blob(28, 26, 284, 188, 0.01, 0.6),
          fill=grad(90, (0, "cardSurface"), (1, "paper")),
          stroke=dash_stroke("inkDan", 1.4, 24, 6),
          shadow={"dx": 0, "dy": 6, "blur": 14, "opacity": 0.35,
                  "token": "shadow"}),
        P("ridge", ridge(44, 34, 252, 46,
                         [(0.15, 0.5), (0.4, 0.95), (0.65, 0.55),
                          (0.88, 0.85)]),
          fill=tok("washLight")),
        T("title", [48, 88, 244, 28], "title", bind="title",
          align="center"),
        T("body", [48, 120, 244, 22], "muted", bind="body",
          align="center"),
        P("cancelBtn", blob(52, 156, 104, 40, 0.03, 1.1),
          fill=tok("cardSurface"),
          stroke=dash_stroke("inkDan", 1.4, 8, 4)),
        T("cancelLabel", [52, 165, 104, 22], "label", text="取消",
          align="center"),
        P("confirmBtn", blob(184, 156, 104, 40, 0.035, 2.9),
          fill=grad(15, (0, "inkZhong"), (1, "inkJiao"))),
        P("confirmFeibai", blob(188, 159, 96, 34, 0.08, 4.4),
          stroke=dash_stroke("feibai", 1.4, 5, 6)),
        T("confirmLabel", [184, 165, 104, 22], "button", text="确认删除",
          align="center", font_size=14),
    ]
    content = ["panel", "ridge", "title", "body", "cancelBtn",
               "cancelLabel", "confirmBtn", "confirmFeibai",
               "confirmLabel"]
    anim = {"id": "expand", "trigger": "stateChange", "durationMs": 280,
            "motion": "inkEase", "layoutMode": "finalSize",
            "loop": {"count": 1}, "reducedMotion": "final",
            "progressBinding": {"property": "expandProgress", "min": 0,
                                "max": 1},
            "keyframes": [
                {"at": 0, "layers": {lid: {"opacity": 0}
                                     for lid in content}},
                {"at": 1, "layers": {lid: {"opacity": 1}
                                     for lid in content}}]}
    return comp(
        "ink-dialog", "水墨对话框", [340, 240], layers,
        [{"id": "title", "type": "text", "default": "确认删除？"},
         {"id": "body", "type": "text",
          "default": "删除后将无法恢复，是否继续？"},
         {"id": "expanded", "type": "boolean", "default": False},
         {"id": "expandProgress", "type": "number", "default": 0}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "overlayChanged"}, {"id": "confirmed"},
         {"id": "cancelled"}, {"id": "focusChanged"}],
        [{"primitive": "select", "property": "expanded",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "overlay", "property": "expanded",
          "event": "overlayChanged",
          "params": {"kind": "dialog", "anchor": "scrim", "modal": True,
                     "dismissOnOutside": False, "dismissOnBack": True,
                     "focusTrap": True, "content": content}},
         {"primitive": "focus",
          "params": {"order": ["cancelBtn", "confirmBtn"], "wrap": True}},
         {"primitive": "tap"}],
        [{"rect": [52, 156, 104, 44], "event": "cancelled"},
         {"rect": [184, 156, 104, 44], "event": "confirmed"}],
        {"role": "container", "labelFrom": "title", "focusable": True,
         "stableId": "ink-dialog"},
        std_overrides("panel", "title",
                      extra={"pressed": {"confirmBtn": {"opacity": 0.82}},
                             "disabled": {"confirmBtn": {"opacity": 0.45},
                                          "cancelBtn": {"opacity": 0.55}}}),
        animations=[anim],
        state_machine={"initial": "closed", "transitions": [
            {"from": "closed", "to": "expanded", "trigger": "toggle",
             "animation": "expand"},
            {"from": "expanded", "to": "closed", "trigger": "toggle",
             "animation": "expand"}]})


def ink_list():
    rows = [("李白", "落花凉风雨，诗成泣鬼神", "10:24", True),
            ("杜甫", "安得广厦千万间", "昨天", False),
            ("苏轼", "回首向来萧瑟处", "03-12", False),
            ("王维", "行到水穷处，坐看云起时", "03-08", False)]
    layers = [P("bg", blob(2, 3, 336, 234, 0.006, 1.5),
                fill=tok("cardSurface"),
                stroke=dash_stroke("inkQing", 1.2, 30, 6))]
    items = []
    for i, (name, sub, when, dot) in enumerate(rows):
        y = 14 + i * 56
        rid = f"row{i}"
        items.append(rid)
        layers.append(P(rid, rr(10, y, 320, 50, 8),
                        fill=tok("washLight") if i == 0 else tok("paper"),
                        opacity=0.55 if i == 0 else 0.35))
        layers.append(P(f"avatar{i}", ell(20, y + 5, 40, 40),
                        fill=rgrad((0, "paper"), (0.7, "washMid"),
                                   (1, "inkDan"))))
        layers.append(P(f"avatarRidge{i}",
                        ridge(23, y + 18, 34, 24,
                              [(0.25, 0.7), (0.55, 1.0), (0.85, 0.6)]),
                        fill=tok("washDeep")))
        layers.append(T(f"name{i}", [72, y + 4, 150, 22], "label",
                        text=name))
        layers.append(T(f"sub{i}", [72, y + 27, 190, 18], "muted",
                        text=sub))
        layers.append(T(f"when{i}", [262, y + 6, 58, 18], "caption",
                        text=when, align="right"))
        if dot:
            layers.append(P("unreadDot", ell(248, y + 10, 8, 8),
                            fill=tok("cinnabar")))
        if i < 3:
            layers.append(P(f"divider{i}",
                            line(72, y + 53, 322, y + 53, 1),
                            stroke=dash_stroke("divider", 1.1, 9, 5)))
    return comp(
        "ink-list", "水墨列表", [340, 240], layers,
        [{"id": "title", "type": "text", "default": "诗人列表"},
         {"id": "scrollOffset", "type": "number", "default": 0},
         {"id": "selected", "type": "boolean", "default": False}],
        [{"id": "clicked"}, {"id": "scrollChanged"},
         {"id": "selectionChanged"}, {"id": "focusChanged"}],
        [{"primitive": "layout",
          "params": {"direction": "column", "gap": 6,
                     "padding": [14, 10, 10, 10], "align": "stretch",
                     "justify": "start", "items": items}},
         {"primitive": "scroll", "property": "scrollOffset",
          "event": "scrollChanged",
          "params": {"axis": "vertical", "viewport": [0, 8, 340, 224],
                     "contentSize": [340, 238], "itemSize": 56,
                     "itemCount": 4, "overscan": 56, "items": items}},
         {"primitive": "select", "property": "selected",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "inkRows",
                     "value": "李白"}},
         {"primitive": "gesture",
          "params": {"kinds": ["tap", "drag", "swipe", "longPress"],
                     "longPressMs": 450, "swipeThreshold": 48}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "list", "labelFrom": "title", "valueFrom": "scrollOffset",
         "focusable": True, "stableId": "ink-list"},
        std_overrides("bg", None,
                      extra={"selected": {"row0": {"opacity": 0.8}},
                             "disabled": {"bg": {"opacity": 0.5}}}))


def ink_bottom_bar():
    tabs = [("home", "首页"), ("compass", "探索"), ("plus", "发布"),
            ("chat", "消息"), ("user", "我的")]
    layers = [
        P("bg", blob(3, 6, 354, 60, 0.01, 0.7), fill=tok("cardSurface"),
          stroke=dash_stroke("inkDan", 1.2, 28, 6),
          shadow={"dx": 0, "dy": 3, "blur": 9, "opacity": 0.25,
                  "token": "shadow"}),
        P("selBlob", blob(14, 11, 58, 50, 0.05, 2.4),
          fill=tok("washLight")),
        brush_layer("selInk", line(26, 60, 60, 59, -1), "inkNong",
                    ref="feibai-brush", size=5, seed=61),
    ]
    for i, (icon, label) in enumerate(tabs):
        x = 14 + i * 68
        icon_layer = {"id": f"icon{i}", "kind": "icon", "icon": icon,
                      "rect": [x + 18, 11, 22, 22], "opacity": 1}
        if icon in ("home", "plus", "chat"):
            icon_layer["fill"] = tok("inkJiao" if i == 0 else "inkDan")
        layers.append(icon_layer)
        layers.append(T(f"tab{i}", [x, 42, 58, 18], "caption", text=label,
                        align="center",
                        fill=tok("inkJiao" if i == 0 else "mutedText")))
    layers.append(P("badgeDot", ell(252, 9, 17, 17), fill=tok("cinnabar")))
    layers.append(T("badgeText", [252, 10, 17, 15], "caption", text="3",
                    align="center", fill=tok("sealText"), font_size=11))
    return comp(
        "ink-bottom-bar", "水墨底栏", [360, 72], layers,
        [{"id": "tab", "type": "text", "default": "首页"}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "select", "property": "tab",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "inkBottomTabs",
                     "value": "首页"}},
         {"primitive": "layout",
          "params": {"direction": "row", "gap": 10,
                     "padding": [8, 14, 8, 14], "align": "center",
                     "justify": "spaceBetween",
                     "items": [f"icon{i}" for i in range(5)]}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}}],
        [{"follow": "bg", "event": "clicked"}],
        {"role": "tab", "label": "底部导航", "valueFrom": "tab",
         "focusable": True, "stableId": "ink-bottom-bar"},
        std_overrides("bg", "tab0",
                      extra={"hover": {"selBlob": {"opacity": 0.75}}}))


def seal_badge():
    layers = [
        P("wash", blob(2, 6, 92, 52, 0.1, 1.2), fill=tok("washLight")),
        P("shape", blob(10, 9, 76, 46, 0.03, 2.8),
          fill=grad(30, (0, "cinnabar"), (1, "cinnabarDeep"))),
        P("feibai", blob(14, 12, 68, 40, 0.09, 4.9),
          stroke=dash_stroke("feibai", 1.5, 4, 6)),
        P("speck1", ell(20, 16, 7, 4), fill=tok("feibai"), opacity=0.7),
        P("speck2", ell(66, 44, 9, 4), fill=tok("feibai"), opacity=0.55),
        T("label", [18, 19, 60, 28], "seal", bind="text", align="center"),
    ]
    variants = [{"id": "tone", "values": ["cinnabar", "ink", "outline"],
                 "default": "cinnabar"}]
    vo = {"tone": {
        "ink": {"shape": {"fill": grad(30, (0, "inkZhong"),
                                       (1, "inkJiao"))}},
        "outline": {"shape": {"fill": tok("cardSurface"),
                              "stroke": {"token": "cinnabar", "width": 2}},
                    "label": {"fill": tok("cinnabar")},
                    "feibai": {"stroke": {"token": "inkDan", "width": 1.4}}},
    }}
    return comp(
        "seal-badge", "印章徽标", [96, 64], layers,
        [{"id": "text", "type": "text", "default": "新"},
         {"id": "selected", "type": "boolean", "default": False}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "focusChanged"}],
        [{"primitive": "tap"},
         {"primitive": "select", "property": "selected",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "focus",
          "params": {"order": ["shape"], "wrap": True}}],
        [{"follow": "shape", "event": "clicked"}],
        {"role": "button", "labelFrom": "text", "valueFrom": "selected",
         "focusable": True, "stableId": "seal-badge"},
        std_overrides("shape", "label",
                      extra={"disabled": {"shape": {"fill": tok("inkDan")}}}),
        variants=variants, variant_overrides=vo,
        animations=[appear_anim(["shape", "label"], [48, 32], dur=360)])


def ink_dropdown():
    options = ["山水", "花鸟", "人物", "书法"]
    layers = [
        P("bg", blob(2, 4, 316, 48, 0.012, 1.6), fill=tok("cardSurface"),
          stroke=dash_stroke("inkDan", 1.2, 24, 5)),
        P("wash", ridge(196, 12, 104, 34,
                        [(0.15, 0.5), (0.42, 0.95), (0.68, 0.55),
                         (0.9, 0.85)]),
          fill=tok("washLight")),
        P("feibai", blob(7, 8, 306, 40, 0.05, 3.3),
          stroke=dash_stroke("inkQing", 1.1, 6, 8)),
        T("labelText", [18, 17, 46, 22], "muted", bind="label"),
        P("dividerV", line(70, 14, 70, 42, 0),
          stroke=dash_stroke("divider", 1.1, 5, 4)),
        T("valueText", [82, 15, 176, 26], "label", bind="value",
          fill=tok("inkJiao")),
        brush_layer("chevronDownL", line(274, 21, 287, 34, 1), "inkNong",
                    ref="feibai-brush", size=6, seed=71),
        brush_layer("chevronDownR", line(287, 34, 300, 21, 1), "inkNong",
                    ref="feibai-brush", size=6, seed=73),
        brush_layer("chevronUpL", line(274, 35, 287, 22, -1), "cinnabar",
                    ref="feibai-brush", size=6, seed=79, opacity=0),
        brush_layer("chevronUpR", line(287, 22, 300, 35, -1), "cinnabar",
                    ref="feibai-brush", size=6, seed=83, opacity=0),
        P("panel", blob(6, 60, 308, 184, 0.008, 0.9),
          fill=grad(90, (0, "cardSurface"), (1, "paper")),
          stroke=dash_stroke("inkDan", 1.3, 24, 6),
          shadow={"dx": 0, "dy": 5, "blur": 12, "opacity": 0.3,
                  "token": "shadow"}),
        P("panelWash", ridge(168, 66, 138, 44,
                             [(0.12, 0.45), (0.4, 0.9), (0.66, 0.55),
                              (0.9, 0.8)]),
          fill=tok("washLight"), opacity=0.45),
        P("panelFeibai", blob(12, 66, 296, 172, 0.03, 4.1),
          stroke=dash_stroke("inkQing", 1.1, 6, 8)),
    ]
    content = ["panel", "panelWash", "panelFeibai"]
    for i, name in enumerate(options):
        y = 68 + i * 44
        rid, tid, mid = f"optRow{i}", f"optText{i}", f"optMark{i}"
        layers.append(P(rid, rr(14, y, 292, 40, 8),
                        fill=tok("washLight") if i == 0 else tok("paper"),
                        opacity=0.85 if i == 0 else 0.35))
        layers.append(T(tid, [30, y + 9, 180, 22], "label", text=name,
                        fill=tok("inkJiao" if i == 0 else "inkZhong")))
        layers.append(P(mid, droplet(288, y + 21, 6),
                        fill=tok("cinnabar"), opacity=1 if i == 0 else 0))
        content += [rid, tid, mid]
        if i < 3:
            did = f"optDivider{i}"
            layers.append(P(did, line(30, y + 42, 290, y + 42, 1),
                            stroke=dash_stroke("divider", 1.1, 9, 5)))
            content.append(did)
    anim = {"id": "expand", "trigger": "stateChange", "durationMs": 260,
            "motion": "inkEase", "layoutMode": "finalSize",
            "loop": {"count": 1}, "reducedMotion": "final",
            "progressBinding": {"property": "expandProgress", "min": 0,
                                "max": 1},
            "keyframes": [
                {"at": 0, "layers": {lid: {"opacity": 0}
                                     for lid in content}},
                {"at": 1, "layers": {lid: {"rest": True}
                                     for lid in content}}]}
    behaviors = [
        {"primitive": "select", "property": "expanded",
         "event": "selectionChanged", "params": {"mode": "toggle"}},
        {"primitive": "overlay", "property": "expanded",
         "event": "overlayChanged",
         "params": {"kind": "popup", "anchor": "bg", "modal": False,
                    "dismissOnOutside": True, "dismissOnBack": True,
                    "focusTrap": False, "content": content,
                    "closeOnEvents": [f"option{i}" for i in range(4)]}},
    ]
    for i, name in enumerate(options):
        behaviors.append(
            {"id": f"opt{i}", "primitive": "select", "property": "value",
             "event": "valueChanged",
             "params": {"mode": "single", "group": "inkDropdownOptions",
                        "value": name}})
    behaviors += [
        {"primitive": "focus",
         "params": {"order": ["bg"] + [f"optRow{i}" for i in range(4)],
                    "wrap": True}},
        {"primitive": "gesture", "params": {"kinds": ["tap"]}},
        {"primitive": "tap"},
    ]
    hit = [{"follow": "bg", "event": "clicked"}] + [
        {"rect": [14, 66 + i * 44, 292, 44], "event": f"option{i}"}
        for i in range(4)]
    return comp(
        "ink-dropdown", "水墨下拉框", [320, 248], layers,
        [{"id": "label", "type": "text", "default": "题材"},
         {"id": "value", "type": "text", "default": "山水"},
         {"id": "expanded", "type": "boolean", "default": False},
         {"id": "expandProgress", "type": "number", "default": 0}],
        [{"id": "clicked"}, {"id": "selectionChanged"},
         {"id": "overlayChanged"}, {"id": "valueChanged"},
         {"id": "focusChanged"}] +
        [{"id": f"option{i}"} for i in range(4)],
        behaviors, hit,
        {"role": "list", "labelFrom": "label", "valueFrom": "value",
         "focusable": True, "stableId": "ink-dropdown"},
        std_overrides(
            "bg", "valueText",
            extra={
                "hover": {"wash": {"opacity": 0.7}},
                "pressed": {"bg": {"fill": tok("paperDeep")}},
                "selected": {"optRow0": {"opacity": 1}},
                "expanded": {
                    "bg": {"stroke": {"token": "inkNong", "width": 1.8}},
                    "chevronDownL": {"opacity": 0},
                    "chevronDownR": {"opacity": 0},
                    "chevronUpL": {"opacity": 1},
                    "chevronUpR": {"opacity": 1}},
                "disabled": {"panel": {"opacity": 0.45},
                             "chevronDownL": {"opacity": 0.45},
                             "chevronDownR": {"opacity": 0.45}}}),
        animations=[anim],
        state_machine={"initial": "collapsed", "transitions": [
            {"from": "collapsed", "to": "expanded", "trigger": "toggle",
             "animation": "expand"},
            {"from": "expanded", "to": "collapsed", "trigger": "toggle",
             "animation": "expand"}]})


BUILDERS = [title_bar, search_box, ink_button, ink_card, ink_switch,
            ink_slider, ink_progress, ink_radio, ink_dialog, ink_list,
            ink_bottom_bar, seal_badge, ink_dropdown]


def main():
    comps = [b() for b in BUILDERS]
    lib = library([c["id"] for c in comps])
    os.makedirs(os.path.join(ROOT, "components"), exist_ok=True)
    with open(os.path.join(ROOT, "library.json"), "w", encoding="utf-8") as f:
        f.write(drawlib.canonicalize(lib) + "\n")
    for c in comps:
        path = os.path.join(ROOT, "components", c["id"] + ".json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(drawlib.canonicalize(c) + "\n")
    print(f"ink-lib: {len(comps)} components -> {ROOT}")


if __name__ == "__main__":
    main()
