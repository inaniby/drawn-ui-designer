#!/usr/bin/env python3
"""假适配器探针：只读中立模型（drawlib/1、1.1、1.2 与 1.3），独立
实现求值。

目的（DESIGN §11 P0）：证明通用接口不漏目标专属概念。它不理解任何
目标语言的注解/包形态，只消费中立模型，输出记录命令序列与能力差异
报告。P3 起 imeComposition/textEdit/clipboard/rootInsets/
keyboardAvoidance 转真实现，能力矩阵无缺失。

独立性：求值逻辑在本文件内独立实现（展平/重采样/缓动/令牌解析均
不调用参考求值器），只共用模型加载（load_library）。
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drawlib import load_library  # noqa: E402  只共用模型加载

ADAPTER_ID = "fake-adapter/1"
# 能力矩阵：1.3 文本/组词/剪贴板/根 inset/键盘避让已实现，无缺失
CAPABILITIES = {
    "pathFill", "pathStroke", "textDraw", "imageDraw", "hitShape",
    "animationKeyframe", "semantics", "gradientFill", "shadow",
    "pathClip", "scrollVirtualization", "focusOrder",
    "reducedMotionSignal", "windowInsets",
    "nestedInstance", "variantAxis", "iconDraw", "semanticBridge",
    "backdropBlur", "layoutContainer", "scroll", "focusTraversal",
    "selection", "valueDrag", "pathScrub", "gesture", "overlay",
    "stateMachine", "progressBinding", "imeComposition", "textEdit",
    "clipboard", "rootInsets", "keyboardAvoidance", "brushStamp",
    "radialGradient", "strokeStyle",
}
KNOWN_CAPABILITIES = set(CAPABILITIES)
POINT_COUNT = 64
# 图层混合模式（加性扩展，独立实现同口径）：缺省 normal，
# 命令带 blend 键仅非 normal；阴影/backdrop/编辑 chrome 不混合
BLEND_MODES = {"normal", "multiply", "screen", "overlay"}
NO_BLEND_OPS = {"shadowPath", "backdropBlur", "selectionRect",
                "compositionUnderline", "caretRect"}


def validate_layer_common(layer):
    """校验图层 name/locked/blend，具名报错（bad-name/bad-locked/
    bad-blend）；name/locked 为编辑语义，求值忽略但形态须合法。"""
    if "name" in layer and not (isinstance(layer["name"], str)
                                 and layer["name"]):
        raise FakeAdapterError(
            f"bad-name: 图层 name 须为非空字符串（图层 {layer.get('id')}）")
    if "locked" in layer and not isinstance(layer["locked"], bool):
        raise FakeAdapterError(
            f"bad-locked: 图层 locked 须为布尔（图层 {layer.get('id')}）")
    if layer.get("blend", "normal") not in BLEND_MODES:
        raise FakeAdapterError(
            f"bad-blend: 图层 blend 须为 normal|multiply|screen|overlay："
            f"{layer.get('blend')!r}（图层 {layer.get('id')}）")


def _stamp_blend(commands, blend, start=0):
    if not blend or blend == "normal":
        return
    for command in commands[start:]:
        if command.get("op") not in NO_BLEND_OPS \
                and "blend" not in command:
            command["blend"] = blend


class FakeAdapterError(Exception):
    pass


def capability_report(library):
    """与库能力声明对照，具名列出缺失与降级项。"""
    declared = library.get("capabilities") or {}
    missing_required = [c for c in declared.get("required") or []
                        if c not in CAPABILITIES]
    missing_optional = [c for c in declared.get("optional") or []
                        if c not in CAPABILITIES]
    return {
        "adapter": ADAPTER_ID,
        "supported": sorted(CAPABILITIES),
        "missingRequired": missing_required,
        "missingOptional": missing_optional,
        "downgrades": [
            {"capability": c, "action": "具名降级：该可选能力不可用，"
             "相关工具/图元禁用，不静默兜底"}
            for c in missing_optional],
        "blocked": bool(missing_required),
    }


# ---- 独立几何实现（de Casteljau 展平 + 累积弧长表重采样） ----

def _split_cubic(p0, c1, c2, p1):
    def mid(a, b):
        return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    a, b, c = mid(p0, c1), mid(c1, c2), mid(c2, p1)
    d, e = mid(a, b), mid(b, c)
    f = mid(d, e)
    return (p0, a, d, f), (f, e, c, p1)


def _flatten_cubic(p0, c1, c2, p1, depth, out):
    if depth == 0:
        out.append(p0)
        return
    left, right = _split_cubic(p0, c1, c2, p1)
    _flatten_cubic(*left, depth - 1, out)
    _flatten_cubic(*right, depth - 1, out)


def _outline(shape):
    kind = shape["type"]
    if kind == "ellipse":
        x, y, w, h = shape["rect"]
        return [(x + w * (0.5 + 0.5 * math.cos(math.tau * i / 288)),
                 y + h * (0.5 + 0.5 * math.sin(math.tau * i / 288)))
                for i in range(288)]
    if kind == "roundRect":
        x, y, w, h = shape["rect"]
        r = max(0.0, min(shape.get("radius", 0), w / 2, h / 2))
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -math.pi / 2),
                           (x + w - r, y + h - r, 0.0),
                           (x + r, y + h - r, math.pi / 2),
                           (x + r, y + r, math.pi)):
            for i in range(49):
                a = a0 + (math.pi / 2) * i / 48
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts
    if kind != "path":
        raise FakeAdapterError(f"未知 shape type：{kind!r}")
    anchors = [tuple(a) for a in shape["anchors"]]
    handles = shape.get("handles") or [None] * len(anchors)
    count = len(anchors) if shape.get("closed", True) else len(anchors) - 1
    pts = []
    for i in range(count):
        p0 = anchors[i]
        p1 = anchors[(i + 1) % len(anchors)]
        c1 = tuple(handles[i][1]) if handles[i] else p0
        c2 = tuple(handles[(i + 1) % len(anchors)][0]) \
            if handles[(i + 1) % len(anchors)] else p1
        if handles[i] or handles[(i + 1) % len(anchors)]:
            _flatten_cubic(p0, c1, c2, p1, 6, pts)
        else:
            pts.append(p0)
    if not shape.get("closed", True):
        pts.append(anchors[-1])
    return pts


def _resample(points, n=POINT_COUNT):
    ring = points + [points[0]]
    cumulative = [0.0]
    for i in range(1, len(ring)):
        cumulative.append(cumulative[-1] + math.dist(ring[i - 1], ring[i]))
    total = cumulative[-1]
    if total == 0:
        return [points[0]] * n
    out = []
    seg = 1
    for k in range(n):
        target = total * k / n
        while seg < len(cumulative) - 1 and cumulative[seg] < target:
            seg += 1
        span = cumulative[seg] - cumulative[seg - 1]
        t = 0.0 if span == 0 else (target - cumulative[seg - 1]) / span
        a, b = ring[seg - 1], ring[seg]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _ease(motion, p):
    if motion is None or p <= 0:
        return max(p, 0.0) if motion else p
    if p >= 1:
        return 1.0
    if motion["type"] == "spring":
        omega = math.sqrt(motion["stiffness"])
        zeta = motion["damping"]
        t = p * 4.0 / (omega * max(zeta, 0.05)) if zeta < 1 else p * 4.0 / omega
        if zeta < 1:
            wd = omega * math.sqrt(1 - zeta * zeta)
            return 1 - math.exp(-zeta * omega * t) * (
                math.cos(wd * t) + zeta * omega / wd * math.sin(wd * t))
        return 1 - math.exp(-omega * t) * (1 + omega * t)
    x1, y1, x2, y2 = motion["points"]
    lo, hi = 0.0, 1.0
    for _ in range(48):  # 二分求贝塞尔参数
        t = (lo + hi) / 2
        u = 1 - t
        bx = 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3
        if bx < p:
            lo = t
        else:
            hi = t
    t = (lo + hi) / 2
    u = 1 - t
    return 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3


STATE_SEQUENCE = ("normal", "hover", "focused", "pressed",
                  "selected", "expanded", "disabled")


def _color(paint, library, theme, layer_id, opacity, token_overrides=None):
    if "backdrop" in paint:
        backdrop = paint["backdrop"]
        return _color(backdrop, library, theme, layer_id,
                      opacity * backdrop.get("opacity", 0.45),
                      token_overrides)
    if "color" in paint:
        raw = paint["color"]
    else:
        if token_overrides and paint["token"] in token_overrides:
            raw = token_overrides[paint["token"]]
        else:
            table = (library.get("tokens") or {}).get(theme) or {}
            if paint["token"] not in table:
                raise FakeAdapterError(
                    f"missing-token: {paint['token']}（主题族 {theme}，图层 {layer_id}）")
            raw = table[paint["token"]]
    body = raw[1:].upper()
    if len(body) == 6:
        body += "FF"
    alpha = round(int(body[6:], 16) * opacity)
    return "#" + body[:6] + format(alpha, "02X")


def _fade(color, factor):
    if factor == 1:
        return color
    return color[:7] + format(round(int(color[7:9], 16) * factor), "02X")


def _merge_into(layer, spec):
    for key, value in (spec or {}).items():
        if key in ("fill", "stroke") and isinstance(value, dict) and \
                {"token", "color", "gradient", "backdrop"} & set(value):
            replaced = json.loads(json.dumps(value))
            if key == "stroke" and isinstance(layer.get(key), dict):
                for keep in ("width", "dash", "cap", "join", "align"):
                    if keep not in replaced and keep in layer[key]:
                        replaced[keep] = json.loads(
                            json.dumps(layer[key][keep]))
            layer[key] = replaced
        elif isinstance(value, dict) and isinstance(layer.get(key), dict):
            layer[key] = {**layer[key], **json.loads(json.dumps(value))}
        else:
            layer[key] = json.loads(json.dumps(value))


def _effective_layers(component, state, variants, extra_overrides):
    """基础 < 变体（轴序，缺省 default）< 状态（合并序）< 实例覆盖。"""
    axes = component.get("variantAxes") or []
    picked = {axis["id"]: axis.get("default") for axis in axes}
    for axis_id, value in (variants or {}).items():
        axis = next((a for a in axes if a.get("id") == axis_id), None)
        if axis is None:
            raise FakeAdapterError(f"unknown-variant-axis: {axis_id!r}")
        if value not in (axis.get("values") or []):
            raise FakeAdapterError(
                f"unknown-variant-value: {axis_id}={value!r}")
        picked[axis_id] = value
    layers = json.loads(json.dumps(component.get("layers") or []))
    index = {layer["id"]: layer for layer in layers}
    for axis in axes:
        table = ((component.get("variantOverrides") or {}).get(axis["id"])
                 or {}).get(picked.get(axis["id"])) or {}
        for lid, spec in table.items():
            if lid in index:
                _merge_into(index[lid], spec)
    names = [state] if isinstance(state, str) else list(state or ["normal"])
    declared = component.get("states") or ["normal"]
    machine = component.get("stateMachine") or {}
    custom = set()
    if machine.get("initial"):
        custom.add(machine["initial"])
    for trans in machine.get("transitions") or []:
        for key in ("from", "to"):
            if trans.get(key):
                custom.add(trans[key])
    for name in names:
        if name not in STATE_SEQUENCE and name not in custom:
            raise FakeAdapterError(
                f"unknown-state: 组件 {component.get('id')} 无状态 {name!r}")
        if name in STATE_SEQUENCE and name not in declared:
            raise FakeAdapterError(
                f"unknown-state: 组件 {component.get('id')} 无状态 {name!r}")

    def rank(name):
        if name in STATE_SEQUENCE:
            return (STATE_SEQUENCE.index(name), "")
        return (STATE_SEQUENCE.index("disabled") - 0.5, name)

    for name in sorted(set(names), key=rank):
        for lid, spec in ((component.get("stateOverrides") or {}).get(name)
                          or {}).items():
            if lid in index:
                _merge_into(index[lid], spec)
    for lid, spec in (extra_overrides or {}).items():
        if lid in index:
            _merge_into(index[lid], spec)
    return layers


def _axis_fn(constraints, design, actual, horizontal):
    if not constraints:
        ratio = actual / design
        return lambda v: v * ratio
    stretch = constraints.get("stretchX" if horizontal else "stretchY")
    delta = actual - design
    if stretch:
        lo, hi = stretch
        grow = (hi - lo + delta) / (hi - lo)

        def stretched(v):
            if v <= lo:
                return v
            if v >= hi:
                return v + delta
            return lo + (v - lo) * grow
        return stretched
    anchor = constraints.get("anchor") or {}
    near = bool(anchor.get("left" if horizontal else "top"))
    far = bool(anchor.get("right" if horizontal else "bottom"))
    if near and far:
        ratio = actual / design
        return lambda v: v * ratio
    if near:
        return lambda v: v
    if far:
        return lambda v: v + delta
    return lambda v: v + delta / 2


def _mapper(layer, design_size, actual_size, placement=None, bbox=None):
    if placement is not None and bbox is not None:
        bx, by, bw, bh = bbox
        px, py, pw, ph = placement
        fx = (lambda v: px + (v - bx) * pw / bw) if bw else (
            lambda v: px + pw / 2)
        fy = (lambda v: py + (v - by) * ph / bh) if bh else (
            lambda v: py + ph / 2)
        return fx, fy
    constraints = layer.get("constraints")
    fx = _axis_fn(constraints, design_size[0], actual_size[0], True)
    fy = _axis_fn(constraints, design_size[1], actual_size[1], False)
    return fx, fy


def _mapped_points(layer, design_size, actual_size, pts, placement=None,
                   shift=(0.0, 0.0), bbox=None):
    fx, fy = _mapper(layer, design_size, actual_size, placement, bbox)
    return [[round(fx(x) + shift[0], 6), round(fy(y) + shift[1], 6)]
            for x, y in pts]


def _mapped_rect(layer, design_size, actual_size, rect, placement=None,
                 shift=(0.0, 0.0), bbox=None):
    fx, fy = _mapper(layer, design_size, actual_size, placement, bbox)
    x, y, w, h = rect
    return [round(fx(x) + shift[0], 6), round(fy(y) + shift[1], 6),
            round(fx(x + w) - fx(x), 6), round(fy(y + h) - fy(y), 6)]


def _rect_ring(rect):
    x, y, w, h = rect
    return [[x, y], [round(x + w, 6), y],
            [round(x + w, 6), round(y + h, 6)], [x, round(y + h, 6)]]


def _span_ratio(before, after, fallback):
    ratios = []
    for i in (0, 1):
        old = max(p[i] for p in before) - min(p[i] for p in before)
        new = max(p[i] for p in after) - min(p[i] for p in after)
        ratios.append(new / old if old else fallback[i])
    return ratios


def _shadow_cmd(points, shadow, library, theme, lid, opacity,
                token_overrides, scale):
    return {"op": "shadowPath", "points": points,
            "dx": round(shadow.get("dx", 0) * scale[0], 6),
            "dy": round(shadow.get("dy", 0) * scale[1], 6),
            "blur": round(shadow.get("blur", 0) * (scale[0] + scale[1]) / 2, 6),
            "color": _color(shadow, library, theme, lid,
                            opacity * shadow.get("opacity", 1),
                            token_overrides)}


def _gradient_cmd(op, points, paint, layer, library, theme, opacity,
                  token_overrides):
    # C4: linear 带 angle（旧形）；radial 带 type/center/radius
    # （实际空间，center 包围盒相对、radius 长边比例换算）
    gradient = paint["gradient"]
    stops = [{"at": s["at"],
              "color": _color(s, library, theme, layer["id"], opacity,
                              token_overrides)}
             for s in gradient["stops"]]
    if gradient.get("type", "linear") == "radial":
        xs = [pt[0] for pt in points]
        ys = [pt[1] for pt in points]
        rel = gradient.get("center", [0.5, 0.5])
        return {"op": op, "points": points, "type": "radial",
                "center": [round(min(xs) + rel[0] * (max(xs) - min(xs)), 6),
                           round(min(ys) + rel[1] * (max(ys) - min(ys)), 6)],
                "radius": round(gradient.get("radius", 0.5) * max(
                    max(xs) - min(xs), max(ys) - min(ys)), 6),
                "stops": stops}
    return {"op": op, "points": points,
            "angle": gradient.get("angle", 0), "stops": stops}


def _with_stroke_style(command, stroke, scale):
    # C4 描边样式：只带非缺省；dash 随描边缩放
    dash = stroke.get("dash")
    if dash:
        command["dash"] = {
            "on": round(dash["on"] * scale, 6),
            "off": round(dash["off"] * scale, 6),
            "offset": round(dash.get("offset", 0) * scale, 6)}
    for key, default in (("cap", "butt"), ("join", "miter"),
                         ("align", "center")):
        if stroke.get(key, default) != default:
            command[key] = stroke[key]
    return command


def _paint_cmds(commands, points, layer, library, theme, opacity,
                token_overrides, scale, fill=None, stroke=None):
    if fill:
        if "backdrop" in fill:
            commands.append({
                "op": "backdropBlur", "points": points,
                "blur": round(fill["backdrop"].get("blur", 0)
                              * (scale[0] + scale[1]) / 2, 6),
                "tint": _color(fill, library, theme, layer["id"],
                               opacity, token_overrides)})
        elif "gradient" in fill:
            commands.append(_gradient_cmd(
                "fillGradient", points, fill, layer, library, theme,
                opacity, token_overrides))
        else:
            commands.append({"op": "fillPath", "points": points,
                             "fill": _color(fill, library, theme, layer["id"],
                                            opacity, token_overrides)})
    if stroke:
        width = round(stroke["width"] * (scale[0] + scale[1]) / 2, 6)
        if "backdrop" in stroke:
            commands.append({
                "op": "backdropBlur", "points": points,
                "blur": round(stroke["backdrop"].get("blur", 0)
                              * (scale[0] + scale[1]) / 2, 6),
                "tint": _color(stroke, library, theme, layer["id"],
                               opacity, token_overrides)})
        elif "gradient" in stroke:
            command = _gradient_cmd(
                "strokeGradient", points, stroke, layer, library, theme,
                opacity, token_overrides)
            command["width"] = width
            commands.append(_with_stroke_style(
                command, stroke, (scale[0] + scale[1]) / 2))
        else:
            commands.append(_with_stroke_style(
                {"op": "strokePath", "points": points, "width": width,
                 "stroke": _color(stroke, library, theme, layer["id"],
                                  opacity, token_overrides)},
                stroke, (scale[0] + scale[1]) / 2))



# ---- 行为状态面（独立实现，与参考口径一致） ----
# behavior_state 以行为 id 为键（缺省 primitive）：scroll offset、
# overlay open、select selected/value、valueDrag value、focus
# focused/index、gesture last、tap/press pressed、textEdit 文本状态
# {text,caret,selStart,selEnd,composing,undo,redo,valid,error}
# （码点索引，text 含组词串）；stateMachine current，root 键盘高。

def _kind_of(behavior):
    kind = behavior.get("primitive") if isinstance(behavior, dict) else None
    return "textEdit" if kind == "input" else kind


def _bid(behavior):
    return behavior.get("id") or _kind_of(behavior)


def _behavior_list(component):
    return [b for b in component.get("behaviors") or []
            if isinstance(b, dict) and b.get("primitive")]


def _lookup(component, ref=None, primitive=None):
    entries = _behavior_list(component)
    if isinstance(ref, dict):
        return ref
    if ref is not None:
        for entry in entries:
            if _bid(entry) == ref:
                return entry
        wanted = "textEdit" if ref == "input" else ref
        for entry in entries:
            if _kind_of(entry) == wanted:
                return entry
        return None
    wanted = "textEdit" if primitive == "input" else primitive
    for entry in entries:
        if wanted is None or _kind_of(entry) == wanted:
            return entry
    return None


def _defaults(component):
    return {p["id"]: p.get("default")
            for p in component.get("properties") or []
            if isinstance(p, dict) and p.get("id")}


def _between(value, lo, hi):
    return lo if value < lo else hi if value > hi else value


def _snap(value, params):
    lo, hi = params.get("min", 0), params.get("max", 1)
    value = _between(value, lo, hi)
    step = params.get("step")
    if isinstance(step, (int, float)) and not isinstance(step, bool) \
            and step > 0:
        value = _between(lo + round((value - lo) / step) * step, lo, hi)
    return round(value, 6) if isinstance(value, float) else value


UNDO_CAP = 64


def _text_cfg(entry):
    params = (entry or {}).get("params") or {}
    multi = bool(params.get("multiline", False))
    return {"multiline": multi,
            "placeholder": params.get("placeholder") or "",
            "maxLength": params.get("maxLength"),
            "inputType": params.get("inputType", "text"),
            "action": params.get("action") or ("none" if multi else "done"),
            "readOnly": bool(params.get("readOnly", False)),
            "textLayer": params.get("textLayer"),
            "initialText": params.get("initialText"),
            "validate": params.get("validate") or {},
            "submitEvent": params.get("submitEvent")}


def _check_text(cfg, text):
    spec = cfg["validate"]
    if spec.get("required") and text == "":
        return False, "required"
    if isinstance(cfg["maxLength"], int) and len(text) > cfg["maxLength"]:
        return False, "maxLength"
    if text:
        if isinstance(spec.get("minLength"), int) \
                and len(text) < spec["minLength"]:
            return False, "minLength"
        if spec.get("pattern"):
            try:
                if re.fullmatch(spec["pattern"], text) is None:
                    return False, "pattern"
            except re.error:
                return False, "pattern"
    return True, None


def _idx(value, length, fallback=None):
    if not isinstance(value, int) or isinstance(value, bool):
        value = length if fallback is None else fallback
    return min(length, max(0, value))


def _tidy_text(slot, cfg):
    raw = slot.get("text")
    slot["text"] = raw if isinstance(raw, str) else (
        "" if raw is None else str(raw))
    n = len(slot["text"])
    slot["caret"] = _idx(slot.get("caret"), n)
    lo = _idx(slot.get("selStart"), n, slot["caret"]) \
        if "selStart" in slot else slot["caret"]
    hi = _idx(slot.get("selEnd"), n, slot["caret"]) \
        if "selEnd" in slot else slot["caret"]
    slot["selStart"], slot["selEnd"] = min(lo, hi), max(lo, hi)
    comp = slot.get("composing")
    if isinstance(comp, dict):
        a, b = _idx(comp.get("start"), n), _idx(comp.get("end"), n)
        a, b = min(a, b), max(a, b)
        slot["composing"] = {"start": a, "end": b,
                             "text": slot["text"][a:b]}
    else:
        slot["composing"] = None
    for key in ("undo", "redo"):
        if not isinstance(slot.get(key), list):
            slot[key] = []
        slot[key] = slot[key][-UNDO_CAP:]
    slot["valid"], slot["error"] = _check_text(cfg, slot["text"])
    return slot


def _snap_text(slot):
    return {key: slot[key]
            for key in ("text", "caret", "selStart", "selEnd")}


def _record_undo(slot, snap):
    slot["undo"] = (slot.get("undo") or [])[-UNDO_CAP + 1:] + [snap]
    slot["redo"] = []


def behavior_initial_state(component):
    defaults = _defaults(component)
    state = {}
    for entry in _behavior_list(component):
        kind = entry["primitive"]
        params = entry.get("params") or {}
        prop = entry.get("property")
        if kind == "scroll":
            value = {"offset": [0, 0]}
        elif kind == "overlay":
            value = {"open": bool(params.get("open",
                                             defaults.get(prop, False)))}
        elif kind == "select":
            mode = params.get("mode", "toggle")
            raw = defaults[prop] if prop in defaults else params.get("value")
            if mode == "toggle":
                picked = bool(raw)
            elif mode == "multiple":
                picked = list(raw) if isinstance(raw, list) else (
                    [] if raw is None else [raw])
            elif "value" in params:
                chosen = raw == params["value"] or raw is True
                picked = params["value"] if chosen else None
            else:
                picked = raw
            value = {"selected": json.loads(json.dumps(picked)),
                     "value": json.loads(json.dumps(
                         raw if mode == "single" and "value" in params
                         else picked))}
        elif kind == "valueDrag":
            raw = params.get("value", defaults.get(prop, params.get("min", 0)))
            if not isinstance(raw, (int, float)) or isinstance(raw, bool):
                raw = params.get("min", 0)
            value = {"value": _snap(float(raw), params)}
        elif kind == "focus":
            order = list(params.get("order") or [])
            value = {"focused": order[0] if order else None,
                     "index": 0 if order else -1}
        elif kind == "gesture":
            value = {"last": None}
        elif kind in ("tap", "press"):
            value = {"pressed": False}
        elif _kind_of(entry) == "textEdit":
            cfg = _text_cfg(entry)
            seed = cfg["initialText"]
            if seed is None:
                seed = defaults.get(prop, "")
            if not isinstance(seed, str):
                seed = "" if seed is None else str(seed)
            value = _tidy_text(
                {"text": seed, "caret": len(seed), "selStart": len(seed),
                 "selEnd": len(seed), "composing": None, "undo": [],
                 "redo": []}, cfg)
        else:
            value = {}
        state[_bid(entry)] = value
    machine = component.get("stateMachine")
    if isinstance(machine, dict) and machine.get("initial"):
        state["stateMachine"] = {"current": machine["initial"]}
    return state


def _state_with_defaults(component, given):
    state = behavior_initial_state(component)
    for key, value in (given or {}).items():
        if isinstance(value, dict) and isinstance(state.get(key), dict):
            merged = dict(state[key])
            merged.update(json.loads(json.dumps(value)))
            state[key] = merged
        else:
            state[key] = json.loads(json.dumps(value))
    for entry in _behavior_list(component):
        if _kind_of(entry) == "textEdit":
            slot = state.get(_bid(entry))
            if isinstance(slot, dict):
                _tidy_text(slot, _text_cfg(entry))
    return state


def _state_properties(component, state):
    values = {}
    for entry in _behavior_list(component):
        prop = entry.get("property")
        if not prop:
            continue
        slot = state.get(_bid(entry)) or {}
        kind = entry["primitive"]
        if kind == "select" and "selected" in slot:
            values[prop] = json.loads(json.dumps(
                slot.get("value", slot["selected"])))
        elif kind == "valueDrag" and "value" in slot:
            values[prop] = slot["value"]
        elif kind == "overlay" and "open" in slot:
            values[prop] = bool(slot["open"])
        elif kind == "scroll" and "offset" in slot:
            values[prop] = json.loads(json.dumps(slot["offset"]))
        elif _kind_of(entry) == "textEdit" and "text" in slot:
            values[prop] = slot["text"]
    return values


def _bbox_of(layer):
    if layer.get("kind") == "path" and isinstance(layer.get("shape"), dict):
        pts = _outline(layer["shape"])
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]
    if isinstance(layer.get("rect"), list) and len(layer["rect"]) == 4:
        return list(layer["rect"])
    return None


def _natural(component, layer_id):
    for layer in component.get("layers") or []:
        if isinstance(layer, dict) and layer.get("id") == layer_id:
            return _bbox_of(layer) or [0, 0, 0, 0]
    raise FakeAdapterError(f"unknown-behavior-layer: {layer_id}")


def layout_rects(component, behavior=None, size=None):
    entry = _lookup(component, behavior, "layout")
    if entry is None:
        return {}
    params = entry.get("params")
    if params is None and "direction" in entry:
        params = entry
    params = params or {}
    design_w, design_h = component["designSize"]
    width, height = size if size else (design_w, design_h)
    kx, ky = width / design_w, height / design_h
    frame = params.get("rect") or [0, 0, design_w, design_h]
    pad = params.get("padding", 0)
    pads = [pad] * 4 if isinstance(pad, (int, float)) else list(pad)
    top, right, bottom, left = (pads[0] * ky, pads[1] * kx,
                                pads[2] * ky, pads[3] * kx)
    origin_x = frame[0] * kx + left
    origin_y = frame[1] * ky + top
    span_w = max(0.0, frame[2] * kx - left - right)
    span_h = max(0.0, frame[3] * ky - top - bottom)
    items = list(params.get("items") or [])
    sizes = {}
    for lid in items:
        nat = _natural(component, lid)
        sizes[lid] = (nat[2] * kx, nat[3] * ky)
    direction = params.get("direction", "column")
    align = params.get("align", "stretch")
    justify = params.get("justify", "start")
    gap = params.get("gap", 0)
    out = {}

    def place(start, span, extent, mode):
        if mode == "stretch":
            return start, span
        if mode == "center":
            return start + (span - extent) / 2, extent
        if mode == "end":
            return start + span - extent, extent
        return start, extent

    if direction in ("row", "column"):
        vertical = direction == "column"
        main_gap = gap * (ky if vertical else kx)
        extents = [sizes[lid][1 if vertical else 0] for lid in items]
        total = sum(extents) + main_gap * max(0, len(items) - 1)
        main_span = span_h if vertical else span_w
        cursor = origin_y if vertical else origin_x
        spread = 0.0
        if justify == "center":
            cursor += (main_span - total) / 2
        elif justify == "end":
            cursor += main_span - total
        elif justify == "spaceBetween" and len(items) > 1:
            spread = max(0.0, (main_span - total) / (len(items) - 1))
        origin_main = origin_y if vertical else origin_x
        if cursor < origin_main:
            cursor = origin_main
        for lid, extent in zip(items, extents):
            nat_w, nat_h = sizes[lid]
            if vertical:
                x, w = place(origin_x, span_w, nat_w, align)
                out[lid] = [x, cursor, w, nat_h]
            else:
                y, h = place(origin_y, span_h, nat_h, align)
                out[lid] = [cursor, y, nat_w, h]
            cursor += extent + main_gap + spread
    elif direction == "stack":
        for lid in items:
            nat = _natural(component, lid)
            nat_w, nat_h = sizes[lid]
            if align == "stretch":
                out[lid] = [origin_x, origin_y, span_w, span_h]
                continue
            if justify in ("start", "spaceBetween"):
                x, w = nat[0] * kx, nat_w
            else:
                x, w = place(origin_x, span_w, nat_w, justify)
            if align == "start":
                y, h = nat[1] * ky, nat_h
            else:
                y, h = place(origin_y, span_h, nat_h, align)
            out[lid] = [x, y, w, h]
    elif direction == "grid":
        columns = params.get("columns") or (
            max(1, math.ceil(math.sqrt(len(items)))) if items else 1)
        rows = math.ceil(len(items) / columns) if items else 0
        gap_x, gap_y = gap * kx, gap * ky
        cell_w = (span_w - gap_x * (columns - 1)) / columns
        cell_h = (span_h - gap_y * (rows - 1)) / rows if rows else 0
        for index, lid in enumerate(items):
            cell_x = origin_x + (index % columns) * (cell_w + gap_x)
            cell_y = origin_y + (index // columns) * (cell_h + gap_y)
            nat_w, nat_h = sizes[lid]
            x, w = place(cell_x, cell_w, min(nat_w, cell_w), align)
            y, h = place(cell_y, cell_h, min(nat_h, cell_h),
                         "center" if justify == "spaceBetween" else justify)
            if align == "stretch":
                y, h = cell_y, cell_h
            out[lid] = [x, y, w, h]
    else:
        raise FakeAdapterError(f"bad-behavior-params: layout {direction!r}")
    return {lid: [round(v, 6) for v in rect] for lid, rect in out.items()}


def _clamp_offset(params, offset, component=None):
    axis = params.get("axis", "vertical")
    viewport = params.get("viewport") or (
        [0, 0] + list(component["designSize"]) if component else [0, 0, 0, 0])
    content = params.get("contentSize") or [viewport[2], viewport[3]]
    x = _between(float(offset[0]), 0.0,
                 max(0.0, content[0] - viewport[2])) \
        if axis in ("horizontal", "both") else 0.0
    y = _between(float(offset[1]), 0.0,
                 max(0.0, content[1] - viewport[3])) \
        if axis in ("vertical", "both") else 0.0
    return [round(x, 6), round(y, 6)]


def scroll_visible_range(component, behavior=None, offset=None):
    entry = _lookup(component, behavior, "scroll")
    if entry is None:
        return (0, 0)
    params = entry.get("params") or {}
    count = params.get("itemCount", len(params.get("items") or []))
    item_size = params.get("itemSize")
    if not item_size or not count:
        return (0, count)
    if offset is None:
        offset = [0, 0]
    if isinstance(offset, (int, float)):
        offset = [offset, offset]
    offset = _clamp_offset(params, offset, component)
    viewport = params.get("viewport") or [0, 0] + list(component["designSize"])
    horizontal = params.get("axis", "vertical") == "horizontal"
    main = offset[0] if horizontal else offset[1]
    view = viewport[2] if horizontal else viewport[3]
    size_main = item_size[0] if isinstance(item_size, list) and horizontal \
        else item_size[1] if isinstance(item_size, list) else item_size
    overscan = params.get("overscan", 0)
    start = max(0, math.floor((main - overscan) / size_main))
    end = min(count, math.ceil((main + view + overscan) / size_main))
    return (start, max(start, end))


def _polyline(component, layer_id):
    for layer in component.get("layers") or []:
        if isinstance(layer, dict) and layer.get("id") == layer_id:
            shape = layer.get("shape")
            if not isinstance(shape, dict):
                bbox = _bbox_of(layer)
                if bbox is None:
                    break
                x, y, w, h = bbox
                return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True
            closed = shape.get("type") != "path" or shape.get("closed", True)
            return _outline(shape), closed
    raise FakeAdapterError(f"unknown-behavior-layer: {layer_id}")


def _segments(points, closed):
    total = len(points) if closed else len(points) - 1
    return [(points[i], points[(i + 1) % len(points)]) for i in range(total)]


def _at_fraction(points, closed, fraction):
    segs = _segments(points, closed)
    lengths = [math.dist(a, b) for a, b in segs]
    total = sum(lengths)
    if not total:
        return points[0]
    target = _between(fraction, 0.0, 1.0) * total
    walked = 0.0
    for (a, b), length in zip(segs, lengths):
        if walked + length >= target:
            t = 0.0 if not length else (target - walked) / length
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        walked += length
    return segs[-1][1]


def _fraction_at(points, closed, point):
    segs = _segments(points, closed)
    lengths = [math.dist(a, b) for a, b in segs]
    total = sum(lengths)
    if not total:
        return 0.0
    best = None
    walked = 0.0
    for (a, b), length in zip(segs, lengths):
        vx, vy = b[0] - a[0], b[1] - a[1]
        denom = vx * vx + vy * vy
        t = 0.0 if not denom else _between(
            ((point[0] - a[0]) * vx + (point[1] - a[1]) * vy) / denom,
            0.0, 1.0)
        dist = math.dist(point, (a[0] + vx * t, a[1] + vy * t))
        if best is None or dist < best[0]:
            best = (dist, walked + length * t)
        walked += length
    return best[1] / total


def value_from_point(component, behavior=None, point=None):
    if point is None and isinstance(behavior, (list, tuple)):
        behavior, point = None, behavior
    entry = _lookup(component, behavior, "valueDrag")
    if entry is None:
        raise FakeAdapterError("unknown-behavior: valueDrag")
    params = entry.get("params") or {}
    lo, hi = params.get("min", 0), params.get("max", 1)
    axis = params.get("axis", "horizontal")
    if axis == "path":
        points, closed = _polyline(component, params.get("pathLayer"))
        fraction = _fraction_at(points, closed, point)
    else:
        rect = _natural(component, params["trackLayer"]) \
            if params.get("trackLayer") else [0, 0] + list(
                component["designSize"])
        if axis == "vertical":
            fraction = (point[1] - rect[1]) / rect[3] if rect[3] else 0.0
        else:
            fraction = (point[0] - rect[0]) / rect[2] if rect[2] else 0.0
    return _snap(lo + _between(fraction, 0.0, 1.0) * (hi - lo), params)


def focus_traversal(component, behavior=None):
    entry = _lookup(component, behavior, "focus")
    if not entry:
        return []
    return list((entry.get("params") or {}).get("order") or [])


def next_focus(component, current=None, direction=1, behavior=None):
    entry = _lookup(component, behavior, "focus")
    order = focus_traversal(component, behavior)
    if not order:
        return None
    wrap = (entry.get("params") or {}).get("wrap", True) if entry else True
    step = 1 if direction >= 0 else -1
    if current not in order:
        return order[0] if step > 0 else order[-1]
    index = order.index(current) + step
    if wrap:
        return order[index % len(order)]
    return order[int(_between(index, 0, len(order) - 1))]


def _announce(component, state, value=None):
    sem = component.get("semantics") or {}
    values = dict(_defaults(component))
    values.update(_state_properties(component, state))
    label = sem.get("label") or (
        values.get(sem["labelFrom"]) if sem.get("labelFrom") else None) \
        or component.get("name") or component.get("id")
    if value is None and sem.get("valueFrom"):
        value = values.get(sem["valueFrom"])
    if sem.get("valueText") and value is not None:
        value = sem["valueText"].replace("{value}", str(value))
    if isinstance(value, str) and any(
            _kind_of(e) == "textEdit"
            and _text_cfg(e)["inputType"] == "password"
            for e in _behavior_list(component)):
        value = "•" * len(value)
    derived = "normal"
    overlay_open = False
    for entry in _behavior_list(component):
        slot = state.get(_bid(entry)) or {}
        kind = entry["primitive"]
        mapping = entry.get("stateMap") or {}
        if kind == "select" and slot.get("selected") not in (False, None, []):
            derived = mapping.get("selected", "selected")
            if (entry.get("params") or {}).get("mode", "toggle") == "toggle" \
                    and "expanded" in (component.get("states") or []):
                derived = mapping.get("expanded", "expanded")
        elif kind == "overlay" and slot.get("open"):
            derived = mapping.get("expanded", "expanded")
            overlay_open = True
        elif kind == "focus" and slot.get("focused") and derived == "normal":
            derived = "focused"
    current = (state.get("stateMachine") or {}).get("current")
    if current and not overlay_open:
        derived = current
    return {"role": sem.get("role") or "custom", "label": label,
            "value": json.loads(json.dumps(value)), "state": derived}


def _guard_ok(guard, component, state):
    if guard is None or isinstance(guard, bool):
        return True if guard is None else guard
    values = dict(_defaults(component))
    values.update(_state_properties(component, state))
    text = str(guard).strip()
    for op in ("==", "!="):
        if op in text:
            key, _, expected = text.partition(op)
            matched = str(values.get(key.strip())) == \
                expected.strip().strip("'\"")
            return matched if op == "==" else not matched
    return bool(values.get(text))


def apply_behavior_event(component, state, event):
    new_state = _state_with_defaults(component, state)
    if not isinstance(event, dict) or not event.get("type"):
        raise FakeAdapterError("bad-behavior-event: 缺 type")
    etype = event["type"]
    emitted = []
    last = None

    def emit(entry, value, fallback=None):
        record = {"event": (entry or {}).get("event") or fallback or etype,
                  "behavior": _bid(entry) if entry else None,
                  "value": json.loads(json.dumps(value))}
        if entry and entry.get("property"):
            record["property"] = entry["property"]
        emitted.append(record)

    def need(primitive):
        entry = _lookup(component, event.get("behavior"), primitive)
        if entry is None or _kind_of(entry) != (
                "textEdit" if primitive == "input" else primitive):
            raise FakeAdapterError(f"unknown-behavior: {primitive}")
        return entry

    # ---- 文本状态面独立实现（textEdit，legacy input 映射） ----
    def text_ref():
        behavior = _lookup(component, event.get("behavior"),
                                  "textEdit")
        return behavior if behavior is not None \
            and _kind_of(behavior) == "textEdit" else None

    def emit_more(behavior, name, value, extra=None):
        entry = {"event": name,
                 "behavior": _bid(behavior) if behavior else None,
                 "value": json.loads(json.dumps(value))}
        if behavior and behavior.get("property"):
            entry["property"] = behavior["property"]
        if extra:
            entry.update(extra)
        emitted.append(entry)

    def chg_name(behavior):
        return (behavior or {}).get("event") or "change"

    def slot_of(behavior):
        entry = new_state.setdefault(_bid(behavior), {})
        return _tidy_text(entry, _text_cfg(behavior))

    def refuse_ro(behavior, entry):
        nonlocal last
        last = entry["text"]
        emit_more(behavior, chg_name(behavior), entry["text"],
                   {"rejected": "readOnly"})

    def done_text(behavior, entry, extra=None):
        nonlocal last
        _tidy_text(entry, _text_cfg(behavior))
        last = entry["text"]
        emit_more(behavior, chg_name(behavior), entry["text"], extra)

    def one_line(params, raw):
        return raw if params["multiline"] else raw.replace("\r", "") \
            .replace("\n", "")

    def put_text(behavior, entry, raw, extra=None):
        params = _text_cfg(behavior)
        if params["readOnly"]:
            refuse_ro(behavior, entry)
            return
        if entry.get("composing"):
            entry["composing"] = None  # 先定稿组词串再插入
        raw = one_line(params, raw if isinstance(raw, str) else "")
        start, end = entry["selStart"], entry["selEnd"]
        inserted, truncated = raw, False
        if isinstance(params["maxLength"], int):
            avail = max(0, params["maxLength"]
                        - (len(entry["text"]) - (end - start)))
            if len(inserted) > avail:
                inserted, truncated = inserted[:avail], True
        if not inserted and start == end:
            if truncated:
                done_text(behavior, entry,
                            {**(extra or {}), "truncated": True})
            else:
                set_last(entry["text"])
            return
        _record_undo(entry, _snap_text(entry))
        entry["text"] = entry["text"][:start] + inserted \
            + entry["text"][end:]
        entry["caret"] = entry["selStart"] = entry["selEnd"] = \
            start + len(inserted)
        done_text(behavior, entry,
                    {**(extra or {}),
                     **({"truncated": True} if truncated else {})})

    def set_last(value):
        nonlocal last
        last = value

    def erase_text(behavior, entry, direction):
        params = _text_cfg(behavior)
        if params["readOnly"]:
            refuse_ro(behavior, entry)
            return
        start, end = entry["selStart"], entry["selEnd"]
        if start == end:
            caret = entry["caret"]
            if direction == "backward" and caret > 0:
                start, end = caret - 1, caret
            elif direction == "forward" and caret < len(entry["text"]):
                start, end = caret, caret + 1
            else:
                set_last(entry["text"])
                return
        _record_undo(entry, _snap_text(entry))
        entry["text"] = entry["text"][:start] + entry["text"][end:]
        entry["caret"] = entry["selStart"] = entry["selEnd"] = start
        entry["composing"] = None
        done_text(behavior, entry)

    def pick_range(behavior, entry, start, end):
        length = len(entry["text"])
        start = _idx(start, length) if isinstance(start, int) \
            and not isinstance(start, bool) else entry["caret"]
        end = _idx(end, length) if isinstance(end, int) \
            and not isinstance(end, bool) else start
        if start > end:
            start, end = end, start
        if (start, end) == (entry["selStart"], entry["selEnd"]) \
                and entry["caret"] == end:
            set_last(entry["text"])
            return
        entry["selStart"], entry["selEnd"], entry["caret"] = start, end, end
        _tidy_text(entry, _text_cfg(behavior))
        set_last(entry["text"])
        emit_more(behavior, "selectionChange", [start, end],
                   {"caret": end})

    def compose_op(behavior, entry, op, raw=None):
        params = _text_cfg(behavior)
        if params["readOnly"] and op != "cancel":
            refuse_ro(behavior, entry)
            return
        composing = entry.get("composing")
        if op == "start":
            if not composing:
                caret = entry["caret"]
                entry["selStart"] = entry["selEnd"] = caret
                entry["composing"] = {"start": caret, "end": caret,
                                      "text": ""}
            set_last(entry["text"])
            return
        if op == "update":
            if not composing:
                caret = entry["caret"]
                entry["selStart"] = entry["selEnd"] = caret
                composing = {"start": caret, "end": caret, "text": ""}
            raw = one_line(
                params, raw if isinstance(raw, str) else "")
            start, end = composing["start"], composing["end"]
            inserted, truncated = raw, False
            if isinstance(params["maxLength"], int):
                avail = max(0, params["maxLength"]
                            - (len(entry["text"]) - (end - start)))
                if len(inserted) > avail:
                    inserted, truncated = inserted[:avail], True
            entry["text"] = entry["text"][:start] + inserted \
                + entry["text"][end:]
            entry["caret"] = entry["selStart"] = entry["selEnd"] = \
                start + len(inserted)
            entry["composing"] = {"start": start,
                                  "end": start + len(inserted),
                                  "text": inserted}
            done_text(behavior, entry,
                        {"composition": "update",
                         **({"truncated": True} if truncated else {})})
            return
        if op == "cancel":
            if not composing:
                set_last(entry["text"])
                return
            start, end = composing["start"], composing["end"]
            entry["text"] = entry["text"][:start] + entry["text"][end:]
            entry["caret"] = entry["selStart"] = entry["selEnd"] = start
            entry["composing"] = None
            if end > start:
                done_text(behavior, entry, {"composition": "cancel"})
            else:
                set_last(entry["text"])
            return
        # commit
        if not composing:
            if raw is not None:
                put_text(behavior, entry, raw,
                            {"composition": "commit"})
            else:
                set_last(entry["text"])
            return
        start, end = composing["start"], composing["end"]
        final = composing["text"] if raw is None else one_line(
            params, raw if isinstance(raw, str) else "")
        truncated = False
        if isinstance(params["maxLength"], int):
            avail = max(0, params["maxLength"]
                        - (len(entry["text"]) - (end - start)))
            if len(final) > avail:
                final, truncated = final[:avail], True
        before = {"text": entry["text"][:start] + entry["text"][end:],
                  "caret": start, "selStart": start, "selEnd": start}
        entry["text"] = entry["text"][:start] + final + entry["text"][end:]
        entry["caret"] = entry["selStart"] = entry["selEnd"] = \
            start + len(final)
        entry["composing"] = None
        if final or end > start:
            _record_undo(entry, before)
        done_text(behavior, entry,
                    {"composition": "commit",
                     **({"truncated": True} if truncated else {})})

    def clip_op(behavior, entry, op, raw=None):
        params = _text_cfg(behavior)
        selected = entry["text"][entry["selStart"]:entry["selEnd"]]
        if op == "copy":
            emit_more(behavior, "clipboard", selected, {"op": "copy"})
            set_last(entry["text"])
        elif op == "cut":
            if params["readOnly"]:
                refuse_ro(behavior, entry)
                return
            emit_more(behavior, "clipboard", selected, {"op": "cut"})
            if selected:
                _record_undo(entry, _snap_text(entry))
                start = entry["selStart"]
                entry["text"] = entry["text"][:start] \
                    + entry["text"][entry["selEnd"]:]
                entry["caret"] = entry["selStart"] = entry["selEnd"] = start
                entry["composing"] = None
                done_text(behavior, entry, {"clipboard": "cut"})
            else:
                set_last(entry["text"])
        elif op == "paste":
            if raw is None:
                emit_more(behavior, "clipboard", "",
                           {"op": "paste", "rejected": "emptyClipboard"})
                set_last(entry["text"])
            else:
                put_text(behavior, entry, raw, {"clipboard": "paste"})
        else:
            raise FakeAdapterError(f"unknown-clipboard-op: {op!r}")

    def history_op(behavior, entry, redo=False):
        params = _text_cfg(behavior)
        if params["readOnly"]:
            refuse_ro(behavior, entry)
            return
        source = entry["redo"] if redo else entry["undo"]
        if not source:
            set_last(entry["text"])
            return
        snapshot = source.pop()
        target_stack = entry["undo"] if redo else entry["redo"]
        target_stack.append(_snap_text(entry))
        entry["text"] = snapshot.get("text", "")
        entry["caret"] = snapshot.get("caret", len(entry["text"]))
        entry["selStart"] = snapshot.get("selStart", entry["caret"])
        entry["selEnd"] = snapshot.get("selEnd", entry["caret"])
        entry["composing"] = None
        done_text(behavior, entry,
                    {"redo": True} if redo else {"undo": True})

    def send_text(behavior, entry):
        params = _text_cfg(behavior)
        _tidy_text(entry, params)
        set_last(entry["text"])
        emit_more(behavior, params["submitEvent"] or "submit",
                   entry["text"],
                   {"valid": entry["valid"], "error": entry["error"],
                    "action": params["action"]})

    def edit_key(behavior, key):
        entry = slot_of(behavior)
        params = _text_cfg(behavior)
        composing = entry.get("composing")
        if key == "backspace":
            if composing and composing["end"] > composing["start"]:
                compose_op(behavior, entry, "update",
                               composing["text"][:-1])
            elif composing:
                entry["composing"] = None
                set_last(entry["text"])
            else:
                erase_text(behavior, entry, "backward")
        elif key == "delete":
            if composing:
                caret = entry["caret"]
                if caret < composing["end"]:
                    compose_op(
                        behavior, entry, "update",
                        composing["text"][:caret - composing["start"]]
                        + composing["text"][caret - composing["start"] + 1:])
                else:
                    set_last(entry["text"])
            else:
                erase_text(behavior, entry, "forward")
        elif key in ("left", "right"):
            if entry["selStart"] != entry["selEnd"]:
                pos = entry["selStart"] if key == "left" else entry["selEnd"]
                pick_range(behavior, entry, pos, pos)
            else:
                pos = entry["caret"] + (-1 if key == "left" else 1)
                pick_range(behavior, entry, pos, pos)
        elif key in ("home", "end"):
            text, caret = entry["text"], entry["caret"]
            if key == "home":
                pos = text.rfind("\n", 0, caret) + 1
            else:
                found = text.find("\n", caret)
                pos = len(text) if found < 0 else found
            pick_range(behavior, entry, pos, pos)
        elif key in ("up", "down"):
            text, caret = entry["text"], entry["caret"]
            line_start = text.rfind("\n", 0, caret) + 1
            column = caret - line_start
            if key == "up":
                if line_start == 0:
                    pick_range(behavior, entry, 0, 0)
                else:
                    prev_end = line_start - 1
                    prev_start = text.rfind("\n", 0, prev_end) + 1
                    pick_range(behavior, entry,
                                  min(prev_start + column, prev_end),
                                  min(prev_start + column, prev_end))
            else:
                found = text.find("\n", caret)
                if found < 0:
                    pick_range(behavior, entry, len(text), len(text))
                else:
                    next_start = found + 1
                    next_end = text.find("\n", next_start)
                    if next_end < 0:
                        next_end = len(text)
                    pos = min(next_start + column, next_end)
                    pick_range(behavior, entry, pos, pos)
        elif key == "selectAll":
            pick_range(behavior, entry, 0, len(entry["text"]))
        elif key in ("copy", "cut", "paste"):
            clip_op(behavior, entry, key, event.get("text"))
        elif key in ("undo", "redo"):
            history_op(behavior, entry, redo=key == "redo")
        elif key == "enter":
            if params["multiline"]:
                put_text(behavior, entry, "\n")
            else:
                send_text(behavior, entry)
        elif key == "space":
            put_text(behavior, entry, " ")

    def trapped_order(order):
        """打开的 modal dialog 焦点陷阱：遍历序只留浮层 content 内
        图层（focusTrap=False 时不陷阱）。无陷阱返回原序。"""
        for behavior in _behavior_list(component):
            if _kind_of(behavior) != "overlay":
                continue
            params = behavior.get("params") or {}
            if params.get("kind", "popup") != "dialog":
                continue
            if not params.get("modal", True) \
                    or params.get("focusTrap") is False:
                continue
            slot = new_state.get(_bid(behavior)) or {}
            if slot.get("open"):
                content = set(params.get("content") or [])
                restricted = [lid for lid in order if lid in content]
                return restricted
        return order



    if etype in ("tap", "press"):
        entry = _lookup(component, event.get("behavior"), etype) \
            or _lookup(component, None, "gesture")
        if entry is None:
            raise FakeAdapterError("unknown-behavior: tap/press")
        pressed = bool(event.get("pressed", etype == "press"))
        new_state.setdefault(_bid(entry), {})["pressed"] = pressed
        last = pressed if etype == "press" else True
        emit(entry, last)
    elif etype == "select":
        entry = need("select")
        params = entry.get("params") or {}
        mode = params.get("mode", "toggle")
        slot = new_state.setdefault(_bid(entry), {})
        item = event.get("item", event.get("value", params.get("value")))
        if mode == "toggle":
            picked = bool(event["value"]) if isinstance(
                event.get("value"), bool) else not bool(slot.get("selected"))
        elif mode == "multiple":
            picked = list(slot.get("selected") or [])
            if item in picked:
                picked.remove(item)
            else:
                picked.append(item)
        else:
            picked = item if ("value" not in params
                              or item == params["value"]) else None
            group = params.get("group")
            if group:
                for other in _behavior_list(component):
                    if other is entry or other["primitive"] != "select":
                        continue
                    other_params = other.get("params") or {}
                    if other_params.get("group") == group:
                        slot_other = new_state.setdefault(_bid(other), {})
                        other_picked = item if (
                            "value" not in other_params
                            or item == other_params["value"]) else None
                        slot_other["selected"] = other_picked
                        slot_other["value"] = json.loads(json.dumps(item))
        slot["selected"] = json.loads(json.dumps(picked))
        slot["value"] = json.loads(json.dumps(
            item if mode == "single" else picked))
        last = item if mode == "single" else picked
        emit(entry, last)
    elif etype == "value":
        entry = need("valueDrag")
        params = entry.get("params") or {}
        if event.get("point") is not None:
            value = value_from_point(component, entry, event["point"])
        else:
            value = _snap(float(event.get("value", params.get("min", 0))),
                          params)
        new_state.setdefault(_bid(entry), {})["value"] = value
        last = value
        emit(entry, value)
    elif etype == "scroll":
        entry = need("scroll")
        params = entry.get("params") or {}
        slot = new_state.setdefault(_bid(entry), {"offset": [0, 0]})
        offset = list(slot.get("offset") or [0, 0])
        if event.get("offset") is not None:
            raw = event["offset"]
            offset = [raw, raw] if isinstance(raw, (int, float)) else list(raw)
        if event.get("delta") is not None:
            raw = event["delta"]
            delta = [raw, raw] if isinstance(raw, (int, float)) else list(raw)
            offset = [offset[0] + delta[0], offset[1] + delta[1]]
        slot["offset"] = _clamp_offset(params, offset, component)
        last = list(slot["offset"])
        emit(entry, last)
    elif etype in ("focusNext", "focusPrev", "focus"):
        entry = need("focus")
        order = trapped_order(focus_traversal(component, entry))
        slot = new_state.setdefault(_bid(entry), {})
        if etype == "focus":
            focused = event.get("target", event.get("value"))
            if focused not in order:
                raise FakeAdapterError(f"unknown-focus-target: {focused!r}")
        elif not order:
            focused = slot.get("focused")
        elif slot.get("focused") not in order:
            focused = order[0] if etype == "focusNext" else order[-1]
        else:
            step = 1 if etype == "focusNext" else -1
            wrap = (entry.get("params") or {}).get("wrap", True)
            pos = order.index(slot["focused"]) + step
            focused = order[pos % len(order)] if wrap else \
                order[int(_between(pos, 0, len(order) - 1))]
        slot["focused"] = focused
        slot["index"] = order.index(focused) if focused in order else -1
        last = focused
        emit(entry, focused)
    elif etype in ("overlayOpen", "overlayClose", "overlay"):
        entry = need("overlay")
        opened = etype == "overlayOpen" or (
            etype == "overlay" and bool(event.get("open", event.get("value"))))
        new_state.setdefault(_bid(entry), {})["open"] = opened
        last = opened
        emit(entry, opened)
    elif etype == "gesture":
        entry = need("gesture")
        kind = event.get("kind") or event.get("value")
        allowed = (entry.get("params") or {}).get("kinds")
        if allowed and kind not in allowed:
            raise FakeAdapterError(f"unknown-gesture-kind: {kind!r}")
        record = {"kind": kind}
        for key in ("point", "delta", "scale", "durationMs"):
            if key in event:
                record[key] = json.loads(json.dumps(event[key]))
        new_state.setdefault(_bid(entry), {})["last"] = record
        last = kind
        emit(entry, kind)
    elif etype == "transition":
        machine = component.get("stateMachine") or {}
        current = (new_state.get("stateMachine") or {}).get(
            "current", machine.get("initial"))
        chosen = None
        for trans in machine.get("transitions") or []:
            if trans.get("from") != current:
                continue
            if event.get("trigger") and trans.get("trigger") != event["trigger"]:
                continue
            if event.get("to") and trans.get("to") != event["to"]:
                continue
            if not _guard_ok(trans.get("guard"), component, new_state):
                continue
            chosen = trans
            break
        if chosen is not None:
            new_state["stateMachine"] = {"current": chosen["to"]}
            last = chosen["to"]
            record = {"event": chosen.get("trigger") or etype,
                      "behavior": "stateMachine", "value": chosen["to"]}
            if chosen.get("animation"):
                record["animation"] = chosen["animation"]
            emitted.append(record)
        else:
            last = current
    elif etype in ("textInsert", "textDelete", "setSelection",
                   "compositionStart", "compositionUpdate",
                   "compositionCommit", "compositionCancel",
                   "clipboard", "undo", "redo", "submit"):
        entry = need("textEdit")
        slot = slot_of(entry)
        if etype == "textInsert":
            put_text(entry, slot, event.get("text", ""))
        elif etype == "textDelete":
            direction = event.get("dir", "backward")
            if direction not in ("backward", "forward"):
                raise FakeAdapterError(
                    f"bad-behavior-event: textDelete dir {direction!r}")
            if slot.get("composing"):
                edit_key(entry, "backspace" if direction == "backward"
                         else "delete")
            else:
                erase_text(entry, slot, direction)
        elif etype == "setSelection":
            pick_range(entry, slot,
                       event.get("start", event.get("caret")),
                       event.get("end", event.get("caret")))
        elif etype == "compositionStart":
            compose_op(entry, slot, "start")
        elif etype == "compositionUpdate":
            compose_op(entry, slot, "update", event.get("text", ""))
        elif etype == "compositionCommit":
            compose_op(entry, slot, "commit", event.get("text"))
        elif etype == "compositionCancel":
            compose_op(entry, slot, "cancel")
        elif etype == "clipboard":
            clip_op(entry, slot, event.get("op"), event.get("text"))
        elif etype in ("undo", "redo"):
            history_op(entry, slot, redo=etype == "redo")
        else:
            send_text(entry, slot)
    elif etype == "key":
        # 键盘事件（独立实现）：back/escape 关可关浮层、tab/shiftTab
        # 移焦点、方向键调值/滚动、enter/space 激活；无对应行为未
        # 消费（emitted 空、state 不变）。overlay 同步同 property
        # 的 toggle select。
        key = event.get("key")
        if key not in ("back", "escape", "tab", "shiftTab", "left",
                       "right", "up", "down", "enter", "space",
                       "backspace", "delete", "home", "end", "selectAll",
                       "copy", "cut", "paste", "undo", "redo"):
            raise FakeAdapterError(
                f"unknown-key: {key!r}（须为 back/escape/tab/shiftTab/"
                "left/right/up/down/enter/space/backspace/delete/home/"
                "end/selectAll/copy/cut/paste/undo/redo）")
        ref = event.get("behavior")

        def find(primitive):
            entry = _lookup(component, ref, primitive)
            return entry if entry is not None \
                and _kind_of(entry) == primitive else None

        def set_overlay(entry, opened, fallback):
            nonlocal last
            new_state.setdefault(_bid(entry), {})["open"] = opened
            prop = entry.get("property")
            if prop:
                for other in _behavior_list(component):
                    if other["primitive"] == "select" \
                            and other.get("property") == prop \
                            and (other.get("params") or {}).get(
                                "mode", "toggle") == "toggle":
                        slot = new_state.setdefault(_bid(other), {})
                        slot["selected"] = opened
                        slot["value"] = opened
            last = opened
            emit(entry, opened, fallback)

        text_entry = find("textEdit")
        if key in ("back", "escape") and text_entry is not None \
                and (new_state.get(_bid(text_entry)) or {}).get("composing"):
            compose_op(text_entry, slot_of(text_entry), "cancel")
        elif key in ("back", "escape"):
            candidates = [find("overlay")] if ref is not None else [
                b for b in _behavior_list(component)
                if b["primitive"] == "overlay"]
            for entry in candidates:
                if entry is None:
                    continue
                slot = new_state.get(_bid(entry)) or {}
                if slot.get("open") and (entry.get("params") or {}).get(
                        "dismissOnBack") is not False:
                    set_overlay(entry, False, "overlayClose")
                    break
        elif key in ("tab", "shiftTab"):
            entry = find("focus")
            if entry is not None:
                order = trapped_order(focus_traversal(component, entry))
                slot = new_state.setdefault(_bid(entry), {})
                if order:
                    if slot.get("focused") not in order:
                        focused = order[0] if key == "tab" else order[-1]
                    else:
                        step = 1 if key == "tab" else -1
                        wrap = (entry.get("params") or {}).get("wrap", True)
                        pos = order.index(slot["focused"]) + step
                        focused = order[pos % len(order)] if wrap else \
                            order[int(_between(pos, 0, len(order) - 1))]
                    slot["focused"] = focused
                    slot["index"] = order.index(focused) \
                        if focused in order else -1
                    last = focused
                    emit(entry, focused,
                         "focusNext" if key == "tab" else "focusPrev")
        elif key in ("left", "right", "up", "down") \
                and text_entry is not None and (
                    key in ("left", "right")
                    or _text_cfg(text_entry)["multiline"]):
            edit_key(text_entry, key)
        elif key in ("left", "right", "up", "down"):
            entry = find("valueDrag")
            if entry is not None:
                params = entry.get("params") or {}
                lo, hi = params.get("min", 0), params.get("max", 1)
                step = params.get("step")
                amount = step if isinstance(step, (int, float)) \
                    and not isinstance(step, bool) and step > 0 \
                    else (hi - lo) / 20
                slot = new_state.setdefault(_bid(entry), {})
                current = slot.get("value", lo)
                if not isinstance(current, (int, float)) \
                        or isinstance(current, bool):
                    current = lo
                value = _snap(
                    float(current)
                    + (amount if key in ("right", "up") else -amount),
                    params)
                slot["value"] = value
                last = value
                emit(entry, value, "value")
            else:
                entry = find("scroll")
                if entry is not None:
                    params = entry.get("params") or {}
                    viewport = params.get("viewport") or (
                        [0, 0] + list(component["designSize"]))
                    item_size = params.get("itemSize")
                    axis = 0 if key in ("left", "right") else 1
                    if isinstance(item_size, list):
                        amount = item_size[axis]
                    elif isinstance(item_size, (int, float)) \
                            and not isinstance(item_size, bool):
                        amount = item_size
                    else:
                        amount = viewport[2 + axis] / 2
                    slot = new_state.setdefault(
                        _bid(entry), {"offset": [0, 0]})
                    offset = list(slot.get("offset") or [0, 0])
                    offset[axis] += amount \
                        if key in ("down", "right") else -amount
                    slot["offset"] = _clamp_offset(params, offset, component)
                    last = list(slot["offset"])
                    emit(entry, last, "scroll")
        elif key in ("backspace", "delete", "home", "end", "selectAll",
                     "copy", "cut", "paste", "undo", "redo"):
            if text_entry is not None:
                edit_key(text_entry, key)
        elif key == "enter" and text_entry is not None \
                and find("overlay") is None:
            edit_key(text_entry, "enter")
        elif key == "space" and text_entry is not None and ref is not None:
            edit_key(text_entry, "space")
        else:  # enter / space
            entry = find("overlay")
            if entry is not None:
                opened = not bool(
                    (new_state.get(_bid(entry)) or {}).get("open"))
                set_overlay(entry, opened,
                            "overlayOpen" if opened else "overlayClose")
            else:
                entry = find("select")
                params = (entry.get("params") or {}) \
                    if entry is not None else {}
                mode = params.get("mode", "toggle")
                if entry is not None and mode in ("toggle", "single"):
                    slot = new_state.setdefault(_bid(entry), {})
                    if mode == "toggle":
                        picked = not bool(slot.get("selected"))
                        slot["selected"] = picked
                        slot["value"] = picked
                        last = picked
                    else:
                        item = params.get(
                            "value", slot.get("value", slot.get("selected")))
                        group = params.get("group")
                        if group:
                            for other in _behavior_list(component):
                                if other is entry \
                                        or other["primitive"] != "select":
                                    continue
                                other_params = other.get("params") or {}
                                if other_params.get("group") == group:
                                    other_slot = new_state.setdefault(
                                        _bid(other), {})
                                    other_slot["selected"] = item if (
                                        "value" not in other_params
                                        or item == other_params["value"]) \
                                        else None
                                    other_slot["value"] = json.loads(
                                        json.dumps(item))
                        slot["selected"] = json.loads(json.dumps(item))
                        slot["value"] = json.loads(json.dumps(item))
                        last = item
                    emit(entry, last, "select")
                else:
                    entry = find("tap")
                    if entry is None:
                        gesture = find("gesture")
                        if gesture is not None and "tap" in (
                                (gesture.get("params") or {}).get("kinds")
                                or []):
                            entry = gesture
                    if entry is not None:
                        new_state.setdefault(
                            _bid(entry), {})["pressed"] = False
                        last = True
                        emit(entry, True, "tap")
    else:
        raise FakeAdapterError(f"unknown-behavior-event: {etype!r}")
    return new_state, emitted, _announce(component, new_state, last)


def _fraction_of(component, entry, slot):
    params = entry.get("params") or {}
    kind = entry["primitive"]
    if kind == "valueDrag":
        lo, hi = params.get("min", 0), params.get("max", 1)
        return _between((slot.get("value", lo) - lo) / (hi - lo), 0.0, 1.0) \
            if hi > lo else 0.0
    if kind == "select":
        return 1.0 if slot.get("selected") not in (False, None, []) else 0.0
    if kind == "overlay":
        return 1.0 if slot.get("open") else 0.0
    if kind == "scroll":
        offset = _clamp_offset(params, slot.get("offset") or [0, 0], component)
        viewport = params.get("viewport") or [0, 0] + list(
            component["designSize"])
        content = params.get("contentSize") or [viewport[2], viewport[3]]
        horizontal = params.get("axis", "vertical") == "horizontal"
        span = (content[0] - viewport[2]) if horizontal else (
            content[1] - viewport[3])
        main = offset[0] if horizontal else offset[1]
        return _between(main / span, 0.0, 1.0) if span > 0 else 0.0
    if _kind_of(entry) == "textEdit":
        text = slot.get("text") or ""
        cap = params.get("maxLength")
        if isinstance(cap, int) and cap > 0:
            return _between(len(text) / cap, 0.0, 1.0)
        return 1.0 if text else 0.0
    if kind == "focus":
        order = params.get("order") or []
        index = slot.get("index", -1)
        return index / (len(order) - 1) if len(order) > 1 and index >= 0 else 0.0
    return 0.0


def _token_if(library, theme, name, layer_id, opacity, token_overrides):
    table = (library.get("tokens") or {}).get(theme) or {}
    if (token_overrides and name in token_overrides) or name in table:
        return _color({"token": name}, library, theme, layer_id, opacity,
                      token_overrides)
    return None


def _range_rects(display, start, end, rect, font_size, align,
                 letter_spacing, line_height):
    """区间 rect（度量桩）：ASCII 0.6em、非 ASCII 1.0em 加字距，
    按换行分行，不自动换行。"""
    start = min(len(display), max(0, start))
    end = min(len(display), max(start, end))
    out, pos = [], 0
    for row, part in enumerate(display.split("\n")):
        line_lo, line_hi = pos, pos + len(part)
        pos = line_hi + 1
        seg_lo, seg_hi = max(start, line_lo), min(end, line_hi)
        if start == end:
            if not (line_lo <= start <= line_hi):
                continue
        elif seg_lo >= seg_hi:
            continue
        widths = [(0.6 if ord(ch) < 128 else 1.0) * font_size
                  + letter_spacing for ch in part]
        line_w = sum(widths)
        origin = rect[0] + (max(0.0, (rect[2] - line_w) / 2)
                            if align == "center" else
                            max(0.0, rect[2] - line_w)
                            if align == "right" else 0.0)
        x = origin + sum(widths[:seg_lo - line_lo])
        w = sum(widths[seg_lo - line_lo:seg_hi - line_lo])
        out.append([round(x, 6), round(rect[1] + row * line_height, 6),
                    round(w, 6), round(line_height, 6)])
        if start == end:
            break
    return out


# ---- 画笔盖印（独立实现，同 BRUSH-MODEL.md 口径） ----
# 参数缺省/序与参考实现同表；步进 spacing*size 补末点；每印固定
# 抽 4 个 LCG 数（1664525/1013904223 mod 2^32）；种子缺省 FNV-1a
# 派生（图层 id|画笔 id|size|全参数，数值 %.6g 格式）。
_BRUSH_DEFAULTS = [
    ("spacing", 0.25), ("scatter", 0.0), ("angleFollow", 1.0),
    ("baseAngle", 0.0), ("angleJitter", 0.0), ("sizeJitter", 0.0),
    ("taperStart", 0.0), ("taperEnd", 0.0), ("speedWidth", 0.0),
    ("pressureWidth", 0.0), ("opacity", 1.0), ("flow", 1.0),
    ("grain", 0.0), ("softness", 0.0), ("glow", 0.0),
    ("stampCount", 1),
]


def _brush_stamps(library, layer, frame, opacity, design_size,
                  actual_size, placement, shift, bbox, theme,
                  token_overrides):
    spec = layer.get("brush") or {}
    if "definition" in spec:
        definition = spec["definition"]
    else:
        definition = next(
            (b for b in library.get("brushes") or []
             if isinstance(b, dict) and b.get("id") == spec.get("ref")),
            None)
        if definition is None:
            raise FakeAdapterError(f"unknown-brush: {spec.get('ref')!r}")
    params = dict(_BRUSH_DEFAULTS)
    params.update(definition.get("params") or {})
    params.update(spec.get("params") or {})
    size = spec.get("size", 16)
    fill = layer.get("fill") or {}
    if ("token" in fill) == ("color" in fill):
        raise FakeAdapterError("bad-brush-paint")
    alpha = opacity * params["opacity"] * params["flow"]
    color = _color(fill, library, theme, layer["id"], alpha,
                   token_overrides)
    shapes = [definition["tipPath"]] if "tipPath" in definition \
        else definition["motif"]["paths"]
    outlines = [_resample(_outline(shape), 32) for shape in shapes]
    shape = layer["shape"]
    stroke = _outline(shape)
    closed = bool(shape.get("closed", True))
    if frame:
        fa, fb, t = frame

        def seed_of(f):
            entry = (f.get("layers") or {}).get(layer["id"]) or {}
            return tuple(entry["seed"]) if "seed" in entry else None

        sa, sb = seed_of(fa), seed_of(fb)
        if sa is not None or sb is not None:
            stroke = [((sa or point)[0]
                       + ((sb or point)[0] - (sa or point)[0]) * t,
                       (sa or point)[1]
                       + ((sb or point)[1] - (sa or point)[1]) * t)
                      for point in stroke]
    segments = []
    total = 0.0
    for i in range(len(stroke) if closed else len(stroke) - 1):
        a, b = stroke[i], stroke[(i + 1) % len(stroke)]
        d = math.dist(a, b)
        segments.append((a, b, d))
        total += d
    step = params["spacing"] * size
    if total == 0:
        positions = [0.0]
    else:
        positions = [i * step for i in range(int(total / step) + 1)]
        if total - positions[-1] > 1e-9:
            positions.append(total)
    if len(positions) * int(params["stampCount"]) > 10000:
        raise FakeAdapterError("brush-stamp-overflow")
    if spec.get("seed") is not None:
        state = spec["seed"] or 0x9E3779B9
    else:
        text = "|".join(
            [str(layer.get("id")), str(definition.get("id")),
             format(size, ".6g")]
            + [format(params[key], ".6g")
               for key, _ in _BRUSH_DEFAULTS])
        state = 2166136261
        for byte in text.encode("utf-8"):
            state = ((state ^ byte) * 16777619) & 0xFFFFFFFF
        state = state or 0x9E3779B9

    def sample(u, key, fallback):
        pts = [(sm["at"], sm[key]) for sm in spec.get("samples") or []
               if isinstance(sm, dict) and key in sm]
        if not pts:
            return fallback
        if u <= pts[0][0]:
            return pts[0][1]
        if u >= pts[-1][0]:
            return pts[-1][1]
        for (a0, v0), (a1, v1) in zip(pts, pts[1:]):
            if a0 <= u <= a1:
                return v0 if a1 == a0 else \
                    v0 + (v1 - v0) * (u - a0) / (a1 - a0)
        return pts[-1][1]

    fx, fy = _mapper(layer, design_size, actual_size, placement, bbox)
    scale = (actual_size[0] / design_size[0]
             + actual_size[1] / design_size[1]) / 2
    commands = []
    seg_idx, acc, index = 0, 0.0, 0
    for s in positions:
        while seg_idx < len(segments) - 1 and acc + segments[seg_idx][2] < s:
            acc += segments[seg_idx][2]
            seg_idx += 1
        if segments:
            a, b, d = segments[seg_idx]
            t = 0.0 if d == 0 else min(1.0, max(0.0, (s - acc) / d))
            cx, cy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            tangent = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) \
                if d else params["baseAngle"]
        else:
            cx, cy = stroke[0]
            tangent = params["baseAngle"]
        u = 0.0 if total == 0 else s / total
        taper = 1.0
        if params["taperStart"] > 0:
            taper = min(taper,
                        math.sqrt(min(1.0, u / params["taperStart"])))
        if params["taperEnd"] > 0:
            taper = min(taper, math.sqrt(
                min(1.0, (1.0 - u) / params["taperEnd"])))
        speed_factor = 1.0 - params["speedWidth"] * 0.7 * min(
            1.0, max(0.0, sample(u, "speed", 0.0) / 800.0))
        pressure_factor = (1.0 - params["pressureWidth"]) \
            + params["pressureWidth"] * min(
                1.0, max(0.0, sample(u, "pressure", 1.0)))
        delta = (tangent - params["baseAngle"] + 180.0) % 360.0 - 180.0
        follow = params["baseAngle"] + delta * params["angleFollow"]
        tx = math.cos(math.radians(tangent))
        ty = math.sin(math.radians(tangent))
        for _ in range(int(params["stampCount"])):
            draws = []
            for _ in range(4):
                state = (1664525 * state + 1013904223) & 0xFFFFFFFF
                draws.append(state / 4294967296.0)
            r_along, r_perp, r_size, r_angle = draws
            off_along = (r_along * 2 - 1) * params["scatter"] * size
            off_perp = (r_perp * 2 - 1) * params["scatter"] * size
            center = (cx + tx * off_along - ty * off_perp,
                      cy + ty * off_along + tx * off_perp)
            factor = min(4.0, max(0.02, taper * speed_factor
                                  * pressure_factor * (
                                      1.0 + (r_size * 2 - 1)
                                      * params["sizeJitter"])))
            stamp_size = size * factor
            angle = follow + (r_angle * 2 - 1) * params["angleJitter"]
            ca = math.cos(math.radians(angle))
            sa = math.sin(math.radians(angle))
            paths = []
            for outline in outlines:
                design = [(center[0] + (x * ca - y * sa) * stamp_size,
                           center[1] + (x * sa + y * ca) * stamp_size)
                          for x, y in outline]
                paths.append(_mapped_points(
                    layer, design_size, actual_size, design, placement,
                    shift, bbox))
            commands.append({
                "op": "brushStamp",
                "brush": definition.get("id"),
                "index": index,
                "center": [round(fx(center[0]) + shift[0], 6),
                           round(fy(center[1]) + shift[1], 6)],
                "size": round(stamp_size * scale, 6),
                "angle": round(angle, 6),
                "paths": paths,
                "color": color,
                "alpha": round(alpha, 6),
                "softness": params["softness"],
                "grain": params["grain"],
                "glow": params["glow"],
                "glowRadius": round(params["glow"] * stamp_size * scale, 6),
            })
            index += 1
    return commands



def evaluate_fake(library, component, state="normal", progress=None,
                  size=None, theme="light", props=None, animation=None,
                  variants=None, components=None, reduced_motion=False,
                  token_overrides=None, behavior_state=None,
                  properties=None, _extra_overrides=None, _stack=()):
    """独立求值：与参考求值器同口径输出归一化命令序列（含 layout/
    scroll clip+virtual/overlay/positionBinding/progressBinding/
    backdropBlur/textEdit placeholder·掩码·caret·selection·组词
    下划线/rootInsets·键盘避让行为状态面）。"""
    design_size = tuple(component["designSize"])
    actual_size = tuple(size) if size else design_size
    sx = actual_size[0] / design_size[0]
    sy = actual_size[1] / design_size[1]
    bstate = _state_with_defaults(component, behavior_state)
    values = {p["id"]: p.get("default")
              for p in component.get("properties") or []}
    values.update(_state_properties(component, bstate))
    values.update(props or {})
    values.update(properties or {})
    given_props = set(props or {}) | set(properties or {})
    edits = {}
    for entry in _behavior_list(component):
        if _kind_of(entry) == "textEdit":
            cfg = _text_cfg(entry)
            if cfg["textLayer"]:
                edits[cfg["textLayer"]] = (
                    entry, cfg, bstate.get(_bid(entry)) or {})
    if progress is None:
        chosen = None
        for anim in component.get("animations") or []:
            if animation is not None and anim.get("id") == animation:
                chosen = anim
                break
            if animation is None and anim.get("progressBinding"):
                chosen = anim
                break
        if chosen is not None and chosen.get("progressBinding"):
            binding = chosen["progressBinding"]
            animation = chosen.get("id")
            if "property" in binding:
                raw = values.get(binding["property"])
                lo, hi = binding.get("min", 0), binding.get("max", 1)
                if isinstance(raw, bool):
                    progress = (1.0 if raw else 0.0) if (lo, hi) == (0, 1) \
                        else _between(
                            (lo + (1.0 if raw else 0.0) * (hi - lo) - lo)
                            / (hi - lo), 0.0, 1.0)
                elif isinstance(raw, (int, float)):
                    progress = _between((raw - lo) / (hi - lo), 0.0, 1.0)
                else:
                    raise FakeAdapterError(
                        f"unknown-progress-property: {binding['property']!r}")
            else:
                entry = _lookup(component, binding.get("behavior"))
                if entry is None:
                    raise FakeAdapterError(
                        f"unknown-progress-behavior: {binding.get('behavior')!r}")
                progress = _fraction_of(
                    component, entry, bstate.get(_bid(entry)) or {})
    if isinstance(components, dict):
        comp_map = dict(components)
    elif components:
        comp_map = {c["id"]: c for c in components}
    else:
        comp_map = {}
    if component.get("id"):
        comp_map.setdefault(component["id"], component)
    stack = _stack or (component.get("id"),)
    frame = None
    if progress is not None:
        anim = next((a for a in component.get("animations") or []
                     if animation is None or a["id"] == animation), None)
        if anim is None:
            raise FakeAdapterError(f"unknown-animation: {animation!r}")
        if reduced_motion and anim.get("reducedMotion") == "final":
            progress = 1.0
        motion = None
        if anim.get("motion"):
            motion = (library.get("motions") or {}).get(anim["motion"])
            if motion is None:
                raise FakeAdapterError(f"unknown-motion: {anim['motion']}")
        p = _ease(motion, min(1.0, max(0.0, progress)))
        frames = sorted(anim["keyframes"], key=lambda f: f["at"])
        if p <= frames[0]["at"]:
            frame = (frames[0], frames[0], 0.0)
        elif p >= frames[-1]["at"]:
            frame = (frames[-1], frames[-1], 0.0)
        else:
            for a, b in zip(frames, frames[1:]):
                if a["at"] <= p <= b["at"]:
                    frame = (a, b, (p - a["at"]) / (b["at"] - a["at"]))
                    break
    merged = _effective_layers(component, state, variants, _extra_overrides)
    for _layer in merged:
        validate_layer_common(_layer)
    placements = {}
    for entry in _behavior_list(component):
        if entry["primitive"] == "layout":
            placements.update(layout_rects(component, entry,
                                           size=actual_size))
    shifts, clips, hidden, deferred = {}, [], set(), []
    for entry in _behavior_list(component):
        params = entry.get("params") or {}
        slot = bstate.get(_bid(entry)) or {}
        if entry["primitive"] == "scroll":
            offset = _clamp_offset(params, slot.get("offset") or [0, 0],
                                   component)
            items = list(params.get("items") or [])
            shown = items
            if params.get("virtual", bool(params.get("itemSize")
                                           and params.get("itemCount"))):
                lo_i, hi_i = scroll_visible_range(component, entry, offset)
                shown = items[lo_i:hi_i]
                hidden.update(set(items) - set(shown))
            for lid in shown:
                dx, dy = shifts.get(lid, (0.0, 0.0))
                shifts[lid] = (dx - offset[0] * sx, dy - offset[1] * sy)
            viewport = params.get("viewport") or [0, 0, design_size[0],
                                                   design_size[1]]
            clips.append((set(shown), [round(viewport[0] * sx, 6),
                                       round(viewport[1] * sy, 6),
                                       round(viewport[2] * sx, 6),
                                       round(viewport[3] * sy, 6)]))
        elif entry["primitive"] == "overlay":
            content = list(params.get("content") or [])
            if slot.get("open"):
                deferred.extend(lid for lid in content
                                if lid not in deferred)
            else:
                hidden.update(content)
    hidden -= set(deferred)
    for layer in merged:
        binding = layer.get("positionBinding")
        if not binding:
            continue
        raw = values.get(binding.get("property"))
        lo, hi = binding.get("min", 0), binding.get("max", 1)
        if isinstance(raw, bool):
            fraction = 1.0 if raw else 0.0
        elif isinstance(raw, (int, float)):
            fraction = _between((raw - lo) / (hi - lo), 0.0, 1.0)
        else:
            raise FakeAdapterError(
                f"unknown-position-property: {binding.get('property')!r}")
        points, closed = _polyline(component, binding.get("pathLayer"))
        target = _at_fraction(points, closed, fraction)
        bbox = _bbox_of(layer)
        if bbox is None:
            continue
        placement = placements.get(layer["id"])
        if placement is not None:
            dx = target[0] * sx - (placement[0] + placement[2] / 2)
            dy = target[1] * sy - (placement[1] + placement[3] / 2)
        else:
            dx = (target[0] - (bbox[0] + bbox[2] / 2)) * sx
            dy = (target[1] - (bbox[1] + bbox[3] / 2)) * sy
        old = shifts.get(layer["id"], (0.0, 0.0))
        shifts[layer["id"]] = (old[0] + dx, old[1] + dy)
    grouped = []
    for layer in merged:
        if layer.get("visible") is False or layer["id"] in hidden:
            grouped.append((layer["id"], []))
            continue
        commands = []
        placement = placements.get(layer["id"])
        shift = shifts.get(layer["id"], (0.0, 0.0))
        bbox = _bbox_of(layer)
        opacity = layer.get("opacity", 1)
        if frame:
            fa, fb, t = frame

            def side_opacity(f):
                spec = (f.get("layers") or {}).get(layer["id"]) or {}
                if "opacity" in spec:
                    return spec["opacity"]
                return 0.0 if spec.get("born") == "fade" else opacity

            opacity = side_opacity(fa) + (side_opacity(fb)
                                          - side_opacity(fa)) * t
        kind = layer["kind"]
        if kind == "path" and "brush" in layer:
            commands.extend(_brush_stamps(
                library, layer, frame, opacity, design_size, actual_size,
                placement, shift, bbox, theme, token_overrides))
        elif kind == "path":
            rest = _resample(_outline(layer["shape"]))
            if frame:
                fa, fb, t = frame

                def side_points(f):
                    spec = (f.get("layers") or {}).get(layer["id"]) or {}
                    if "seed" in spec:
                        return [tuple(spec["seed"])] * len(rest)
                    return rest

                pa, pb = side_points(fa), side_points(fb)
                design_pts = [(a[0] + (b[0] - a[0]) * t,
                               a[1] + (b[1] - a[1]) * t)
                              for a, b in zip(pa, pb)]
            else:
                design_pts = rest
            scaled = _mapped_points(layer, design_size, actual_size,
                                    design_pts, placement, shift, bbox)
            scale = _span_ratio(design_pts, scaled, (sx, sy))
            if layer.get("shadow"):
                commands.append(_shadow_cmd(
                    scaled, layer["shadow"], library, theme, layer["id"],
                    opacity, token_overrides, scale))
            _paint_cmds(commands, scaled, layer, library, theme, opacity,
                        token_overrides, scale,
                        fill=layer.get("fill"), stroke=layer.get("stroke"))
        elif kind == "text":
            style = (library.get("textStyles") or {}).get(layer.get("style"))
            if style is None:
                raise FakeAdapterError(
                    f"unknown-text-style: {layer.get('style')}")
            rect = _mapped_rect(layer, design_size, actual_size,
                                layer["rect"], placement, shift, bbox)
            font_scale = rect[3] / layer["rect"][3] if layer["rect"][3] else sy
            if layer.get("shadow"):
                commands.append(_shadow_cmd(
                    _rect_ring(rect), layer["shadow"], library, theme,
                    layer["id"], opacity, token_overrides, (sx, sy)))
            paint = layer.get("fill")
            if paint is None and style.get("colorToken"):
                paint = {"token": style["colorToken"]}
            text = values.get(layer.get("bind"), layer.get("text", ""))
            font_size = round(layer.get("fontSize", style["fontSize"])
                              * font_scale, 6)
            color = _color(paint or {"color": "#000000FF"}, library,
                           theme, layer["id"], opacity, token_overrides)
            edit = edits.get(layer["id"])
            is_placeholder = False
            if edit is not None:
                entry, cfg, slot = edit
                given_state = isinstance(behavior_state, dict) and \
                    isinstance(behavior_state.get(_bid(entry)), dict) and \
                    "text" in behavior_state[_bid(entry)]
                if given_state:
                    text = slot.get("text", "")
                elif entry.get("property") in given_props:
                    text = values.get(entry["property"], "")
                else:
                    text = slot.get("text", "")
                text = "" if text is None else str(text)
                if not text and not slot.get("composing") \
                        and cfg["placeholder"]:
                    is_placeholder = True
                    shown = cfg["placeholder"]
                    color = _token_if(library, theme, "placeholder",
                                      layer["id"], opacity,
                                      token_overrides) or _token_if(
                        library, theme, "muted", layer["id"], opacity,
                        token_overrides) or _fade(color, 0.5)
                elif cfg["inputType"] == "password":
                    shown = "•" * len(text)
                else:
                    shown = text
            else:
                shown = "" if text is None else str(text)
            command = {
                "op": "drawText", "text": shown, "rect": rect,
                "fontSize": font_size, "color": color,
                "align": layer.get("align", "left")}
            if is_placeholder:
                command["placeholder"] = True
            if "letterSpacing" in style:
                command["letterSpacing"] = round(
                    style["letterSpacing"] * font_scale, 6)
            if "overflow" in layer:
                command["overflow"] = layer["overflow"]
            if "maxLines" in layer:
                command["maxLines"] = layer["maxLines"]
            commands.append(command)
            if edit is not None:
                entry, cfg, slot = edit
                spacing = command.get("letterSpacing", 0)
                line_h = font_size * style.get("lineHeight", 1.25)
                align = layer.get("align", "left")
                base = "" if is_placeholder else shown
                lo = slot.get("selStart", slot.get("caret", 0))
                hi = slot.get("selEnd", slot.get("caret", 0))
                if not is_placeholder and isinstance(lo, int) \
                        and isinstance(hi, int) and hi > lo:
                    sel_color = _token_if(
                        library, theme, "selection", layer["id"], opacity,
                        token_overrides) or _fade(color, 0.35)
                    for seg in _range_rects(base, lo, hi, rect, font_size,
                                            align, spacing, line_h):
                        commands.append({"op": "selectionRect",
                                         "rect": seg, "color": sel_color})
                comp = slot.get("composing")
                if comp and not is_placeholder:
                    under = _token_if(library, theme, "caret", layer["id"],
                                      opacity, token_overrides) or color
                    for seg in _range_rects(
                            base, comp.get("start", 0), comp.get("end", 0),
                            rect, font_size, align, spacing, line_h):
                        commands.append({
                            "op": "compositionUnderline",
                            "rect": [seg[0], round(seg[1] + seg[3] - 2, 6),
                                     seg[2], 2],
                            "color": under})
                focus_slot = {}
                for other in _behavior_list(component):
                    if _kind_of(other) == "focus":
                        focus_slot = bstate.get(_bid(other)) or {}
                states = [state] if isinstance(state, str) else list(
                    state or ["normal"])
                if "focused" in states \
                        or focus_slot.get("focused") == layer["id"] \
                        or slot.get("focused") or comp:
                    caret = 0 if is_placeholder else slot.get("caret", 0)
                    if not isinstance(caret, int) \
                            or isinstance(caret, bool):
                        caret = len(base)
                    caret_color = _token_if(
                        library, theme, "caret", layer["id"], opacity,
                        token_overrides) or color
                    for seg in _range_rects(base, caret, caret, rect,
                                            font_size, align, spacing,
                                            line_h):
                        commands.append({
                            "op": "caretRect",
                            "rect": [seg[0], seg[1],
                                     round(max(1.0, font_size * 0.08), 6),
                                     seg[3]],
                            "color": caret_color})
        elif kind == "image":
            if "imageDraw" not in CAPABILITIES:
                raise FakeAdapterError("capability-missing: imageDraw")
            rect = _mapped_rect(layer, design_size, actual_size,
                                layer["rect"], placement, shift, bbox)
            if layer.get("shadow"):
                commands.append(_shadow_cmd(
                    _rect_ring(rect), layer["shadow"], library, theme,
                    layer["id"], opacity, token_overrides, (sx, sy)))
            commands.append({
                "op": "drawImage", "asset": layer["asset"], "rect": rect,
                "fit": layer.get("fit", "cover"),
                "opacity": round(opacity, 6)})
        elif kind == "icon":
            icon = (library.get("icons") or {}).get(layer.get("icon"))
            if icon is None:
                raise FakeAdapterError(f"unknown-icon: {layer.get('icon')}")
            view_w, view_h = icon["viewBox"]
            rx, ry, rw, rh = layer["rect"]
            for icon_layer in icon.get("layers") or []:
                validate_layer_common(icon_layer)
                _icon_start = len(commands)
                icon_opacity = opacity * icon_layer.get("opacity", 1)
                design_pts = [(rx + x / view_w * rw, ry + y / view_h * rh)
                              for x, y in _resample(
                                  _outline(icon_layer["shape"]))]
                scaled = _mapped_points(layer, design_size, actual_size,
                                        design_pts, placement, shift, bbox)
                scale = _span_ratio(design_pts, scaled, (sx, sy))
                shadow = layer.get("shadow") or icon_layer.get("shadow")
                if shadow:
                    commands.append(_shadow_cmd(
                        scaled, shadow, library, theme, layer["id"],
                        icon_opacity, token_overrides, scale))
                _paint_cmds(commands, scaled, layer, library, theme,
                            icon_opacity, token_overrides, scale,
                            fill=layer.get("fill") or icon_layer.get("fill"),
                            stroke=layer.get("stroke")
                            or icon_layer.get("stroke"))
                _stamp_blend(commands, icon_layer.get("blend"),
                             _icon_start)
        elif kind == "instance":
            target_id = layer.get("component")
            if target_id in stack:
                raise FakeAdapterError(
                    "instance-cycle: " + " -> ".join(
                        [str(s) for s in stack] + [str(target_id)]))
            target = comp_map.get(target_id)
            if target is None:
                raise FakeAdapterError(
                    f"unknown-instance-component: {target_id}")
            rect = _mapped_rect(layer, design_size, actual_size,
                                layer["rect"], placement, shift, bbox)
            if layer.get("shadow"):
                commands.append(_shadow_cmd(
                    _rect_ring(rect), layer["shadow"], library, theme,
                    layer["id"], opacity, token_overrides, (sx, sy)))
            child = evaluate_fake(
                library, target, state=layer.get("state", "normal"),
                size=(rect[2], rect[3]), theme=theme,
                props=layer.get("properties"), variants=layer.get("variants"),
                components=comp_map, reduced_motion=reduced_motion,
                token_overrides=token_overrides,
                _extra_overrides=layer.get("overrides"),
                _stack=stack + (target_id,))
            for command in child:
                command = json.loads(json.dumps(command))
                if "points" in command:
                    command["points"] = [
                        [round(x + rect[0], 6), round(y + rect[1], 6)]
                        for x, y in command["points"]]
                if "paths" in command:
                    command["paths"] = [
                        [[round(x + rect[0], 6), round(y + rect[1], 6)]
                         for x, y in sub] for sub in command["paths"]]
                if "center" in command:
                    command["center"] = [
                        round(command["center"][0] + rect[0], 6),
                        round(command["center"][1] + rect[1], 6)]
                if "rect" in command:
                    command["rect"] = [
                        round(command["rect"][0] + rect[0], 6),
                        round(command["rect"][1] + rect[1], 6),
                        command["rect"][2], command["rect"][3]]
                if opacity != 1:
                    for key in ("fill", "stroke", "color", "tint"):
                        if key in command:
                            command[key] = _fade(command[key], opacity)
                    for stop in command.get("stops") or []:
                        stop["color"] = _fade(stop["color"], opacity)
                    if "opacity" in command:
                        command["opacity"] = round(
                            command["opacity"] * opacity, 6)
                    if "alpha" in command:
                        command["alpha"] = round(
                            command["alpha"] * opacity, 6)
                commands.append(command)
        else:
            raise FakeAdapterError(f"未知图层 kind：{kind!r}")
        _stamp_blend(commands, layer.get("blend"))
        grouped.append((layer["id"], commands))
    deferred_set = set(deferred)
    entries = [(lid, cmds) for lid, cmds in grouped
               if lid not in deferred_set]
    by_id = dict(grouped)
    entries += [(lid, by_id.get(lid, [])) for lid in deferred]
    for item_ids, clip_rect in clips:
        indices = [i for i, (lid, cmds) in enumerate(entries)
                   if lid in item_ids and cmds]
        if not indices:
            continue
        entries.insert(indices[-1] + 1, (None, [{"op": "clipEnd"}]))
        entries.insert(indices[0], (None, [{"op": "clipRect",
                                            "rect": clip_rect}]))
    commands = [command for _, cmds in entries for command in cmds]
    if len(stack) <= 1 and isinstance(library.get("root"), dict):
        root = library["root"]
        root_state = bstate.get("root") or {}
        if not isinstance(root_state, dict):
            root_state = {}
        head = []
        if "insets" in root or "insets" in root_state:
            merged_insets = {**(root.get("insets") or {}),
                             **(root_state.get("insets") or {})}
            head.append({
                "op": "rootInsets",
                "insets": {side: round(merged_insets.get(side, 0), 6)
                           if isinstance(merged_insets.get(side, 0),
                                         (int, float))
                           and not isinstance(merged_insets.get(side, 0),
                                              bool)
                           else merged_insets.get(side, 0)
                           for side in ("top", "bottom", "left", "right")},
                "keyboardAvoidance": root.get("keyboardAvoidance",
                                              "resize"),
                "darkMode": root.get("darkMode", "follow")})
        kb = root_state.get("keyboardHeight", 0)
        if not isinstance(kb, (int, float)) or isinstance(kb, bool) \
                or kb < 0:
            kb = 0
        mode = root.get("keyboardAvoidance", "resize")
        if kb > 0 and mode == "resize":
            head.append({"op": "rootResize",
                         "keyboardHeight": round(kb, 6),
                         "width": round(actual_size[0], 6),
                         "height": round(max(0.0, actual_size[1] - kb), 6)})
        elif kb > 0 and mode == "pan":
            head.append({"op": "rootPan", "dy": round(-kb, 6),
                         "keyboardHeight": round(kb, 6)})
            for command in commands:
                if "points" in command:
                    command["points"] = [[x, round(y - kb, 6)]
                                         for x, y in command["points"]]
                if "paths" in command:
                    command["paths"] = [
                        [[x, round(y - kb, 6)] for x, y in sub]
                        for sub in command["paths"]]
                if "center" in command:
                    command["center"] = [
                        command["center"][0],
                        round(command["center"][1] - kb, 6)]
                if "rect" in command:
                    command["rect"] = [command["rect"][0],
                                       round(command["rect"][1] - kb, 6),
                                       command["rect"][2],
                                       command["rect"][3]]
        commands = head + commands
    return commands


def run(package_path, component_id, **kwargs):
    package = load_library(package_path)
    comp = package["components"][component_id]
    kwargs.setdefault("components", package["components"])
    return {
        "adapter": ADAPTER_ID,
        "component": component_id,
        "commands": evaluate_fake(package["library"], comp, **kwargs),
        "capabilityReport": capability_report(package["library"]),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="假适配器探针")
    parser.add_argument("path")
    parser.add_argument("component")
    parser.add_argument("--state", default="normal",
                        help="单状态或逗号分隔状态列表")
    parser.add_argument("--variant", action="append", default=[],
                        help="轴=值，可重复")
    parser.add_argument("--progress", type=float, default=None)
    parser.add_argument("--size", default=None)
    parser.add_argument("--theme", default="light")
    args = parser.parse_args(argv)
    size = None
    if args.size:
        w, h = args.size.lower().split("x")
        size = (float(w), float(h))
    states = [x for x in args.state.split(",") if x]
    result = run(args.path, args.component,
                 state=states[0] if len(states) == 1 else states,
                 progress=args.progress, size=size, theme=args.theme,
                 variants=dict(kv.split("=", 1) for kv in args.variant))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
