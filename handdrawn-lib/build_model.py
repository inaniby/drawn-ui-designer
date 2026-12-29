#!/usr/bin/env python3
"""手绘风 UI 库中立模型生成器（drawlib/1.3）。

风格来源：imagine_media 手绘效果图（素描纸底、铅笔歪扭线、马克笔涂色、
涂鸦星/心/箭头、五色板 暖黄#FFD66B 珊瑚#FF7A6B 薄荷#8FE3C0
天蓝#8ECDF0 铅笔灰#5A5A5A）。
实现口径（模型内真几何，非渲染器特效）：
- 歪扭线：稀疏控制点（边距 ~62 单位、圆角三点+逐角半径/中心差异）
  沿周长低频正弦位移（长波弯曲，非逐点独立抖动的锯齿），再
  Catmull-Rom 闭合样条采样成锚点；圆角放大 1.3 倍更软；
- 双线描边：主轮廓 + 内缩 2 单位并错位 (0.9,0.7) 的粗采样半透明
  第二轮廓（不同种子相位，与主线时合时分如铅笔重描）；
- 马克笔涂色：半透明令牌填充（alpha C9，透纸）+ 近水平马克笔
  笔触带（宽 ~9.5、两端收尖、逐带透明度 0.13–0.30、带端随机
  溢出轮廓 0–4.5 单位）多层叠色；
- 纸纹/涂鸦阴影：大面积纸面盒内 7 道淡铅笔短纹，带阴影盒底边
  一道铅笔涂鸦线，投影 blur 5 柔边；
- 涂鸦：星/心/箭头/对勾/波浪线均为闭合路径或细带多边形
  （开放路径求值会闭合重采样，故线条一律细带化）。
重跑本脚本即重生成 library.json + components/*.json（规范化 JSON）。
"""
import hashlib
import json
import math
import os
import random

ROOT = os.path.dirname(os.path.abspath(__file__))
STATES = ["normal", "hover", "focused", "pressed", "selected",
          "expanded", "disabled"]


def rng(seed):
    return random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16))


def r2(v):
    return round(float(v), 2)


def pts_out(pts):
    return [[r2(x), r2(y)] for x, y in pts]


def _cr_closed(ctrl, step):
    """闭合 Catmull-Rom 样条采样：控制点平滑曲线化为锚点。"""
    n = len(ctrl)
    out = []
    for i in range(n):
        p0, p1 = ctrl[i - 1], ctrl[i]
        p2, p3 = ctrl[(i + 1) % n], ctrl[(i + 2) % n]
        k = max(1, round(math.dist(p1, p2) / step))
        for j in range(k):
            t = j / k
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * (2 * p1[d] + (-p0[d] + p2[d]) * t
                       + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t2
                       + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t3)
                for d in (0, 1)))
    return out


def wobble_rect(x, y, w, h, radius, seed, amp=1.9, step=None):
    """手绘圆角矩形：稀疏控制点 + 低频长波位移 + 样条采样。

    位移是沿周长的两档正弦（波长 ~260/110 单位），长边呈缓慢
    弯曲/下垂而非锯齿；逐角半径与中心各异，圆角放大更软。
    """
    g = rng(seed)
    r = max(0.0, min(radius * 1.3, w / 2, h / 2))
    amp = min(amp, max(0.5, min(w, h) * 0.20))
    amp *= max(0.45, min(1.0, min(w, h) / 52))  # 小件抖动按尺寸收
    jit = min(1.4, 0.25 + min(w, h) * 0.012)
    pill = r >= min(w, h) * 0.45
    r_lo, r_hi = (0.92, 1.05) if pill else (0.82, 1.18)
    corners = []  # (cx, cy, r, 起始角) 顺序 TR/BR/BL/TL
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        corners.append((cx + g.uniform(-jit, jit),
                        cy + g.uniform(-jit, jit),
                        max(1.5, r * g.uniform(r_lo, r_hi)), a0))
    raw = []  # (x, y, nx, ny) 控制点

    def pt(c, deg):
        a = math.radians(deg)
        return (c[0] + c[2] * math.cos(a), c[1] + c[2] * math.sin(a))

    def edge(p0, p1, nx, ny):
        n = max(1, round(math.dist(p0, p1) / 62))
        for i in range(n):
            t = i / n
            raw.append((p0[0] + (p1[0] - p0[0]) * t,
                        p0[1] + (p1[1] - p0[1]) * t, nx, ny))

    def corner(c):
        for i in range(3):
            a = math.radians(c[3] + 30 * i)
            raw.append((c[0] + c[2] * math.cos(a),
                        c[1] + c[2] * math.sin(a),
                        math.cos(a), math.sin(a)))

    tr, br, bl, tl = corners
    edge(pt(tl, -90), pt(tr, -90), 0, -1)
    corner(tr)
    edge(pt(tr, 0), pt(br, 0), 1, 0)
    corner(br)
    edge(pt(br, 90), pt(bl, 90), 0, 1)
    corner(bl)
    edge(pt(bl, 180), pt(tl, 180), -1, 0)
    corner(tl)
    # 沿周长低频位移（法向为主、切向为辅，相位由种子派生）
    perim = sum(math.dist(raw[i][:2], raw[(i + 1) % len(raw)][:2])
                for i in range(len(raw))) or 1
    k1 = max(2, round(perim / 260))
    k2 = 2 * k1 + 1
    ph = [g.uniform(0, 2 * math.pi) for _ in range(3)]
    ctrl, s_acc = [], 0.0
    for i, (px, py, nx, ny) in enumerate(raw):
        if i:
            s_acc += math.dist(raw[i - 1][:2], (px, py))
        u = 2 * math.pi * s_acc / perim
        dn = amp * (0.66 * math.sin(k1 * u + ph[0])
                    + 0.34 * math.sin(k2 * u + ph[1]))
        dt = amp * 0.35 * math.sin(k1 * u + ph[2])
        ctrl.append((px + nx * dn - ny * dt, py + ny * dn + nx * dt))
    if step is None:
        step = max(4.0, min(7.0, perim / 60))
    return _cr_closed(ctrl, step)


def wobble_ellipse(x, y, w, h, seed, amp=1.7, n=None):
    """手绘椭圆：低频谐波半径调制（2/3 次）+ 样条采样，去多边形感。"""
    g = rng(seed)
    cx, cy, rx, ry = x + w / 2, y + h / 2, w / 2, h / 2
    amp = min(amp, min(rx, ry) * 0.16 + 0.2)
    ph1, ph2 = g.uniform(0, 6.28), g.uniform(0, 6.28)
    perim = math.pi * (rx + ry)
    m = n or max(8, min(14, round(perim / 16)))
    ctrl = []
    for i in range(m):
        a = 2 * math.pi * i / m
        d = amp * (0.6 * math.sin(2 * a + ph1)
                   + 0.4 * math.sin(3 * a + ph2))
        ctrl.append((cx + (rx + d) * math.cos(a),
                     cy + (ry + d * 0.8) * math.sin(a)))
    return _cr_closed(ctrl, min(5.0, perim / 24))


def ribbon(points, width, taper=False):
    """折线细带化为闭合多边形（线条/笔触/对勾用）；
    taper 时两端收尖、中段加宽，模拟落笔/抬笔的粗细变化。"""
    left, right = [], []
    for i, (x, y) in enumerate(points):
        if i == 0:
            dx, dy = points[1][0] - x, points[1][1] - y
        elif i == len(points) - 1:
            dx, dy = x - points[i - 1][0], y - points[i - 1][1]
        else:
            dx, dy = points[i + 1][0] - points[i - 1][0], \
                points[i + 1][1] - points[i - 1][1]
        d = math.hypot(dx, dy) or 1
        f = 1.0
        if taper and len(points) > 2:
            f = 0.35 + 0.75 * math.sin(
                math.pi * i / (len(points) - 1)) ** 0.8
        nx, ny = -dy / d * width * f / 2, dx / d * width * f / 2
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    return left + right[::-1]


def hatch(x, y, w, h, seed, step=14, width=9.5):
    """马克笔笔触带：近水平宽带逐行叠色，带端溢出轮廓、逐带
    透明度不一（返回 [(折线, opacity)]，调用方 taper 细带化）。"""
    g = rng(seed)
    segs = []
    if w <= 8 or h <= 4:
        return segs
    slope = g.uniform(-0.045, 0.045)
    cx = x + w / 2
    yy = y + min(step * 0.55, h / 2)
    while yy < y + h - 1:
        pts = []
        for px in (x + 3 - g.uniform(0, 4.5), x + w * 0.36,
                   x + w * 0.68, x + w - 3 + g.uniform(0, 4.5)):
            pts.append((px, yy + slope * (px - cx)
                        + g.uniform(-1.0, 1.0)))
        dense = []
        ext = [pts[0]] + pts + [pts[-1]]
        for i in range(len(pts) - 1):
            p0, p1, p2, p3 = ext[i:i + 4]
            for j in range(4):
                t = j / 4; t2, t3 = t * t, t * t * t
                dense.append(tuple(
                    0.5 * (2 * p1[d] + (-p0[d] + p2[d]) * t
                           + (2 * p0[d] - 5 * p1[d] + 4 * p2[d] - p3[d]) * t2
                           + (-p0[d] + 3 * p1[d] - 3 * p2[d] + p3[d]) * t3)
                    for d in (0, 1)))
        dense.append(pts[-1])
        segs.append((dense, round(g.uniform(0.13, 0.30), 3)))
        yy += step * g.uniform(0.85, 1.15)
    return segs


def star(cx, cy, r_out, r_in=None):
    r_in = r_in or r_out * 0.52
    return [(cx + (r_out if i % 2 == 0 else r_in) *
             math.cos(-math.pi / 2 + i * math.pi / 5),
             cy + (r_out if i % 2 == 0 else r_in) *
             math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]


def heart(cx, cy, s):
    pts = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        hx = 16 * math.sin(t) ** 3
        hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) \
            - math.cos(4 * t)
        pts.append((cx + hx * s / 16, cy - hy * s / 16))
    return pts


def wave(x, y, w, amp=2.2, n=25):
    return [(x + w * i / (n - 1), y + amp * math.sin(i * 1.7))
            for i in range(n)]


# ---- 图层构造 ----
def path(lid, pts, fill=None, stroke=None, width=2.0, opacity=1.0,
         shadow=False, visible=True, dash=None, blend=None):
    layer = {"id": lid, "kind": "path", "opacity": opacity,
             "shape": {"type": "path", "anchors": pts_out(pts),
                       "closed": True}}
    if fill:
        layer["fill"] = {"token": fill}
    if stroke:
        layer["stroke"] = {"token": stroke, "width": width,
                           "cap": "round", "join": "round"}
        if dash:
            layer["stroke"]["dash"] = dash
    if shadow:
        layer["shadow"] = {"dx": 3, "dy": 4, "blur": 5,
                           "token": "shadow", "opacity": 0.13}
    if not visible:
        layer["visible"] = False
    if blend:
        layer["blend"] = blend
    return layer


def sketch(lid, rect, radius, fill, seed, stroke="pencil", width=2.05,
           double=True, hatch_token=None, opacity=1.0, shadow=False,
           dash=None):
    """手绘盒：透纸填充+马克笔笔触+主描边+错位双线（+纸纹/涂鸦影）。
    返回图层列表（bg id=lid）。"""
    x, y, w, h = rect
    layers = [path(lid, wobble_rect(x, y, w, h, radius, seed), fill=fill,
                   stroke=stroke, width=width, opacity=opacity,
                   shadow=shadow, dash=dash)]
    if hatch_token:
        bw = min(10.0, max(6.0, h * 0.24))
        for i, (seg, op) in enumerate(hatch(x, y, w, h, seed + "-hatch",
                                            step=14, width=bw)):
            layers.append(path(f"{lid}Hatch{i}", ribbon(seg, bw,
                                                        taper=True),
                               fill=hatch_token, opacity=op))
    if double and w > 30 and h > 24:
        layers.append(path(lid + "Inner",
                           wobble_rect(x + 2.9, y + 2.7, w - 4, h - 4,
                                       max(2, radius - 2), seed + "-in",
                                       amp=1.7, step=6),
                           stroke="pencilSoft", width=1.05, opacity=0.38))
    if shadow:
        g = rng(seed + "-scribble")
        pts = [(x + w * (0.16 + 0.68 * i / 5),
                y + h + 3.2 + 1.6 * math.sin(i * 1.9 + g.uniform(0, 3)))
               for i in range(6)]
        layers.append(path(lid + "Scribble", ribbon(pts, 1.5, taper=True),
                           fill="pencilSoft", opacity=0.20))
    if not hatch_token and w * h >= 24000:
        g = rng(seed + "-grain")
        for i in range(7):
            gx = x + g.uniform(14, max(15, w - 30))
            gy = y + g.uniform(10, max(11, h - 10))
            gl = g.uniform(9, 18)
            ga = g.uniform(-0.35, 0.35)
            layers.append(path(
                f"{lid}Grain{i}",
                ribbon([(gx, gy),
                        (gx + gl * math.cos(ga), gy + gl * math.sin(ga))],
                       1.0),
                fill="pencilSoft", opacity=round(g.uniform(0.10, 0.16), 3)))
    return layers


def blob(lid, rect, fill, seed, stroke="pencil", width=1.9, opacity=1.0):
    x, y, w, h = rect
    return path(lid, wobble_ellipse(x, y, w, h, seed), fill=fill,
                stroke=stroke, width=width, opacity=opacity)


def open_path(lid, points, fill):
    return {"id": lid, "kind": "path", "opacity": 1, "visible": False,
            "fill": {"token": fill},
            "shape": {"type": "path", "anchors": pts_out(points),
                      "closed": False}}


def line(lid, points, token="pencil", width=2.4, opacity=1.0,
         taper=False):
    return path(lid, ribbon(points, width, taper=taper), fill=token,
                opacity=opacity)


def text(lid, rect, style, bind=None, fixed=None, align="center",
         fill=None, font_size=None):
    layer = {"id": lid, "kind": "text", "rect": list(rect), "style": style,
             "align": align, "overflow": "ellipsis", "maxLines": 1,
             "opacity": 1}
    if bind:
        layer["bind"] = bind
        layer["slot"] = bind
    if fixed is not None:
        layer["text"] = fixed
    if fill:
        layer["fill"] = {"token": fill}
    if font_size:
        layer["fontSize"] = font_size
    return layer


def icon(lid, name, rect, fill):
    return {"id": lid, "kind": "icon", "icon": name, "rect": list(rect),
            "fill": {"token": fill}, "opacity": 1}


def instance(lid, comp, rect, properties=None, variants=None, state=None):
    layer = {"id": lid, "kind": "instance", "component": comp,
             "rect": list(rect), "opacity": 1}
    if properties:
        layer["properties"] = properties
    if variants:
        layer["variants"] = variants
    if state:
        layer["state"] = state
    return layer


def overrides(bg, extra=None):
    """全状态长相：按下微沉（填充加深）、聚焦天蓝描边、禁用半透明。"""
    ov = {
        "hover": {bg: {"stroke": {"token": "pencil", "width": 2.8}}},
        "focused": {bg: {"stroke": {"token": "skyDeep", "width": 3.0}}},
        "pressed": {bg: {"opacity": 0.82}},
        "selected": {bg: {"stroke": {"token": "coralDeep", "width": 2.8}}},
        "expanded": {bg: {"stroke": {"token": "mintDeep", "width": 2.8}}},
        "disabled": {bg: {"opacity": 0.45}},
    }
    for state, m in (extra or {}).items():
        ov.setdefault(state, {}).update(m)
    return ov


def comp(cid, name, size, layers, properties, events, behaviors, semantics,
         hit, state_ov, variants=None, variant_ov=None, animations=None,
         state_machine=None):
    c = {"schema": "drawlib/1.3", "id": cid, "name": name,
         "designSize": list(size), "properties": properties,
         "events": [{"id": e} for e in events], "states": STATES,
         "layers": layers, "stateOverrides": state_ov,
         "variantAxes": variants or [], "variantOverrides": variant_ov or {},
         "hitAreas": hit, "animations": animations or [],
         "behaviors": behaviors, "escapeHatches": [],
         "semantics": semantics}
    if state_machine:
        c["stateMachine"] = state_machine
    return c


def prop(pid, ptype, default, values=None):
    p = {"id": pid, "type": ptype, "default": default}
    if values:
        p["values"] = values
    return p


def tap_focus(bg):
    return [{"primitive": "tap"},
            {"primitive": "focus", "params": {"order": [bg], "wrap": True}},
            {"primitive": "gesture", "params": {"kinds": ["tap"]}}]


def appear(lid, seed_pt):
    return [{"id": "appear", "trigger": "appear", "durationMs": 320,
             "motion": "gentleSpring", "layoutMode": "finalSize",
             "reducedMotion": "final",
             "keyframes": [{"at": 0, "layers": {lid: {"seed": seed_pt,
                                                      "born": "seed"}}},
                           {"at": 1, "layers": {lid: {"rest": True}}}]}]


# ---- 13 组件 ----
def build_components():
    comps = {}

    # 01 标题栏
    layers = sketch("bg", (4, 6, 332, 52), 16, "paperCard", "title-bg",
                    hatch_token=None, shadow=True)
    layers += [blob("backBtn", (14, 14, 36, 36), "paper", "title-back"),
               line("backChevron", [(36, 24), (27, 32), (36, 41)],
                    width=2.8),
               text("title", (70, 20, 200, 26), "title", bind="text"),
               line("titleUnderline", wave(118, 50, 104), token="coral",
                    width=3.2, opacity=0.85, taper=True),
               icon("bell", "bell", (282, 20, 24, 24), "pencil"),
               blob("bellDot", (300, 16, 11, 11), "coral", "title-dot",
                    width=1.4),
               text("dots", (306, 22, 22, 20), "title", fixed="···"),
               path("starDoodle", star(258, 20, 8), fill="warm",
                    stroke="pencil", width=1.2)]
    comps["title-bar"] = comp(
        "title-bar", "手绘标题栏", (340, 64), layers,
        [prop("text", "text", "我的小旅行")],
        ["clicked", "backClicked", "actionClicked"],
        tap_focus("bg"),
        {"role": "button", "labelFrom": "text", "focusable": True,
         "stableId": "title-bar"},
        [{"rect": [8, 8, 48, 48], "event": "backClicked"},
         {"rect": [272, 8, 60, 48], "event": "actionClicked"},
         {"follow": "bg", "event": "clicked"}],
        overrides("bg"),
        variants=[{"id": "tone", "values": ["plain", "sky"],
                   "default": "plain"}],
        variant_ov={"tone": {"sky": {"bg": {"fill": {"token": "skySoft"}}}}},
        animations=appear("bg", [170, 32]))

    # 02 搜索框
    layers = sketch("bg", (4, 6, 332, 52), 24, "paperCard", "search-bg",
                    shadow=True)
    layers += [path("magGlass", wobble_ellipse(20, 20, 20, 20, "search-mag"),
                    stroke="pencil", width=2.4),
               line("magHandle", [(36, 37), (44, 46)], width=3.0),
               text("inputText", (52, 20, 196, 24), "input", bind="text",
                    align="left"),
               ] + sketch("searchBtn", (258, 14, 66, 36), 16, "coralSoft",
                          "search-btn", hatch_token="coral", double=False) + [
               text("searchLabel", (258, 21, 66, 22), "button",
                    fixed="搜索", fill="onCoral"),
               line("clearX1", [(240, 26), (250, 38)], token="pencilSoft",
                    width=2.2),
               line("clearX2", [(250, 26), (240, 38)], token="pencilSoft",
                    width=2.2),
               line("focusWave", wave(60, 60, 120), token="sky",
                    width=3.4, opacity=0.7, taper=True)]
    comps["search-box"] = comp(
        "search-box", "手绘搜索框", (340, 64), layers,
        [prop("text", "text", "")],
        ["clicked", "textChanged", "submitted", "focusChanged"],
        [{"primitive": "textEdit", "property": "text",
          "event": "textChanged",
          "params": {"inputType": "search", "action": "search",
                     "placeholder": "搜索组件、灵感、笔记…",
                     "submitEvent": "submitted", "textLayer": "inputText"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "textbox", "label": "搜索", "valueFrom": "text",
         "focusable": True, "stableId": "search-box"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {"focused": {"bg": {"stroke": {"token": "skyDeep",
                                                       "width": 3.2}}}}))

    # 03 按钮（变体 tone 对应效果图九宫格）
    layers = sketch("bg", (4, 5, 160, 46), 15, "coralSoft", "btn-bg",
                    hatch_token="coral", shadow=True)
    layers += [path("dashStroke", wobble_rect(4, 5, 160, 46, 15, "btn-bg"),
                    stroke="pencil", width=2.4, opacity=0.0,
                    dash={"on": 6, "off": 4}),
               text("label", (14, 17, 118, 24), "button", bind="text",
                    fill="onCoral"),
               path("heartDoodle", heart(146, 28, 9), fill="cloudPaper",
                    stroke="pencil", width=1.1, opacity=0.95)]
    tones = {"primary": ("coralSoft", "onCoral"), "warm": ("warmSoft", "ink"),
             "mint": ("mintSoft", "ink"), "sky": ("skySoft", "ink"),
             "outline": ("paperCard", "ink"), "ghost": ("paper", "ink"),
             "danger": ("paperCard", "coralDeep")}
    variant_ov = {"tone": {}}
    for tone, (fill, label_fill) in tones.items():
        variant_ov["tone"][tone] = {
            "bg": {"fill": {"token": fill}},
            "label": {"fill": {"token": label_fill}}}
    variant_ov["tone"]["dashed"] = {
        "bg": {"fill": {"token": "paperCard"},
               "stroke": {"token": "paperCard", "width": 2.2}},
        "dashStroke": {"opacity": 1},
        "label": {"fill": {"token": "ink"}}}
    hatch_ids = [l["id"] for l in layers if "Hatch" in l["id"]]
    for tone in ("outline", "ghost", "danger", "dashed"):
        for hid in hatch_ids:
            variant_ov["tone"][tone][hid] = {"opacity": 0}
    variant_ov["tone"]["danger"]["bg"] = {
        "fill": {"token": "paperCard"},
        "stroke": {"token": "coralDeep", "width": 2.4}}
    comps["hand-button"] = comp(
        "hand-button", "手绘按钮", (168, 56), layers,
        [prop("text", "text", "主要按钮")],
        ["clicked"], tap_focus("bg"),
        {"role": "button", "labelFrom": "text", "focusable": True,
         "stableId": "hand-button"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {"pressed": {"bg": {"opacity": 0.78},
                                     "label": {"opacity": 0.85}},
                         "disabled": {"bg": {"opacity": 0.4},
                                      "label": {"opacity": 0.5}}}),
        variants=[{"id": "tone",
                   "values": ["primary", "warm", "mint", "sky", "outline",
                              "dashed", "ghost", "danger"],
                   "default": "primary"}],
        variant_ov=variant_ov, animations=appear("bg", [84, 28]))

    # 04 卡片
    layers = sketch("bg", (4, 4, 312, 232), 18, "paperCard", "card-bg",
                    shadow=True)
    layers += sketch("cover", (16, 14, 288, 104), 14, "skySoft", "card-cover",
                     hatch_token="sky", double=False)
    layers += [blob("sun", (40, 30, 34, 34), "warm", "card-sun", width=1.6)]
    for i, a in enumerate(range(0, 360, 45)):
        x0 = 57 + 21 * math.cos(math.radians(a))
        y0 = 47 + 21 * math.sin(math.radians(a))
        layers.append(line(f"sunRay{i}",
                           [(x0, y0),
                            (57 + 27 * math.cos(math.radians(a)),
                             47 + 27 * math.sin(math.radians(a)))],
                           token="warmDeep", width=2.4))
    layers += [path("cloud", [(232, 52), (238, 38), (254, 34), (264, 26),
                              (280, 30), (288, 42), (292, 52)],
                    fill="cloudPaper", stroke="pencil", width=1.6),
               path("hillBack", [(20, 112), (70, 76), (118, 100), (160, 82),
                                 (214, 108), (300, 92), (300, 114),
                                 (20, 114)],
                    fill="mintSoft", stroke="pencil", width=1.6),
               path("hillFront", [(20, 114), (90, 92), (150, 110),
                                  (220, 94), (300, 108), (300, 116),
                                  (20, 116)],
                    fill="mint", stroke="pencil", width=1.6, opacity=0.85),
               text("title", (18, 128, 250, 28), "cardTitle", bind="title",
                    align="left"),
               text("body", (18, 158, 250, 22), "body", bind="body",
                    align="left"),
               path("heartDoodle", heart(292, 168, 11), stroke="coralDeep",
                    width=2.0),
               {**instance("tag", "hand-badge", (18, 188, 76, 36),
                           properties={"text": "热门", "count": ""},
                           variants={"tone": "coral"}),
                "overrides": {"bell": {"visible": False},
                              "countDot": {"visible": False},
                              "countLabel": {"visible": False}}},
               instance("action", "hand-button", (176, 186, 128, 40),
                        properties={"text": "查看详情 →"},
                        variants={"tone": "mint"})]
    comps["hand-card"] = comp(
        "hand-card", "手绘卡片", (320, 240), layers,
        [prop("title", "text", "周末去海边露营"),
         prop("body", "text", "3天2夜 · 海边 · 6人同行")],
        ["clicked"],
        [{"primitive": "tap"},
         {"primitive": "layout",
          "params": {"direction": "stack", "gap": 0, "padding": 0,
                     "align": "start", "justify": "start",
                     "items": ["bg", "cover", "title", "body", "tag",
                               "action"]}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}}],
        {"role": "container", "labelFrom": "title", "focusable": False,
         "stableId": "hand-card"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg"), animations=appear("bg", [160, 120]))

    # 05 开关
    layers = sketch("bg", (2, 4, 316, 48), 14, "paperCard", "switch-bg")
    layers += [text("label", (16, 17, 200, 24), "label", bind="text",
                    align="left")]
    layers += sketch("track", (248, 12, 60, 32), 16, "trackOff",
                     "switch-track", double=False)
    layers += [open_path("thumbPath", [(264, 28), (292, 28)], "trackOff"),
               line("trackCheck", [(254, 28), (259, 33), (268, 22)],
                    token="cloudPaper", width=2.6, opacity=0.0),
               blob("thumb", (252, 15, 26, 26), "cloudPaper", "switch-thumb",
                    width=2.0)]
    layers[-1]["positionBinding"] = {"property": "onAmount", "min": 0,
                                     "max": 1, "pathLayer": "thumbPath"}
    comps["hand-switch"] = comp(
        "hand-switch", "手绘开关", (320, 56), layers,
        [prop("text", "text", "开启"), prop("selected", "boolean", False),
         prop("onAmount", "number", 0)],
        ["clicked", "selectionChanged", "focusChanged"],
        [{"primitive": "select", "property": "selected",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "switch", "labelFrom": "text", "valueFrom": "selected",
         "focusable": True, "stableId": "hand-switch"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {
            "selected": {"bg": {"stroke": {"token": "pencil",
                                           "width": 2.2}},
                         "track": {"fill": {"token": "mint"}},
                         "trackCheck": {"opacity": 0.95}},
            "expanded": {"track": {"fill": {"token": "mint"}}}}),
        state_machine={"initial": "off", "transitions": [
            {"from": "off", "to": "on", "trigger": "toggle"},
            {"from": "on", "to": "off", "trigger": "toggle"}]})

    # 06 滑杆
    layers = sketch("bg", (2, 4, 316, 72), 14, "paperCard", "slider-bg")
    layers += [text("label", (16, 10, 160, 22), "label", bind="text",
                    align="left")]
    layers += sketch("bubble", (238, 6, 44, 26), 12, "coralSoft",
                     "slider-bubble", double=False)
    layers += [text("valueLabel", (238, 10, 44, 20), "badge",
                    bind="valueText", fill="onCoral"),
               path("track", wobble_rect(26, 48, 268, 9, 4, "slider-track",
                                         amp=1.1),
                    fill="trackOff", stroke="pencil", width=1.6),
               path("fillBar", wobble_rect(26, 48, 268, 9, 4, "slider-fill",
                                           amp=1.1),
                    fill="coralSoft", stroke="coralDeep", width=1.4),
               open_path("thumbPath", [(30, 52), (290, 52)], "trackOff"),
               blob("thumb", (18, 40, 24, 24), "cloudPaper", "slider-thumb",
                    width=2.2),
               text("minLabel", (18, 58, 24, 16), "small", fixed="0"),
               text("maxLabel", (278, 58, 28, 16), "small", fixed="100")]
    layers[-3]["positionBinding"] = {"property": "value", "min": 0,
                                     "max": 100, "pathLayer": "thumbPath"}
    comps["hand-slider"] = comp(
        "hand-slider", "手绘滑杆", (320, 80), layers,
        [prop("text", "text", "音量"), prop("value", "number", 70),
         prop("valueText", "text", "70")],
        ["clicked", "valueChanged", "focusChanged"],
        [{"primitive": "valueDrag", "property": "value",
          "event": "valueChanged",
          "params": {"axis": "path", "min": 0, "max": 100, "step": 1,
                     "pathLayer": "thumbPath", "trackLayer": "track"}},
         {"primitive": "gesture", "params": {"kinds": ["tap", "drag"]}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "slider", "labelFrom": "text", "valueFrom": "value",
         "focusable": True, "stableId": "hand-slider"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {"selected": {"thumb": {"fill": {"token": "warm"}}},
                         "expanded": {"thumb": {"fill": {"token": "warm"}}}}),
        animations=[{"id": "fillGrow", "trigger": "valueChange",
                     "durationMs": 200, "motion": "linear",
                     "layoutMode": "finalSize", "reducedMotion": "final",
                     "progressBinding": {"property": "value", "min": 0,
                                         "max": 100},
                     "keyframes": [
                         {"at": 0, "layers": {"fillBar": {"seed": [28, 52],
                                                          "born": "seed"}}},
                         {"at": 1, "layers": {"fillBar": {"rest": True}}}]}])

    # 07 进度条
    layers = sketch("bg", (2, 4, 316, 64), 14, "paperCard", "progress-bg")
    layers += [text("label", (16, 10, 200, 22), "label", bind="text",
                    align="left"),
               text("percent", (262, 10, 44, 22), "label", bind="valueText",
                    align="right"),
               path("starDoodle", star(300, 62, 7), fill="warm",
                    stroke="pencil", width=1.1),
               path("track", wobble_rect(16, 38, 288, 16, 8,
                                         "progress-track", amp=1.3),
                    fill="trackOff", stroke="pencil", width=1.8),
               path("fillBar", wobble_rect(16, 38, 288, 16, 8,
                                           "progress-fill", amp=1.3),
                    fill="coralSoft", stroke="coralDeep", width=1.4)]
    for i, (seg, op) in enumerate(hatch(16, 38, 288, 16,
                                        "progress-hatch",
                                        step=10, width=7)):
        layers.append(path(f"fillHatch{i}", ribbon(seg, 7, taper=True),
                           fill="coral", opacity=op + 0.12))
    comps["hand-progress"] = comp(
        "hand-progress", "手绘进度条", (320, 72), layers,
        [prop("text", "text", "下载中…"), prop("value", "number", 70),
         prop("valueText", "text", "70%")],
        ["clicked"], tap_focus("bg"),
        {"role": "slider", "labelFrom": "text", "valueFrom": "value",
         "focusable": True, "stableId": "hand-progress"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg"),
        variants=[{"id": "tone", "values": ["coral", "warm", "mint"],
                   "default": "coral"}],
        variant_ov={"tone": {
            "warm": {"fillBar": {"fill": {"token": "warmSoft"},
                                 "stroke": {"token": "warmDeep",
                                            "width": 1.4}}},
            "mint": {"fillBar": {"fill": {"token": "mintSoft"},
                                 "stroke": {"token": "mintDeep",
                                            "width": 1.4}}}}},
        animations=[{"id": "fillGrow", "trigger": "valueChange",
                     "durationMs": 240, "motion": "linear",
                     "layoutMode": "finalSize", "reducedMotion": "final",
                     "progressBinding": {"property": "value", "min": 0,
                                         "max": 100},
                     "keyframes": [
                         {"at": 0, "layers": {
                             lid: {"seed": [20, 46], "born": "seed"}
                             for lid in ["fillBar"] + [
                                 l["id"] for l in layers
                                 if l["id"].startswith("fillHatch")]}},
                         {"at": 1, "layers": {
                             lid: {"rest": True}
                             for lid in ["fillBar"] + [
                                 l["id"] for l in layers
                                 if l["id"].startswith("fillHatch")]}}]}])

    # 08 单选/复选
    layers = sketch("bg", (2, 4, 316, 142), 14, "paperCard", "choice-bg")
    layers += [blob("radioOn", (20, 22, 26, 26), "paper", "choice-r1"),
               blob("radioDot", (27, 29, 12, 12), "coral", "choice-rdot",
                    width=1.2),
               text("radioOnLabel", (56, 24, 90, 22), "label", fixed="已选中",
                    align="left"),
               blob("radioOff", (20, 62, 26, 26), "paper", "choice-r2"),
               text("radioOffLabel", (56, 64, 90, 22), "label", fixed="未选中",
                    align="left"),
               blob("radioDis", (20, 102, 26, 26), "trackOff", "choice-r3"),
               text("radioDisLabel", (56, 104, 90, 22), "label", fixed="禁用",
                    align="left", fill="muted")]
    layers += sketch("checkOn", (176, 22, 26, 26), 6, "mintSoft",
                     "choice-c1", double=False)
    layers += [line("checkMark", [(181, 35), (187, 42), (198, 27)],
                    token="mintDeep", width=3.4),
               text("checkOnLabel", (212, 24, 90, 22), "label",
                    fixed="已勾选", align="left")]
    layers += sketch("checkOff", (176, 62, 26, 26), 6, "paper",
                     "choice-c2", double=False)
    layers += [text("checkOffLabel", (212, 64, 90, 22), "label",
                    fixed="未勾选", align="left")]
    layers += sketch("checkPart", (176, 102, 26, 26), 6, "warmSoft",
                     "choice-c3", double=False)
    layers += [line("partMark", [(182, 115), (196, 115)],
                    token="warmDeep", width=3.4),
               text("checkPartLabel", (212, 104, 100, 22), "label",
                    fixed="部分选中", align="left"),
               path("heartDoodle", heart(300, 134, 8), stroke="coralDeep",
                    width=1.6)]
    comps["choice-group"] = comp(
        "choice-group", "手绘单选复选", (320, 150), layers,
        [prop("selected", "boolean", True), prop("checked", "boolean", True),
         prop("value", "text", "option-a")],
        ["clicked", "selectionChanged", "checkChanged", "focusChanged"],
        [{"id": "radioSelect", "primitive": "select",
          "property": "selected", "event": "selectionChanged",
          "params": {"mode": "single", "group": "handRadio",
                     "value": "option-a"}},
         {"id": "checkSelect", "primitive": "select",
          "property": "checked", "event": "checkChanged",
          "params": {"mode": "toggle"}},
         {"primitive": "focus",
          "params": {"order": ["radioOn", "checkOn"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "radio", "label": "单选与复选", "valueFrom": "value",
         "focusable": True, "stableId": "choice-group"},
        [{"rect": [8, 12, 140, 44], "event": "selectionChanged"},
         {"rect": [164, 12, 140, 44], "event": "checkChanged"},
         {"follow": "bg", "event": "clicked"}],
        overrides("bg", {
            "selected": {"radioDot": {"fill": {"token": "coralDeep"}},
                         "checkMark": {"opacity": 1}},
            "disabled": {"bg": {"opacity": 0.5},
                         "radioDis": {"opacity": 0.6}}}))

    # 09 对话框
    layers = sketch("header", (4, 4, 312, 44), 14, "skySoft", "dlg-header",
                    hatch_token="sky")
    layers += [text("headerTitle", (60, 14, 200, 24), "label",
                    fixed="点我打开对话框 ♡"),
               line("headerChevron", [(292, 20), (300, 28), (292, 36)],
                    width=2.6)]
    layers += sketch("panel", (24, 60, 272, 168), 16, "paperCard",
                     "dlg-panel", shadow=True)
    layers += [path("tape", [(196, 52), (262, 62), (258, 80), (192, 70)],
                    fill="warm", stroke="pencilSoft", width=1.2,
                    opacity=0.75),
               path("heartDoodle", heart(160, 96, 15), fill="coralSoft",
                    stroke="coralDeep", width=1.8),
               path("sparkL", star(118, 88, 7), fill="warm",
                    stroke="pencil", width=1.0),
               path("sparkR", star(202, 88, 7), fill="warm",
                    stroke="pencil", width=1.0),
               text("dialogTitle", (60, 116, 200, 28), "cardTitle",
                    bind="title"),
               text("bodyText", (40, 148, 240, 22), "body", bind="body"),
               line("closeX1", [(272, 72), (284, 84)], width=2.4),
               line("closeX2", [(284, 72), (272, 84)], width=2.4)]
    layers += sketch("cancelBtn", (44, 182, 104, 36), 16, "paperCard",
                     "dlg-cancel", double=False)
    layers += [text("cancelLabel", (44, 189, 104, 22), "button",
                    bind="cancelText", fill="ink")]
    layers += sketch("confirmBtn", (172, 182, 104, 36), 16, "coralSoft",
                     "dlg-confirm", hatch_token="coral", double=False)
    layers += [text("confirmLabel", (172, 189, 104, 22), "button",
                    bind="confirmText", fill="onCoral"),
               path("confirmStar", star(262, 200, 7), fill="warm",
                    stroke="pencil", width=1.0)]
    content = ["panel", "panelInner", "tape", "heartDoodle", "sparkL",
               "sparkR", "dialogTitle", "bodyText", "closeX1", "closeX2",
               "cancelBtn", "cancelLabel", "confirmBtn", "confirmLabel",
               "confirmStar"]
    content += [l["id"] for l in layers
                if any(k in l["id"] for k in ("Hatch", "Grain", "Scribble"))]
    comps["hand-dialog"] = comp(
        "hand-dialog", "手绘对话框", (320, 240), layers,
        [prop("title", "text", "保存成功！"),
         prop("body", "text", "你的手绘组件已保存到草稿箱啦～"),
         prop("cancelText", "text", "取消"),
         prop("confirmText", "text", "确定"),
         prop("expanded", "boolean", False),
         prop("expandProgress", "number", 0)],
        ["clicked", "selectionChanged", "overlayChanged", "confirmed",
         "cancelled", "focusChanged"],
        [{"primitive": "select", "property": "expanded",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "overlay", "property": "expanded",
          "event": "overlayChanged",
          "params": {"kind": "dialog", "anchor": "header", "modal": True,
                     "dismissOnOutside": True, "dismissOnBack": True,
                     "focusTrap": True, "content": content}},
         {"primitive": "focus", "params": {"order": ["header"],
                                           "wrap": True}},
         {"primitive": "tap"}],
        {"role": "button", "labelFrom": "title", "focusable": True,
         "stableId": "hand-dialog"},
        [{"rect": [36, 176, 120, 48], "event": "cancelled"},
         {"rect": [164, 176, 120, 48], "event": "confirmed"},
         {"follow": "header", "event": "clicked"}],
        overrides("header"),
        animations=[{"id": "expand", "trigger": "stateChange",
                     "durationMs": 260, "motion": "gentleSpring",
                     "layoutMode": "finalSize", "reducedMotion": "final",
                     "progressBinding": {"property": "expandProgress",
                                         "min": 0, "max": 1},
                     "keyframes": [
                         {"at": 0, "layers": {"panel": {"seed": [160, 144],
                                                        "born": "seed"}}},
                         {"at": 1, "layers": {"panel": {"rest": True}}}]}],
        state_machine={"initial": "collapsed", "transitions": [
            {"from": "collapsed", "to": "expanded", "trigger": "toggle",
             "animation": "expand"},
            {"from": "expanded", "to": "collapsed", "trigger": "toggle",
             "animation": "expand"}]})

    # 10 列表
    rows = [("coralSoft", "小熊的笔记", "刚刚更新 · 12条组件", "heart"),
            ("warmSoft", "灵感收藏", "手绘 / 涂鸦 / 贴纸", "sun"),
            ("mintSoft", "我的收藏", "共 28 个", "heart"),
            ("skySoft", "设置", "深色模式 / 字体大小", "pencil")]
    layers = sketch("bg", (2, 4, 316, 256), 16, "paperCard", "list-bg",
                    shadow=True)
    scroll_items = []
    for i, (tone, title, sub, doodle) in enumerate(rows):
        y = 12 + i * 62
        rid = f"row{i + 1}"
        layers += sketch(rid, (12, y, 296, 54), 12,
                         "paper" if i % 2 == 0 else "paperCard",
                         f"list-row{i}", double=False)
        layers += [blob(f"{rid}Avatar", (22, y + 9, 36, 36), tone,
                        f"list-av{i}", width=1.6)]
        if doodle == "heart":
            layers.append(path(f"{rid}Doodle", heart(40, y + 28, 11),
                               fill="coral", stroke="pencil", width=1.2))
        elif doodle == "sun":
            layers.append(blob(f"{rid}Doodle", (31, y + 18, 18, 18),
                               "warm", f"list-sun{i}", width=1.4))
        else:
            layers.append(line(f"{rid}Doodle",
                               [(32, y + 38), (46, y + 20), (50, y + 24),
                                (36, y + 42)], token="pencil", width=2.6))
        layers += [text(f"{rid}Title", (70, y + 8, 190, 22), "label",
                        fixed=title, align="left"),
                   text(f"{rid}Sub", (70, y + 31, 190, 18), "small",
                        fixed=sub, align="left", fill="muted")]
        if i < 3:
            layers.append(line(f"{rid}Chevron",
                               [(288, y + 20), (296, y + 28), (288, y + 36)],
                               token="pencilSoft", width=2.4))
        else:
            layers += sketch("rowSwitch", (252, y + 13, 46, 27), 13,
                             "mint", "list-switch", double=False)
            layers.append(blob("rowSwitchThumb", (272, y + 16, 21, 21),
                               "cloudPaper", "list-sw-thumb", width=1.6))
        if i < 3:
            layers.append(line(f"{rid}Divider",
                               wave(24, y + 58, 272, amp=1.2),
                               token="pencilSoft", width=1.4, opacity=0.5,
                               taper=True))
        scroll_items += [l["id"] for l in layers
                         if l["id"].startswith(rid)]
    comps["hand-list"] = comp(
        "hand-list", "手绘列表", (320, 264), layers,
        [prop("text", "text", "小熊的笔记"), prop("selected", "boolean",
                                                    False),
         prop("value", "text", "row1"), prop("scrollOffset", "number", 0)],
        ["clicked", "selectionChanged", "longPressed", "swiped",
         "focusChanged", "scrollChanged"],
        [{"primitive": "scroll", "property": "scrollOffset",
          "event": "scrollChanged",
          "params": {"axis": "vertical", "viewport": [0, 8, 320, 248],
                     "contentSize": [320, 264], "itemSize": 62,
                     "itemCount": 4, "overscan": 62, "virtual": False,
                     "items": scroll_items}},
         {"primitive": "select", "property": "value",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "handRows"}},
         {"primitive": "gesture",
          "params": {"kinds": ["tap", "longPress", "swipe"],
                     "longPressMs": 450, "swipeThreshold": 48}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "list", "labelFrom": "text", "valueFrom": "value",
         "focusable": True, "stableId": "hand-list"},
        [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {"selected": {"row1": {"fill": {"token": "warmSoft"}}}}))

    # 11 底部导航
    layers = sketch("bg", (4, 14, 352, 62), 20, "paperCard", "nav-bg",
                    shadow=True)
    layers += sketch("homeBlob", (16, 20, 56, 34), 12, "coralSoft",
                     "nav-home-blob", hatch_token="coral", double=False)
    items = [("home", "首页", 44), ("compass", "发现", 112),
             ("plus", "发布", 180), ("heart", "收藏", 248),
             ("person", "我的", 316)]
    for name, label, cx in items:
        if name == "plus":
            layers.append(blob("plusBtn", (cx - 26, 4, 52, 52), "warmSoft",
                               "nav-plus", width=2.4))
            layers += [line("plusV", [(cx, 18), (cx, 42)], width=3.4),
                       line("plusH", [(cx - 12, 30), (cx + 12, 30)],
                            width=3.4)]
        elif name == "home":
            layers.append(path("homeIcon",
                               [(cx - 13, 40), (cx, 26), (cx + 13, 40),
                                (cx + 10, 40), (cx + 10, 50), (cx - 10, 50),
                                (cx - 10, 40)],
                               fill="cloudPaper", stroke="pencil", width=1.8))
        elif name == "compass":
            layers += [blob("compassIcon", (cx - 12, 26, 24, 24), "cloudPaper",
                            "nav-compass", width=1.8),
                       line("compassNeedle", [(cx - 6, 44), (cx + 6, 32)],
                            token="coralDeep", width=2.6)]
        elif name == "heart":
            layers.append(path("heartIcon", heart(cx, 40, 13),
                               stroke="pencil", width=2.0))
        else:
            layers += [blob("personHead", (cx - 8, 25, 16, 16), "cloudPaper",
                            "nav-person", width=1.8),
                       path("personBody",
                            [(cx - 13, 54), (cx - 10, 44), (cx + 10, 44),
                             (cx + 13, 54)],
                            fill="skySoft", stroke="pencil", width=1.8)]
        layers.append(text(f"{name}Label", (cx - 28, 57, 56, 17), "small",
                           fixed=label,
                           fill="coralDeep" if name == "home" else "ink"))
    layers.append(blob("homeDot", (40, 76, 8, 8), "warm", "nav-dot",
                       width=1.2))
    comps["bottom-nav"] = comp(
        "bottom-nav", "手绘底部导航", (360, 88), layers,
        [prop("tab", "text", "home"), prop("selected", "boolean", True)],
        ["clicked", "selectionChanged", "focusChanged"],
        [{"primitive": "select", "property": "tab",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "handTabs"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "tab", "label": "底部导航", "valueFrom": "tab",
         "focusable": True, "stableId": "bottom-nav"},
        [{"rect": [10, 18, 64, 56], "event": "selectionChanged"},
         {"rect": [146, 4, 68, 70], "event": "clicked"},
         {"follow": "bg", "event": "clicked"}],
        overrides("bg", {"selected": {"homeBlob": {"opacity": 1}}}))

    # 12 徽标
    layers = sketch("bg", (4, 12, 118, 40), 14, "coralSoft", "badge-bg",
                    hatch_token="coral")
    layers += [text("label", (12, 21, 84, 22), "badge", bind="text",
                    fill="onCoral"),
               path("starDoodle", star(108, 32, 8), fill="warm",
                    stroke="pencil", width=1.1),
               icon("bell", "bell", (140, 18, 28, 28), "pencil"),
               blob("countDot", (162, 10, 26, 26), "coral", "badge-count",
                    width=1.6),
               text("countLabel", (162, 15, 26, 18), "badge", bind="count",
                    fill="onCoral")]
    tones = {"coral": ("coralSoft", "onCoral"), "warm": ("warmSoft", "ink"),
             "mint": ("mintSoft", "ink"), "sky": ("skySoft", "ink"),
             "outline": ("paperCard", "ink")}
    variant_ov = {"tone": {t: {"bg": {"fill": {"token": f}},
                               "label": {"fill": {"token": lf}}}
                           for t, (f, lf) in tones.items()}}
    for hid in [l["id"] for l in layers if "Hatch" in l["id"]]:
        variant_ov["tone"]["outline"][hid] = {"opacity": 0}
    comps["hand-badge"] = comp(
        "hand-badge", "手绘徽标", (200, 64), layers,
        [prop("text", "text", "NEW"), prop("count", "text", "3"),
         prop("selected", "boolean", False)],
        ["clicked", "selectionChanged"],
        [{"primitive": "select", "property": "selected",
          "event": "selectionChanged", "params": {"mode": "toggle"}},
         {"primitive": "focus", "params": {"order": ["bg"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "button", "labelFrom": "text", "valueFrom": "selected",
         "focusable": True, "stableId": "hand-badge"},
        [{"rect": [0, 4, 140, 56], "event": "clicked"}],
        overrides("bg", {"selected": {"bg": {"stroke": {"token": "coralDeep",
                                                        "width": 3.0}}}}),
        variants=[{"id": "tone",
                   "values": ["coral", "warm", "mint", "sky", "outline"],
                   "default": "coral"}],
        variant_ov=variant_ov, animations=appear("bg", [63, 32]))

    # 13 下拉列表框：收起态选中项+手绘箭头，展开 overlay(popup)
    # 选项浮层；点选走 select(single) 更新 value 并收起
    # （closeOnEvents 供 aster-t 区域事件关浮层，外点/返回由
    # dismissOnOutside/dismissOnBack 关）。选项行独立 rect 区
    # 事件 option1..4：.t 无参事件无法带值，宿主据事件回填
    # 文字/值（同 bottom-nav/choice-group 单选口径）。
    options = [("skySoft", "纸飞机"), ("mintSoft", "薄荷汽水"),
               ("coralSoft", "小熊软糖"), ("warmSoft", "星星贴纸")]
    layers = sketch("bg", (4, 4, 312, 52), 16, "paperCard", "drop-bg",
                    shadow=True)
    layers += [blob("selDot", (18, 17, 26, 26), "mintSoft", "drop-dot",
                    width=1.8),
               path("selStar", star(31, 30, 7), fill="warm",
                    stroke="pencil", width=1.0),
               text("label", (56, 18, 196, 24), "label", bind="text",
                    align="left"),
               line("labelWave", wave(58, 48, 92), token="coral",
                    width=3.0, opacity=0.7, taper=True),
               line("chevronDown", [(270, 23), (283, 36), (296, 23)],
                    width=3.2),
               line("chevronUp", [(270, 37), (283, 24), (296, 37)],
                    width=3.2, opacity=0.0)]
    field_ids = {l["id"] for l in layers}
    layers += sketch("panel", (4, 64, 312, 192), 16, "paperCard",
                     "drop-panel", shadow=True)
    layers += [path("tape", [(196, 56), (262, 66), (258, 84), (192, 74)],
                    fill="warm", stroke="pencilSoft", width=1.2,
                    opacity=0.75),
               path("panelStar", star(292, 240, 8), fill="warm",
                    stroke="pencil", width=1.1)]
    for i, (tone, label) in enumerate(options):
        y = 76 + i * 44
        oid = f"option{i + 1}"
        if i == 1:  # 默认选中行：马克笔涂色 + 对勾
            layers += sketch(oid, (16, y, 288, 38), 12, "mintSoft",
                             f"drop-{oid}", hatch_token="mint",
                             double=False)
        else:
            layers += sketch(oid, (16, y, 288, 38), 12, "paper",
                             f"drop-{oid}", double=False)
        layers += [blob(f"{oid}Dot", (28, y + 9, 18, 18), tone,
                        f"drop-{oid}-dot", width=1.5),
                   text(f"{oid}Label", (56, y + 7, 180, 22), "label",
                        fixed=label, align="left")]
        if i == 1:
            layers.append(line("selCheck",
                               [(260, y + 18), (268, y + 26),
                                (282, y + 10)],
                               token="mintDeep", width=3.4))
    content = [l["id"] for l in layers if l["id"] not in field_ids]
    comps["dropdown"] = comp(
        "dropdown", "手绘下拉列表框", (320, 264), layers,
        [prop("text", "text", "薄荷汽水"),
         prop("value", "text", "薄荷汽水"),
         prop("expanded", "boolean", False),
         prop("expandProgress", "number", 0)],
        ["clicked", "selectionChanged", "overlayChanged", "focusChanged",
         "option1", "option2", "option3", "option4"],
        [{"primitive": "select", "property": "value",
          "event": "selectionChanged",
          "params": {"mode": "single", "group": "handDropdown"}},
         {"primitive": "overlay", "property": "expanded",
          "event": "overlayChanged",
          "params": {"kind": "popup", "anchor": "bg", "modal": False,
                     "dismissOnOutside": True, "dismissOnBack": True,
                     "focusTrap": False, "content": content,
                     "closeOnEvents": ["option1", "option2", "option3",
                                       "option4"]}},
         {"primitive": "focus",
          "params": {"order": ["bg", "option1", "option2", "option3",
                               "option4"], "wrap": True}},
         {"primitive": "tap"}],
        {"role": "button", "label": "下拉列表框", "valueFrom": "value",
         "focusable": True, "stableId": "dropdown"},
        [{"rect": [12, 74 + i * 44, 296, 44], "event": f"option{i + 1}"}
         for i in range(4)] + [{"follow": "bg", "event": "clicked"}],
        overrides("bg", {
            "expanded": {"chevronDown": {"opacity": 0},
                         "chevronUp": {"opacity": 1}},
            "disabled": {"bg": {"opacity": 0.45},
                         "label": {"opacity": 0.5},
                         "chevronDown": {"opacity": 0.4}}}),
        animations=[{"id": "expand", "trigger": "stateChange",
                     "durationMs": 240, "motion": "gentleSpring",
                     "layoutMode": "finalSize", "reducedMotion": "final",
                     "progressBinding": {"property": "expandProgress",
                                         "min": 0, "max": 1},
                     "keyframes": [
                         {"at": 0, "layers": {"panel": {"seed": [160, 64],
                                                        "born": "seed"}}},
                         {"at": 1, "layers": {"panel": {"rest": True}}}]}],
        state_machine={"initial": "collapsed", "transitions": [
            {"from": "collapsed", "to": "expanded", "trigger": "toggle",
             "animation": "expand"},
            {"from": "expanded", "to": "collapsed", "trigger": "toggle",
             "animation": "expand"}]})
    return comps


ORDER = ["title-bar", "search-box", "hand-button", "hand-card",
         "hand-switch", "hand-slider", "hand-progress", "choice-group",
         "hand-dialog", "hand-list", "bottom-nav", "hand-badge",
         "dropdown"]

LIGHT = {
    "surface": "#FBF6E9FF", "paper": "#FFFDF4FF", "cloudPaper": "#FFFDF4FF", "paperCard": "#FFF9E8FF",
    "ink": "#3D3A33FF", "pencil": "#4E4A44FF", "pencilSoft": "#9A958AFF",
    "muted": "#8A8474FF", "warm": "#FFD66BFF", "warmSoft": "#FFD66BC9",
    "warmDeep": "#D9A62EFF", "coral": "#FF7A6BFF", "coralSoft": "#FF7A6BC9",
    "coralDeep": "#E5533FFF", "mint": "#8FE3C0FF", "mintSoft": "#8FE3C0C9",
    "mintDeep": "#2FA37CFF", "sky": "#8ECDF0FF", "skySoft": "#8ECDF0C9",
    "skyDeep": "#3E8FC4FF", "onCoral": "#FFFFFFFF", "trackOff": "#E7E0CCFF",
    "shadow": "#5A5A5AFF", "placeholder": "#A39B88FF", "caret": "#E5533FFF",
    "selection": "#FFD66B99", "focusRing": "#3E8FC4FF",
    "error": "#E5533FFF", "selected": "#2FA37CFF",
}
DARK = {
    "surface": "#2B2925FF", "paper": "#37342DFF", "cloudPaper": "#EDE6D4FF", "paperCard": "#3E3A32FF",
    "ink": "#F3ECDBFF", "pencil": "#CFC8B8FF", "pencilSoft": "#8A8474FF",
    "muted": "#B4AC99FF", "warm": "#FFD66BFF", "warmSoft": "#FFD66BB8",
    "warmDeep": "#FFD66BFF", "coral": "#FF7A6BFF", "coralSoft": "#FF7A6BB8",
    "coralDeep": "#FF9A8CFF", "mint": "#8FE3C0FF", "mintSoft": "#8FE3C0B8",
    "mintDeep": "#8FE3C0FF", "sky": "#8ECDF0FF", "skySoft": "#8ECDF0B8",
    "skyDeep": "#8ECDF0FF", "onCoral": "#3D2018FF", "trackOff": "#55504AFF",
    "shadow": "#000000FF", "placeholder": "#8A8474FF", "caret": "#FF9A8CFF",
    "selection": "#FFD66B66", "focusRing": "#8ECDF0FF",
    "error": "#FF9A8CFF", "selected": "#8FE3C0FF",
}


def icon_def(pts):
    return {"viewBox": [24, 24], "layers": [
        {"id": "glyph", "kind": "path",
         "shape": {"type": "path", "anchors": pts_out(pts), "closed": True},
         "fill": {"token": "pencil"}}]}


def build_library():
    return {
        "schema": "drawlib/1.3", "id": "handdrawn-lib",
        "name": "手绘风UI库", "version": "1.0.0", "author": "drawlib contributors",
        "tokens": {"light": LIGHT, "dark": DARK},
        "textStyles": {
            "title": {"fontSize": 18, "fontWeight": 700, "lineHeight": 1.3,
                      "colorToken": "ink"},
            "cardTitle": {"fontSize": 19, "fontWeight": 700,
                          "lineHeight": 1.3, "colorToken": "ink"},
            "label": {"fontSize": 15, "fontWeight": 600, "lineHeight": 1.3,
                      "colorToken": "ink"},
            "body": {"fontSize": 13, "fontWeight": 400, "lineHeight": 1.45,
                     "colorToken": "muted"},
            "button": {"fontSize": 15, "fontWeight": 700, "lineHeight": 1.25,
                       "colorToken": "ink"},
            "badge": {"fontSize": 13, "fontWeight": 700, "lineHeight": 1.25,
                      "colorToken": "ink"},
            "input": {"fontSize": 15, "fontWeight": 400, "lineHeight": 1.35,
                      "colorToken": "ink"},
            "small": {"fontSize": 12, "fontWeight": 500, "lineHeight": 1.3,
                      "colorToken": "ink"},
        },
        "motions": {
            "easeOut": {"type": "bezier", "points": [0, 0, 0.58, 1]},
            "fade": {"type": "bezier", "points": [0.25, 0.1, 0.25, 1]},
            "linear": {"type": "bezier", "points": [0, 0, 1, 1]},
            "gentleSpring": {"type": "spring", "stiffness": 170,
                             "damping": 0.82},
        },
        "icons": {
            "star": icon_def(star(12, 12, 10)),
            "heart": icon_def(heart(12, 13, 10)),
            "bell": icon_def([(12, 3), (16, 6), (17, 13), (19, 17),
                              (5, 17), (7, 13), (8, 6)]),
            "check": icon_def([(9.5, 16.2), (4.8, 11.5), (3.4, 12.9),
                               (9.5, 19), (20.6, 7.9), (19.2, 6.5)]),
        },
        "capabilities": {
            "required": ["pathFill", "pathStroke", "textDraw", "hitShape",
                         "animationKeyframe", "semantics", "shadow",
                         "nestedInstance", "variantAxis", "iconDraw",
                         "focusOrder", "layoutContainer", "scroll",
                         "focusTraversal", "selection", "valueDrag",
                         "pathScrub", "gesture", "overlay", "stateMachine",
                         "progressBinding", "textEdit", "clipboard",
                         "rootInsets", "keyboardAvoidance", "imeComposition",
                         "strokeStyle"],
            "optional": ["semanticBridge", "reducedMotionSignal",
                         "imageDraw"],
        },
        "components": ORDER, "examples": ORDER, "focusOrder": ORDER,
        "root": {"id": "root", "name": "素描纸根容器",
                 "insets": {"top": 0, "bottom": 0, "left": 0, "right": 0},
                 "keyboardAvoidance": "resize", "darkMode": "follow"},
        "dependencies": [],
        "budgets": {"maxLayers": 192, "maxVertices": 16384,
                    "maxShadowArea": 400000},
        "preview": {"themes": True, "states": True, "scrub": True,
                    "sizes": True, "longText": True},
        "palette": ["#FFD66BFF", "#FF7A6BFF", "#8FE3C0FF", "#8ECDF0FF",
                    "#5A5A5AFF", "#FBF6E9FF"],
    }


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True,
                  separators=(",", ":"))
        f.write("\n")


def main():
    comps = build_components()
    os.makedirs(os.path.join(ROOT, "components"), exist_ok=True)
    dump(build_library(), os.path.join(ROOT, "library.json"))
    for cid in ORDER:
        dump(comps[cid], os.path.join(ROOT, "components", cid + ".json"))
    total_layers = sum(len(comps[c]["layers"]) for c in ORDER)
    print(f"components={len(ORDER)} layers={total_layers}")


if __name__ == "__main__":
    main()
