#!/usr/bin/env python3
"""国风 UI 库中立模型生成器（drawlib/1.3）。

真相是生成的 library.json + components/*.json；本脚本只是可复现的
作者工具（改母题/令牌后重跑，再经 tools/drawlib.py canonicalize）。
风格依据效果图：宣纸底、墨字、朱砂标、黛青辅、描金饰、山水意；
母题云纹（螺旋祥云带）、竹节、梅花、窗棂角、印章、卷轴轴杆、玉佩。
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
STATES = ["normal", "hover", "focused", "pressed", "selected",
          "expanded", "disabled"]


def tok(name):
    return {"token": name}


def grad(a, b, angle=90):
    return {"gradient": {"type": "linear", "angle": angle, "stops": [
        {"at": 0, "token": a}, {"at": 1, "token": b}]}}


def rr(lid, rect, radius, fill=None, stroke=None, opacity=1, shadow=None):
    layer = {"id": lid, "kind": "path", "opacity": opacity,
             "shape": {"type": "roundRect", "rect": rect, "radius": radius}}
    if fill:
        layer["fill"] = fill
    if stroke:
        layer["stroke"] = stroke
    if shadow:
        layer["shadow"] = shadow
    return layer


def ell(lid, rect, fill=None, stroke=None, opacity=1):
    layer = {"id": lid, "kind": "path", "opacity": opacity,
             "shape": {"type": "ellipse", "rect": rect}}
    if fill:
        layer["fill"] = fill
    if stroke:
        layer["stroke"] = stroke
    return layer


def poly(lid, anchors, fill=None, stroke=None, opacity=1, closed=True):
    layer = {"id": lid, "kind": "path", "opacity": opacity,
             "shape": {"type": "path",
                       "anchors": [[round(x, 2), round(y, 2)]
                                   for x, y in anchors],
                       "closed": closed}}
    if fill:
        layer["fill"] = fill
    if stroke:
        layer["stroke"] = stroke
    return layer


def text(lid, rect, style, bind=None, fixed=None, align="center",
         fill=None, font_size=None):
    layer = {"id": lid, "kind": "text", "opacity": 1, "rect": rect,
             "style": style, "align": align, "overflow": "ellipsis",
             "maxLines": 1}
    if bind:
        layer["bind"] = bind
        layer["slot"] = bind
    else:
        layer["text"] = fixed
    if fill:
        layer["fill"] = fill
    if font_size:
        layer["fontSize"] = font_size
    return layer


def icon(lid, name, rect, fill):
    return {"id": lid, "kind": "icon", "icon": name, "rect": rect,
            "opacity": 1, "fill": fill}


def ribbon(points, width):
    """折线 -> 等宽带多边形（云纹/枝条/流苏等线条母题）。"""
    left, right = [], []
    for i, (x, y) in enumerate(points):
        x0, y0 = points[max(0, i - 1)]
        x1, y1 = points[min(len(points) - 1, i + 1)]
        dx, dy = x1 - x0, y1 - y0
        norm = math.hypot(dx, dy) or 1
        nx, ny = -dy / norm * width / 2, dx / norm * width / 2
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return left + right[::-1]


def cloud(lid, cx, cy, scale, fill, opacity=1):
    """祥云：螺旋云头 + 向右舒展的云尾，一条带状路径。"""
    pts = []
    for i in range(25):  # 内旋两圈
        t = i / 24
        ang = t * math.pi * 3.4 + 0.4
        r = scale * (0.16 + 0.5 * t)
        pts.append((cx + r * math.cos(ang), cy + r * 0.72 * math.sin(ang)))
    x_end, y_end = pts[-1]
    for i in range(1, 13):  # 云尾弧线
        t = i / 12
        pts.append((x_end + scale * 1.7 * t,
                    y_end + scale * 0.34 * math.sin(t * math.pi * 0.9)
                    - scale * 0.1 * t))
    return poly(lid, ribbon(pts, max(1.6, scale * 0.16)), fill=fill,
                opacity=opacity)


def mountain(lid, x, y, w, h, fill, opacity, seed=0):
    peaks = [(0, 0.78), (0.14, 0.42), (0.26, 0.62), (0.4, 0.18),
             (0.52, 0.5), (0.64, 0.3), (0.78, 0.58), (0.9, 0.4), (1, 0.72)]
    pts = [(x + px * w, y + py * h) for px, py in peaks]
    pts += [(x + w, y + h), (x, y + h)]
    return poly(lid, pts, fill=fill, opacity=opacity)


def pine(prefix, x, y, s):
    layers = [poly(prefix + "Trunk",
                   ribbon([(x, y), (x + 2 * s, y - 16 * s),
                           (x + 6 * s, y - 30 * s)], 2.4 * s),
                   fill=tok("ink"), opacity=0.75)]
    for i, (dx, dy, w) in enumerate([(-13, -34, 30), (-6, -44, 24),
                                      (4, -52, 17)]):
        layers.append(ell(f"{prefix}Leaf{i}",
                          [x + dx * s, y + dy * s, w * s, 9 * s],
                          fill=tok("mountainDeep"), opacity=0.8))
    return layers


def plum(prefix, cx, cy, r, fill, stroke=None, opacity=1):
    layers = []
    for i in range(5):
        ang = -math.pi / 2 + i * math.pi * 2 / 5
        px, py = cx + r * 0.62 * math.cos(ang), cy + r * 0.62 * math.sin(ang)
        layers.append(ell(f"{prefix}Petal{i}",
                          [px - r * 0.52, py - r * 0.52, r * 1.04, r * 1.04],
                          fill=fill, stroke=stroke, opacity=opacity))
    layers.append(ell(prefix + "Heart",
                      [cx - r * 0.16, cy - r * 0.16, r * 0.32, r * 0.32],
                      fill=tok("gold")))
    return layers


def lattice_corner(prefix, x, y, s, flip_x=1, flip_y=1):
    """窗棂角：双 L 框 + 回纹小方格。"""
    def P(dx, dy):
        return (x + flip_x * dx * s, y + flip_y * dy * s)
    layers = [
        poly(prefix + "Outer",
             [P(34, 0), P(0, 0), P(0, 34), P(5, 34), P(5, 5), P(34, 5)],
             fill=tok("goldDeep")),
        poly(prefix + "Inner",
             [P(28, 9), P(9, 9), P(9, 28), P(12, 28), P(12, 12), P(28, 12)],
             fill=tok("gold")),
    ]
    for i, (dx, dy) in enumerate([(16, 16), (16, 23), (23, 16)]):
        layers.append(rr(f"{prefix}Cell{i}",
                         [min(P(dx, dy)[0], P(dx + 5, dy + 5)[0]),
                          min(P(dx, dy)[1], P(dx + 5, dy + 5)[1]),
                          5 * s, 5 * s], 1, fill=tok("gold"), opacity=0.85))
    return layers


def seal(prefix, x, y, w=22, h=30):
    return [
        rr(prefix + "Bg", [x, y, w, h], 4, fill=tok("primary")),
        text(prefix + "Top", [x, y + 1, w, h / 2], "seal-text", fixed="国"),
        text(prefix + "Bottom", [x, y + h / 2 - 1, w, h / 2],
             "seal-text", fixed="风"),
    ]


def bamboo(prefix, x, y, w, h, segments, fill, node_fill=None):
    layers, seg_w = [], w / segments
    for i in range(segments):
        layers.append(rr(f"{prefix}Seg{i}",
                         [x + i * seg_w + 1, y, seg_w - 2, h], h / 2,
                         fill=fill))
        layers.append(rr(f"{prefix}Node{i}",
                         [x + i * seg_w + 1, y - 1.5, 3.5, h + 3], 1.5,
                         fill=node_fill or tok("goldDeep"), opacity=0.9))
    return layers


def base_overrides(bg="bg", pressed_fill="quietDeep"):
    return {
        "hover": {bg: {"stroke": {"token": "gold", "width": 1.5}}},
        "focused": {bg: {"stroke": {"token": "focusRing", "width": 2.5}}},
        "pressed": {bg: {"fill": tok(pressed_fill)}},
        "selected": {bg: {"stroke": {"token": "primary", "width": 1.5}}},
        "expanded": {bg: {"stroke": {"token": "teal", "width": 1.5}}},
        "disabled": {bg: {"opacity": 0.5}},
    }


def comp(cid, name, size, props, events, layers, semantics,
         behaviors=None, overrides=None, hit=None, variants=None,
         variant_overrides=None, animations=None):
    return {
        "schema": "drawlib/1.3", "id": cid, "name": name,
        "designSize": size, "properties": props,
        "events": [{"id": e} for e in events], "states": STATES,
        "layers": layers, "stateOverrides": overrides or base_overrides(),
        "variantAxes": variants or [],
        "variantOverrides": variant_overrides or {},
        "hitAreas": hit or [{"follow": "bg", "event": "clicked"}],
        "animations": animations or [],
        "behaviors": behaviors or [{"primitive": "tap"},
                                   {"primitive": "focus", "params": {
                                       "order": ["bg"], "wrap": True}}],
        "escapeHatches": [], "semantics": semantics,
    }


def prop(pid, ptype, default):
    return {"id": pid, "type": ptype, "default": default}


def sem(role, label_from, value_from=None, focusable=True, cid=""):
    s = {"role": role, "labelFrom": label_from, "focusable": focusable,
         "stableId": cid}
    if value_from:
        s["valueFrom"] = value_from
    return s


COMPONENTS = []

# 01 标题栏 -------------------------------------------------------------
layers = [
    rr("bg", [0, 2, 360, 72], 14, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1},
       shadow={"dx": 0, "dy": 2, "blur": 6, "token": "shadow",
               "opacity": 0.18}),
    cloud("cloudLeft", 34, 58, 15, tok("cloud")),
    cloud("cloudRight", 292, 60, 12, tok("cloud"), opacity=0.8),
    icon("backIcon", "chevron-left", [14, 26, 24, 24], tok("ink")),
    text("titleText", [90, 16, 180, 44], "display", bind="title"),
    *seal("seal", 272, 24, 20, 28),
    icon("bellIcon", "bell", [316, 25, 26, 26], tok("ink")),
    ell("bellDot", [337, 23, 8, 8], fill=tok("primary")),
]
COMPONENTS.append(comp(
    "guofeng-topbar", "国风标题栏", [360, 76],
    [prop("title", "text", "山水人间")], ["clicked", "focusChanged"],
    layers, sem("container", "title", focusable=False,
                cid="guofeng-topbar")))

# 02 搜索框 -------------------------------------------------------------
layers = [
    rr("bg", [0, 4, 360, 48], 24, fill=tok("inputSurface"),
       stroke={"token": "gold", "width": 1.2}),
    ell("searchRing", [16, 19, 17, 17], fill=tok("inputSurface"),
        stroke={"token": "goldDeep", "width": 2}),
    poly("searchHandle", ribbon([(30, 33), (38, 41)], 3),
         fill=tok("goldDeep")),
    text("inputText", [46, 15, 226, 26], "input-text", bind="text",
         align="left"),
    rr("searchPill", [286, 12, 62, 32], 16, fill=grad("gold", "goldDeep")),
    text("searchLabel", [286, 17, 62, 22], "button-text", fixed="搜索"),
]
ov = base_overrides()
ov["focused"]["bg"] = {"stroke": {"token": "primary", "width": 2}}
ov["selected"]["bg"] = {"stroke": {"token": "goldDeep", "width": 1.8}}
COMPONENTS.append(comp(
    "guofeng-search", "国风搜索框", [360, 56],
    [prop("label", "text", "搜索"), prop("text", "text", "")],
    ["clicked", "textChanged", "submitted", "focusChanged"], layers,
    sem("textbox", "label", "text", cid="guofeng-search"),
    behaviors=[
        {"primitive": "textEdit", "property": "text",
         "event": "textChanged",
         "params": {"action": "search", "inputType": "search",
                    "placeholder": "搜索山水 · 名胜 · 诗词",
                    "submitEvent": "submitted", "textLayer": "inputText"}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov))

# 03 云纹按钮 -----------------------------------------------------------
layers = [
    rr("bg", [2, 6, 316, 52], 26, fill=grad("primaryHover", "primaryDeep", 0),
       stroke={"token": "gold", "width": 1.2},
       shadow={"dx": 0, "dy": 3, "blur": 7, "token": "shadow",
               "opacity": 0.25}),
    cloud("cloudLeft", 26, 40, 13, tok("cloud"), opacity=0.55),
    cloud("cloudRight", 252, 24, 11, tok("cloud"), opacity=0.45),
    text("label", [40, 19, 240, 28], "button-text", bind="text"),
]
ov = {
    "hover": {"bg": {"fill": grad("primaryHover", "primary", 0)}},
    "focused": {"bg": {"stroke": {"token": "focusRing", "width": 2.5}}},
    "pressed": {"bg": {"fill": grad("primary", "primaryPressed", 0)}},
    "selected": {"bg": {"stroke": {"token": "gold", "width": 2.2}}},
    "expanded": {"bg": {"stroke": {"token": "teal", "width": 2}}},
    "disabled": {"bg": {"fill": tok("primaryDisabled")},
                 "label": {"opacity": 0.65},
                 "cloudLeft": {"opacity": 0.25},
                 "cloudRight": {"opacity": 0.2}},
}
COMPONENTS.append(comp(
    "guofeng-button", "云纹按钮", [320, 64],
    [prop("text", "text", "开始探索 →")], ["clicked", "focusChanged"],
    layers, sem("button", "text", cid="guofeng-button"),
    behaviors=[{"primitive": "tap"},
               {"primitive": "focus",
                "params": {"order": ["bg"], "wrap": True}},
               {"primitive": "gesture", "params": {"kinds": ["tap"]}}],
    overrides=ov,
    variants=[{"id": "tone", "values": ["primary", "teal", "quiet"],
               "default": "primary"}],
    variant_overrides={"tone": {
        "teal": {"bg": {"fill": grad("teal", "tealDeep", 0)}},
        "quiet": {"bg": {"fill": tok("quietLight"),
                         "stroke": {"token": "gold", "width": 1.5}},
                  "label": {"fill": tok("ink")},
                  "cloudLeft": {"fill": tok("gold")},
                  "cloudRight": {"fill": tok("gold")}}}} ,
    animations=[{"id": "appear", "trigger": "appear", "durationMs": 360,
                 "motion": "easeOut", "layoutMode": "finalSize",
                 "reducedMotion": "final",
                 "keyframes": [
                     {"at": 0, "layers": {"bg": {"seed": [160, 32],
                                                 "born": "seed"},
                                          "label": {"opacity": 0}}},
                     {"at": 1, "layers": {"bg": {"rest": True},
                                          "label": {"opacity": 1}}}]}]))

# 04 卷轴卡片 -----------------------------------------------------------
layers = [
    rr("bg", [14, 8, 332, 134], 8, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1},
       shadow={"dx": 0, "dy": 3, "blur": 8, "token": "shadow",
               "opacity": 0.16}),
    mountain("mountFar", 24, 26, 150, 104, tok("mountain"), 0.5),
    mountain("mountNear", 24, 58, 150, 72, tok("mountainDeep"), 0.55),
    *pine("pine", 52, 126, 0.9),
    cloud("cardCloud", 96, 44, 10, tok("cloud"), opacity=0.85),
    rr("rodLeft", [8, 4, 9, 142], 4, fill=grad("gold", "goldDeep")),
    rr("rodRight", [343, 4, 9, 142], 4, fill=grad("gold", "goldDeep")),
    ell("rodLeftTop", [6, 0, 13, 10], fill=tok("goldDeep")),
    ell("rodLeftBottom", [6, 140, 13, 10], fill=tok("goldDeep")),
    ell("rodRightTop", [341, 0, 13, 10], fill=tok("goldDeep")),
    ell("rodRightBottom", [341, 140, 13, 10], fill=tok("goldDeep")),
    rr("verticalTag", [184, 26, 30, 92], 4, fill=tok("quietLight"),
       stroke={"token": "gold", "width": 1}),
    text("tagText1", [184, 32, 30, 26], "card-title", fixed="山"),
    text("tagText2", [184, 58, 30, 26], "card-title", fixed="水"),
    text("tagText3", [184, 84, 30, 26], "card-title", fixed="卷"),
    text("titleText", [226, 30, 112, 30], "card-title", bind="title",
         align="left"),
    text("bodyText", [226, 64, 112, 22], "card-body", bind="body",
         align="left"),
    {"id": "tag", "kind": "instance", "component": "guofeng-badge",
     "rect": [226, 96, 84, 34], "opacity": 1,
     "properties": {"text": "山水", "selected": False},
     "variants": {"tone": "plain"}},
]
COMPONENTS.append(comp(
    "guofeng-scroll-card", "卷轴卡片", [360, 150],
    [prop("title", "text", "江南烟雨图"),
     prop("body", "text", "宋代山水 · 高清原作")],
    ["clicked", "focusChanged"], layers,
    sem("container", "title", focusable=False, cid="guofeng-scroll-card"),
    animations=[{"id": "appear", "trigger": "appear", "durationMs": 420,
                 "motion": "easeOut", "layoutMode": "finalSize",
                 "reducedMotion": "final",
                 "keyframes": [
                     {"at": 0, "layers": {"titleText": {"opacity": 0},
                                          "bodyText": {"opacity": 0}}},
                     {"at": 1, "layers": {"titleText": {"opacity": 1},
                                          "bodyText": {"opacity": 1}}}]}]))

# 05 祥云开关 -----------------------------------------------------------
layers = [
    rr("bg", [0, 2, 320, 52], 14, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1}),
    cloud("rowCloud", 22, 34, 10, tok("cloud")),
    text("label", [64, 16, 150, 24], "row-title", bind="text",
         align="left"),
    rr("track", [240, 12, 64, 32], 16, fill=tok("switchOff"),
       stroke={"token": "gold", "width": 1}),
    poly("thumbPath", [[256, 28], [288, 28]], fill=tok("switchOff"), closed=False),
    ell("thumb", [244, 16, 24, 24], fill=tok("thumb"),
        stroke={"token": "gold", "width": 1.2}),
]
layers[-2]["visible"] = False
layers[-1]["positionBinding"] = {"property": "onAmount", "min": 0,
                                 "max": 1, "pathLayer": "thumbPath"}
ov = base_overrides()
ov["selected"]["track"] = {"fill": tok("switchOn")}
ov["expanded"]["track"] = {"fill": tok("switchOn")}
ov["disabled"]["track"] = {"opacity": 0.5}
COMPONENTS.append(comp(
    "guofeng-switch", "祥云开关", [320, 56],
    [prop("text", "text", "开启"), prop("selected", "boolean", True),
     prop("onAmount", "number", 1)],
    ["clicked", "selectionChanged", "focusChanged"], layers,
    sem("switch", "text", "selected", cid="guofeng-switch"),
    behaviors=[
        {"primitive": "select", "property": "selected",
         "event": "selectionChanged", "params": {"mode": "toggle"}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov))

# 06 玉佩滑杆 -----------------------------------------------------------
layers = [
    rr("bg", [0, 2, 360, 80], 14, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1}),
    text("label", [16, 8, 160, 22], "row-title", bind="text",
         align="left"),
    text("valueLabel", [288, 8, 56, 22], "row-title", bind="valueText"),
    rr("track", [28, 38, 304, 7], 3.5, fill=tok("sliderTrack")),
    rr("fillBar", [28, 37, 304, 9], 4.5, fill=grad("primaryHover",
                                                   "primary", 0)),
    poly("thumbPath", [[28, 41.5], [332, 41.5]], fill=tok("sliderTrack"), closed=False),
]
layers[-1]["visible"] = False
pendant = [
    poly("tasselFan", [(28, 6), (39, 74), (17, 74)], fill=tok("gold"),
         opacity=0.75),
    poly("tasselCore", [(28, 6), (33, 74), (23, 74)], fill=tok("primary"),
         opacity=0.85),
    ell("pendantRing", [14, 26, 28, 28], fill=tok("jade"),
        stroke={"token": "jadeDeep", "width": 3}),
    ell("pendantHole", [22, 34, 12, 12], fill=tok("cardSurface"),
        stroke={"token": "gold", "width": 1.2}),
]
for layer in pendant:
    layer["positionBinding"] = {"property": "value", "min": 0, "max": 100,
                                "pathLayer": "thumbPath"}
layers += pendant
ov = base_overrides()
ov["disabled"]["fillBar"] = {"fill": tok("primaryDisabled")}
ov["disabled"]["pendantRing"] = {"opacity": 0.55}
COMPONENTS.append(comp(
    "guofeng-slider", "玉佩滑杆", [360, 84],
    [prop("text", "text", "当前值"), prop("value", "number", 68),
     prop("valueText", "text", "68")],
    ["clicked", "valueChanged", "focusChanged"], layers,
    sem("slider", "text", "value", cid="guofeng-slider"),
    behaviors=[
        {"primitive": "valueDrag", "property": "value",
         "event": "valueChanged",
         "params": {"axis": "path", "min": 0, "max": 100, "step": 1,
                    "pathLayer": "thumbPath", "trackLayer": "track"}},
        {"primitive": "gesture", "params": {"kinds": ["tap", "drag"]}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov,
    animations=[{"id": "fill", "trigger": "stateChange", "durationMs": 200,
                 "motion": "linear", "layoutMode": "finalSize",
                 "reducedMotion": "final",
                 "progressBinding": {"property": "value", "min": 0,
                                     "max": 100},
                 "keyframes": [
                     {"at": 0, "layers": {"fillBar": {"seed": [28, 41.5],
                                                      "born": "seed"}}},
                     {"at": 1, "layers": {"fillBar": {"rest": True}}}]}]))

# 07 竹节进度 -----------------------------------------------------------
SEG = 8
layers = [
    rr("bg", [0, 2, 360, 60], 14, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1}),
    text("label", [16, 8, 200, 22], "row-title", bind="text",
         align="left"),
    text("valueLabel", [288, 8, 56, 22], "row-title", bind="valueText"),
]
layers += bamboo("trackBamboo", 20, 38, 320, 14, SEG, tok("bambooLight"),
                 tok("cardOutline"))
layers += bamboo("fillBamboo", 20, 38, 320, 14, SEG,
                 grad("bamboo", "jadeDeep", 0), tok("goldDeep"))
layers += plum("endPlum", 348, 45, 8, tok("plum"), opacity=0.9)
keyframes = []
for k in range(SEG + 1):
    keyframes.append({"at": k / SEG, "layers": {
        f"fillBambooSeg{i}": {"opacity": 1 if i < k else 0}
        for i in range(SEG)}})
ov = base_overrides()
ov["disabled"]["label"] = {"opacity": 0.55}
COMPONENTS.append(comp(
    "guofeng-progress", "竹节进度", [360, 64],
    [prop("text", "text", "竹林修行进度"), prop("value", "number", 68),
     prop("valueText", "text", "68%")],
    ["clicked", "focusChanged"], layers,
    sem("slider", "text", "value", cid="guofeng-progress"),
    overrides=ov,
    variants=[{"id": "tone", "values": ["bamboo", "cinnabar", "gold"],
               "default": "bamboo"}],
    variant_overrides={"tone": {
        "cinnabar": {f"fillBambooSeg{i}": {
            "fill": grad("primaryHover", "primaryDeep", 0)}
            for i in range(SEG)},
        "gold": {f"fillBambooSeg{i}": {"fill": grad("gold", "goldDeep", 0)}
                 for i in range(SEG)}}},
    animations=[{"id": "fill", "trigger": "stateChange", "durationMs": 300,
                 "motion": "linear", "layoutMode": "finalSize",
                 "reducedMotion": "final",
                 "progressBinding": {"property": "value", "min": 0,
                                     "max": 100},
                 "keyframes": keyframes}]))

# 08 梅花单选 -----------------------------------------------------------
layers = [
    rr("bg", [0, 2, 320, 60], 12, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1}),
    *plum("plum", 36, 32, 17, tok("cardSurface"),
          stroke={"token": "gold", "width": 1.4}),
    text("label", [68, 10, 180, 24], "row-title", bind="text",
         align="left"),
    text("subtitleText", [68, 36, 180, 18], "row-body", bind="subtitle",
         align="left"),
]
ov = base_overrides()
ov["selected"]["bg"] = {"fill": tok("rowSelected"),
                        "stroke": {"token": "gold", "width": 1.5}}
for i in range(5):
    ov["selected"][f"plumPetal{i}"] = {"fill": tok("primary")}
    ov["disabled"][f"plumPetal{i}"] = {"opacity": 0.45}
ov["selected"]["label"] = {"fill": tok("primary")}
COMPONENTS.append(comp(
    "guofeng-radio", "梅花单选", [320, 64],
    [prop("text", "text", "西湖"), prop("subtitle", "text", "已选中"),
     prop("value", "text", "西湖")],
    ["clicked", "selectionChanged", "focusChanged"], layers,
    sem("radio", "text", "value", cid="guofeng-radio"),
    behaviors=[
        {"primitive": "select", "property": "value",
         "event": "selectionChanged",
         "params": {"mode": "single", "group": "destinations",
                    "value": "西湖"}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov))

# 09 窗棂对话框 ---------------------------------------------------------
content_ids = ["panel", "panelInner", "cornerTL", "cornerTR", "cornerBL",
               "cornerBR", "dialogSeal", "dialogTitle", "bodyText",
               "cancelBtn", "cancelLabel", "confirmBtn", "confirmLabel",
               "dialogCloud"]
layers = [
    rr("bg", [0, 2, 360, 44], 12, fill=tok("quietLight"),
       stroke={"token": "gold", "width": 1}),
    text("headerText", [16, 12, 240, 24], "row-title", fixed="确认出行",
         align="left"),
    icon("headerChevron", "chevron-right", [320, 12, 24, 24], tok("goldDeep")),
    rr("panel", [8, 54, 344, 198], 10, fill=tok("panelSurface"),
       stroke={"token": "goldDeep", "width": 2},
       shadow={"dx": 0, "dy": 4, "blur": 10, "token": "shadow",
               "opacity": 0.22}),
    rr("panelInner", [18, 64, 324, 178], 6, fill=tok("panelSurface"),
       stroke={"token": "gold", "width": 1}),
]
# 窗棂四角（每角一组图层，content 清单只列组首层不全——逐层列入）
corner_layers = []
corner_layers += lattice_corner("cornerTL", 18, 64, 1, 1, 1)
corner_layers += lattice_corner("cornerTR", 342, 64, 1, -1, 1)
corner_layers += lattice_corner("cornerBL", 18, 242, 1, 1, -1)
corner_layers += lattice_corner("cornerBR", 342, 242, 1, -1, -1)
layers += corner_layers
content_ids = ["panel", "panelInner"] + [l["id"] for l in corner_layers]
layers += [
    *seal("dialogSeal", 169, 74, 22, 30),
    text("dialogTitle", [60, 110, 240, 34], "dialog-title", bind="title"),
    text("bodyText", [50, 150, 260, 24], "card-body", bind="body"),
    cloud("dialogCloud", 52, 228, 10, tok("cloud"), opacity=0.8),
    rr("cancelBtn", [62, 192, 104, 40], 20, fill=tok("quietLight"),
       stroke={"token": "gold", "width": 1.2}),
    text("cancelLabel", [62, 201, 104, 22], "row-title",
         bind="cancelText"),
    rr("confirmBtn", [194, 192, 104, 40], 20,
       fill=grad("primaryHover", "primaryDeep", 0)),
    text("confirmLabel", [194, 201, 104, 22], "button-text",
         bind="confirmText"),
]
content_ids += ["dialogSealBg", "dialogSealTop", "dialogSealBottom",
                "dialogTitle", "bodyText", "dialogCloud", "cancelBtn",
                "cancelLabel", "confirmBtn", "confirmLabel"]
ov = base_overrides()
ov["pressed"]["confirmBtn"] = {"fill": tok("primaryPressed")}
ov["disabled"]["panel"] = {"opacity": 0.55}
COMPONENTS.append(comp(
    "guofeng-dialog", "窗棂对话框", [360, 260],
    [prop("title", "text", "确认出行？"),
     prop("body", "text", "是否继续预订江南山水之旅？"),
     prop("cancelText", "text", "再想想"),
     prop("confirmText", "text", "确认出行"),
     prop("expanded", "boolean", True),
     prop("expandProgress", "number", 1)],
    ["clicked", "selectionChanged", "overlayChanged", "confirmed",
     "cancelled", "focusChanged"], layers,
    sem("button", "title", "expanded", cid="guofeng-dialog"),
    behaviors=[
        {"primitive": "select", "property": "expanded",
         "event": "selectionChanged", "params": {"mode": "toggle"}},
        {"primitive": "overlay", "property": "expanded",
         "event": "overlayChanged",
         "params": {"kind": "dialog", "anchor": "bg", "modal": True,
                    "dismissOnOutside": False, "dismissOnBack": True,
                    "focusTrap": True, "content": content_ids}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov,
    hit=[{"rect": [62, 192, 104, 44], "event": "cancelled"},
         {"rect": [194, 192, 104, 44], "event": "confirmed"},
         {"follow": "bg", "event": "clicked"}],
    animations=[{"id": "expand", "trigger": "stateChange",
                 "durationMs": 240, "motion": "easeOut",
                 "layoutMode": "finalSize", "reducedMotion": "final",
                 "progressBinding": {"property": "expandProgress",
                                     "min": 0, "max": 1},
                 "keyframes": [
                     {"at": 0, "layers": {"panel": {"opacity": 0},
                                          "dialogTitle": {"opacity": 0},
                                          "bodyText": {"opacity": 0},
                                          "confirmBtn": {"opacity": 0}}},
                     {"at": 1, "layers": {"panel": {"opacity": 1},
                                          "dialogTitle": {"opacity": 1},
                                          "bodyText": {"opacity": 1},
                                          "confirmBtn": {"opacity": 1}}}]}]))

# 10 列表行 -------------------------------------------------------------
layers = [
    rr("bg", [0, 2, 360, 60], 12, fill=tok("rowSurface"),
       stroke={"token": "cardOutline", "width": 1}),
    ell("avatar", [14, 12, 40, 40], fill=tok("quietLight"),
        stroke={"token": "gold", "width": 1.2}),
    mountain("avatarMount", 18, 22, 32, 26, tok("mountainDeep"), 0.75),
    text("titleText", [66, 10, 200, 24], "row-title", bind="text",
         align="left"),
    text("subtitleText", [66, 36, 200, 18], "row-body", bind="subtitle",
         align="left"),
    rr("newBadge", [282, 20, 38, 24], 12, fill=tok("primary")),
    text("newLabel", [282, 23, 38, 18], "badge-text", fixed="新",
         fill=tok("onPrimary")),
    icon("chevron", "chevron-right", [326, 20, 24, 24], tok("chevron")),
]
ov = base_overrides()
ov["selected"]["bg"] = {"fill": tok("rowSelected"),
                        "stroke": {"token": "gold", "width": 1.5}}
ov["disabled"]["newBadge"] = {"opacity": 0.5}
COMPONENTS.append(comp(
    "guofeng-list-row", "国风列表行", [360, 64],
    [prop("text", "text", "李清照 · 如梦令"),
     prop("subtitle", "text", "常记溪亭日暮…"),
     prop("value", "text", "row"), prop("selected", "boolean", False)],
    ["clicked", "selectionChanged", "longPressed", "swiped",
     "focusChanged"], layers,
    sem("listItem", "text", "value", cid="guofeng-list-row"),
    behaviors=[
        {"primitive": "select", "property": "selected",
         "event": "selectionChanged",
         "params": {"mode": "single", "group": "guofengRows",
                    "value": "row"}},
        {"primitive": "gesture",
         "params": {"kinds": ["tap", "longPress", "swipe"],
                    "longPressMs": 450, "swipeThreshold": 48}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov))

# 11 山水底栏 -----------------------------------------------------------
tabs = [("home", "首页"), ("compass", "发现"), ("brush", "创作"),
        ("message", "消息"), ("person", "我的")]
layers = [
    rr("bg", [0, 18, 360, 62], 16, fill=tok("cardSurface"),
       stroke={"token": "cardOutline", "width": 1},
       shadow={"dx": 0, "dy": -2, "blur": 8, "token": "shadow",
               "opacity": 0.14}),
    mountain("tabMount", 0, 0, 360, 34, tok("mountain"), 0.35),
    cloud("tabCloud", 268, 16, 9, tok("cloud"), opacity=0.8),
]
for i, (icon_name, label) in enumerate(tabs):
    cx = 36 + i * 72
    if i == 2:
        layers.append(ell("createCircle", [cx - 27, 6, 54, 54],
                          fill=grad("primaryHover", "primaryDeep"),
                          stroke={"token": "gold", "width": 2}))
        layers.append(icon("tabIcon2", icon_name, [cx - 14, 20, 28, 28],
                           tok("onPrimary")))
    else:
        fill = tok("primary") if i == 0 else tok("mutedText")
        layers.append(icon(f"tabIcon{i}", icon_name, [cx - 12, 28, 24, 24],
                           fill))
    layers.append(text(f"tabLabel{i}", [cx - 30, 56, 60, 18], "tab-label",
                       fixed=label,
                       fill=tok("primary") if i == 0 else tok("mutedText")))
layers.append(rr("selectedBar", [22, 76, 28, 3], 1.5, fill=tok("primary")))
layers.append(ell("messageDot", [272, 26, 16, 16], fill=tok("primary")))
layers.append(text("messageCount", [272, 27, 16, 14], "badge-text",
                   fixed="3", fill=tok("onPrimary"), font_size=10))
ov = base_overrides()
ov["pressed"]["createCircle"] = {"fill": tok("primaryPressed")}
ov["selected"]["tabIcon0"] = {"fill": tok("primary")}
ov["disabled"]["bg"] = {"opacity": 0.55}
COMPONENTS.append(comp(
    "guofeng-tabbar", "山水底栏", [360, 84],
    [prop("value", "text", "首页"), prop("selected", "boolean", True)],
    ["clicked", "selectionChanged", "focusChanged"], layers,
    sem("tab", "value", "value", cid="guofeng-tabbar"),
    behaviors=[
        {"primitive": "select", "property": "value",
         "event": "selectionChanged",
         "params": {"mode": "single", "group": "guofengTabs",
                    "value": "首页"}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov))

# 12 徽标 ---------------------------------------------------------------
layers = [
    rr("bg", [6, 6, 108, 36], 18, fill=tok("badgeSurface"),
       stroke={"token": "gold", "width": 1.2}),
    *plum("badgePlum", 26, 24, 9, tok("primary")),
    text("label", [38, 13, 70, 22], "badge-text", bind="text"),
]
ov = base_overrides()
ov["selected"]["bg"] = {"fill": tok("primary"),
                        "stroke": {"token": "gold", "width": 1.5}}
ov["selected"]["label"] = {"fill": tok("onPrimary")}
ov["pressed"]["bg"] = {"fill": tok("quietDeep")}
COMPONENTS.append(comp(
    "guofeng-badge", "国风徽标", [120, 48],
    [prop("text", "text", "热门"), prop("selected", "boolean", False)],
    ["clicked", "selectionChanged", "focusChanged"], layers,
    sem("button", "text", "selected", cid="guofeng-badge"),
    behaviors=[
        {"primitive": "tap"},
        {"primitive": "select", "property": "selected",
         "event": "selectionChanged", "params": {"mode": "toggle"}},
        {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}}],
    overrides=ov,
    hit=[{"rect": [0, 0, 120, 48], "event": "clicked"}],
    variants=[{"id": "tone", "values": ["plain", "accent"],
               "default": "accent"}],
    variant_overrides={"tone": {"accent": {
        "bg": {"fill": grad("primaryHover", "primaryDeep", 0)},
        "label": {"fill": tok("onPrimary")}}}}))

# 13 下拉列表框 ---------------------------------------------------------
# 收起：标签 + 选中值 + 云纹箭头；展开：窗棂浮层四选项（固定选项集，
# 点选经 option* 点击区事件回写值、closeOnEvents 收起，外点/返回收起）。
OPTIONS = [("optionXihu", "西湖", "烟雨"), ("optionWuzhen", "乌镇", "水乡"),
           ("optionSuzhou", "苏州园林", "园林"),
           ("optionHuangshan", "黄山云海", "云海")]
layers = [
    rr("bg", [0, 2, 360, 52], 14, fill=tok("inputSurface"),
       stroke={"token": "gold", "width": 1.2},
       shadow={"dx": 0, "dy": 2, "blur": 6, "token": "shadow",
               "opacity": 0.16}),
    cloud("headerCloud", 26, 38, 10, tok("cloud")),
    text("labelText", [58, 8, 120, 18], "row-body", bind="label",
         align="left"),
    text("valueText", [58, 26, 200, 24], "row-title", bind="value",
         align="left"),
    cloud("arrowCloud", 286, 24, 8, tok("gold"), opacity=0.85),
    ell("arrowRing", [314, 12, 34, 34], fill=tok("quietLight"),
        stroke={"token": "gold", "width": 1.2}),
    icon("arrowIcon", "chevron-down", [320, 18, 22, 22], tok("primary")),
    rr("panel", [8, 62, 344, 192], 12, fill=tok("panelSurface"),
       stroke={"token": "goldDeep", "width": 1.6},
       shadow={"dx": 0, "dy": 4, "blur": 10, "token": "shadow",
               "opacity": 0.2}),
    rr("panelInner", [16, 70, 328, 176], 8, fill=tok("panelSurface"),
       stroke={"token": "gold", "width": 1}),
]
corner_layers = []
corner_layers += lattice_corner("cornerTL", 16, 70, 0.62, 1, 1)
corner_layers += lattice_corner("cornerTR", 344, 70, 0.62, -1, 1)
corner_layers += lattice_corner("cornerBL", 16, 246, 0.62, 1, -1)
corner_layers += lattice_corner("cornerBR", 344, 246, 0.62, -1, -1)
layers += corner_layers
content_ids = ["panel", "panelInner"] + [l["id"] for l in corner_layers]
for i, (_event, name, desc) in enumerate(OPTIONS):
    y = 74 + i * 44
    chosen = i == 0
    layers.append(rr(f"optionRow{i}", [24, y, 312, 40], 10,
                     fill=tok("rowSelected") if chosen
                     else tok("panelSurface"),
                     stroke={"token": "gold", "width": 1} if chosen
                     else None))
    layers += plum(f"optionPlum{i}", 48, y + 20, 9,
                   tok("primary") if chosen else tok("plum"),
                   opacity=1 if chosen else 0.75)
    layers.append(text(f"optionText{i}", [68, y + 9, 180, 22],
                       "row-title", fixed=name, align="left",
                       fill=tok("primary") if chosen else None))
    layers.append(text(f"optionDesc{i}", [256, y + 11, 64, 20],
                       "row-body", fixed=desc, align="right"))
    content_ids += [f"optionRow{i}"] + \
        [f"optionPlum{i}Petal{j}" for j in range(5)] + \
        [f"optionPlum{i}Heart", f"optionText{i}", f"optionDesc{i}"]
ov = base_overrides()
ov["expanded"]["bg"] = {"stroke": {"token": "primary", "width": 2}}
ov["expanded"]["arrowRing"] = {"fill": tok("primary"),
                               "stroke": {"token": "gold", "width": 1.5}}
ov["expanded"]["arrowIcon"] = {"fill": tok("onPrimary")}
ov["selected"]["bg"] = {"stroke": {"token": "goldDeep", "width": 1.8}}
ov["pressed"]["bg"] = {"fill": tok("quietDeep")}
ov["disabled"]["panel"] = {"opacity": 0.55}
ov["disabled"]["labelText"] = {"opacity": 0.55}
ov["disabled"]["valueText"] = {"opacity": 0.55}
ov["disabled"]["arrowIcon"] = {"opacity": 0.5}
COMPONENTS.append(comp(
    "guofeng-dropdown", "国风下拉列表框", [360, 258],
    [prop("label", "text", "目的地"), prop("value", "text", "西湖"),
     prop("expanded", "boolean", False),
     prop("expandProgress", "number", 0)],
    ["clicked", "selectionChanged", "overlayChanged", "focusChanged"]
    + [e for e, _n, _d in OPTIONS], layers,
    sem("list", "label", "value", cid="guofeng-dropdown"),
    behaviors=[
        {"primitive": "select", "property": "expanded",
         "event": "selectionChanged", "params": {"mode": "toggle"}},
        {"id": "optionSelect", "primitive": "select", "property": "value",
         "event": "selectionChanged",
         "params": {"mode": "single", "group": "guofengDropdownOptions"}},
        {"primitive": "overlay", "property": "expanded",
         "event": "overlayChanged",
         "params": {"kind": "popup", "anchor": "bg", "modal": False,
                    "dismissOnOutside": True, "dismissOnBack": True,
                    "focusTrap": False, "content": content_ids,
                    "closeOnEvents": [e for e, _n, _d in OPTIONS]}},
        {"primitive": "focus",
         "params": {"order": ["bg"] + [f"optionRow{i}" for i in range(4)],
                    "wrap": True}},
        {"primitive": "tap"}],
    overrides=ov,
    hit=[{"rect": [16, 72 + i * 44, 328, 44], "event": e}
         for i, (e, _n, _d) in enumerate(OPTIONS)]
    + [{"follow": "bg", "event": "clicked"}],
    animations=[{"id": "expand", "trigger": "stateChange",
                 "durationMs": 220, "motion": "easeOut",
                 "layoutMode": "finalSize", "reducedMotion": "final",
                 "progressBinding": {"property": "expandProgress",
                                     "min": 0, "max": 1},
                 "keyframes": [
                     {"at": 0, "layers": {"panel": {"opacity": 0},
                                          "optionText0": {"opacity": 0},
                                          "optionText1": {"opacity": 0},
                                          "optionText2": {"opacity": 0},
                                          "optionText3": {"opacity": 0}}},
                     {"at": 1, "layers": {"panel": {"opacity": 1},
                                          "optionText0": {"opacity": 1},
                                          "optionText1": {"opacity": 1},
                                          "optionText2": {"opacity": 1},
                                          "optionText3": {"opacity": 1}}}]}]))

# 库头 ------------------------------------------------------------------
LIGHT = {
    "surface": "#F7F2E7FF", "cardSurface": "#FFFAF0FF",
    "panelSurface": "#FFFAF0FF", "rowSurface": "#FFFAF0FF",
    "inputSurface": "#FFFDF6FF", "ink": "#2B2B2BFF",
    "onSurface": "#2B2B2BFF", "mutedText": "#7A6F5FFF",
    "placeholder": "#A79B86FF", "primary": "#C73E2EFF",
    "primaryHover": "#D6543FFF", "primaryDeep": "#A93224FF",
    "primaryPressed": "#9E2B1FFF", "primaryDisabled": "#D8CDB8FF",
    "onPrimary": "#FFF8ECFF", "teal": "#2F4F4FFF",
    "tealDeep": "#223D3DFF", "gold": "#C9A86AFF",
    "goldDeep": "#A8894EFF", "outline": "#C9A86AFF",
    "cardOutline": "#E2D5BCFF", "focusRing": "#C73E2EFF",
    "selected": "#C73E2EFF", "selectedSurface": "#F6E3D3FF",
    "rowSelected": "#F3E7D3FF", "badgeSurface": "#F3E7D3FF",
    "quietLight": "#F1E8D5FF", "quietDeep": "#E7DCC4FF",
    "cloud": "#E9DCC0FF", "mountain": "#8FA8A0FF",
    "mountainDeep": "#4A6B62FF", "jade": "#BFD8CCFF",
    "jadeDeep": "#4E7A6AFF", "bamboo": "#6E9B7EFF",
    "bambooLight": "#DCE8D8FF", "plum": "#E8A0A8FF",
    "switchOn": "#C73E2EFF", "switchOff": "#D8CDB8FF",
    "thumb": "#FFFAF0FF", "sliderFill": "#C73E2EFF",
    "sliderTrack": "#E5D9C2FF", "caret": "#C73E2EFF",
    "selection": "#EFD9B8FF", "error": "#C73E2EFF",
    "shadow": "#8A7350FF", "scrim": "#2B2B2BFF", "chevron": "#A8894EFF",
}
DARK = {
    "surface": "#1E2422FF", "cardSurface": "#2A322EFF",
    "panelSurface": "#2A322EFF", "rowSurface": "#2A322EFF",
    "inputSurface": "#232B28FF", "ink": "#F1E8D5FF",
    "onSurface": "#F1E8D5FF", "mutedText": "#B8AB90FF",
    "placeholder": "#8A7F68FF", "primary": "#D6543FFF",
    "primaryHover": "#E06A52FF", "primaryDeep": "#B03A2AFF",
    "primaryPressed": "#9E2B1FFF", "primaryDisabled": "#4A554CFF",
    "onPrimary": "#FFF8ECFF", "teal": "#7FA8A0FF",
    "tealDeep": "#4A6B62FF", "gold": "#D6BC85FF",
    "goldDeep": "#B89B5EFF", "outline": "#D6BC85FF",
    "cardOutline": "#4A554CFF", "focusRing": "#E06A52FF",
    "selected": "#E06A52FF", "selectedSurface": "#4A3226FF",
    "rowSelected": "#3D3428FF", "badgeSurface": "#3D3428FF",
    "quietLight": "#333D38FF", "quietDeep": "#3D4A44FF",
    "cloud": "#46554CFF", "mountain": "#5A7A70FF",
    "mountainDeep": "#7FA8A0FF", "jade": "#3D5A50FF",
    "jadeDeep": "#8FB8A8FF", "bamboo": "#7FA98CFF",
    "bambooLight": "#33443AFF", "plum": "#C97F8AFF",
    "switchOn": "#D6543FFF", "switchOff": "#4A554CFF",
    "thumb": "#F1E8D5FF", "sliderFill": "#D6543FFF",
    "sliderTrack": "#4A554CFF", "caret": "#E06A52FF",
    "selection": "#5A4A2EFF", "error": "#E06A52FF",
    "shadow": "#000000FF", "scrim": "#000000FF", "chevron": "#B89B5EFF",
}
assert set(LIGHT) == set(DARK)

def icon_def(layers, view_box=(24, 24)):
    return {"viewBox": list(view_box), "layers": layers}


def ipath(lid, anchors, fill="selected"):
    return {"id": lid, "kind": "path", "fill": tok(fill),
            "shape": {"type": "path", "anchors": anchors, "closed": True}}


def iell(lid, rect, fill="selected"):
    return {"id": lid, "kind": "path", "fill": tok(fill),
            "shape": {"type": "ellipse", "rect": rect}}


ICONS = {
    "chevron-left": icon_def([ipath("p", [[15, 3], [6, 12], [15, 21],
                                          [18, 18], [11, 12], [18, 6]])]),
    "chevron-right": icon_def([ipath("p", [[9, 3], [18, 12], [9, 21],
                                           [6, 18], [13, 12], [6, 6]])]),
    "chevron-down": icon_def([ipath("p", [[3, 9], [12, 18], [21, 9],
                                          [18, 6], [12, 12], [6, 6]])]),
    "bell": icon_def([
        ipath("body", [[12, 2], [15, 5], [16, 10], [18, 16], [6, 16],
                       [8, 10], [9, 5]]),
        iell("clapper", [9.5, 17, 5, 5])]),
    "home": icon_def([
        ipath("roof", [[12, 2], [22, 11], [19, 11], [19, 21], [14.5, 21],
                       [14.5, 15], [9.5, 15], [9.5, 21], [5, 21],
                       [5, 11], [2, 11]])]),
    "compass": icon_def([
        ipath("needle", [[12, 2], [15, 12], [12, 22], [9, 12]]),
        ipath("needleCross", [[2, 12], [12, 9], [22, 12], [12, 15]]),
        iell("hub", [10, 10, 4, 4], fill="cardSurface")]),
    "brush": icon_def([
        ipath("tip", [[17, 3], [21, 7], [10, 18], [4, 20], [6, 14]]),
        ipath("band", [[8, 13], [11, 16], [9.5, 17.5], [6.5, 14.5]],
              fill="gold")]),
    "message": icon_def([
        ipath("bubble", [[4, 4], [20, 4], [20, 16], [12, 16], [7, 20],
                         [7, 16], [4, 16]])]),
    "person": icon_def([
        iell("head", [8, 3, 8, 8]),
        ipath("shoulders", [[4, 21], [5, 15], [9, 12.5], [15, 12.5],
                            [19, 15], [20, 21]])]),
}

IDS = [c["id"] for c in COMPONENTS]
LIBRARY = {
    "schema": "drawlib/1.3", "id": "guofeng-lib", "name": "国风UI库",
    "version": "1.0.0", "author": "drawlib contributors",
    "tokens": {"light": LIGHT, "dark": DARK},
    "textStyles": {
        "display": {"fontSize": 28, "fontWeight": 700, "lineHeight": 1.3,
                    "colorToken": "ink", "letterSpacing": 2},
        "dialog-title": {"fontSize": 24, "fontWeight": 700,
                         "lineHeight": 1.3, "colorToken": "ink",
                         "letterSpacing": 1},
        "card-title": {"fontSize": 19, "fontWeight": 700, "lineHeight": 1.3,
                       "colorToken": "ink", "letterSpacing": 0.5},
        "button-text": {"fontSize": 17, "fontWeight": 600,
                        "lineHeight": 1.25, "colorToken": "onPrimary",
                        "letterSpacing": 1},
        "row-title": {"fontSize": 15, "fontWeight": 600, "lineHeight": 1.3,
                      "colorToken": "onSurface", "letterSpacing": 0},
        "row-body": {"fontSize": 12, "fontWeight": 400, "lineHeight": 1.3,
                     "colorToken": "mutedText", "letterSpacing": 0},
        "card-body": {"fontSize": 13, "fontWeight": 400, "lineHeight": 1.45,
                      "colorToken": "mutedText", "letterSpacing": 0},
        "input-text": {"fontSize": 15, "fontWeight": 400, "lineHeight": 1.35,
                       "colorToken": "onSurface", "letterSpacing": 0},
        "badge-text": {"fontSize": 13, "fontWeight": 600, "lineHeight": 1.25,
                       "colorToken": "ink", "letterSpacing": 0.5},
        "tab-label": {"fontSize": 12, "fontWeight": 500, "lineHeight": 1.25,
                      "colorToken": "mutedText", "letterSpacing": 0},
        "seal-text": {"fontSize": 12, "fontWeight": 700, "lineHeight": 1.2,
                      "colorToken": "onPrimary", "letterSpacing": 0},
    },
    "motions": {
        "easeOut": {"type": "bezier", "points": [0, 0, 0.58, 1]},
        "linear": {"type": "bezier", "points": [0, 0, 1, 1]},
        "gentleSpring": {"type": "spring", "stiffness": 170,
                         "damping": 0.82},
    },
    "icons": ICONS,
    "capabilities": {
        "required": ["pathFill", "pathStroke", "textDraw", "hitShape",
                     "animationKeyframe", "semantics", "gradientFill",
                     "shadow", "nestedInstance", "variantAxis", "iconDraw",
                     "focusOrder", "selection", "valueDrag", "pathScrub",
                     "gesture", "overlay", "progressBinding", "textEdit",
                     "clipboard", "rootInsets", "keyboardAvoidance",
                     "imeComposition"],
        "optional": ["imageDraw", "semanticBridge", "reducedMotionSignal"],
    },
    "components": IDS, "examples": IDS, "focusOrder": IDS,
    "dependencies": [],
    "root": {"id": "root", "name": "国风根容器",
             "insets": {"top": 0, "bottom": 0, "left": 0, "right": 0},
             "keyboardAvoidance": "resize", "darkMode": "follow"},
    "budgets": {"maxLayers": 160, "maxVertices": 16384,
                "maxShadowArea": 240000},
    "preview": {"themes": True, "states": True, "scrub": True,
                "sizes": True, "longText": True},
    "palette": ["#F7F2E7FF", "#2B2B2BFF", "#C73E2EFF", "#2F4F4FFF",
                "#C9A86AFF"],
}


def main():
    os.makedirs(os.path.join(ROOT, "components"), exist_ok=True)
    with open(os.path.join(ROOT, "library.json"), "w", encoding="utf-8") as f:
        json.dump(LIBRARY, f, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    for c in COMPONENTS:
        path = os.path.join(ROOT, "components", c["id"] + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, sort_keys=True)
            f.write("\n")
    print(f"guofeng-lib: {len(COMPONENTS)} components, "
          f"{sum(len(c['layers']) for c in COMPONENTS)} layers")


if __name__ == "__main__":
    main()
