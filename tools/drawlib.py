#!/usr/bin/env python3
"""drawlib 中立模型工具：校验、规范化、完整性校验、参考求值、命中、迁移。

只依赖 Python 标准库。模型语义见 ../model/schema.md。
schema 接受 drawlib/1、drawlib/1.1、drawlib/1.2 与 drawlib/1.3
（P3 文本编辑/组词/根 inset/键盘避让状态面）。
求值口径：
- 路径锚点+贝塞尔展平后按弧长重采样 N=64（闭合），起始点为首锚点；
- 种子帧所有顶点=seed，进度 p 先经动效缓动再线性插值顶点；
- 覆盖序：基础 < 变体 < 状态（列表按 normal<hover<focused<pressed<
  selected<disabled 合并）< 动画关键帧；实例 overrides 优先于母版；
- 无 constraints 时实际尺寸非等比缩放；有 constraints 时按锚点/拉伸区
  逐轴映射（拉伸区内拉伸区外保形，锚单边保偏移与尺寸、双边拉伸、
  无边居中跟随）；字号随文字 rect 高度比缩放，描边宽随两轴均值缩放；
  opacity 乘入颜色 alpha；
- 渐变发 fillGradient、阴影在填充前发 shadowPath，stops/阴影色令牌
  解析后精确值；instance/icon 递归展开变换到 rect；
- 令牌按主题族解析（引用方令牌表优先），缺失具名报错。
"""
import argparse
import copy
import json
import math
import os
import re
import sys

SCHEMA = "drawlib/1"
SCHEMA_11 = "drawlib/1.1"
SCHEMA_12 = "drawlib/1.2"
SCHEMA_LATEST = "drawlib/1.3"
SCHEMA_ORDER = [SCHEMA, SCHEMA_11, SCHEMA_12, SCHEMA_LATEST]
SCHEMAS = set(SCHEMA_ORDER)
RESAMPLE_N = 64
CAPABILITY_IDS = {
    "pathFill", "pathStroke", "textDraw", "imageDraw", "hitShape",
    "animationKeyframe", "semantics", "backdropBlur", "imeComposition",
    "gradientFill", "shadow", "pathClip", "scrollVirtualization",
    "focusOrder", "reducedMotionSignal", "windowInsets",
    "nestedInstance", "variantAxis", "iconDraw", "semanticBridge",
    "layoutContainer", "scroll", "focusTraversal", "selection",
    "valueDrag", "pathScrub", "gesture", "overlay", "stateMachine",
    "progressBinding", "textEdit", "clipboard", "rootInsets",
    "keyboardAvoidance", "brushStamp", "radialGradient",
    "strokeStyle",
}
# 画笔（加性扩展，不升 schema 大版本；口径见 BRUSH-MODEL.md）
BRUSH_PACK_SCHEMA = "drawbrush/1"
BRUSH_TIP_N = 32          # 笔尖轮廓重采样点数
BRUSH_MAX_STAMPS = 10000  # 单笔画盖印上限，超限具名拒绝
# 参数名 -> (缺省, 下限, 上限)；stampCount 为整数另查
BRUSH_PARAM_SPEC = {
    "spacing": (0.25, 0.02, 4.0),       # 步进 = spacing * size（逻辑单位）
    "scatter": (0.0, 0.0, 2.0),         # 散布半径，size 的倍数
    "angleFollow": (1.0, 0.0, 1.0),     # 0=固定 baseAngle，1=跟随切线
    "baseAngle": (0.0, -360.0, 360.0),  # 度
    "angleJitter": (0.0, 0.0, 180.0),   # 度，均匀抖动半幅
    "sizeJitter": (0.0, 0.0, 1.0),      # 相对大小抖动半幅
    "taperStart": (0.0, 0.0, 1.0),      # 起笔渐细占弧长比例
    "taperEnd": (0.0, 0.0, 1.0),        # 收笔渐细占弧长比例
    "speedWidth": (0.0, -1.0, 1.0),     # 正=快则细，负=快则粗
    "pressureWidth": (0.0, 0.0, 1.0),   # 压感调宽强度
    "opacity": (1.0, 0.0, 1.0),
    "flow": (1.0, 0.0, 1.0),            # 单印流量（alpha 乘子）
    "grain": (0.0, 0.0, 1.0),           # 颗粒感（渲染面）
    "softness": (0.0, 0.0, 1.0),        # 软边（渲染面）
    "glow": (0.0, 0.0, 1.0),            # 发光（渲染面，半径=glow*印宽）
    "stampCount": (1, 1, 16),           # 每步进盖印数（喷枪/颗粒）
}
BRUSH_PARAM_ORDER = list(BRUSH_PARAM_SPEC)
SEMANTIC_ROLES = {
    "button", "switch", "slider", "text", "image", "container",
    "checkbox", "radio", "tab", "listItem", "list", "custom", "textbox",
}
# 状态合并序：列表状态按此序依次覆盖（后者优先）
STATE_ORDER = ["normal", "hover", "focused", "pressed", "selected",
               "expanded", "disabled"]
STATE_SET = set(STATE_ORDER)
LAYER_KINDS = {"path", "text", "image", "instance", "icon"}
OVERFLOW_MODES = {"ellipsis", "clip", "wrap", "shrink"}
# 图层混合模式（加性扩展）：缺省 normal，命令带 blend 键仅非 normal
BLEND_MODES = {"normal", "multiply", "screen", "overlay"}
# 不混合的命令（阴影/毛玻璃/文本编辑 chrome 恒 normal）
NO_BLEND_OPS = {"shadowPath", "backdropBlur", "selectionRect",
                "compositionUnderline", "caretRect"}
BORN_MODES = {"seed", "clip", "fade"}
REDUCED_MOTION_MODES = {"final", "none"}
# 已知行为原语 id（完整性未接线判定以目标声明 target_primitives 为准，
# 此表只用于无目标信息时具名未知原语警告）
BEHAVIOR_PRIMITIVES = {
    "tap", "press", "focus", "layout", "scroll", "select", "valueDrag",
    "gesture", "overlay", "rootContainer", "textEdit",
    "drag", "input",  # legacy：input 映射 textEdit（P3），不再未接线
}
# 行为条目 id 缺省取 primitive；同组件内唯一
BEHAVIOR_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
ANCHOR_KEYS = {"left", "right", "top", "bottom"}
SHAPE_TYPES = {"path", "roundRect", "ellipse"}
ANCHOR_TYPES = {"corner", "smooth", "symmetric"}
PROPERTY_TYPES = {"text", "number", "boolean", "colorToken", "enum", "image", "icon"}
ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")


class DrawlibError(Exception):
    """具名错误：code 供机器判定，message 供人读。"""

    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# ---------------------------------------------------------------- 加载

def load_library(path):
    """读目录包：<path>/library.json + components/<id>.json。

    返回 {"library": ..., "components": {id: 组件}, "path": path}。
    """
    lib_file = os.path.join(path, "library.json")
    with open(lib_file, encoding="utf-8") as f:
        library = json.load(f)
    components = {}
    for cid in library.get("components", []):
        comp_file = os.path.join(path, "components", cid + ".json")
        with open(comp_file, encoding="utf-8") as f:
            components[cid] = json.load(f)
    return {"library": library, "components": components, "path": path}


def _comp_items(components):
    if components is None:
        return []
    if isinstance(components, dict):
        return list(components.values())
    return list(components)


# ---------------------------------------------------------------- 规范化

def _canonical_value(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        r = round(v, 3)
        return 0.0 if r == 0 else r
    if isinstance(v, dict):
        return {k: _canonical_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_canonical_value(x) for x in v]
    return v


def canonicalize(obj):
    """规范化 JSON 文本：键序固定、浮点 3 位、紧凑分隔、未知字段保留。幂等。"""
    return json.dumps(_canonical_value(obj), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=False)


# ---------------------------------------------------------------- 校验

def _issue(code, path, message):
    return {"code": code, "severity": "error", "path": path, "message": message}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_point(v):
    return isinstance(v, list) and len(v) == 2 and all(_is_num(x) for x in v)


def _is_rect(v):
    return isinstance(v, list) and len(v) == 4 and all(_is_num(x) for x in v)


def _check_color_value(value, path, issues):
    if not (isinstance(value, str) and COLOR_RE.match(value)):
        issues.append(_issue("bad-color", path,
                             f"颜色须为 #RRGGBB 或 #RRGGBBAA：{value!r}"))


def _check_gradient(gradient, path, issues):
    if not isinstance(gradient, dict):
        issues.append(_issue("bad-gradient", path, "gradient 须为对象"))
        return
    gtype = gradient.get("type", "linear")
    if gtype not in ("linear", "radial"):
        issues.append(_issue("bad-gradient-type", path + ".type",
                             f"渐变 type 须为 linear/radial：{gtype!r}"))
    if gtype == "linear" and not _is_num(gradient.get("angle", 0)):
        issues.append(_issue("bad-gradient-angle", path + ".angle",
                             "渐变 angle 须为数值（度，0=左到右，90=上到下）"))
    if gtype == "radial":
        center = gradient.get("center", [0.5, 0.5])
        if not (_is_point(center)
                and all(0 <= v <= 1 for v in center)):
            issues.append(_issue(
                "bad-gradient-center", path + ".center",
                f"径向渐变 center 须为 [0..1,0..1] 包围盒相对坐标：{center!r}"))
        radius = gradient.get("radius", 0.5)
        if not (_is_num(radius) and 0 < radius <= 4):
            issues.append(_issue(
                "bad-gradient-radius", path + ".radius",
                f"径向渐变 radius 须在 (0,4]（包围盒长边比例）：{radius!r}"))
    stops = gradient.get("stops")
    if not (isinstance(stops, list) and len(stops) >= 2):
        issues.append(_issue("bad-gradient-stops", path + ".stops",
                             "渐变 stops 须为至少 2 个停靠点"))
        return
    if len(stops) > 8:
        issues.append(_issue("gradient-stops-too-many", path + ".stops",
                             f"渐变 stops 至多 8 个（内核停靠表上限）：{len(stops)}"))
    ats = []
    for i, stop in enumerate(stops):
        spath = f"{path}.stops[{i}]"
        if not isinstance(stop, dict):
            issues.append(_issue("bad-gradient-stop", spath, "停靠点须为对象"))
            continue
        at = stop.get("at")
        if not (_is_num(at) and 0 <= at <= 1):
            issues.append(_issue("bad-gradient-stop-at", spath + ".at",
                                 "停靠点 at 须在 0..1"))
        else:
            ats.append(at)
        has_token, has_color = "token" in stop, "color" in stop
        if has_token == has_color:
            issues.append(_issue("gradient-stop-token-xor-color", spath,
                                 "停靠点须恰有 token 或 color 之一"))
        if has_token and not (isinstance(stop["token"], str) and stop["token"]):
            issues.append(_issue("bad-gradient-stop-token", spath + ".token",
                                 "停靠点 token 须为非空字符串"))
        if has_color:
            _check_color_value(stop["color"], spath + ".color", issues)
    if ats != sorted(ats):
        issues.append(_issue("gradient-stops-not-ascending", path + ".stops",
                             "渐变 stops 的 at 须升序"))


def _check_paint(paint, path, issues, need_width=False):
    if not isinstance(paint, dict):
        issues.append(_issue("paint-not-object", path, "填充/描边须为对象"))
        return
    kinds = [k for k in ("token", "color", "gradient", "backdrop")
             if k in paint]
    if len(kinds) != 1:
        issues.append(_issue("paint-token-xor-color", path,
                             "填充/描边须恰有 token/color/gradient/backdrop 之一"))
    if "backdrop" in paint:
        backdrop = paint["backdrop"]
        if not isinstance(backdrop, dict):
            issues.append(_issue("bad-backdrop", path + ".backdrop",
                                 "backdrop 须为对象 {blur, token|color, opacity?}"))
        else:
            if not (_is_num(backdrop.get("blur")) and backdrop["blur"] >= 0):
                issues.append(_issue("bad-backdrop-blur",
                                     path + ".backdrop.blur",
                                     "backdrop blur 须为非负数"))
            has_token, has_color = "token" in backdrop, "color" in backdrop
            if has_token == has_color:
                issues.append(_issue("backdrop-token-xor-color",
                                     path + ".backdrop",
                                     "backdrop 须恰有 token 或 color 之一"))
            if has_token and not (isinstance(backdrop["token"], str)
                                  and backdrop["token"]):
                issues.append(_issue("bad-backdrop-token",
                                     path + ".backdrop.token",
                                     "backdrop token 须为非空字符串"))
            if has_color:
                _check_color_value(backdrop["color"],
                                   path + ".backdrop.color", issues)
            if "opacity" in backdrop and not (
                    _is_num(backdrop["opacity"])
                    and 0 <= backdrop["opacity"] <= 1):
                issues.append(_issue("bad-backdrop-opacity",
                                     path + ".backdrop.opacity",
                                     "backdrop opacity 须在 0..1"))
    if "token" in paint and not (isinstance(paint["token"], str)
                                 and paint["token"]):
        issues.append(_issue("bad-paint-token", path + ".token",
                             "paint token 须为非空字符串"))
    if "color" in paint:
        _check_color_value(paint["color"], path + ".color", issues)
    if "gradient" in paint:
        _check_gradient(paint["gradient"], path + ".gradient", issues)
    if need_width and not (_is_num(paint.get("width")) and paint["width"] > 0):
        issues.append(_issue("bad-stroke-width", path + ".width",
                             "描边 width 须为正数"))
    # C4 描边样式（加性）：dash{on,off,offset?}/cap/join/align，
    # 缺省 butt/miter/center/实线；只许出现在 stroke paint。
    style_keys = [k for k in ("dash", "cap", "join", "align") if k in paint]
    if style_keys and not need_width:
        issues.append(_issue("stroke-style-on-fill", path,
                             "描边样式 dash/cap/join/align 只许在 stroke："
                             + "/".join(style_keys)))
    if "dash" in paint:
        dash = paint["dash"]
        if not (isinstance(dash, dict) and _is_num(dash.get("on"))
                and dash["on"] > 0 and _is_num(dash.get("off"))
                and dash["off"] >= 0
                and _is_num(dash.get("offset", 0))):
            issues.append(_issue(
                "bad-stroke-dash", path + ".dash",
                f"虚线 dash 须为 {{on>0,off>=0,offset?}}：{dash!r}"))
    if paint.get("cap", "butt") not in ("butt", "round", "square"):
        issues.append(_issue("bad-stroke-cap", path + ".cap",
                             f"描边端点 cap 须为 butt/round/square：{paint.get('cap')!r}"))
    if paint.get("join", "miter") not in ("miter", "round", "bevel"):
        issues.append(_issue("bad-stroke-join", path + ".join",
                             f"描边连接 join 须为 miter/round/bevel：{paint.get('join')!r}"))
    if paint.get("align", "center") not in ("center", "inside", "outside"):
        issues.append(_issue("bad-stroke-align", path + ".align",
                             f"描边对齐 align 须为 center/inside/outside：{paint.get('align')!r}"))


def _check_shadow(shadow, path, issues):
    if not isinstance(shadow, dict):
        issues.append(_issue("bad-shadow", path, "shadow 须为对象"))
        return
    for field in ("dx", "dy", "blur"):
        if not _is_num(shadow.get(field)):
            issues.append(_issue("bad-shadow", f"{path}.{field}",
                                 f"阴影 {field} 须为数值"))
    if _is_num(shadow.get("blur")) and shadow["blur"] < 0:
        issues.append(_issue("bad-shadow-blur", path + ".blur",
                             "阴影 blur 须非负"))
    has_token, has_color = "token" in shadow, "color" in shadow
    if has_token == has_color:
        issues.append(_issue("shadow-token-xor-color", path,
                             "阴影须恰有 token 或 color 之一"))
    if has_color:
        _check_color_value(shadow["color"], path + ".color", issues)
    if "opacity" in shadow and not (_is_num(shadow["opacity"])
                                    and 0 <= shadow["opacity"] <= 1):
        issues.append(_issue("bad-shadow-opacity", path + ".opacity",
                             "阴影 opacity 须在 0..1"))


def _check_constraints(constraints, path, issues, design_size=None):
    if not isinstance(constraints, dict):
        issues.append(_issue("bad-constraints", path, "constraints 须为对象"))
        return
    anchor = constraints.get("anchor")
    if anchor is not None:
        if not isinstance(anchor, dict):
            issues.append(_issue("bad-constraints-anchor", path + ".anchor",
                                 "anchor 须为对象"))
        else:
            for key, value in anchor.items():
                if key not in ANCHOR_KEYS:
                    issues.append(_issue(
                        "bad-constraints-anchor", path + ".anchor",
                        f"anchor 未知边：{key}（须为 left/right/top/bottom）"))
                elif not isinstance(value, bool):
                    issues.append(_issue(
                        "bad-constraints-anchor", f"{path}.anchor.{key}",
                        "anchor 边须为布尔"))
    for axis, limit in (("stretchX", 0), ("stretchY", 1)):
        stretch = constraints.get(axis)
        if stretch is None:
            continue
        if not (_is_point(stretch) and stretch[0] < stretch[1]):
            issues.append(_issue("bad-constraints-stretch", f"{path}.{axis}",
                                 f"{axis} 须为 [a,b] 且 a<b（设计坐标区间）"))
        elif design_size and _is_point(design_size) and (
                stretch[0] < 0 or stretch[1] > design_size[limit]):
            issues.append(_issue(
                "constraints-stretch-out-of-bounds", f"{path}.{axis}",
                f"{axis} {stretch} 超出设计尺寸 {design_size[limit]}"))


def _check_layer_common(layer, path, issues, design_size=None):
    """图层通用字段：name/locked/blend/opacity/visible/shadow/
    constraints/fontSize。name/locked 为编辑语义（导出忽略、往返
    保留），blend 缺省 normal。"""
    if "name" in layer and not (isinstance(layer["name"], str)
                                 and layer["name"]):
        issues.append(_issue("bad-name", path + ".name",
                             "图层 name 须为非空字符串"))
    if "locked" in layer and not isinstance(layer["locked"], bool):
        issues.append(_issue("bad-locked", path + ".locked",
                             "图层 locked 须为布尔"))
    if "blend" in layer and layer["blend"] not in BLEND_MODES:
        issues.append(_issue(
            "bad-blend", path + ".blend",
            f"图层 blend 须为 normal|multiply|screen|overlay："
            f"{layer['blend']!r}"))
    if "opacity" in layer and not (_is_num(layer["opacity"])
                                   and 0 <= layer["opacity"] <= 1):
        issues.append(_issue("bad-opacity", path + ".opacity",
                             "opacity 须在 0..1"))
    if "visible" in layer and not isinstance(layer["visible"], bool):
        issues.append(_issue("bad-visible", path + ".visible",
                             "visible 须为布尔"))
    if "shadow" in layer:
        _check_shadow(layer["shadow"], path + ".shadow", issues)
    if "constraints" in layer:
        _check_constraints(layer["constraints"], path + ".constraints",
                           issues, design_size)
    if "fontSize" in layer and not (_is_num(layer["fontSize"])
                                    and layer["fontSize"] > 0):
        issues.append(_issue("bad-font-size", path + ".fontSize",
                             "图层 fontSize 覆盖须为正数"))


def _check_override_spec(spec, path, issues, design_size=None):
    """覆盖表（状态/变体/实例）单图层字段的形态校验。"""
    if not isinstance(spec, dict):
        issues.append(_issue("bad-override", path, "覆盖须为对象"))
        return
    if "fill" in spec:
        _check_paint(spec["fill"], path + ".fill", issues)
    if "stroke" in spec:
        # 覆盖描边可只改颜色不带 width（合并保留基础 width）
        _check_paint(spec["stroke"], path + ".stroke", issues)
        if "width" in spec["stroke"] and not (
                _is_num(spec["stroke"]["width"])
                and spec["stroke"]["width"] > 0):
            issues.append(_issue("bad-stroke-width", path + ".stroke.width",
                                 "描边 width 须为正数"))
    if isinstance(spec.get("brush"), dict) and "params" in spec["brush"]:
        _check_brush_params(spec["brush"]["params"],
                            path + ".brush.params", issues)
    _check_layer_common(spec, path, issues, design_size)


# ---------------------------------------------------------------- 画笔校验

def _check_brush_params(params, path, issues):
    """画笔参数面校验：未知参数/越界具名，不静默钳制。"""
    if not isinstance(params, dict):
        issues.append(_issue("bad-brush-params", path,
                             "画笔 params 须为对象"))
        return
    for key, value in params.items():
        spec = BRUSH_PARAM_SPEC.get(key)
        if spec is None:
            issues.append(_issue("unknown-brush-param", f"{path}.{key}",
                                 f"未知画笔参数：{key}"))
            continue
        _, lo, hi = spec
        if key == "stampCount":
            if not (isinstance(value, int) and not isinstance(value, bool)
                    and lo <= value <= hi):
                issues.append(_issue(
                    "bad-brush-param", f"{path}.{key}",
                    f"stampCount 须为 {lo}..{hi} 整数：{value!r}"))
        elif not (_is_num(value) and lo <= value <= hi):
            issues.append(_issue(
                "bad-brush-param", f"{path}.{key}",
                f"画笔参数 {key} 须在 {lo}..{hi}：{value!r}"))
    taper = params.get("taperStart", 0) + params.get("taperEnd", 0) \
        if _is_num(params.get("taperStart", 0)) \
        and _is_num(params.get("taperEnd", 0)) else 0
    if taper > 1:
        issues.append(_issue("bad-brush-taper", path,
                             "taperStart+taperEnd 须不大于 1"))


def _check_brush_tip_shape(shape, path, issues):
    """笔尖/图案子形：闭合形，单位坐标（原点中心，x 为行进方向，
    坐标应在 -2..2，包围盒宽高为正）。"""
    issues.extend(_validate_shape(shape, path))
    if not isinstance(shape, dict):
        return
    if shape.get("type") == "path" and not shape.get("closed", True):
        issues.append(_issue("bad-brush-tip", path + ".closed",
                             "笔尖路径须闭合（closed 为真）"))
        return
    try:
        pts = flatten_shape(shape)
    except (KeyError, TypeError, IndexError):
        return
    if not pts:
        issues.append(_issue("bad-brush-tip", path, "笔尖形状为空"))
        return
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    if max(xs) - min(xs) <= 0 or max(ys) - min(ys) <= 0:
        issues.append(_issue("bad-brush-tip", path,
                             "笔尖包围盒宽高须为正"))
    if min(xs) < -2 or max(xs) > 2 or min(ys) < -2 or max(ys) > 2:
        issues.append(_issue(
            "bad-brush-tip", path,
            "笔尖坐标须在单位空间 -2..2（原点中心，1 单位 = 画笔 size）"))


def _check_brush_definition(brush, path, issues):
    """画笔定义：{id, name, tipPath|motif, params?}，恰有笔尖或图案。"""
    if not isinstance(brush, dict):
        issues.append(_issue("bad-brush", path, "画笔定义须为对象"))
        return
    bid = brush.get("id")
    if not (isinstance(bid, str) and ID_RE.match(bid)):
        issues.append(_issue("bad-brush-id", path + ".id",
                             f"画笔 id 不合规：{bid!r}"))
    if not (isinstance(brush.get("name"), str) and brush["name"]):
        issues.append(_issue("bad-brush-name", path + ".name",
                             "画笔须含显示名 name"))
    has_tip, has_motif = "tipPath" in brush, "motif" in brush
    if has_tip == has_motif:
        issues.append(_issue(
            "bad-brush-tip", path,
            "画笔须恰有 tipPath（笔尖路径）或 motif（图案）之一"))
    if has_tip:
        _check_brush_tip_shape(brush["tipPath"], path + ".tipPath", issues)
    if has_motif:
        motif = brush["motif"]
        paths = motif.get("paths") if isinstance(motif, dict) else None
        if not (isinstance(paths, list) and paths):
            issues.append(_issue("bad-brush-motif", path + ".motif.paths",
                                 "motif 须含非空 paths 子形数组"))
        else:
            for i, sub in enumerate(paths):
                _check_brush_tip_shape(sub, f"{path}.motif.paths[{i}]",
                                       issues)
    if "params" in brush:
        _check_brush_params(brush["params"], path + ".params", issues)


def _brush_table(library):
    """库级画笔表：library.brushes 数组 -> {id: 定义}（后者不覆盖先者）。"""
    table = {}
    for brush in (library or {}).get("brushes") or []:
        if isinstance(brush, dict) and brush.get("id") \
                and brush["id"] not in table:
            table[brush["id"]] = brush
    return table


def _check_brush_layer(layer, path, issues, library):
    """笔画图层 brush 字段校验（path 图层加性字段）。"""
    brush = layer.get("brush")
    bpath = path + ".brush"
    if not isinstance(brush, dict):
        issues.append(_issue("bad-brush-layer", bpath,
                             "brush 须为对象 {ref|definition, size, ...}"))
        return
    has_ref, has_def = "ref" in brush, "definition" in brush
    if has_ref == has_def:
        issues.append(_issue(
            "bad-brush-layer", bpath,
            "brush 须恰有 ref（引用库级画笔）或 definition（内嵌定义）之一"))
    if has_ref:
        if not (isinstance(brush["ref"], str) and brush["ref"]):
            issues.append(_issue("bad-brush-ref", bpath + ".ref",
                                 "brush.ref 须为非空画笔 id"))
        elif brush["ref"] not in _brush_table(library):
            issues.append(_issue(
                "unknown-brush", bpath + ".ref",
                f"引用未知画笔：{brush['ref']}"
                "（须先在 library.brushes 声明或加载画笔包合并）"))
    if has_def:
        _check_brush_definition(brush["definition"],
                                bpath + ".definition", issues)
    if "size" in brush and not (_is_num(brush["size"])
                                and 0 < brush["size"] <= 512):
        issues.append(_issue("bad-brush-size", bpath + ".size",
                             "brush.size 须在 (0,512] 逻辑单位"))
    if "seed" in brush and not (
            isinstance(brush["seed"], int)
            and not isinstance(brush["seed"], bool)
            and 0 <= brush["seed"] <= 0xFFFFFFFF):
        issues.append(_issue("bad-brush-seed", bpath + ".seed",
                             "brush.seed 须为 0..4294967295 整数"))
    if "params" in brush:
        _check_brush_params(brush["params"], bpath + ".params", issues)
    samples = brush.get("samples")
    if samples is not None:
        if not isinstance(samples, list):
            issues.append(_issue("bad-brush-samples", bpath + ".samples",
                                 "samples 须为数组 [{at,pressure?,speed?}]"))
        else:
            ats = []
            for i, sample in enumerate(samples):
                spath = f"{bpath}.samples[{i}]"
                if not isinstance(sample, dict) or not (
                        _is_num(sample.get("at"))
                        and 0 <= sample["at"] <= 1):
                    issues.append(_issue(
                        "bad-brush-sample", spath,
                        "采样须含 at（弧长比例 0..1）"))
                    continue
                ats.append(sample["at"])
                if "pressure" in sample and not (
                        _is_num(sample["pressure"])
                        and 0 <= sample["pressure"] <= 1):
                    issues.append(_issue(
                        "bad-brush-sample", spath + ".pressure",
                        "pressure 须在 0..1"))
                if "speed" in sample and not (
                        _is_num(sample["speed"]) and sample["speed"] >= 0):
                    issues.append(_issue(
                        "bad-brush-sample", spath + ".speed",
                        "speed 须为非负数（逻辑单位/秒）"))
            if ats != sorted(ats):
                issues.append(_issue("bad-brush-samples",
                                     bpath + ".samples",
                                     "samples 的 at 须升序"))
    shape = layer.get("shape") or {}
    if shape.get("type") != "path":
        issues.append(_issue(
            "bad-brush-shape", path + ".shape",
            "笔画图层 shape 须为 path（开放或闭合笔画路径）"))
    fill = layer.get("fill")
    if not isinstance(fill, dict) or not (
            ("token" in fill) != ("color" in fill)):
        issues.append(_issue(
            "bad-brush-paint", path + ".fill",
            "笔画图层 fill 须恰有 token 或 color 之一（墨色）"))
    if "stroke" in layer:
        issues.append(_issue(
            "brush-stroke-unsupported", path + ".stroke",
            "笔画图层不带 stroke（宽度由画笔 size 与参数决定）"))
    if "shadow" in layer:
        issues.append(_issue(
            "brush-shadow-unsupported", path + ".shadow",
            "笔画图层不带 shadow（发光用画笔 glow 参数）"))


def validate_brush_pack(pack):
    """画笔包 drawbrush/1 结构校验，返回具名问题列表（空=通过）。"""
    issues = []
    if not isinstance(pack, dict):
        return [_issue("brush-pack-not-object", "pack",
                       "画笔包须为对象")]
    if pack.get("schema") != BRUSH_PACK_SCHEMA:
        issues.append(_issue(
            "bad-brush-pack-schema", "pack.schema",
            f"画笔包 schema 须为 {BRUSH_PACK_SCHEMA}，"
            f"实际 {pack.get('schema')!r}"))
    for field in ("id", "name", "version"):
        if not (isinstance(pack.get(field), str) and pack[field]):
            issues.append(_issue("missing-field", f"pack.{field}",
                                 f"画笔包缺 {field}"))
    brushes = pack.get("brushes")
    if not (isinstance(brushes, list) and brushes):
        issues.append(_issue("bad-brush-pack-brushes", "pack.brushes",
                             "画笔包须含非空 brushes 数组"))
        return issues
    seen = set()
    for brush in brushes:
        bid = brush.get("id") if isinstance(brush, dict) else None
        bpath = f"pack.brushes.{bid or '?'}"
        if bid:
            if bid in seen:
                issues.append(_issue("duplicate-brush", bpath,
                                     f"画笔 id 重复：{bid}"))
            seen.add(bid)
        _check_brush_definition(brush, bpath, issues)
    return issues


def make_brush_pack(brushes, pack_id, name, version="1.0.0", author=None):
    """由画笔定义数组组装画笔包（分享形态）；坏形具名拒绝。"""
    pack = {"schema": BRUSH_PACK_SCHEMA, "id": pack_id, "name": name,
            "version": version, "brushes": copy.deepcopy(list(brushes))}
    if author:
        pack["author"] = author
    issues = validate_brush_pack(pack)
    if issues:
        raise DrawlibError(issues[0]["code"], issues[0]["message"])
    return pack


def load_brush_pack(source):
    """加载画笔包：source 为文件路径或已解析对象；坏形具名拒绝。"""
    if isinstance(source, (str, os.PathLike)):
        with open(source, encoding="utf-8") as f:
            pack = json.load(f)
    else:
        pack = source
    issues = validate_brush_pack(pack)
    if issues:
        raise DrawlibError(issues[0]["code"], issues[0]["message"])
    return pack


def merge_brush_pack(library, pack, replace=False):
    """把画笔包合并进库级 brushes（工程内自制/全局加载共用此口径）。

    返回新 library（不改入参）；id 冲突默认具名拒绝，
    replace 为真时以包内定义替换同 id 画笔。"""
    pack = load_brush_pack(pack)
    merged = copy.deepcopy(library)
    brushes = merged.setdefault("brushes", [])
    index = {b["id"]: i for i, b in enumerate(brushes)
             if isinstance(b, dict) and b.get("id")}
    for brush in pack["brushes"]:
        bid = brush["id"]
        if bid in index:
            if not replace:
                raise DrawlibError(
                    "duplicate-brush",
                    f"画笔 id 已存在：{bid}（replace 为真才替换）")
            brushes[index[bid]] = copy.deepcopy(brush)
        else:
            index[bid] = len(brushes)
            brushes.append(copy.deepcopy(brush))
    return merged


def validate(library, components=None):
    """结构校验，返回具名问题列表（空=通过）。未知字段允许（往返保留）。"""
    issues = []
    if not isinstance(library, dict):
        return [_issue("library-not-object", "library", "库头须为对象")]
    if library.get("schema") not in SCHEMAS:
        issues.append(_issue("bad-schema", "library.schema",
                             f"schema 须为 {'/'.join(SCHEMA_ORDER)}，实际 {library.get('schema')!r}"))
    for field in ("id", "name", "version"):
        if not isinstance(library.get(field), str) or not library[field]:
            issues.append(_issue("missing-field", f"library.{field}",
                                 f"库头缺 {field}"))
    if isinstance(library.get("id"), str) and not ID_RE.match(library["id"]):
        issues.append(_issue("bad-id", "library.id", f"库 id 不合规：{library['id']}"))
    tokens = library.get("tokens", {})
    if not isinstance(tokens, dict) or "light" not in tokens:
        issues.append(_issue("missing-light-tokens", "library.tokens",
                             "令牌表须含 light 族"))
    if isinstance(tokens, dict):
        for family, table in tokens.items():
            if not isinstance(table, dict):
                issues.append(_issue("tokens-not-object", f"library.tokens.{family}",
                                     "令牌族须为对象"))
                continue
            for name, value in table.items():
                if not (isinstance(value, str) and COLOR_RE.match(value)):
                    issues.append(_issue("bad-token-color",
                                         f"library.tokens.{family}.{name}",
                                         f"令牌值须为 #RRGGBBAA：{value!r}"))
    text_styles = library.get("textStyles") or {}
    if not isinstance(text_styles, dict):
        issues.append(_issue("bad-text-styles", "library.textStyles",
                             "textStyles 须为对象"))
        text_styles = {}
    for name, style in text_styles.items():
        spath = f"library.textStyles.{name}"
        if not isinstance(style, dict) or not (
                _is_num(style.get("fontSize")) and style["fontSize"] > 0):
            issues.append(_issue("bad-text-style", spath,
                                 "文字样式须含正数 fontSize"))
            continue
        if "colorToken" in style and not (
                isinstance(style["colorToken"], str) and style["colorToken"]):
            issues.append(_issue("bad-text-style-color-token",
                                 spath + ".colorToken",
                                 "colorToken 须为非空令牌名"))
        if "letterSpacing" in style and not _is_num(style["letterSpacing"]):
            issues.append(_issue("bad-text-style-letter-spacing",
                                 spath + ".letterSpacing",
                                 "letterSpacing 须为数值"))
        if "lineHeight" in style and not (
                _is_num(style["lineHeight"]) and style["lineHeight"] > 0):
            issues.append(_issue("bad-text-style", spath + ".lineHeight",
                                 "lineHeight 须为正数"))
        if "fontWeight" in style and not (
                _is_num(style["fontWeight"])
                or isinstance(style["fontWeight"], str)):
            issues.append(_issue("bad-text-style", spath + ".fontWeight",
                                 "fontWeight 须为数值或字符串"))
    icons = library.get("icons") or {}
    if not isinstance(icons, dict):
        issues.append(_issue("bad-icons", "library.icons", "icons 须为对象"))
        icons = {}
    for name, icon in icons.items():
        ipath = f"library.icons.{name}"
        if not isinstance(icon, dict):
            issues.append(_issue("bad-icon", ipath, "图标须为对象"))
            continue
        view_box = icon.get("viewBox")
        if not (_is_point(view_box) and view_box[0] > 0 and view_box[1] > 0):
            issues.append(_issue("bad-icon-view-box", ipath + ".viewBox",
                                 "图标 viewBox 须为 [正宽, 正高]"))
        icon_layers = icon.get("layers")
        if not (isinstance(icon_layers, list) and icon_layers):
            issues.append(_issue("bad-icon-layers", ipath + ".layers",
                                 "图标须含至少一个 path 图层"))
            continue
        seen_icon_layers = set()
        for layer in icon_layers:
            if not isinstance(layer, dict):
                issues.append(_issue("bad-icon-layer", ipath + ".layers",
                                     "图标图层须为对象"))
                continue
            lid = layer.get("id")
            lpath = f"{ipath}.layers.{lid or '?'}"
            if lid:
                if lid in seen_icon_layers:
                    issues.append(_issue("duplicate-icon-layer", lpath,
                                         "图标图层 id 重复"))
                seen_icon_layers.add(lid)
            if layer.get("kind", "path") != "path":
                issues.append(_issue("unknown-icon-layer-kind", lpath,
                                     f"图标图层 kind 须为 path：{layer.get('kind')!r}"))
                continue
            issues.extend(_validate_shape(layer.get("shape"),
                                          lpath + ".shape"))
            if "fill" in layer:
                _check_paint(layer["fill"], lpath + ".fill", issues)
            if "stroke" in layer:
                _check_paint(layer["stroke"], lpath + ".stroke", issues,
                             need_width=True)
            if "fill" not in layer and "stroke" not in layer:
                issues.append(_issue("icon-layer-no-paint", lpath,
                                     "图标图层须有 fill 或 stroke"))
            _check_layer_common(layer, lpath, issues)
    dependencies = library.get("dependencies")
    if dependencies is not None:
        if not isinstance(dependencies, list):
            issues.append(_issue("bad-dependencies", "library.dependencies",
                                 "dependencies 须为数组"))
        else:
            for dep in dependencies:
                if not (isinstance(dep, dict)
                        and isinstance(dep.get("id"), str) and dep["id"]):
                    issues.append(_issue("bad-dependency",
                                         "library.dependencies",
                                         "依赖须含 id"))
                elif "version" in dep and not (
                        isinstance(dep["version"], str) and dep["version"]):
                    issues.append(_issue(
                        "bad-dependency-version",
                        f"library.dependencies.{dep['id']}.version",
                        "依赖 version 须为非空字符串"))
    budgets = library.get("budgets")
    if budgets is not None:
        if not isinstance(budgets, dict):
            issues.append(_issue("bad-budgets", "library.budgets",
                                 "budgets 须为对象"))
        else:
            for key, value in budgets.items():
                if not (_is_num(value) and value >= 0):
                    issues.append(_issue("bad-budget",
                                         f"library.budgets.{key}",
                                         "预算值须为非负数"))
    preview = library.get("preview")
    if preview is not None:
        if not isinstance(preview, dict):
            issues.append(_issue("bad-preview", "library.preview",
                                 "preview 须为对象"))
        else:
            for key, value in preview.items():
                if not isinstance(value, bool):
                    issues.append(_issue("bad-preview",
                                         f"library.preview.{key}",
                                         "preview 能力声明须为布尔"))
    for name, motion in (library.get("motions") or {}).items():
        mtype = motion.get("type") if isinstance(motion, dict) else None
        if mtype == "bezier":
            pts = motion.get("points")
            if not (isinstance(pts, list) and len(pts) == 4
                    and all(_is_num(x) for x in pts)):
                issues.append(_issue("bad-motion", f"library.motions.{name}",
                                     "bezier 动效须含 points [x1,y1,x2,y2]"))
        elif mtype == "spring":
            if not (_is_num(motion.get("stiffness"))
                    and _is_num(motion.get("damping"))):
                issues.append(_issue("bad-motion", f"library.motions.{name}",
                                     "spring 动效须含 stiffness 与 damping"))
        else:
            issues.append(_issue("bad-motion", f"library.motions.{name}",
                                 f"动效 type 须为 bezier/spring，实际 {mtype!r}"))
    # C4 工程级色板/最近颜色（编辑器数据，加性；导出忽略）
    for field, code in (("palette", "bad-palette"),
                        ("recentColors", "bad-recent-colors")):
        colors = library.get(field)
        if colors is not None and not (
                isinstance(colors, list)
                and all(isinstance(c, str) and COLOR_RE.match(c)
                        for c in colors)):
            issues.append(_issue(code, f"library.{field}",
                                 f"{field} 须为颜色字符串数组"))
    caps = library.get("capabilities") or {}
    for level in ("required", "optional"):
        for cap in caps.get(level, []) or []:
            if cap not in CAPABILITY_IDS:
                issues.append(_issue("unknown-capability",
                                     f"library.capabilities.{level}",
                                     f"未知能力 id：{cap}"))
    root = library.get("root")
    if root is not None and not (isinstance(root, dict) and root.get("id")):
        issues.append(_issue("bad-root", "library.root", "root 须含 id"))
    if isinstance(root, dict):
        if "name" in root and not isinstance(root["name"], str):
            issues.append(_issue("bad-root", "library.root.name",
                                 "root.name 须为字符串"))
        insets = root.get("insets")
        if insets is not None:
            if not isinstance(insets, dict):
                issues.append(_issue("bad-root-insets", "library.root.insets",
                                     "root.insets 须为对象 {top,bottom,left,right}"))
            else:
                for side in ("top", "bottom", "left", "right"):
                    if side in insets and not _is_num(insets[side]):
                        issues.append(_issue(
                            "bad-root-insets", f"library.root.insets.{side}",
                            f"root inset {side} 须为数值：{insets[side]!r}"))
                    elif side in insets and insets[side] < 0:
                        issues.append(_issue(
                            "negative-root-inset",
                            f"library.root.insets.{side}",
                            f"root inset {side} 为负值：{insets[side]}"))
        if root.get("keyboardAvoidance", "resize") not in (
                "resize", "pan", "none"):
            issues.append(_issue(
                "unknown-keyboard-avoidance",
                "library.root.keyboardAvoidance",
                "keyboardAvoidance 须为 resize/pan/none："
                f"{root.get('keyboardAvoidance')!r}"))
        if root.get("darkMode", "follow") not in ("follow", "light", "dark"):
            issues.append(_issue(
                "unknown-root-dark-mode", "library.root.darkMode",
                f"darkMode 须为 follow/light/dark：{root.get('darkMode')!r}"))
    brushes = library.get("brushes")
    if brushes is not None:
        if not isinstance(brushes, list):
            issues.append(_issue("bad-brushes", "library.brushes",
                                 "brushes 须为画笔定义数组"))
        else:
            seen_brushes = set()
            for brush in brushes:
                bid = brush.get("id") if isinstance(brush, dict) else None
                bpath = f"library.brushes.{bid or '?'}"
                if bid:
                    if bid in seen_brushes:
                        issues.append(_issue("duplicate-brush", bpath,
                                             f"画笔 id 重复：{bid}"))
                    seen_brushes.add(bid)
                _check_brush_definition(brush, bpath, issues)
    declared = library.get("components") or []
    if not isinstance(declared, list) or not all(
            isinstance(c, str) for c in declared):
        issues.append(_issue("bad-components", "library.components",
                             "components 须为组件 id 字符串数组"))
        declared = [c for c in declared if isinstance(c, str)] \
            if isinstance(declared, list) else []
    if len(set(declared)) != len(declared):
        issues.append(_issue("duplicate-component-declaration",
                             "library.components", "组件清单 id 重复"))
    comps = _comp_items(components)
    comp_map = {c["id"]: c for c in comps
                if isinstance(c, dict) and c.get("id")}
    known_ids = set(comp_map) if components is not None else set(declared)
    if components is not None:
        for cid in declared:
            if cid not in comp_map:
                issues.append(_issue("missing-component", "library.components",
                                     f"声明的组件未提供：{cid}"))
    for field, code in (("examples", "unknown-example"),
                        ("focusOrder", "unknown-focus-order-component")):
        entries = library.get(field)
        if entries is None:
            continue
        if not (isinstance(entries, list)
                and all(isinstance(e, str) for e in entries)):
            issues.append(_issue(f"bad-{field}", f"library.{field}",
                                 f"{field} 须为组件 id 字符串数组"))
            continue
        for entry in entries:
            if entry not in known_ids:
                issues.append(_issue(code, f"library.{field}",
                                     f"{field} 引用未知组件：{entry}"))
        if field == "focusOrder" and len(set(entries)) != len(entries):
            issues.append(_issue("duplicate-focus-order", "library.focusOrder",
                                 "focusOrder 组件重复（焦点遍历成环）"))
    for comp in comps:
        issues.extend(_validate_component(library, comp, comp_map))
    if components is not None:
        issues.extend(_instance_cycle_issues(comp_map))
    return issues


def _instance_cycle_issues(comp_map):
    """instance 引用成环具名（DFS，报告环路径）。"""
    issues = []
    visiting, done = [], set()

    def visit(cid):
        if cid in done:
            return
        if cid in visiting:
            cycle = visiting[visiting.index(cid):] + [cid]
            issues.append(_issue(
                "instance-cycle", f"components.{cid}",
                "instance 引用成环：" + " -> ".join(cycle)))
            return
        visiting.append(cid)
        comp = comp_map.get(cid) or {}
        for layer in comp.get("layers") or []:
            if isinstance(layer, dict) and layer.get("kind") == "instance" \
                    and layer.get("component") in comp_map:
                visit(layer["component"])
        visiting.pop()
        done.add(cid)

    for cid in comp_map:
        visit(cid)
    return issues


def _primitive(behavior):
    """行为原语名（legacy input 映射 textEdit，P3）。"""
    if isinstance(behavior, dict):
        primitive = behavior.get("primitive")
        return "textEdit" if primitive == "input" else primitive
    return None


def behavior_id(behavior):
    """行为条目 id：缺省取 primitive（input 缺省 id 为 textEdit）。"""
    if isinstance(behavior, dict):
        return behavior.get("id") or _primitive(behavior)
    return None


def _state_machine_states(comp):
    """stateMachine 涉及的状态名集合（initial + transitions from/to，
    自定义状态名由使用处定义）。"""
    machine = comp.get("stateMachine") if isinstance(comp, dict) else None
    names = set()
    if isinstance(machine, dict):
        if isinstance(machine.get("initial"), str) and machine["initial"]:
            names.add(machine["initial"])
        for trans in machine.get("transitions") or []:
            if isinstance(trans, dict):
                for key in ("from", "to"):
                    if isinstance(trans.get(key), str) and trans[key]:
                        names.add(trans[key])
    return names


def _check_behavior_params(behavior, path, issues, layer_ids,
                           layer_kinds=None, prop_types=None):
    """behaviors 参数校验（1.2 原语参数面）。参数错误统一具名
    bad-behavior-params 并在消息里点名字段；引用未知图层具名
    unknown-behavior-layer。"""
    primitive = _primitive(behavior)
    params = behavior.get("params") or {}

    def bad(field, message):
        issues.append(_issue("bad-behavior-params", f"{path}.params.{field}",
                             f"行为 {primitive} 参数 {field} {message}"))

    def layer_ref(field, value):
        if value is not None and value not in layer_ids:
            issues.append(_issue(
                "unknown-behavior-layer", f"{path}.params.{field}",
                f"行为 {primitive} 参数 {field} 引用未知图层：{value}"))

    def layer_list(field):
        value = params.get(field)
        if value is None:
            return
        if not (isinstance(value, list)
                and all(isinstance(v, str) for v in value)):
            bad(field, "须为图层 id 字符串数组")
            return
        if len(set(value)) != len(value):
            bad(field, "图层 id 重复")
        for entry in value:
            layer_ref(field, entry)

    def enum(field, allowed, default=None):
        value = params.get(field, default)
        if value is not None and value not in allowed:
            bad(field, f"须为 {'/'.join(allowed)} 之一：{value!r}")

    def num(field, minimum=None, positive=False):
        value = params.get(field)
        if value is None:
            return
        if not _is_num(value) or (minimum is not None and value < minimum) \
                or (positive and value <= 0):
            bad(field, "须为" + ("正数" if positive else f"不小于 {minimum} 的数")
                + f"：{value!r}")

    def boolean(field):
        if field in params and not isinstance(params[field], bool):
            bad(field, "须为布尔")

    if primitive == "layout":
        enum("direction", ("column", "row", "stack", "grid"), "column")
        num("gap", minimum=0)
        padding = params.get("padding")
        if padding is not None and not (
                (_is_num(padding) and padding >= 0)
                or (isinstance(padding, list) and len(padding) == 4
                    and all(_is_num(v) and v >= 0 for v in padding))):
            bad("padding", "须为非负数或 [上,右,下,左] 四元组")
        enum("align", ("start", "center", "end", "stretch"))
        enum("justify", ("start", "center", "end", "spaceBetween"))
        if "columns" in params and not (
                isinstance(params["columns"], int)
                and not isinstance(params["columns"], bool)
                and params["columns"] > 0):
            bad("columns", "须为正整数（grid 列数）")
        if "rect" in params and not _is_rect(params["rect"]):
            bad("rect", "须为 [x,y,w,h]")
        layer_list("items")
    elif primitive == "scroll":
        enum("axis", ("vertical", "horizontal", "both"), "vertical")
        if "viewport" in params and not (
                _is_rect(params["viewport"]) and params["viewport"][2] > 0
                and params["viewport"][3] > 0):
            bad("viewport", "须为 [x,y,正宽,正高]")
        if "contentSize" in params and not (
                _is_point(params["contentSize"])
                and params["contentSize"][0] >= 0
                and params["contentSize"][1] >= 0):
            bad("contentSize", "须为 [宽,高] 非负二元组")
        item_size = params.get("itemSize")
        if item_size is not None and not (
                (_is_num(item_size) and item_size > 0)
                or (_is_point(item_size) and item_size[0] > 0
                    and item_size[1] > 0)):
            bad("itemSize", "须为正数或 [宽,高] 正二元组")
        if "itemCount" in params and not (
                isinstance(params["itemCount"], int)
                and not isinstance(params["itemCount"], bool)
                and params["itemCount"] >= 0):
            bad("itemCount", "须为非负整数")
        num("overscan", minimum=0)  # 逻辑单位，虚拟窗口外扩距离
        boolean("virtual")
        layer_list("items")
    elif primitive == "focus":
        layer_list("order")
        if "group" in params and not isinstance(params["group"], str):
            bad("group", "须为字符串")
        boolean("wrap")
    elif primitive == "select":
        enum("mode", ("toggle", "single", "multiple"), "toggle")
        if "group" in params and not isinstance(params["group"], str):
            bad("group", "须为字符串")
    elif primitive == "valueDrag":
        num("min")
        num("max")
        if _is_num(params.get("min")) and _is_num(params.get("max")) \
                and params["min"] >= params["max"]:
            bad("min", f"须小于 max（min={params['min']} max={params['max']}）")
        num("step", minimum=0)
        enum("axis", ("horizontal", "vertical", "path"), "horizontal")
        layer_ref("pathLayer", params.get("pathLayer"))
        layer_ref("trackLayer", params.get("trackLayer"))
        if params.get("axis") == "path" and not params.get("pathLayer"):
            bad("pathLayer", "axis=path 时必需（沿路径弧长映射）")
    elif primitive == "gesture":
        kinds = params.get("kinds")
        if kinds is not None:
            if not isinstance(kinds, list) or not kinds:
                bad("kinds", "须为非空数组")
            else:
                for kind in kinds:
                    if kind not in ("tap", "longPress", "drag", "swipe",
                                    "pinch"):
                        bad("kinds", f"未知手势 kind：{kind!r}"
                            "（须为 tap/longPress/drag/swipe/pinch）")
        num("longPressMs", positive=True)
        num("swipeThreshold", minimum=0)
    elif primitive == "overlay":
        enum("kind", ("popup", "dialog", "drawer", "tooltip"), "popup")
        layer_ref("anchor", params.get("anchor"))
        boolean("modal")
        boolean("dismissOnOutside")
        boolean("dismissOnBack")
        boolean("open")
        boolean("focusTrap")
        layer_list("content")
    elif primitive == "textEdit":
        boolean("multiline")
        boolean("readOnly")
        if "placeholder" in params and not isinstance(
                params["placeholder"], str):
            bad("placeholder", "须为字符串")
        if "initialText" in params and not isinstance(
                params["initialText"], str):
            bad("initialText", "须为字符串")
        if "maxLength" in params and not (
                isinstance(params["maxLength"], int)
                and not isinstance(params["maxLength"], bool)
                and params["maxLength"] > 0):
            bad("maxLength", "须为正整数（码点数）")
        enum("inputType",
             ("text", "number", "password", "email", "phone", "search"),
             "text")
        enum("action", ("done", "next", "search", "send", "none"))
        if not params.get("textLayer"):
            bad("textLayer", "必填（文本图层 id）")
        else:
            layer_ref("textLayer", params.get("textLayer"))
            if layer_kinds is not None and params["textLayer"] in layer_kinds \
                    and layer_kinds[params["textLayer"]] != "text":
                bad("textLayer",
                    f"须引用 text 图层，实际 kind="
                    f"{layer_kinds[params['textLayer']]!r}")
        if "submitEvent" in params and not (
                isinstance(params["submitEvent"], str)
                and params["submitEvent"]):
            bad("submitEvent", "须为非空事件名")
        validate_spec = params.get("validate")
        if validate_spec is not None:
            if not isinstance(validate_spec, dict):
                bad("validate", "须为对象 {required?,minLength?,pattern?}")
            else:
                if "required" in validate_spec and not isinstance(
                        validate_spec["required"], bool):
                    bad("validate.required", "须为布尔")
                if "minLength" in validate_spec and not (
                        isinstance(validate_spec["minLength"], int)
                        and not isinstance(validate_spec["minLength"], bool)
                        and validate_spec["minLength"] >= 0):
                    bad("validate.minLength", "须为非负整数（码点数）")
                if "pattern" in validate_spec:
                    pattern = validate_spec["pattern"]
                    if not isinstance(pattern, str) or not pattern:
                        bad("validate.pattern", "须为非空正则字符串")
                    else:
                        try:
                            re.compile(pattern)
                        except re.error as exc:
                            bad("validate.pattern", f"正则不合法：{exc}")
        prop = behavior.get("property")
        if prop and prop_types is not None and prop in prop_types \
                and prop_types[prop] != "text":
            bad("property",
                f"textEdit property 须为 text 属性，实际 {prop_types[prop]!r}")


def _check_state_machine(comp, base, issues):
    machine = comp.get("stateMachine")
    if machine is None:
        return
    path = base + ".stateMachine"
    if not isinstance(machine, dict):
        issues.append(_issue("bad-state-machine", path,
                             "stateMachine 须为对象 {initial, transitions}"))
        return
    initial = machine.get("initial")
    if not (isinstance(initial, str) and initial):
        issues.append(_issue("bad-state-machine-initial", path + ".initial",
                             "stateMachine.initial 须为状态名"))
    transitions = machine.get("transitions")
    if not isinstance(transitions, list):
        issues.append(_issue("bad-state-machine-transitions",
                             path + ".transitions",
                             "stateMachine.transitions 须为数组（列表式，DC-8）"))
        return
    animation_ids = {a.get("id") for a in comp.get("animations") or []
                     if isinstance(a, dict)}
    seen_states = set(comp.get("states") or [])
    for i, trans in enumerate(transitions):
        tpath = f"{path}.transitions[{i}]"
        if not isinstance(trans, dict):
            issues.append(_issue("bad-state-machine-transition", tpath,
                                 "转移须为对象 {from,to,trigger}"))
            continue
        for key in ("from", "to"):
            value = trans.get(key)
            if not (isinstance(value, str) and value):
                issues.append(_issue(
                    "unknown-state-machine-state", f"{tpath}.{key}",
                    f"转移 {key} 须为状态名或自定义状态名：{value!r}"))
            else:
                seen_states.add(value)
        if not (isinstance(trans.get("trigger"), str) and trans["trigger"]):
            issues.append(_issue("bad-state-machine-trigger",
                                 tpath + ".trigger", "转移 trigger 须为字符串"))
        if trans.get("animation") and trans["animation"] not in animation_ids:
            issues.append(_issue(
                "unknown-state-machine-animation", tpath + ".animation",
                f"转移引用未知动画：{trans['animation']}"))
        if "guard" in trans and not isinstance(
                trans["guard"], (str, bool)):
            issues.append(_issue("bad-state-machine-guard", tpath + ".guard",
                                 "guard 须为字符串表达式或布尔"))
    if isinstance(initial, str) and initial and initial not in seen_states:
        issues.append(_issue(
            "unknown-state-machine-state", path + ".initial",
            f"initial 状态 {initial} 未在 states 或 transitions 中出现"))


def _validate_component(library, comp, comp_map=None):
    issues = []
    if not isinstance(comp, dict):
        return [_issue("component-not-object", "component", "组件须为对象")]
    comp_map = comp_map or {}
    cid = comp.get("id", "?")
    base = f"components.{cid}"
    if comp.get("schema") not in SCHEMAS:
        issues.append(_issue("bad-schema", base + ".schema",
                             f"schema 须为 {'/'.join(SCHEMA_ORDER)}，实际 {comp.get('schema')!r}"))
    if not (isinstance(cid, str) and ID_RE.match(cid)):
        issues.append(_issue("bad-id", base + ".id", f"组件 id 不合规：{cid!r}"))
    if not comp.get("name"):
        issues.append(_issue("missing-field", base + ".name", "组件缺显示名 name"))
    size = comp.get("designSize")
    design_size = size if (_is_point(size) and size[0] > 0 and size[1] > 0) else None
    if design_size is None:
        issues.append(_issue("bad-design-size", base + ".designSize", "designSize 须为 [正宽, 正高]"))
    prop_ids = set()
    for prop in comp.get("properties") or []:
        pid = prop.get("id") if isinstance(prop, dict) else None
        if not pid:
            issues.append(_issue("bad-property", base + ".properties", "属性缺 id")); continue
        if pid in prop_ids:
            issues.append(_issue("duplicate-property", f"{base}.properties.{pid}", "属性 id 重复"))
        prop_ids.add(pid)
        if prop.get("type") not in PROPERTY_TYPES:
            issues.append(_issue("bad-property-type", f"{base}.properties.{pid}", f"属性 type 不合规：{prop.get('type')!r}"))
        if prop.get("type") == "enum" and not (isinstance(prop.get("values"), list) and prop["values"]):
            issues.append(_issue("bad-property-enum", f"{base}.properties.{pid}", "enum 属性须含非空 values"))
    event_ids = set()
    for event in comp.get("events") or []:
        eid = event.get("id") if isinstance(event, dict) else None
        if not eid:
            issues.append(_issue("bad-event", base + ".events", "事件缺 id")); continue
        if eid in event_ids:
            issues.append(_issue("duplicate-event", f"{base}.events.{eid}", "事件 id 重复"))
        event_ids.add(eid)
    states = comp.get("states") or []
    if not isinstance(states, list):
        issues.append(_issue("bad-states", base + ".states", "states 须为数组")); states = []
    for state in states:
        if state not in STATE_SET:
            issues.append(_issue("unknown-state", base + ".states", f"未知状态：{state!r}（须为 " + "/".join(STATE_ORDER) + "）"))
    if len(set(states)) != len(states):
        issues.append(_issue("duplicate-state", base + ".states", "状态重复声明"))
    if "normal" not in states:
        issues.append(_issue("missing-normal-state", base + ".states", "states 须含 normal"))
    axes = {}
    for axis in comp.get("variantAxes") or []:
        if not isinstance(axis, dict) or not axis.get("id"):
            issues.append(_issue("bad-variant-axis", base + ".variantAxes", "变体轴缺 id")); continue
        aid, apath = axis["id"], f"{base}.variantAxes.{axis['id']}"
        if aid in axes:
            issues.append(_issue("duplicate-variant-axis", apath, "变体轴 id 重复"))
        values = axis.get("values")
        if not (isinstance(values, list) and values and all(isinstance(v, str) for v in values)):
            issues.append(_issue("bad-variant-axis-values", apath + ".values", "变体轴 values 须为非空字符串数组")); values = []
        if len(set(values)) != len(values):
            issues.append(_issue("duplicate-variant-value", apath + ".values", "变体轴取值重复"))
        if axis.get("default") not in values:
            issues.append(_issue("bad-variant-axis-default", apath + ".default", f"变体轴 default 须在 values 内：{axis.get('default')!r}"))
        axes[aid] = values
    layer_ids, layers = set(), comp.get("layers")
    if not isinstance(layers, list):
        issues.append(_issue("bad-layers", base + ".layers", "layers 须为数组")); layers = []
    for layer in layers:
        if not isinstance(layer, dict) or not layer.get("id"):
            issues.append(_issue("bad-layer", base + ".layers", "图层缺 id")); continue
        lid, lpath = layer["id"], f"{base}.layers.{layer['id']}"
        if lid in layer_ids:
            issues.append(_issue("duplicate-layer", lpath, "图层 id 重复"))
        layer_ids.add(lid)
        kind = layer.get("kind")
        if kind not in LAYER_KINDS:
            issues.append(_issue("unknown-layer-kind", lpath, f"未知图层 kind：{kind!r}")); continue
        _check_layer_common(layer, lpath, issues, design_size)
        if "brush" in layer and kind != "path":
            issues.append(_issue(
                "bad-brush-layer", lpath + ".brush",
                "brush 字段只许在 path 图层（笔画存路径+画笔引用+参数）"))
        if kind == "path":
            issues.extend(_validate_shape(layer.get("shape"), lpath + ".shape"))
            if "fill" in layer: _check_paint(layer["fill"], lpath + ".fill", issues)
            if "stroke" in layer: _check_paint(layer["stroke"], lpath + ".stroke", issues, need_width=True)
            if "brush" in layer:
                _check_brush_layer(layer, lpath, issues, library)
            elif "fill" not in layer and "stroke" not in layer:
                issues.append(_issue("path-no-paint", lpath, "路径图层须有 fill 或 stroke"))
        elif kind == "text":
            if layer.get("bind") and layer["bind"] not in prop_ids:
                issues.append(_issue("unknown-bind", lpath + ".bind", f"文字绑定了未声明属性：{layer['bind']}"))
            style = layer.get("style")
            if not style:
                issues.append(_issue("missing-text-style", lpath + ".style", "文字图层须声明 style"))
            elif style not in (library.get("textStyles") or {}):
                issues.append(_issue("unknown-text-style", lpath + ".style", f"未知文字样式：{style}"))
            if layer.get("align", "left") not in ("left", "center", "right"):
                issues.append(_issue("bad-text-align", lpath + ".align", f"align 须为 left/center/right：{layer.get('align')!r}"))
            if "overflow" in layer and layer["overflow"] not in OVERFLOW_MODES:
                issues.append(_issue("bad-text-overflow", lpath + ".overflow", f"overflow 须为 ellipsis/clip/wrap/shrink：{layer['overflow']!r}"))
            if "maxLines" in layer and not (isinstance(layer["maxLines"], int) and not isinstance(layer["maxLines"], bool) and layer["maxLines"] > 0):
                issues.append(_issue("bad-text-max-lines", lpath + ".maxLines", "maxLines 须为正整数"))
            if not _is_rect(layer.get("rect")):
                issues.append(_issue("bad-rect", lpath + ".rect", "文字图层须含 rect [x,y,w,h]"))
            if "fill" in layer: _check_paint(layer["fill"], lpath + ".fill", issues)
        elif kind == "image":
            if not layer.get("asset"):
                issues.append(_issue("image-no-asset", lpath, "图片图层须含 asset 引用"))
            if layer.get("fit", "cover") not in ("cover", "contain", "stretch"):
                issues.append(_issue("bad-image-fit", lpath + ".fit", f"fit 须为 cover/contain/stretch：{layer.get('fit')!r}"))
            if not _is_rect(layer.get("rect")):
                issues.append(_issue("bad-rect", lpath + ".rect", "图片图层须含 rect [x,y,w,h]"))
        elif kind == "icon":
            if not layer.get("icon"):
                issues.append(_issue("icon-no-name", lpath + ".icon", "图标图层须含 icon 名"))
            elif layer["icon"] not in (library.get("icons") or {}):
                issues.append(_issue("unknown-icon", lpath + ".icon", f"未知图标：{layer['icon']}（库 icons 未声明）"))
            if not (_is_rect(layer.get("rect")) and layer["rect"][2] > 0 and layer["rect"][3] > 0):
                issues.append(_issue("bad-rect", lpath + ".rect", "图标图层须含 rect [x,y,正宽,正高]"))
            if "fill" in layer: _check_paint(layer["fill"], lpath + ".fill", issues)
            if "stroke" in layer: _check_paint(layer["stroke"], lpath + ".stroke", issues)
        elif kind == "instance":
            target_id = layer.get("component")
            target = comp_map.get(target_id) if target_id else None
            if not target_id:
                issues.append(_issue("instance-no-component", lpath + ".component", "instance 图层须含 component 引用"))
            elif comp_map and target is None:
                issues.append(_issue("unknown-instance-component", lpath + ".component", f"instance 引用未知组件：{target_id}"))
            if not (_is_rect(layer.get("rect")) and layer["rect"][2] > 0 and layer["rect"][3] > 0):
                issues.append(_issue("bad-rect", lpath + ".rect", "instance 图层须含 rect [x,y,正宽,正高]"))
            if "properties" in layer and not isinstance(layer["properties"], dict):
                issues.append(_issue("bad-instance-properties", lpath + ".properties", "instance properties 须为对象"))
            elif target is not None and isinstance(layer.get("properties"), dict):
                tprops = {p.get("id") for p in target.get("properties") or [] if isinstance(p, dict)}
                for pid in layer["properties"]:
                    if pid not in tprops:
                        issues.append(_issue("unknown-instance-property", f"{lpath}.properties.{pid}", f"instance 传了母版未声明属性：{pid}"))
            iv = layer.get("variants")
            if iv is not None:
                if not isinstance(iv, dict):
                    issues.append(_issue("bad-instance-variants", lpath + ".variants", "instance variants 须为对象"))
                elif target is not None:
                    taxes = {a.get("id"): a.get("values") or [] for a in target.get("variantAxes") or [] if isinstance(a, dict)}
                    for axis_id, value in iv.items():
                        if axis_id not in taxes:
                            issues.append(_issue("unknown-instance-variant-axis", f"{lpath}.variants.{axis_id}", f"instance 变体轴母版未声明：{axis_id}"))
                        elif value not in taxes[axis_id]:
                            issues.append(_issue("unknown-instance-variant-value", f"{lpath}.variants.{axis_id}", f"instance 变体取值不合规：{value!r}"))
            if layer.get("state") is not None:
                for state in (layer["state"] if isinstance(layer["state"], list) else [layer["state"]]):
                    if state not in STATE_SET and not (
                            target is not None
                            and state in _state_machine_states(target)):
                        issues.append(_issue("unknown-instance-state", lpath + ".state", f"instance 状态未知：{state!r}"))
                    elif target is not None and state in STATE_SET and state not in (target.get("states") or []):
                        issues.append(_issue("unknown-instance-state", lpath + ".state", f"instance 状态母版未声明：{state}"))
            io = layer.get("overrides")
            if io is not None:
                if not isinstance(io, dict):
                    issues.append(_issue("bad-instance-overrides", lpath + ".overrides", "instance overrides 须为对象"))
                else:
                    tlayers = {l.get("id") for l in target.get("layers") or [] if isinstance(l, dict)} if target else None
                    for olid, spec in io.items():
                        if tlayers is not None and olid not in tlayers:
                            issues.append(_issue("unknown-instance-override-layer", f"{lpath}.overrides.{olid}", f"instance 覆盖了母版未知图层：{olid}"))
                        _check_override_spec(spec, f"{lpath}.overrides.{olid}", issues, target.get("designSize") if target else None)
    so = comp.get("stateOverrides") or {}
    if not isinstance(so, dict):
        issues.append(_issue("bad-state-overrides", base + ".stateOverrides", "stateOverrides 须为对象")); so = {}
    for state, overrides in so.items():
        if state not in states and state not in _state_machine_states(comp):
            issues.append(_issue("unknown-state-override", f"{base}.stateOverrides.{state}", f"覆盖了未声明状态：{state}"))
        if not isinstance(overrides, dict):
            issues.append(_issue("bad-state-overrides", f"{base}.stateOverrides.{state}", "状态覆盖须为对象")); continue
        for lid, spec in overrides.items():
            if lid not in layer_ids:
                issues.append(_issue("unknown-override-layer", f"{base}.stateOverrides.{state}.{lid}", f"覆盖了未知图层：{lid}"))
            _check_override_spec(spec, f"{base}.stateOverrides.{state}.{lid}", issues, design_size)
    vo = comp.get("variantOverrides") or {}
    if not isinstance(vo, dict):
        issues.append(_issue("bad-variant-overrides", base + ".variantOverrides", "variantOverrides 须为对象")); vo = {}
    for axis_id, by_value in vo.items():
        if axis_id not in axes:
            issues.append(_issue("unknown-variant-axis", f"{base}.variantOverrides.{axis_id}", f"覆盖了未声明变体轴：{axis_id}")); continue
        if not isinstance(by_value, dict):
            issues.append(_issue("bad-variant-overrides", f"{base}.variantOverrides.{axis_id}", "变体覆盖须为对象")); continue
        for value, overrides in by_value.items():
            if value not in axes[axis_id]:
                issues.append(_issue("unknown-variant-value", f"{base}.variantOverrides.{axis_id}.{value}", f"覆盖了变体轴未声明取值：{value}"))
            if not isinstance(overrides, dict):
                issues.append(_issue("bad-variant-overrides", f"{base}.variantOverrides.{axis_id}.{value}", "变体覆盖须为对象")); continue
            for lid, spec in overrides.items():
                if lid not in layer_ids:
                    issues.append(_issue("unknown-variant-override-layer", f"{base}.variantOverrides.{axis_id}.{value}.{lid}", f"变体覆盖了未知图层：{lid}"))
                _check_override_spec(spec, f"{base}.variantOverrides.{axis_id}.{value}.{lid}", issues, design_size)
    behavior_ids = set()
    behaviors = comp.get("behaviors") or []
    if not isinstance(behaviors, list):
        issues.append(_issue("bad-behaviors", base + ".behaviors", "behaviors 须为数组"))
        behaviors = []
    for behavior in behaviors:
        if not (isinstance(behavior, dict) and isinstance(behavior.get("primitive"), str) and behavior["primitive"]):
            issues.append(_issue("bad-behavior", base + ".behaviors", "行为须含 primitive 名"))
            continue
        primitive = behavior["primitive"]
        bid = behavior_id(behavior)
        bpath = f"{base}.behaviors.{bid}"
        if primitive not in BEHAVIOR_PRIMITIVES:
            issues.append(_issue("unknown-behavior-primitive", bpath,
                                 f"未知行为原语：{primitive}"))
        if "id" in behavior and not (isinstance(behavior["id"], str)
                                     and BEHAVIOR_ID_RE.match(behavior["id"])):
            issues.append(_issue("bad-behavior-id", bpath + ".id",
                                 f"行为 id 不合规：{behavior['id']!r}"))
        if bid in behavior_ids:
            issues.append(_issue("duplicate-behavior-id", bpath,
                                 f"行为 id 重复：{bid}（同组件内唯一，缺省取 primitive）"))
        behavior_ids.add(bid)
        if "params" in behavior and not isinstance(behavior["params"], dict):
            issues.append(_issue("bad-behavior-params", bpath + ".params", "行为 params 须为对象"))
        elif primitive in BEHAVIOR_PRIMITIVES:
            _check_behavior_params(
                behavior, bpath, issues, layer_ids,
                layer_kinds={l["id"]: l.get("kind") for l in layers
                             if isinstance(l, dict) and l.get("id")},
                prop_types={pr["id"]: pr.get("type")
                            for pr in comp.get("properties") or []
                            if isinstance(pr, dict) and pr.get("id")})
        if behavior.get("property") and behavior["property"] not in prop_ids:
            issues.append(_issue("unknown-behavior-property", bpath + ".property",
                                 f"行为绑定未声明属性：{behavior['property']}"))
        if behavior.get("event") and behavior["event"] not in event_ids:
            issues.append(_issue("unknown-behavior-event", bpath + ".event",
                                 f"行为绑定未声明事件：{behavior['event']}"))
        submit_event = (behavior.get("params") or {}).get("submitEvent") \
            if isinstance(behavior.get("params"), dict) else None
        if submit_event and submit_event not in event_ids:
            issues.append(_issue(
                "unknown-behavior-event", bpath + ".params.submitEvent",
                f"textEdit submitEvent 未声明事件：{submit_event}"))
        state_map = behavior.get("stateMap")
        if state_map is not None and not (
                isinstance(state_map, dict)
                and all(isinstance(v, str) for v in state_map.values())):
            issues.append(_issue("bad-behavior-state-map", bpath + ".stateMap",
                                 "stateMap 须为对象，值为状态名"))
    # 图层 positionBinding（pathLayer 可为后声明图层，故图层全扫后查）
    for layer in layers:
        if not isinstance(layer, dict) or "positionBinding" not in layer:
            continue
        binding = layer["positionBinding"]
        lpath = f"{base}.layers.{layer.get('id')}.positionBinding"
        if not isinstance(binding, dict):
            issues.append(_issue("bad-position-binding", lpath,
                                 "positionBinding 须为对象 {property,min,max,pathLayer}"))
            continue
        if binding.get("property") not in prop_ids:
            issues.append(_issue("unknown-position-property", lpath + ".property",
                                 f"positionBinding 绑定未声明属性：{binding.get('property')!r}"))
        if binding.get("pathLayer") not in layer_ids:
            issues.append(_issue("unknown-position-path-layer", lpath + ".pathLayer",
                                 f"positionBinding 引用未知路径图层：{binding.get('pathLayer')!r}"))
        elif binding["pathLayer"] == layer.get("id"):
            issues.append(_issue("bad-position-binding", lpath + ".pathLayer",
                                 "positionBinding pathLayer 不得为图层自身"))
        lo, hi = binding.get("min", 0), binding.get("max", 1)
        if not (_is_num(lo) and _is_num(hi) and lo < hi):
            issues.append(_issue("bad-position-binding-range", lpath,
                                 f"positionBinding min 须小于 max：min={lo!r} max={hi!r}"))
    escape_ids = set()
    for hatch in comp.get("escapeHatches") or []:
        hid = hatch.get("id") if isinstance(hatch, dict) else None
        if not hid:
            issues.append(_issue("bad-escape-hatch", base + ".escapeHatches", "逃生口须含 id")); continue
        if hid in escape_ids:
            issues.append(_issue("duplicate-escape-hatch", f"{base}.escapeHatches.{hid}", "逃生口 id 重复"))
        escape_ids.add(hid)
        if "description" in hatch and not isinstance(hatch["description"], str):
            issues.append(_issue("bad-escape-hatch", f"{base}.escapeHatches.{hid}.description", "逃生口 description 须为字符串"))
    for area in comp.get("hitAreas") or []:
        if not isinstance(area, dict):
            issues.append(_issue("bad-hit-area", base + ".hitAreas", "点击区须为对象")); continue
        if "follow" in area and area["follow"] not in layer_ids:
            issues.append(_issue("unknown-hit-follow", base + ".hitAreas", f"点击区跟随未知图层：{area['follow']}"))
        if "follow" not in area and not _is_rect(area.get("rect")):
            issues.append(_issue("bad-hit-area", base + ".hitAreas", "点击区须含 follow 或 rect"))
        if area.get("event") and area["event"] not in event_ids:
            issues.append(_issue("unknown-hit-event", base + ".hitAreas", f"点击区事件未声明：{area['event']}"))
    for anim in comp.get("animations") or []:
        aid = anim.get("id", "?") if isinstance(anim, dict) else "?"
        apath = f"{base}.animations.{aid}"
        if not isinstance(anim, dict):
            issues.append(_issue("bad-animation", apath, "动画须为对象")); continue
        if anim.get("motion") and anim["motion"] not in (library.get("motions") or {}):
            issues.append(_issue("unknown-motion", apath + ".motion", f"未知动效：{anim['motion']}（library.motions 未声明）"))
        if "durationMs" in anim and not (_is_num(anim["durationMs"]) and anim["durationMs"] > 0):
            issues.append(_issue("bad-animation-duration", apath + ".durationMs", "durationMs 须为正数"))
        if anim.get("layoutMode", "finalSize") not in ("finalSize", "participate"):
            issues.append(_issue("bad-layout-mode", apath + ".layoutMode", "layoutMode 须为 finalSize/participate"))
        if anim.get("loop") is not None:
            count = anim["loop"].get("count") if isinstance(anim["loop"], dict) else None
            if not (count == "infinite" or (isinstance(count, int) and not isinstance(count, bool) and count > 0)):
                issues.append(_issue("bad-animation-loop", apath + ".loop", "loop.count 须为正整数或 infinite"))
        if "reducedMotion" in anim and anim["reducedMotion"] not in REDUCED_MOTION_MODES:
            issues.append(_issue("bad-reduced-motion", apath + ".reducedMotion", f"reducedMotion 须为 final/none：{anim['reducedMotion']!r}"))
        binding = anim.get("progressBinding")
        if binding is not None:
            if not isinstance(binding, dict) or (
                    ("property" in binding) == ("behavior" in binding)):
                issues.append(_issue("bad-progress-binding", apath + ".progressBinding",
                                     "progressBinding 须恰有 property 或 behavior 之一"))
            elif "property" in binding:
                if binding["property"] not in prop_ids:
                    issues.append(_issue("unknown-progress-property", apath + ".progressBinding.property",
                                         f"progressBinding 绑定未声明属性：{binding['property']}"))
                lo, hi = binding.get("min", 0), binding.get("max", 1)
                if not (_is_num(lo) and _is_num(hi) and lo < hi):
                    issues.append(_issue("bad-progress-binding-range", apath + ".progressBinding",
                                         f"progressBinding min 须小于 max：min={lo!r} max={hi!r}"))
            elif binding["behavior"] not in behavior_ids and binding["behavior"] not in {
                    b.get("primitive") for b in behaviors if isinstance(b, dict)}:
                issues.append(_issue("unknown-progress-behavior", apath + ".progressBinding.behavior",
                                     f"progressBinding 引用未知行为：{binding['behavior']}"))
        frames = anim.get("keyframes") or []
        ats = [f.get("at") for f in frames if isinstance(f, dict)]
        if not frames or any(not _is_num(a) or a < 0 or a > 1 for a in ats) or ats != sorted(ats):
            issues.append(_issue("bad-keyframes", apath + ".keyframes", "关键帧 at 须在 0..1 且升序"))
        for frame in frames:
            for lid, spec in ((frame.get("layers") or {}).items() if isinstance(frame, dict) else []):
                if lid not in layer_ids:
                    issues.append(_issue("unknown-keyframe-layer", apath, f"关键帧引用未知图层：{lid}"))
                if not isinstance(spec, dict):
                    issues.append(_issue("bad-keyframe-layer", apath, f"关键帧图层规格须为对象：{lid}")); continue
                if "seed" in spec and not _is_point(spec["seed"]):
                    issues.append(_issue("bad-seed", apath, f"seed 须为 [x,y]：{spec['seed']!r}"))
                if "born" in spec and spec["born"] not in BORN_MODES:
                    issues.append(_issue("bad-born", apath, f"born 须为 seed/clip/fade：{spec['born']!r}"))
                if "opacity" in spec and not (_is_num(spec["opacity"]) and 0 <= spec["opacity"] <= 1):
                    issues.append(_issue("bad-keyframe-opacity", apath, "关键帧 opacity 须在 0..1"))
                if "rest" in spec and not isinstance(spec["rest"], bool):
                    issues.append(_issue("bad-keyframe-rest", apath, "关键帧 rest 须为布尔"))
    sem = comp.get("semantics")
    if sem is not None:
        if not isinstance(sem, dict):
            issues.append(_issue("bad-semantics", base + ".semantics", "semantics 须为对象"))
        else:
            if sem.get("role") and sem["role"] not in SEMANTIC_ROLES:
                issues.append(_issue("unknown-semantic-role", base + ".semantics.role", f"未知语义角色：{sem['role']}"))
            if "focusable" in sem and not isinstance(sem["focusable"], bool):
                issues.append(_issue("bad-semantics-focusable", base + ".semantics.focusable", "focusable 须为布尔"))
            if "stableId" in sem and not (isinstance(sem["stableId"], str) and re.match(r"^[A-Za-z][A-Za-z0-9_-]*$", sem["stableId"])):
                issues.append(_issue("bad-semantics-stable-id", base + ".semantics.stableId", "stableId 须为稳定标识字符串"))
            if sem.get("labelFrom") and sem["labelFrom"] not in prop_ids:
                issues.append(_issue("unknown-semantics-label-from", base + ".semantics.labelFrom", f"语义标签绑定未声明属性：{sem['labelFrom']}"))
            if sem.get("valueFrom") and sem["valueFrom"] not in prop_ids:
                issues.append(_issue("unknown-semantics-value-from", base + ".semantics.valueFrom", f"语义值绑定未声明属性：{sem['valueFrom']}"))
            if "valueText" in sem and not isinstance(sem["valueText"], str):
                issues.append(_issue("bad-semantics-value-text", base + ".semantics.valueText", "valueText 须为字符串（可含 {value} 占位）"))
    _check_state_machine(comp, base, issues)
    return issues


def _validate_shape(shape, path):
    issues = []
    if not isinstance(shape, dict):
        return [_issue("shape-not-object", path, "shape 须为对象")]
    stype = shape.get("type")
    if stype not in SHAPE_TYPES:
        issues.append(_issue("unknown-shape-type", path,
                             f"未知 shape type：{stype!r}"))
    elif stype == "path":
        anchors = shape.get("anchors")
        min_anchors = 3 if shape.get("closed", True) else 2
        if not (isinstance(anchors, list) and len(anchors) >= min_anchors
                and all(_is_point(a) for a in anchors)):
            issues.append(_issue("bad-anchors", path + ".anchors",
                                 f"路径 anchors 须为至少 {min_anchors} 个 [x,y]"
                                 "（闭合 3、开放 2）"))
        handles = shape.get("handles")
        if handles is not None:
            ok = isinstance(anchors, list) and isinstance(handles, list) \
                and len(handles) == len(anchors) and all(
                    h is None or (isinstance(h, list) and len(h) == 2
                                  and all(_is_point(p) for p in h))
                    for h in handles)
            if not ok:
                issues.append(_issue("bad-handles", path + ".handles",
                                     "handles 须与 anchors 等长，每项为 "
                                     "[[入控x,入控y],[出控x,出控y]] 或 null"))
        # anchorTypes（C2 加性可选）：编辑语义，缺省 corner；
        # 几何真相仍是 handles，求值不读此字段
        anchor_types = shape.get("anchorTypes")
        if "anchorTypes" in shape:
            ok = isinstance(anchors, list) \
                and isinstance(anchor_types, list) \
                and len(anchor_types) == len(anchors) \
                and all(t in ANCHOR_TYPES for t in anchor_types)
            if not ok:
                issues.append(_issue(
                    "bad-anchor-types", path + ".anchorTypes",
                    "anchorTypes 须与 anchors 等长，每项为 "
                    "corner/smooth/symmetric 之一（缺省 corner）"))
    elif stype == "roundRect":
        if not _is_rect(shape.get("rect")):
            issues.append(_issue("bad-rect", path + ".rect",
                                 "roundRect 须含 rect [x,y,w,h]"))
        if not (_is_num(shape.get("radius", 0)) and shape.get("radius", 0) >= 0):
            issues.append(_issue("bad-radius", path + ".radius",
                                 "radius 须为非负数"))
    elif stype == "ellipse":
        if not _is_rect(shape.get("rect")):
            issues.append(_issue("bad-rect", path + ".rect",
                                 "ellipse 须含 rect [x,y,w,h]"))
    return issues


# ---------------------------------------------------------------- 几何

def _cubic(p0, c1, c2, p1, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * c1[0]
            + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
            u ** 3 * p0[1] + 3 * u * u * t * c1[1]
            + 3 * u * t * t * c2[1] + t ** 3 * p1[1])


_GEOM_CACHE = {}
_GEOM_CACHE_MAX = 4096


def _shape_key(shape):
    """形状内容键（只含几何字段）：模型 dict 每轮求值被深拷贝/
    重建，id 不可用；内容键使 flatten/resample 跨轮命中，形状
    被编辑改动后键随之变化，不会读到旧几何。"""
    stype = shape["type"]
    if stype == "ellipse":
        return (stype, tuple(shape["rect"]))
    if stype == "roundRect":
        return (stype, tuple(shape["rect"]), shape.get("radius", 0))
    handles = shape.get("handles")
    return (stype, tuple(tuple(a) for a in shape["anchors"]),
            None if not handles else tuple(
                None if h is None else (tuple(h[0]), tuple(h[1]))
                for h in handles),
            bool(shape.get("closed", True)))


def _geom_cached(key, build):
    hit = _GEOM_CACHE.get(key)
    if hit is None:
        if len(_GEOM_CACHE) >= _GEOM_CACHE_MAX:
            _GEOM_CACHE.clear()
        hit = build()
        _GEOM_CACHE[key] = hit
    return list(hit)


def flatten_shape(shape):
    """形状展平为闭合折线点列（设计坐标，不含重复末点）。
    结果按形状内容缓存（返回副本，调用方改动不污染缓存）。"""
    return _geom_cached(("flat", _shape_key(shape)),
                        lambda: _flatten_shape(shape))


def _flatten_shape(shape):
    stype = shape["type"]
    if stype == "ellipse":
        x, y, w, h = shape["rect"]
        return [(x + w / 2 + w / 2 * math.cos(2 * math.pi * i / 288),
                 y + h / 2 + h / 2 * math.sin(2 * math.pi * i / 288))
                for i in range(288)]
    if stype == "roundRect":
        x, y, w, h = shape["rect"]
        r = min(shape.get("radius", 0), w / 2, h / 2)
        pts = []
        corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                   (x + r, y + h - r, 90), (x + r, y + r, 180)]
        for cx, cy, start in corners:
            for i in range(49):
                a = math.radians(start + 90 * i / 48)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return pts
    anchors = [tuple(a) for a in shape["anchors"]]
    handles = shape.get("handles") or [None] * len(anchors)
    closed = shape.get("closed", True)
    seg_count = len(anchors) if closed else len(anchors) - 1
    pts = []
    for i in range(seg_count):
        p0 = anchors[i]
        p1 = anchors[(i + 1) % len(anchors)]
        h0 = handles[i]
        h1 = handles[(i + 1) % len(anchors)]
        c1 = tuple(h0[1]) if h0 else p0
        c2 = tuple(h1[0]) if h1 else p1
        steps = 64 if (h0 or h1) else 1
        for s in range(steps):
            pts.append(_cubic(p0, c1, c2, p1, s / steps))
    if not closed:
        pts.append(anchors[-1])
    return pts


def resample_closed(points, n=RESAMPLE_N):
    """闭合折线按弧长重采样为 n 点，起始点为 points[0]。"""
    if not points:
        return []
    segs = []
    total = 0.0
    for i in range(len(points)):
        a = points[i]
        b = points[(i + 1) % len(points)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, d))
        total += d
    if total == 0:
        return [points[0]] * n
    out = []
    idx = 0
    acc = 0.0
    for k in range(n):
        target = total * k / n
        while idx < len(segs) - 1 and acc + segs[idx][2] < target:
            acc += segs[idx][2]
            idx += 1
        a, b, d = segs[idx]
        t = 0.0 if d == 0 else (target - acc) / d
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _resampled_shape(shape, n=RESAMPLE_N):
    return _geom_cached(
        ("resample", n, _shape_key(shape)),
        lambda: resample_closed(_flatten_shape(shape), n))


def rest_points(layer):
    """路径图层静止形顶点（设计坐标，64 点重采样）。"""
    return _resampled_shape(layer["shape"])


def polygon_area(points):
    s = 0.0
    for i in range(len(points)):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % len(points)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def point_in_polygon(point, polygon):
    """射线法点内判定（边缘点结果不保证，容差带见一致性套件口径）。"""
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside


# ---------------------------------------------------------------- 动效

def _bezier_ease(points, x):
    x1, y1, x2, y2 = points
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    t = x
    for _ in range(32):
        u = 1 - t
        bx = 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3
        dx = 3 * u * u * x1 + 6 * u * t * (x2 - x1) + 3 * t * t * (1 - x2)
        if abs(bx - x) < 1e-9 or dx == 0:
            break
        t -= (bx - x) / dx
        t = min(1.0, max(0.0, t))
    u = 1 - t
    return 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3


def _spring_ease(stiffness, damping, x):
    """弹簧阶跃响应：damping 为阻尼比 ζ，stiffness 为 ω²。允许过冲。"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    omega = math.sqrt(max(stiffness, 1e-9))
    zeta = damping
    # 归一化进度映射到时间：x=1 时包络衰减到约 e^-4，基本收敛
    t = x * 4.0 / (omega * max(zeta, 0.05)) if zeta < 1 else x * 4.0 / omega
    if zeta < 1:
        wd = omega * math.sqrt(1 - zeta * zeta)
        return 1 - math.exp(-zeta * omega * t) * (
            math.cos(wd * t) + zeta * omega / wd * math.sin(wd * t))
    return 1 - math.exp(-omega * t) * (1 + omega * t)


def ease(motion, p):
    if motion is None:
        return p
    if motion.get("type") == "bezier":
        return _bezier_ease(motion["points"], p)
    if motion.get("type") == "spring":
        return _spring_ease(motion["stiffness"], motion["damping"], p)
    raise DrawlibError("bad-motion", f"未知动效 type：{motion.get('type')!r}")



# ---------------------------------------------------------------- 行为状态面
# 纯函数：不修改入参。behavior_state 以行为 id 为键（id 缺省=primitive）：
#   scroll {offset:[x,y]}、overlay {open:bool}、select {selected,value}、
#   valueDrag {value}、focus {focused,index}、gesture {last}、
#   tap/press {pressed}、layout/rootContainer/drag {}、
#   textEdit（legacy input 映射）{text,caret,selStart,selEnd,
#   composing:null|{start,end,text},undo,redo,valid,error}；
# 组件 stateMachine 另占键 "stateMachine" {current}，根状态另占键
# "root" {keyboardHeight,insets?}（求值键盘避让/inset，见 evaluate）。
# 文本索引为 Unicode 码点（Python str 索引）；IME 桥负责与平台
# UTF-16 索引转换。text 含组词串，composing 区间在 text 内。

def _behaviors_of(component):
    return [b for b in component.get("behaviors") or []
            if isinstance(b, dict) and b.get("primitive")]


def _find_behavior(component, ref=None, primitive=None):
    """按 id（缺省 primitive）或 primitive 名找行为条目。"""
    behaviors = _behaviors_of(component)
    if ref is not None:
        if isinstance(ref, dict):
            return ref
        for behavior in behaviors:
            if behavior_id(behavior) == ref:
                return behavior
        wanted = "textEdit" if ref == "input" else ref
        for behavior in behaviors:
            if _primitive(behavior) == wanted:
                return behavior
        return None
    if primitive is not None:
        wanted = "textEdit" if primitive == "input" else primitive
        for behavior in behaviors:
            if _primitive(behavior) == wanted:
                return behavior
    return behaviors[0] if behaviors else None


def _property_defaults(component):
    return {p["id"]: p.get("default")
            for p in component.get("properties") or []
            if isinstance(p, dict) and p.get("id")}


def _clamp(value, lo, hi):
    return min(hi, max(lo, value))


def _snap_value(value, params):
    lo = params.get("min", 0)
    hi = params.get("max", 1)
    value = _clamp(value, lo, hi)
    step = params.get("step")
    if _is_num(step) and step > 0:
        value = lo + round((value - lo) / step) * step
        value = _clamp(value, lo, hi)
    return round(value, 6) if isinstance(value, float) else value


TEXT_UNDO_LIMIT = 64


def _text_params(behavior):
    """textEdit 参数归一化（缺省口径）：multiline/readOnly 缺省
    False，inputType 缺省 text，action 缺省单行 done/多行 none，
    placeholder/initialText 缺省空/None，validate 缺省 {}。"""
    params = (behavior or {}).get("params") or {}
    multiline = bool(params.get("multiline", False))
    return {
        "multiline": multiline,
        "placeholder": params.get("placeholder") or "",
        "maxLength": params.get("maxLength"),
        "inputType": params.get("inputType", "text"),
        "action": params.get("action") or ("none" if multiline else "done"),
        "readOnly": bool(params.get("readOnly", False)),
        "textLayer": params.get("textLayer"),
        "initialText": params.get("initialText"),
        "validate": params.get("validate") or {},
        "submitEvent": params.get("submitEvent"),
    }


def _text_validate(params, text):
    """文本校验纯函数 -> (valid, error)。error ∈ required/
    minLength/maxLength/pattern/None；pattern 为正则 fullmatch
    （同口径实现，不留残差）。空文本且非 required 时跳过
    minLength/pattern（可选字段口径）。长度为码点数。"""
    spec = params.get("validate") or {}
    if spec.get("required") and not text:
        return False, "required"
    max_length = params.get("maxLength")
    if isinstance(max_length, int) and len(text) > max_length:
        return False, "maxLength"
    if text:
        min_length = spec.get("minLength")
        if isinstance(min_length, int) and len(text) < min_length:
            return False, "minLength"
        pattern = spec.get("pattern")
        if pattern:
            try:
                if re.fullmatch(pattern, text) is None:
                    return False, "pattern"
            except re.error:
                return False, "pattern"
    return True, None


def _clamp_index(value, length):
    if not isinstance(value, int) or isinstance(value, bool):
        value = length
    return min(length, max(0, value))


def _normalize_text_entry(entry, params):
    """文本状态归一化：补齐字段、钳制光标/选区/组词区间到码点
    范围、重算 valid/error。原地改 entry（调用方已深拷贝）。"""
    text = entry.get("text")
    entry["text"] = text if isinstance(text, str) else (
        "" if text is None else str(text))
    length = len(entry["text"])
    entry["caret"] = _clamp_index(entry.get("caret"), length)
    sel_start = _clamp_index(entry.get("selStart"), entry["caret"]) \
        if "selStart" in entry else entry["caret"]
    sel_end = _clamp_index(entry.get("selEnd"), entry["caret"]) \
        if "selEnd" in entry else entry["caret"]
    if sel_start > sel_end:
        sel_start, sel_end = sel_end, sel_start
    entry["selStart"], entry["selEnd"] = sel_start, sel_end
    composing = entry.get("composing")
    if isinstance(composing, dict):
        start = _clamp_index(composing.get("start"), length)
        end = _clamp_index(composing.get("end"), length)
        if start > end:
            start, end = end, start
        entry["composing"] = {"start": start, "end": end,
                              "text": entry["text"][start:end]}
    else:
        entry["composing"] = None
    if not isinstance(entry.get("undo"), list):
        entry["undo"] = []
    if not isinstance(entry.get("redo"), list):
        entry["redo"] = []
    entry["undo"] = entry["undo"][-TEXT_UNDO_LIMIT:]
    entry["redo"] = entry["redo"][-TEXT_UNDO_LIMIT:]
    entry["valid"], entry["error"] = _text_validate(params, entry["text"])
    return entry


def _text_snapshot(entry):
    return {"text": entry["text"], "caret": entry["caret"],
            "selStart": entry["selStart"], "selEnd": entry["selEnd"]}


def _push_undo(entry, snapshot):
    entry["undo"] = (entry.get("undo") or []) + [snapshot]
    entry["undo"] = entry["undo"][-TEXT_UNDO_LIMIT:]
    entry["redo"] = []


def behavior_initial_state(component):
    """由 behaviors/stateMachine/属性默认值派生初始行为状态。"""
    defaults = _property_defaults(component)
    state = {}
    for behavior in _behaviors_of(component):
        primitive = behavior["primitive"]
        params = behavior.get("params") or {}
        prop = behavior.get("property")
        if primitive == "scroll":
            state[behavior_id(behavior)] = {"offset": [0, 0]}
        elif primitive == "overlay":
            opened = params.get("open", defaults.get(prop, False))
            state[behavior_id(behavior)] = {"open": bool(opened)}
        elif primitive == "select":
            mode = params.get("mode", "toggle")
            initial = defaults[prop] if prop in defaults else params.get("value")
            if mode == "toggle":
                selected = bool(initial)
            elif mode == "multiple":
                selected = list(initial) if isinstance(initial, list) else (
                    [] if initial is None else [initial])
            elif "value" in params:
                # params.value 为本项标识，property 为当前选择：
                # 属性值等于本项（或布尔真）时本项选中
                chosen = initial == params["value"] or initial is True
                selected = params["value"] if chosen else None
            else:
                selected = initial
            state[behavior_id(behavior)] = {
                "selected": copy.deepcopy(selected),
                # single 的 value 为当前选择（property 口径），
                # selected 为本项是否选中
                "value": copy.deepcopy(
                    initial if mode == "single" and "value" in params
                    else selected)}
        elif primitive == "valueDrag":
            initial = params.get("value", defaults.get(prop, params.get("min", 0)))
            if not _is_num(initial):
                initial = params.get("min", 0)
            state[behavior_id(behavior)] = {
                "value": _snap_value(float(initial), params)}
        elif primitive == "focus":
            order = list(params.get("order") or [])
            state[behavior_id(behavior)] = {
                "focused": order[0] if order else None,
                "index": 0 if order else -1}
        elif primitive == "gesture":
            state[behavior_id(behavior)] = {"last": None}
        elif primitive in ("tap", "press"):
            state[behavior_id(behavior)] = {"pressed": False}
        elif _primitive(behavior) == "textEdit":
            text_params = _text_params(behavior)
            initial = text_params["initialText"]
            if initial is None:
                initial = defaults.get(prop, "")
            if not isinstance(initial, str):
                initial = "" if initial is None else str(initial)
            state[behavior_id(behavior)] = _normalize_text_entry({
                "text": initial, "caret": len(initial),
                "selStart": len(initial), "selEnd": len(initial),
                "composing": None, "undo": [], "redo": []}, text_params)
        else:
            state[behavior_id(behavior)] = {}
    machine = component.get("stateMachine")
    if isinstance(machine, dict) and machine.get("initial"):
        state["stateMachine"] = {"current": machine["initial"]}
    return state


def _merged_behavior_state(component, behavior_state):
    state = behavior_initial_state(component)
    for key, value in (behavior_state or {}).items():
        if isinstance(value, dict) and isinstance(state.get(key), dict):
            state[key] = {**state[key], **copy.deepcopy(value)}
        else:
            state[key] = copy.deepcopy(value)
    for behavior in _behaviors_of(component):
        if _primitive(behavior) == "textEdit":
            entry = state.get(behavior_id(behavior))
            if isinstance(entry, dict):
                _normalize_text_entry(entry, _text_params(behavior))
    return state


def _behavior_property_values(component, state):
    """行为状态回写的属性值（select/valueDrag/scroll/overlay）。"""
    values = {}
    for behavior in _behaviors_of(component):
        prop = behavior.get("property")
        if not prop:
            continue
        entry = state.get(behavior_id(behavior)) or {}
        primitive = behavior["primitive"]
        if primitive == "select" and "selected" in entry:
            values[prop] = copy.deepcopy(entry.get("value", entry["selected"]))
        elif primitive == "valueDrag" and "value" in entry:
            values[prop] = entry["value"]
        elif primitive == "overlay" and "open" in entry:
            values[prop] = bool(entry["open"])
        elif primitive == "scroll" and "offset" in entry:
            values[prop] = copy.deepcopy(entry["offset"])
        elif _primitive(behavior) == "textEdit" and "text" in entry:
            values[prop] = entry["text"]
    return values


def _layer_natural_rect(component, layer_id):
    for layer in component.get("layers") or []:
        if isinstance(layer, dict) and layer.get("id") == layer_id:
            bbox = _layer_bbox(layer)
            return list(bbox) if bbox else [0, 0, 0, 0]
    raise DrawlibError("unknown-behavior-layer",
                       f"布局引用未知图层：{layer_id}（组件 {component.get('id')}）")


def layout_rects(component, behavior=None, size=None):
    """layout 原语：items 图层 id -> rect [x,y,w,h]（size 空间；
    size 缺省为 designSize，gap/padding/自然尺寸按 size/design 缩放）。

    direction column/row：主轴按自然尺寸+gap 排布，justify 定主轴起点/
    分布，align 定交叉轴（stretch 拉满交叉轴，缺省 stretch）；
    stack：justify 定横向、align 定纵向（start 保留设计位置、
    stretch 两轴拉满）；
    grid：columns 列均分可用区，align 定格内横向、justify 定格内纵向
    （spaceBetween 按 center），stretch 填满格。
    """
    entry = _find_behavior(component, behavior, "layout")
    if entry is None:
        return {}
    params = entry.get("params") if isinstance(entry, dict) else None
    if params is None and isinstance(entry, dict) and "direction" in entry:
        params = entry
    params = params or {}
    design_w, design_h = component["designSize"]
    actual_w, actual_h = size if size else (design_w, design_h)
    sx, sy = actual_w / design_w, actual_h / design_h
    rect = params.get("rect") or [0, 0, design_w, design_h]
    area = [rect[0] * sx, rect[1] * sy, rect[2] * sx, rect[3] * sy]
    padding = params.get("padding", 0)
    if _is_num(padding):
        pad = [padding, padding, padding, padding]
    else:
        pad = list(padding)
    pad_t, pad_r, pad_b, pad_l = pad[0] * sy, pad[1] * sx, pad[2] * sy, pad[3] * sx
    avail_x, avail_y = area[0] + pad_l, area[1] + pad_t
    avail_w = max(0.0, area[2] - pad_l - pad_r)
    avail_h = max(0.0, area[3] - pad_t - pad_b)
    gap = params.get("gap", 0)
    items = list(params.get("items") or [])
    natural = {}
    for lid in items:
        nat = _layer_natural_rect(component, lid)
        natural[lid] = (nat[2] * sx, nat[3] * sy)
    direction = params.get("direction", "column")
    align = params.get("align", "stretch")
    justify = params.get("justify", "start")
    result = {}

    def cross(pos, avail, extent, mode):
        if mode == "center":
            return pos + (avail - extent) / 2, extent
        if mode == "end":
            return pos + avail - extent, extent
        if mode == "stretch":
            return pos, avail
        return pos, extent

    if direction in ("column", "row"):
        vertical = direction == "column"
        gap_main = gap * (sy if vertical else sx)
        extents = [natural[lid][1 if vertical else 0] for lid in items]
        total = sum(extents) + gap_main * max(0, len(items) - 1)
        avail_main = avail_h if vertical else avail_w
        start_main = avail_y if vertical else avail_x
        extra = 0.0
        if justify == "center":
            start_main += (avail_main - total) / 2
        elif justify == "end":
            start_main += avail_main - total
        elif justify == "spaceBetween" and len(items) > 1:
            extra = max(0.0, (avail_main - total) / (len(items) - 1))
        # center/end overflow clamp: anchor at start edge
        # (keyboard resize must not push first item offscreen)
        origin_main = avail_y if vertical else avail_x
        if start_main < origin_main:
            start_main = origin_main
        cursor = start_main
        for lid, extent in zip(items, extents):
            nat_w, nat_h = natural[lid]
            if vertical:
                x, w = cross(avail_x, avail_w, nat_w, align)
                result[lid] = [x, cursor, w, nat_h]
            else:
                y, h = cross(avail_y, avail_h, nat_h, align)
                result[lid] = [cursor, y, nat_w, h]
            cursor += extent + gap_main + extra
    elif direction == "stack":
        for lid in items:
            nat = _layer_natural_rect(component, lid)
            nat_w, nat_h = natural[lid]
            if align == "stretch":
                result[lid] = [avail_x, avail_y, avail_w, avail_h]
                continue
            if justify in ("start", "spaceBetween"):
                x, w = nat[0] * sx, nat_w
            else:
                x, w = cross(avail_x, avail_w, nat_w, justify)
            if align == "start":
                y, h = nat[1] * sy, nat_h
            else:
                y, h = cross(avail_y, avail_h, nat_h, align)
            result[lid] = [x, y, w, h]
    elif direction == "grid":
        columns = params.get("columns") or max(
            1, math.ceil(math.sqrt(len(items)))) if items else 1
        rows = math.ceil(len(items) / columns) if items else 0
        gap_x, gap_y = gap * sx, gap * sy
        cell_w = (avail_w - gap_x * (columns - 1)) / columns if columns else 0
        cell_h = (avail_h - gap_y * (rows - 1)) / rows if rows else 0
        for index, lid in enumerate(items):
            col, row = index % columns, index // columns
            cell_x = avail_x + col * (cell_w + gap_x)
            cell_y = avail_y + row * (cell_h + gap_y)
            nat_w, nat_h = natural[lid]
            x, w = cross(cell_x, cell_w, min(nat_w, cell_w), align)
            y, h = cross(cell_y, cell_h, min(nat_h, cell_h),
                         justify if justify != "spaceBetween" else "center")
            if align == "stretch":
                y, h = cell_y, cell_h
            result[lid] = [x, y, w, h]
    else:
        raise DrawlibError("bad-behavior-params",
                           f"layout direction 未知：{direction!r}")
    return {lid: [round(v, 6) for v in rect] for lid, rect in result.items()}


def _scroll_clamp_offset(params, offset, component=None):
    axis = params.get("axis", "vertical")
    viewport = params.get("viewport") or (
        [0, 0] + list(component["designSize"]) if component else [0, 0, 0, 0])
    content = params.get("contentSize") or [viewport[2], viewport[3]]
    max_x = max(0.0, content[0] - viewport[2])
    max_y = max(0.0, content[1] - viewport[3])
    x = _clamp(float(offset[0]), 0.0, max_x) if axis in ("horizontal", "both") else 0.0
    y = _clamp(float(offset[1]), 0.0, max_y) if axis in ("vertical", "both") else 0.0
    return [round(x, 6), round(y, 6)]


def scroll_visible_range(component, behavior=None, offset=None):
    """scroll 虚拟窗口条目区间 [start, end)（overscan 为逻辑单位外扩）。
    无 itemSize/itemCount 时返回 (0, len(items))。"""
    entry = _find_behavior(component, behavior, "scroll")
    if entry is None:
        return (0, 0)
    params = entry.get("params") or {}
    items = params.get("items") or []
    count = params.get("itemCount", len(items))
    item_size = params.get("itemSize")
    if not item_size or not count:
        return (0, count)
    axis = params.get("axis", "vertical")
    viewport = params.get("viewport") or [0, 0] + list(component["designSize"])
    if offset is None:
        offset = [0, 0]
    if _is_num(offset):
        offset = [offset, offset]
    offset = _scroll_clamp_offset(params, offset, component)
    if axis == "horizontal":
        main_offset, main_view = offset[0], viewport[2]
        size_main = item_size[0] if isinstance(item_size, list) else item_size
    else:
        main_offset, main_view = offset[1], viewport[3]
        size_main = item_size[1] if isinstance(item_size, list) else item_size
    overscan = params.get("overscan", 0)
    start = max(0, math.floor((main_offset - overscan) / size_main))
    end = min(count, math.ceil(
        (main_offset + main_view + overscan) / size_main))
    return (start, max(start, end))


def _path_polyline(component, layer_id):
    """路径图层折线（设计坐标）：开放路径不闭合，闭合/参数形含回边。"""
    for layer in component.get("layers") or []:
        if isinstance(layer, dict) and layer.get("id") == layer_id:
            shape = layer.get("shape")
            if not isinstance(shape, dict):
                bbox = _layer_bbox(layer)
                if bbox is None:
                    break
                x, y, w, h = bbox
                return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True
            points = flatten_shape(shape)
            closed = shape.get("type") != "path" or shape.get("closed", True)
            return points, closed
    raise DrawlibError("unknown-behavior-layer",
                       f"引用未知路径图层：{layer_id}（组件 {component.get('id')}）")


def _point_at_arc(points, closed, fraction):
    segments = []
    total = 0.0
    count = len(points) if closed else len(points) - 1
    for i in range(count):
        a, b = points[i], points[(i + 1) % len(points)]
        length = math.dist(a, b)
        segments.append((a, b, length))
        total += length
    if total == 0:
        return points[0]
    target = _clamp(fraction, 0.0, 1.0) * total
    acc = 0.0
    for a, b, length in segments:
        if acc + length >= target:
            t = 0.0 if length == 0 else (target - acc) / length
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        acc += length
    return segments[-1][1]


def _arc_fraction_at_point(points, closed, point):
    """点到折线最近点的弧长占比（沿路径 scrub 映射）。"""
    count = len(points) if closed else len(points) - 1
    lengths = [math.dist(points[i], points[(i + 1) % len(points)])
               for i in range(count)]
    total = sum(lengths)
    if total == 0:
        return 0.0
    best_dist, best_arc, acc = None, 0.0, 0.0
    for i in range(count):
        a, b = points[i], points[(i + 1) % len(points)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        span = dx * dx + dy * dy
        t = 0.0 if span == 0 else _clamp(
            ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / span, 0.0, 1.0)
        nearest = (a[0] + dx * t, a[1] + dy * t)
        dist = math.dist(point, nearest)
        if best_dist is None or dist < best_dist:
            best_dist, best_arc = dist, acc + lengths[i] * t
        acc += lengths[i]
    return best_arc / total


def value_from_point(component, behavior=None, point=None):
    """valueDrag 值映射：axis=path 沿 pathLayer 弧长最近点占比；
    horizontal/vertical 按 trackLayer 包围盒（无则组件设计尺寸）线性。
    结果按 min/max/step 钳制吸附。point 为设计坐标。"""
    if point is None and isinstance(behavior, (list, tuple)):
        behavior, point = None, behavior
    entry = _find_behavior(component, behavior, "valueDrag")
    if entry is None:
        raise DrawlibError("unknown-behavior",
                           f"组件 {component.get('id')} 无 valueDrag 行为")
    params = entry.get("params") or {}
    lo, hi = params.get("min", 0), params.get("max", 1)
    axis = params.get("axis", "horizontal")
    if axis == "path":
        points, closed = _path_polyline(component, params.get("pathLayer"))
        fraction = _arc_fraction_at_point(points, closed, point)
    else:
        if params.get("trackLayer"):
            rect = _layer_natural_rect(component, params["trackLayer"])
        else:
            rect = [0, 0] + list(component["designSize"])
        if axis == "vertical":
            fraction = (point[1] - rect[1]) / rect[3] if rect[3] else 0.0
        else:
            fraction = (point[0] - rect[0]) / rect[2] if rect[2] else 0.0
    return _snap_value(lo + _clamp(fraction, 0.0, 1.0) * (hi - lo), params)


def focus_traversal(component, behavior=None):
    """focus 原语遍历序（图层 id 列表）。无 focus 行为返回空表。"""
    entry = _find_behavior(component, behavior, "focus")
    if entry is None:
        return []
    return list((entry.get("params") or {}).get("order") or [])


def next_focus(component, current=None, direction=1, behavior=None):
    """焦点遍历下一步：direction>0 下一个、<0 上一个；wrap 缺省 True，
    不回绕时到头返回当前（无当前返回首/末）。current 不在序内返回首/末。"""
    entry = _find_behavior(component, behavior, "focus")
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
    return order[_clamp(index, 0, len(order) - 1)]


def _announcement(component, state, value=None):
    sem = component.get("semantics") or {}
    defaults = _property_defaults(component)
    prop_values = {**defaults, **_behavior_property_values(component, state)}
    label = sem.get("label")
    if not label and sem.get("labelFrom"):
        label = prop_values.get(sem["labelFrom"])
    if not label:
        label = component.get("name") or component.get("id")
    if value is None and sem.get("valueFrom"):
        value = prop_values.get(sem["valueFrom"])
    if sem.get("valueText") and value is not None:
        value = sem["valueText"].replace("{value}", str(value))
    for behavior in _behaviors_of(component):
        if _primitive(behavior) == "textEdit" and _text_params(
                behavior)["inputType"] == "password" \
                and isinstance(value, str):
            value = "•" * len(value)
    machine_state = (state.get("stateMachine") or {}).get("current")
    derived = "normal"
    overlay_open = False
    for behavior in _behaviors_of(component):
        entry = state.get(behavior_id(behavior)) or {}
        primitive = behavior["primitive"]
        state_map = behavior.get("stateMap") or {}
        if primitive == "select" and entry.get("selected") not in (
                False, None, []):
            derived = state_map.get("selected", "selected")
            if (behavior.get("params") or {}).get("mode", "toggle") == "toggle" \
                    and "expanded" in (component.get("states") or []):
                derived = state_map.get("expanded", "expanded")
        elif primitive == "overlay" and entry.get("open"):
            derived = state_map.get("expanded", "expanded")
            overlay_open = True
        elif primitive == "focus" and entry.get("focused") and derived == "normal":
            derived = "focused"
    if machine_state and not overlay_open:
        derived = machine_state
    return {"role": sem.get("role") or "custom", "label": label,
            "value": copy.deepcopy(value), "state": derived}


def _guard_passes(guard, component, state):
    if guard is None:
        return True
    if isinstance(guard, bool):
        return guard
    values = {**_property_defaults(component),
              **_behavior_property_values(component, state)}
    text = str(guard).strip()
    for op in ("==", "!="):
        if op in text:
            key, _, expected = text.partition(op)
            actual = values.get(key.strip())
            matched = str(actual) == expected.strip().strip("'\"")
            return matched if op == "==" else not matched
    return bool(values.get(text))


def apply_behavior_event(component, state, event):
    """行为事件纯函数：(component, state, event) ->
    (新 state, emitted[], announcement{role,label,value,state})。
    不修改入参 state。事件形 {type, behavior?, value?, item?, point?,
    offset?, delta?, kind?, trigger?, to?, target?}；
    type ∈ tap/press/select/value/scroll/focusNext/focusPrev/focus/
    overlayOpen/overlayClose/gesture/transition/key 与文本事件
    textInsert{text}/textDelete{dir}/setSelection{start,end}/
    compositionStart/compositionUpdate{text}/compositionCommit{text?}/
    compositionCancel/clipboard{op:copy|cut|paste,text?}/undo/redo/
    submit。文本索引为码点，text 含组词串；组词中 backspace 先改
    组词串，commit 替换组词区间并进 undo（组词本身不进，栈上限
    64），maxLength 截断 emitted 带 truncated，readOnly 拒改
    emitted 带 rejected:"readOnly"，copy/cut 经 emitted clipboard
    条目回传选中文本，submit 带 valid/error/action。
    key 事件形 {type:"key", key: back/escape/tab/shiftTab/left/right/
    up/down/enter/space/backspace/delete/home/end/selectAll/copy/
    cut/paste/undo/redo}：back/escape 先取消组词、再关可关浮层
    （dismissOnBack 不为 False，drawer 缺省可关），tab/shiftTab
    等价 focusNext/focusPrev（modal dialog 打开时焦点陷阱在浮层
    content 内环），有 textEdit 时 left/right/home/end 等编辑键
    归文本（多行 up/down 移行、单行 enter=submit、多行 enter=
    换行），否则方向键调 valueDrag 值（step，缺省 (max-min)/20）
    或 scroll 偏移（itemSize 或视口一半），enter/space 依次切换
    overlay、选中 select toggle/single、发 tap 点击；无对应行为
    时未消费（emitted 空、state 不变，平台走默认，如返回退出）。
    overlay 开关同步同 property 的 toggle select 状态。
    emitted 条目 {event, behavior, value, property?, ...}，event
    缺省取行为声明 event，未声明取事件 type（key 取等价事件名；
    文本 change 取行为 event 或 "change"）。"""
    new_state = _merged_behavior_state(component, state)
    if not isinstance(event, dict) or not event.get("type"):
        raise DrawlibError("bad-behavior-event", "行为事件须含 type")
    etype = event["type"]
    emitted = []
    last_value = None

    def emit(behavior, value, fallback=None):
        entry = {"event": (behavior or {}).get("event") or fallback or etype,
                 "behavior": behavior_id(behavior) if behavior else None,
                 "value": copy.deepcopy(value)}
        if behavior and behavior.get("property"):
            entry["property"] = behavior["property"]
        emitted.append(entry)

    def target(primitive):
        behavior = _find_behavior(component, event.get("behavior"), primitive)
        if behavior is None or _primitive(behavior) != (
                "textEdit" if primitive == "input" else primitive):
            raise DrawlibError(
                "unknown-behavior",
                f"组件 {component.get('id')} 无 {primitive} 行为处理事件 {etype}")
        return behavior

    # ---- 文本状态面（textEdit，legacy input 映射） ----
    def find_text():
        behavior = _find_behavior(component, event.get("behavior"),
                                  "textEdit")
        return behavior if behavior is not None \
            and _primitive(behavior) == "textEdit" else None

    def emit_extra(behavior, name, value, extra=None):
        entry = {"event": name,
                 "behavior": behavior_id(behavior) if behavior else None,
                 "value": copy.deepcopy(value)}
        if behavior and behavior.get("property"):
            entry["property"] = behavior["property"]
        if extra:
            entry.update(extra)
        emitted.append(entry)

    def change_name(behavior):
        return (behavior or {}).get("event") or "change"

    def text_slot(behavior):
        entry = new_state.setdefault(behavior_id(behavior), {})
        return _normalize_text_entry(entry, _text_params(behavior))

    def reject_readonly(behavior, entry):
        nonlocal last_value
        last_value = entry["text"]
        emit_extra(behavior, change_name(behavior), entry["text"],
                   {"rejected": "readOnly"})

    def finish_text(behavior, entry, extra=None):
        nonlocal last_value
        _normalize_text_entry(entry, _text_params(behavior))
        last_value = entry["text"]
        emit_extra(behavior, change_name(behavior), entry["text"], extra)

    def strip_single_line(params, raw):
        return raw if params["multiline"] else raw.replace("\r", "") \
            .replace("\n", "")

    def insert_into(behavior, entry, raw, extra=None):
        params = _text_params(behavior)
        if params["readOnly"]:
            reject_readonly(behavior, entry)
            return
        if entry.get("composing"):
            entry["composing"] = None  # 先定稿组词串再插入
        raw = strip_single_line(params, raw if isinstance(raw, str) else "")
        start, end = entry["selStart"], entry["selEnd"]
        inserted, truncated = raw, False
        if isinstance(params["maxLength"], int):
            avail = max(0, params["maxLength"]
                        - (len(entry["text"]) - (end - start)))
            if len(inserted) > avail:
                inserted, truncated = inserted[:avail], True
        if not inserted and start == end:
            if truncated:
                finish_text(behavior, entry,
                            {**(extra or {}), "truncated": True})
            else:
                nonlocal_last(entry["text"])
            return
        _push_undo(entry, _text_snapshot(entry))
        entry["text"] = entry["text"][:start] + inserted \
            + entry["text"][end:]
        entry["caret"] = entry["selStart"] = entry["selEnd"] = \
            start + len(inserted)
        finish_text(behavior, entry,
                    {**(extra or {}),
                     **({"truncated": True} if truncated else {})})

    def nonlocal_last(value):
        nonlocal last_value
        last_value = value

    def delete_text(behavior, entry, direction):
        params = _text_params(behavior)
        if params["readOnly"]:
            reject_readonly(behavior, entry)
            return
        start, end = entry["selStart"], entry["selEnd"]
        if start == end:
            caret = entry["caret"]
            if direction == "backward" and caret > 0:
                start, end = caret - 1, caret
            elif direction == "forward" and caret < len(entry["text"]):
                start, end = caret, caret + 1
            else:
                nonlocal_last(entry["text"])
                return
        _push_undo(entry, _text_snapshot(entry))
        entry["text"] = entry["text"][:start] + entry["text"][end:]
        entry["caret"] = entry["selStart"] = entry["selEnd"] = start
        entry["composing"] = None
        finish_text(behavior, entry)

    def set_selection(behavior, entry, start, end):
        length = len(entry["text"])
        start = _clamp_index(start, length) if isinstance(start, int) \
            and not isinstance(start, bool) else entry["caret"]
        end = _clamp_index(end, length) if isinstance(end, int) \
            and not isinstance(end, bool) else start
        if start > end:
            start, end = end, start
        if (start, end) == (entry["selStart"], entry["selEnd"]) \
                and entry["caret"] == end:
            nonlocal_last(entry["text"])
            return
        entry["selStart"], entry["selEnd"], entry["caret"] = start, end, end
        _normalize_text_entry(entry, _text_params(behavior))
        nonlocal_last(entry["text"])
        emit_extra(behavior, "selectionChange", [start, end],
                   {"caret": end})

    def composition_op(behavior, entry, op, raw=None):
        params = _text_params(behavior)
        if params["readOnly"] and op != "cancel":
            reject_readonly(behavior, entry)
            return
        composing = entry.get("composing")
        if op == "start":
            if not composing:
                caret = entry["caret"]
                entry["selStart"] = entry["selEnd"] = caret
                entry["composing"] = {"start": caret, "end": caret,
                                      "text": ""}
            nonlocal_last(entry["text"])
            return
        if op == "update":
            if not composing:
                caret = entry["caret"]
                entry["selStart"] = entry["selEnd"] = caret
                composing = {"start": caret, "end": caret, "text": ""}
            raw = strip_single_line(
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
            finish_text(behavior, entry,
                        {"composition": "update",
                         **({"truncated": True} if truncated else {})})
            return
        if op == "cancel":
            if not composing:
                nonlocal_last(entry["text"])
                return
            start, end = composing["start"], composing["end"]
            entry["text"] = entry["text"][:start] + entry["text"][end:]
            entry["caret"] = entry["selStart"] = entry["selEnd"] = start
            entry["composing"] = None
            if end > start:
                finish_text(behavior, entry, {"composition": "cancel"})
            else:
                nonlocal_last(entry["text"])
            return
        # commit
        if not composing:
            if raw is not None:
                insert_into(behavior, entry, raw,
                            {"composition": "commit"})
            else:
                nonlocal_last(entry["text"])
            return
        start, end = composing["start"], composing["end"]
        final = composing["text"] if raw is None else strip_single_line(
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
            _push_undo(entry, before)
        finish_text(behavior, entry,
                    {"composition": "commit",
                     **({"truncated": True} if truncated else {})})

    def clipboard_op(behavior, entry, op, raw=None):
        params = _text_params(behavior)
        selected = entry["text"][entry["selStart"]:entry["selEnd"]]
        if op == "copy":
            emit_extra(behavior, "clipboard", selected, {"op": "copy"})
            nonlocal_last(entry["text"])
        elif op == "cut":
            if params["readOnly"]:
                reject_readonly(behavior, entry)
                return
            emit_extra(behavior, "clipboard", selected, {"op": "cut"})
            if selected:
                _push_undo(entry, _text_snapshot(entry))
                start = entry["selStart"]
                entry["text"] = entry["text"][:start] \
                    + entry["text"][entry["selEnd"]:]
                entry["caret"] = entry["selStart"] = entry["selEnd"] = start
                entry["composing"] = None
                finish_text(behavior, entry, {"clipboard": "cut"})
            else:
                nonlocal_last(entry["text"])
        elif op == "paste":
            if raw is None:
                emit_extra(behavior, "clipboard", "",
                           {"op": "paste", "rejected": "emptyClipboard"})
                nonlocal_last(entry["text"])
            else:
                insert_into(behavior, entry, raw, {"clipboard": "paste"})
        else:
            raise DrawlibError("unknown-clipboard-op",
                               f"未知 clipboard op：{op!r}"
                               "（须为 copy/cut/paste）")

    def undo_redo(behavior, entry, redo=False):
        params = _text_params(behavior)
        if params["readOnly"]:
            reject_readonly(behavior, entry)
            return
        source = entry["redo"] if redo else entry["undo"]
        if not source:
            nonlocal_last(entry["text"])
            return
        snapshot = source.pop()
        target_stack = entry["undo"] if redo else entry["redo"]
        target_stack.append(_text_snapshot(entry))
        entry["text"] = snapshot.get("text", "")
        entry["caret"] = snapshot.get("caret", len(entry["text"]))
        entry["selStart"] = snapshot.get("selStart", entry["caret"])
        entry["selEnd"] = snapshot.get("selEnd", entry["caret"])
        entry["composing"] = None
        finish_text(behavior, entry,
                    {"redo": True} if redo else {"undo": True})

    def submit_text(behavior, entry):
        params = _text_params(behavior)
        _normalize_text_entry(entry, params)
        nonlocal_last(entry["text"])
        emit_extra(behavior, params["submitEvent"] or "submit",
                   entry["text"],
                   {"valid": entry["valid"], "error": entry["error"],
                    "action": params["action"]})

    def text_key(behavior, key):
        entry = text_slot(behavior)
        params = _text_params(behavior)
        composing = entry.get("composing")
        if key == "backspace":
            if composing and composing["end"] > composing["start"]:
                composition_op(behavior, entry, "update",
                               composing["text"][:-1])
            elif composing:
                entry["composing"] = None
                nonlocal_last(entry["text"])
            else:
                delete_text(behavior, entry, "backward")
        elif key == "delete":
            if composing:
                caret = entry["caret"]
                if caret < composing["end"]:
                    composition_op(
                        behavior, entry, "update",
                        composing["text"][:caret - composing["start"]]
                        + composing["text"][caret - composing["start"] + 1:])
                else:
                    nonlocal_last(entry["text"])
            else:
                delete_text(behavior, entry, "forward")
        elif key in ("left", "right"):
            if entry["selStart"] != entry["selEnd"]:
                pos = entry["selStart"] if key == "left" else entry["selEnd"]
                set_selection(behavior, entry, pos, pos)
            else:
                pos = entry["caret"] + (-1 if key == "left" else 1)
                set_selection(behavior, entry, pos, pos)
        elif key in ("home", "end"):
            text, caret = entry["text"], entry["caret"]
            if key == "home":
                pos = text.rfind("\n", 0, caret) + 1
            else:
                found = text.find("\n", caret)
                pos = len(text) if found < 0 else found
            set_selection(behavior, entry, pos, pos)
        elif key in ("up", "down"):
            text, caret = entry["text"], entry["caret"]
            line_start = text.rfind("\n", 0, caret) + 1
            column = caret - line_start
            if key == "up":
                if line_start == 0:
                    set_selection(behavior, entry, 0, 0)
                else:
                    prev_end = line_start - 1
                    prev_start = text.rfind("\n", 0, prev_end) + 1
                    set_selection(behavior, entry,
                                  min(prev_start + column, prev_end),
                                  min(prev_start + column, prev_end))
            else:
                found = text.find("\n", caret)
                if found < 0:
                    set_selection(behavior, entry, len(text), len(text))
                else:
                    next_start = found + 1
                    next_end = text.find("\n", next_start)
                    if next_end < 0:
                        next_end = len(text)
                    pos = min(next_start + column, next_end)
                    set_selection(behavior, entry, pos, pos)
        elif key == "selectAll":
            set_selection(behavior, entry, 0, len(entry["text"]))
        elif key in ("copy", "cut", "paste"):
            clipboard_op(behavior, entry, key, event.get("text"))
        elif key in ("undo", "redo"):
            undo_redo(behavior, entry, redo=key == "redo")
        elif key == "enter":
            if params["multiline"]:
                insert_into(behavior, entry, "\n")
            else:
                submit_text(behavior, entry)
        elif key == "space":
            insert_into(behavior, entry, " ")

    def modal_focus_order(order):
        """打开的 modal dialog 焦点陷阱：遍历序只留浮层 content 内
        图层（focusTrap=False 时不陷阱）。无陷阱返回原序。"""
        for behavior in _behaviors_of(component):
            if _primitive(behavior) != "overlay":
                continue
            params = behavior.get("params") or {}
            if params.get("kind", "popup") != "dialog":
                continue
            if not params.get("modal", True) \
                    or params.get("focusTrap") is False:
                continue
            slot = new_state.get(behavior_id(behavior)) or {}
            if slot.get("open"):
                content = set(params.get("content") or [])
                restricted = [lid for lid in order if lid in content]
                return restricted
        return order


    if etype in ("tap", "press"):
        behavior = _find_behavior(component, event.get("behavior"), etype) \
            or _find_behavior(component, None, "gesture")
        if behavior is None:
            raise DrawlibError("unknown-behavior",
                               f"组件 {component.get('id')} 无 tap/press 行为")
        bid = behavior_id(behavior)
        pressed = bool(event.get("pressed", etype == "press"))
        new_state.setdefault(bid, {})["pressed"] = pressed
        last_value = pressed if etype == "press" else True
        emit(behavior, last_value)
    elif etype == "select":
        behavior = target("select")
        bid = behavior_id(behavior)
        params = behavior.get("params") or {}
        mode = params.get("mode", "toggle")
        entry = new_state.setdefault(bid, {})
        item = event.get("item", event.get("value", params.get("value")))
        if mode == "toggle":
            selected = bool(event["value"]) if isinstance(
                event.get("value"), bool) else not bool(entry.get("selected"))
        elif mode == "multiple":
            selected = list(entry.get("selected") or [])
            if item in selected:
                selected.remove(item)
            else:
                selected.append(item)
        else:
            # 单选：本项 params.value 为标识，选中值即 item；
            # 同组其他项标识等于 item 时选中、否则互斥清除
            selected = item if ("value" not in params
                                or item == params["value"]) else None
            group = params.get("group")
            if group:
                for other in _behaviors_of(component):
                    if other is behavior or other["primitive"] != "select":
                        continue
                    other_params = other.get("params") or {}
                    if other_params.get("group") == group:
                        other_entry = new_state.setdefault(
                            behavior_id(other), {})
                        other_selected = item if (
                            "value" not in other_params
                            or item == other_params["value"]) else None
                        other_entry["selected"] = other_selected
                        other_entry["value"] = copy.deepcopy(item)
        entry["selected"] = copy.deepcopy(selected)
        entry["value"] = copy.deepcopy(
            item if mode == "single" else selected)
        last_value = item if mode == "single" else selected
        emit(behavior, last_value)
    elif etype == "value":
        behavior = target("valueDrag")
        bid = behavior_id(behavior)
        params = behavior.get("params") or {}
        if event.get("point") is not None:
            value = value_from_point(component, behavior, event["point"])
        else:
            value = _snap_value(float(event.get("value", params.get("min", 0))),
                                params)
        new_state.setdefault(bid, {})["value"] = value
        last_value = value
        emit(behavior, value)
    elif etype == "scroll":
        behavior = target("scroll")
        bid = behavior_id(behavior)
        params = behavior.get("params") or {}
        entry = new_state.setdefault(bid, {"offset": [0, 0]})
        offset = list(entry.get("offset") or [0, 0])
        if event.get("offset") is not None:
            raw = event["offset"]
            offset = [raw, raw] if _is_num(raw) else list(raw)
        if event.get("delta") is not None:
            raw = event["delta"]
            delta = [raw, raw] if _is_num(raw) else list(raw)
            offset = [offset[0] + delta[0], offset[1] + delta[1]]
        entry["offset"] = _scroll_clamp_offset(params, offset, component)
        last_value = list(entry["offset"])
        emit(behavior, last_value)
    elif etype in ("focusNext", "focusPrev", "focus"):
        behavior = target("focus")
        bid = behavior_id(behavior)
        order = modal_focus_order(focus_traversal(component, behavior))
        entry = new_state.setdefault(bid, {})
        if etype == "focus":
            focused = event.get("target", event.get("value"))
            if focused not in order:
                raise DrawlibError("unknown-focus-target",
                                   f"焦点目标不在遍历序内：{focused!r}")
        elif not order:
            focused = entry.get("focused")  # modal 陷阱内无可聚焦层
        elif entry.get("focused") not in order:
            focused = order[0] if etype == "focusNext" else order[-1]
        else:
            step = 1 if etype == "focusNext" else -1
            wrap = (behavior.get("params") or {}).get("wrap", True)
            index = order.index(entry["focused"]) + step
            focused = order[index % len(order)] if wrap else \
                order[_clamp(index, 0, len(order) - 1)]
        entry["focused"] = focused
        entry["index"] = order.index(focused) if focused in order else -1
        last_value = focused
        emit(behavior, focused)
    elif etype in ("overlayOpen", "overlayClose", "overlay"):
        behavior = target("overlay")
        bid = behavior_id(behavior)
        opened = etype == "overlayOpen" or (
            etype == "overlay" and bool(event.get("open", event.get("value"))))
        new_state.setdefault(bid, {})["open"] = opened
        last_value = opened
        emit(behavior, opened)
    elif etype == "gesture":
        behavior = target("gesture")
        bid = behavior_id(behavior)
        kind = event.get("kind") or event.get("value")
        allowed = (behavior.get("params") or {}).get("kinds")
        if allowed and kind not in allowed:
            raise DrawlibError("unknown-gesture-kind",
                               f"手势 kind 未声明：{kind!r}（声明 {allowed}）")
        record = {"kind": kind}
        for key in ("point", "delta", "scale", "durationMs"):
            if key in event:
                record[key] = copy.deepcopy(event[key])
        new_state.setdefault(bid, {})["last"] = record
        last_value = kind
        emit(behavior, kind)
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
            if not _guard_passes(trans.get("guard"), component, new_state):
                continue
            chosen = trans
            break
        if chosen is not None:
            new_state["stateMachine"] = {"current": chosen["to"]}
            last_value = chosen["to"]
            entry = {"event": chosen.get("trigger") or etype,
                     "behavior": "stateMachine", "value": chosen["to"]}
            if chosen.get("animation"):
                entry["animation"] = chosen["animation"]
            emitted.append(entry)
        else:
            last_value = current
    elif etype in ("textInsert", "textDelete", "setSelection",
                   "compositionStart", "compositionUpdate",
                   "compositionCommit", "compositionCancel",
                   "clipboard", "undo", "redo", "submit"):
        behavior = target("textEdit")
        entry = text_slot(behavior)
        if etype == "textInsert":
            insert_into(behavior, entry, event.get("text", ""))
        elif etype == "textDelete":
            direction = event.get("dir", "backward")
            if direction not in ("backward", "forward"):
                raise DrawlibError(
                    "bad-behavior-event",
                    f"textDelete dir 须为 backward/forward：{direction!r}")
            if entry.get("composing"):
                text_key(behavior,
                         "backspace" if direction == "backward" else "delete")
            else:
                delete_text(behavior, entry, direction)
        elif etype == "setSelection":
            set_selection(behavior, entry,
                          event.get("start", event.get("caret")),
                          event.get("end", event.get("caret")))
        elif etype == "compositionStart":
            composition_op(behavior, entry, "start")
        elif etype == "compositionUpdate":
            composition_op(behavior, entry, "update", event.get("text", ""))
        elif etype == "compositionCommit":
            composition_op(behavior, entry, "commit", event.get("text"))
        elif etype == "compositionCancel":
            composition_op(behavior, entry, "cancel")
        elif etype == "clipboard":
            clipboard_op(behavior, entry, event.get("op"),
                         event.get("text"))
        elif etype in ("undo", "redo"):
            undo_redo(behavior, entry, redo=etype == "redo")
        else:  # submit
            submit_text(behavior, entry)
    elif etype == "key":
        key = event.get("key")
        if key not in ("back", "escape", "tab", "shiftTab", "left",
                       "right", "up", "down", "enter", "space",
                       "backspace", "delete", "home", "end", "selectAll",
                       "copy", "cut", "paste", "undo", "redo"):
            raise DrawlibError(
                "unknown-key",
                f"未知 key：{key!r}（须为 back/escape/tab/shiftTab/"
                "left/right/up/down/enter/space/backspace/delete/home/"
                "end/selectAll/copy/cut/paste/undo/redo）")
        ref = event.get("behavior")

        def find(primitive):
            behavior = _find_behavior(component, ref, primitive)
            return behavior if behavior is not None \
                and _primitive(behavior) == primitive else None

        def set_overlay(behavior, opened, fallback):
            nonlocal last_value
            new_state.setdefault(behavior_id(behavior), {})["open"] = opened
            # 同 property 的 toggle select 与浮层同步（如展开面板
            # overlay/select 共用 expanded），属性回写不打架
            prop = behavior.get("property")
            if prop:
                for other in _behaviors_of(component):
                    if other["primitive"] == "select" \
                            and other.get("property") == prop \
                            and (other.get("params") or {}).get(
                                "mode", "toggle") == "toggle":
                        slot = new_state.setdefault(
                            behavior_id(other), {})
                        slot["selected"] = opened
                        slot["value"] = opened
            last_value = opened
            emit(behavior, opened, fallback)

        text_behavior = find("textEdit")
        if key in ("back", "escape") and text_behavior is not None \
                and (new_state.get(behavior_id(text_behavior)) or {}).get(
                    "composing"):
            composition_op(text_behavior, text_slot(text_behavior),
                           "cancel")
        elif key in ("back", "escape"):
            candidates = [find("overlay")] if ref is not None else [
                b for b in _behaviors_of(component)
                if b["primitive"] == "overlay"]
            for behavior in candidates:
                if behavior is None:
                    continue
                slot = new_state.get(behavior_id(behavior)) or {}
                if slot.get("open") and (behavior.get("params") or {}).get(
                        "dismissOnBack") is not False:
                    set_overlay(behavior, False, "overlayClose")
                    break
            # 无浮层开/不可关：未消费，emitted 空、state 不变
        elif key in ("tab", "shiftTab"):
            behavior = find("focus")
            if behavior is not None:
                order = modal_focus_order(
                    focus_traversal(component, behavior))
                slot = new_state.setdefault(behavior_id(behavior), {})
                if not order:
                    focused = slot.get("focused")
                elif slot.get("focused") not in order:
                    focused = order[0] if key == "tab" else order[-1]
                else:
                    step = 1 if key == "tab" else -1
                    wrap = (behavior.get("params") or {}).get("wrap", True)
                    index = order.index(slot["focused"]) + step
                    focused = order[index % len(order)] if wrap else \
                        order[_clamp(index, 0, len(order) - 1)]
                if order:
                    slot["focused"] = focused
                    slot["index"] = order.index(focused) \
                        if focused in order else -1
                    last_value = focused
                    emit(behavior, focused,
                         "focusNext" if key == "tab" else "focusPrev")
        elif key in ("left", "right", "up", "down") \
                and text_behavior is not None and (
                    key in ("left", "right")
                    or _text_params(text_behavior)["multiline"]):
            text_key(text_behavior, key)
        elif key in ("left", "right", "up", "down"):
            behavior = find("valueDrag")
            if behavior is not None:
                params = behavior.get("params") or {}
                lo, hi = params.get("min", 0), params.get("max", 1)
                step = params.get("step")
                amount = step if _is_num(step) and step > 0 \
                    else (hi - lo) / 20
                slot = new_state.setdefault(behavior_id(behavior), {})
                current = slot.get("value", lo)
                if not _is_num(current):
                    current = lo
                value = _snap_value(
                    float(current)
                    + (amount if key in ("right", "up") else -amount),
                    params)
                slot["value"] = value
                last_value = value
                emit(behavior, value, "value")
            else:
                behavior = find("scroll")
                if behavior is not None:
                    params = behavior.get("params") or {}
                    viewport = params.get("viewport") or (
                        [0, 0] + list(component["designSize"]))
                    item_size = params.get("itemSize")
                    axis = 0 if key in ("left", "right") else 1
                    if isinstance(item_size, list):
                        amount = item_size[axis]
                    elif _is_num(item_size):
                        amount = item_size
                    else:
                        amount = viewport[2 + axis] / 2
                    slot = new_state.setdefault(
                        behavior_id(behavior), {"offset": [0, 0]})
                    offset = list(slot.get("offset") or [0, 0])
                    offset[axis] += amount \
                        if key in ("down", "right") else -amount
                    slot["offset"] = _scroll_clamp_offset(
                        params, offset, component)
                    last_value = list(slot["offset"])
                    emit(behavior, last_value, "scroll")
        elif key in ("backspace", "delete", "home", "end", "selectAll",
                     "copy", "cut", "paste", "undo", "redo"):
            if text_behavior is not None:
                text_key(text_behavior, key)
        elif key == "enter" and text_behavior is not None \
                and find("overlay") is None:
            text_key(text_behavior, "enter")
        elif key == "space" and text_behavior is not None \
                and ref is not None:
            text_key(text_behavior, "space")
        else:  # enter / space
            behavior = find("overlay")
            if behavior is not None:
                opened = not bool(
                    (new_state.get(behavior_id(behavior)) or {}).get("open"))
                set_overlay(behavior, opened,
                            "overlayOpen" if opened else "overlayClose")
            else:
                behavior = find("select")
                params = (behavior.get("params") or {}) \
                    if behavior is not None else {}
                mode = params.get("mode", "toggle")
                if behavior is not None and mode in ("toggle", "single"):
                    slot = new_state.setdefault(behavior_id(behavior), {})
                    if mode == "toggle":
                        selected = not bool(slot.get("selected"))
                        slot["selected"] = selected
                        slot["value"] = selected
                        last_value = selected
                    else:
                        item = params.get(
                            "value", slot.get("value", slot.get("selected")))
                        group = params.get("group")
                        if group:
                            for other in _behaviors_of(component):
                                if other is behavior \
                                        or other["primitive"] != "select":
                                    continue
                                other_params = other.get("params") or {}
                                if other_params.get("group") == group:
                                    other_slot = new_state.setdefault(
                                        behavior_id(other), {})
                                    other_slot["selected"] = item if (
                                        "value" not in other_params
                                        or item == other_params["value"]) \
                                        else None
                                    other_slot["value"] = copy.deepcopy(item)
                        slot["selected"] = copy.deepcopy(item)
                        slot["value"] = copy.deepcopy(item)
                        last_value = item
                    emit(behavior, last_value, "select")
                else:
                    behavior = find("tap")
                    if behavior is None:
                        gesture = find("gesture")
                        if gesture is not None and "tap" in (
                                (gesture.get("params") or {}).get("kinds")
                                or []):
                            behavior = gesture
                    if behavior is not None:
                        new_state.setdefault(
                            behavior_id(behavior), {})["pressed"] = False
                        last_value = True
                        emit(behavior, True, "tap")
    else:
        raise DrawlibError("unknown-behavior-event",
                           f"未知行为事件 type：{etype!r}")
    return new_state, emitted, _announcement(component, new_state, last_value)

# ---------------------------------------------------------------- 求值

def _resolve_color(paint, library, theme, layer_id, opacity, token_overrides):
    if "backdrop" in paint:
        backdrop = paint["backdrop"]
        return _resolve_color(backdrop, library, theme, layer_id,
                              opacity * backdrop.get("opacity", 0.45),
                              token_overrides)
    if "color" in paint:
        raw = paint["color"]
    else:
        name = paint["token"]
        raw = None
        if token_overrides and name in token_overrides:
            raw = token_overrides[name]
        else:
            table = (library.get("tokens") or {}).get(theme) or {}
            raw = table.get(name)
        if raw is None:
            raise DrawlibError(
                "missing-token",
                f"令牌缺失：{name}（主题族 {theme}，图层 {layer_id}）")
    hexpart = raw[1:].upper()
    if len(hexpart) == 6:
        hexpart += "FF"
    alpha = int(round(int(hexpart[6:8], 16) * opacity))
    return "#" + hexpart[:6] + f"{alpha:02X}"


def _scale_alpha(color, factor):
    if factor == 1:
        return color
    alpha = int(round(int(color[7:9], 16) * factor))
    return color[:7] + f"{alpha:02X}"


def _state_list(component, state):
    """状态单名或列表 -> 按合并序排序的列表；未声明具名报错。"""
    states = [state] if isinstance(state, str) else list(state or ["normal"])
    declared = component.get("states") or ["normal"]
    custom = _state_machine_states(component)
    for name in states:
        if name not in STATE_SET and name not in custom:
            raise DrawlibError("unknown-state",
                               f"未知状态：{name!r}（组件 {component.get('id')}）")
        if name in STATE_SET and name not in declared:
            raise DrawlibError("unknown-state",
                               f"组件 {component.get('id')} 无状态 {name!r}")

    def order_key(name):
        # 自定义状态机状态排在 expanded 与 disabled 之间
        if name in STATE_ORDER:
            return (STATE_ORDER.index(name), "")
        return (STATE_ORDER.index("disabled") - 0.5, name)

    return sorted(set(states), key=order_key)


def _apply_override(layer, spec):
    for key, value in (spec or {}).items():
        if key in ("fill", "stroke") and isinstance(value, dict) \
                and any(k in value for k in ("token", "color", "gradient", "backdrop")):
            # paint 整体替换（token/color/gradient 互斥），描边 width 未给则保留
            merged = copy.deepcopy(value)
            if key == "stroke" and isinstance(layer.get(key), dict):
                # width 与 C4 描边样式未给则保留基础值
                for keep in ("width", "dash", "cap", "join", "align"):
                    if keep not in merged and keep in layer[key]:
                        merged[keep] = copy.deepcopy(layer[key][keep])
            layer[key] = merged
        elif isinstance(value, dict) and isinstance(layer.get(key), dict):
            layer[key] = {**layer[key], **copy.deepcopy(value)}
        else:
            layer[key] = copy.deepcopy(value)
    return layer


def _merged_layers(component, state="normal", variants=None, extra_overrides=None):
    """覆盖序：基础 < 变体（轴声明序，缺省取 default）< 状态（合并序）
    < extra_overrides（实例 overrides，优先于母版）。动画在其后。"""
    axes = component.get("variantAxes") or []
    chosen = {}
    for axis in axes:
        chosen[axis["id"]] = axis.get("default")
    for axis_id, value in (variants or {}).items():
        axis = next((a for a in axes if a.get("id") == axis_id), None)
        if axis is None:
            raise DrawlibError("unknown-variant-axis",
                               f"组件 {component.get('id')} 无变体轴 {axis_id!r}")
        if value not in (axis.get("values") or []):
            raise DrawlibError("unknown-variant-value",
                               f"变体轴 {axis_id} 无取值 {value!r}")
        chosen[axis_id] = value
    # copy-on-write：无覆盖命中的图层与模型共享（求值/命中只读
    # 图层，_apply_override 是唯一写者）；被覆盖图层首次命中时
    # 深拷贝，模型不被改动，省去每轮全图层 deepcopy。
    layers = list(component.get("layers") or [])
    index = {layer["id"]: i for i, layer in enumerate(layers)}
    copied = set()

    def apply(spec_map):
        for lid, spec in (spec_map or {}).items():
            i = index.get(lid)
            if i is None:
                continue
            if i not in copied:
                # _apply_override 只替换顶层键（嵌套 dict 合并出
                # 新 dict、paint/spec 深拷贝），浅拷贝足够隔离模型
                layers[i] = dict(layers[i])
                copied.add(i)
            _apply_override(layers[i], spec)

    variant_overrides = component.get("variantOverrides") or {}
    for axis in axes:
        apply((variant_overrides.get(axis["id"]) or {}).get(
            chosen.get(axis["id"])))
    state_overrides = component.get("stateOverrides") or {}
    for name in _state_list(component, state):
        apply(state_overrides.get(name))
    apply(extra_overrides)
    return layers


def _animation_frame(component, library, animation_id, progress,
                     reduced_motion=False):
    """返回 (缓动后进度, 前帧, 后帧, 段内 t)；progress 为 None 时返回 None。
    reduced_motion 且动画声明 reducedMotion=final 时直接取终态。"""
    if progress is None:
        return None
    anim = None
    for a in component.get("animations") or []:
        if animation_id is None or a.get("id") == animation_id:
            anim = a
            break
    if anim is None:
        raise DrawlibError("unknown-animation",
                           f"组件 {component.get('id')} 无动画 {animation_id!r}")
    if reduced_motion and anim.get("reducedMotion") == "final":
        progress = 1.0
    motion = None
    if anim.get("motion"):
        motion = (library.get("motions") or {}).get(anim["motion"])
        if motion is None:
            raise DrawlibError("unknown-motion",
                               f"未知动效：{anim['motion']}（library.motions 未声明）")
    p = ease(motion, min(1.0, max(0.0, progress)))
    frames = sorted(anim["keyframes"], key=lambda f: f["at"])
    if p <= frames[0]["at"]:
        return p, frames[0], frames[0], 0.0
    if p >= frames[-1]["at"]:
        return p, frames[-1], frames[-1], 0.0
    for i in range(len(frames) - 1):
        a, b = frames[i], frames[i + 1]
        if a["at"] <= p <= b["at"]:
            span = b["at"] - a["at"]
            return p, a, b, 0.0 if span == 0 else (p - a["at"]) / span
    return p, frames[-1], frames[-1], 0.0


def _layer_points(layer, frame):
    """路径图层当前顶点（设计坐标）。frame 为 _animation_frame 结果或 None。"""
    rest = rest_points(layer)
    if frame is None:
        return rest
    _, fa, fb, t = frame

    def side(f):
        spec = (f.get("layers") or {}).get(layer["id"]) or {}
        if "seed" in spec:
            return [tuple(spec["seed"])] * len(rest)
        return rest

    pa, pb = side(fa), side(fb)
    return [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for a, b in zip(pa, pb)]


def _check_layer_edit_fields(layer):
    """求值面校验 name/locked/blend（与 validate 同具名）。"""
    if "name" in layer and not (isinstance(layer["name"], str)
                                 and layer["name"]):
        raise DrawlibError("bad-name",
                           f"图层 name 须为非空字符串（图层 {layer.get('id')}）")
    if "locked" in layer and not isinstance(layer["locked"], bool):
        raise DrawlibError("bad-locked",
                           f"图层 locked 须为布尔（图层 {layer.get('id')}）")
    if layer.get("blend", "normal") not in BLEND_MODES:
        raise DrawlibError(
            "bad-blend",
            f"图层 blend 须为 normal|multiply|screen|overlay："
            f"{layer.get('blend')!r}（图层 {layer.get('id')}）")


def _apply_blend(commands, blend, start=0):
    """非 normal 时给 commands[start:] 绘制命令加 blend 键；
    已有 blend（子层自有）优先，阴影/backdrop/编辑 chrome 不加。"""
    if not blend or blend == "normal":
        return
    for command in commands[start:]:
        if command.get("op") not in NO_BLEND_OPS \
                and "blend" not in command:
            command["blend"] = blend


def _layer_opacity(layer, frame):
    base = layer.get("opacity", 1)
    if frame is None:
        return base
    _, fa, fb, t = frame

    def side(f):
        spec = (f.get("layers") or {}).get(layer["id"]) or {}
        if "opacity" in spec:
            return spec["opacity"]
        if spec.get("born") == "fade":
            return 0.0
        return base

    return side(fa) + (side(fb) - side(fa)) * t


def _axis_mapper(constraints, design, actual, axis):
    """单轴设计坐标 -> 实际坐标映射。

    无 constraints：整体非等比缩放。stretch 区间：区内拉伸、区外保形平移。
    anchor：双边拉伸（整体缩放）、单边保偏移与尺寸（近边不变/远边平移）、
    无边居中跟随（平移半差）。stretch 优先于 anchor。
    """
    if not constraints:
        scale = actual / design
        return (lambda v: v * scale), (scale, 0.0)
    stretch = constraints.get("stretchX" if axis == "x" else "stretchY")
    delta = actual - design
    if stretch:
        a, b = stretch
        inner = (b - a + delta) / (b - a) if b != a else 1.0
        return (lambda v: v if v <= a else (
            v + delta if v >= b else a + (v - a) * inner)), None
    anchor = constraints.get("anchor") or {}
    near = bool(anchor.get("left" if axis == "x" else "top"))
    far = bool(anchor.get("right" if axis == "x" else "bottom"))
    if near and far:
        scale = actual / design
        return (lambda v: v * scale), (scale, 0.0)
    if near:
        return (lambda v: v), (1.0, 0.0)
    if far:
        return (lambda v: v + delta), (1.0, delta)
    return (lambda v: v + delta / 2), (1.0, delta / 2)


class _Transform:
    """图层设计坐标 -> 实际坐标（按 constraints 逐轴映射）。"""

    def __init__(self, layer, design_size, actual_size, placement=None,
                 shift=(0.0, 0.0), bbox=None):
        constraints = layer.get("constraints") if isinstance(layer, dict) else None
        self.sx = actual_size[0] / design_size[0]
        self.sy = actual_size[1] / design_size[1]
        self.shift = shift
        if placement is not None and bbox is not None:
            # layout cell：设计包围盒仿射映射到 cell（实际空间），
            # rect 类图层由此恰换 rect，path 类包围盒映射
            bx, by, bw, bh = bbox
            px, py, pw, ph = placement
            self.mx = (lambda v: px + (v - bx) * pw / bw) if bw else (
                lambda v: px + pw / 2)
            self.my = (lambda v: py + (v - by) * ph / bh) if bh else (
                lambda v: py + ph / 2)
            self._affine = None
        else:
            self.mx, ax = _axis_mapper(constraints, design_size[0],
                                       actual_size[0], "x")
            self.my, ay = _axis_mapper(constraints, design_size[1],
                                       actual_size[1], "y")
            # 双轴仿射（无 stretch）时 points() 走系数快路，
            # 浮点运算与 lambda 形逐位相同（a*v+b，b 含 shift）
            self._affine = (ax[0], ax[1] + shift[0],
                            ay[0], ay[1] + shift[1]) \
                if ax is not None and ay is not None else None

    def point(self, x, y):
        return (self.mx(x) + self.shift[0], self.my(y) + self.shift[1])

    def points(self, pts):
        if self._affine is not None:
            ax, bx, ay, by = self._affine
            return [[round(x * ax + bx, 6), round(y * ay + by, 6)]
                    for x, y in pts]
        mx, my = self.mx, self.my
        shx, shy = self.shift
        return [[round(mx(x) + shx, 6), round(my(y) + shy, 6)]
                for x, y in pts]

    def rect(self, rect):
        x, y, w, h = rect
        x1, x2 = self.mx(x), self.mx(x + w)
        y1, y2 = self.my(y), self.my(y + h)
        return [round(x1 + self.shift[0], 6), round(y1 + self.shift[1], 6),
                round(x2 - x1, 6), round(y2 - y1, 6)]

    def rect_polygon(self, rect):
        x, y, w, h = self.rect(rect)
        return [[x, y], [round(x + w, 6), y],
                [round(x + w, 6), round(y + h, 6)], [x, round(y + h, 6)]]


def _bbox_scale(design_pts, mapped_pts, fallback):
    """描边/阴影缩放比：映射后包围盒与设计包围盒之比（退化时用整体比）。"""
    def spans(pts):
        x0 = x1 = pts[0][0]
        y0 = y1 = pts[0][1]
        for px, py in pts:
            if px < x0: x0 = px
            if px > x1: x1 = px
            if py < y0: y0 = py
            if py > y1: y1 = py
        return x1 - x0, y1 - y0
    design = spans(design_pts)
    mapped = spans(mapped_pts)
    return [mapped[i] / design[i] if design[i] else fallback[i]
            for i in (0, 1)]


def _gradient_stops(paint, library, theme, layer_id, opacity, token_overrides):
    gradient = paint["gradient"]
    return gradient, [{
        "at": stop["at"],
        "color": _resolve_color(stop, library, theme, layer_id, opacity,
                                token_overrides),
    } for stop in gradient["stops"]]


def _gradient_command(op, points, paint, library, theme, layer_id,
                      opacity, token_overrides):
    """fillGradient/strokeGradient 命令：linear 带 angle（旧形不变），
    radial 带 type/center/radius（center/radius 为实际空间，center
    由包围盒相对坐标换算，radius 为包围盒长边比例换算）。"""
    gradient, stops = _gradient_stops(
        paint, library, theme, layer_id, opacity, token_overrides)
    if gradient.get("type", "linear") == "radial":
        x0 = x1 = points[0][0]
        y0 = y1 = points[0][1]
        for px, py in points:
            if px < x0: x0 = px
            if px > x1: x1 = px
            if py < y0: y0 = py
            if py > y1: y1 = py
        rel = gradient.get("center", [0.5, 0.5])
        center = [round(x0 + rel[0] * (x1 - x0), 6),
                  round(y0 + rel[1] * (y1 - y0), 6)]
        radius = round(gradient.get("radius", 0.5)
                       * max(x1 - x0, y1 - y0), 6)
        return {"op": op, "points": points, "type": "radial",
                "center": center, "radius": radius, "stops": stops}
    return {"op": op, "points": points,
            "angle": gradient.get("angle", 0), "stops": stops}


def _stroke_style_keys(command, stroke, scale):
    """C4 描边样式进命令：只带非缺省值（旧命令形不变）；
    dash 长度随描边缩放比缩放。"""
    dash = stroke.get("dash")
    if dash:
        command["dash"] = {
            "on": round(dash["on"] * scale, 6),
            "off": round(dash["off"] * scale, 6),
            "offset": round(dash.get("offset", 0) * scale, 6)}
    if stroke.get("cap", "butt") != "butt":
        command["cap"] = stroke["cap"]
    if stroke.get("join", "miter") != "miter":
        command["join"] = stroke["join"]
    if stroke.get("align", "center") != "center":
        command["align"] = stroke["align"]
    return command


def _shadow_command(points, shadow, library, theme, layer_id, opacity,
                    token_overrides, scale_x, scale_y):
    return {
        "op": "shadowPath", "points": points,
        "dx": round(shadow.get("dx", 0) * scale_x, 6),
        "dy": round(shadow.get("dy", 0) * scale_y, 6),
        "blur": round(shadow.get("blur", 0) * (scale_x + scale_y) / 2, 6),
        "color": _resolve_color(shadow, library, theme, layer_id,
                                opacity * shadow.get("opacity", 1),
                                token_overrides)}


def _comp_map(components, component=None):
    if isinstance(components, dict):
        result = dict(components)
    elif components:
        result = {c["id"]: c for c in components if isinstance(c, dict)}
    else:
        result = {}
    if component is not None and component.get("id"):
        result.setdefault(component["id"], component)
    return result


def _behavior_fraction(component, behavior, entry):
    """行为状态归一化占比（progressBinding behavior 形）。"""
    params = behavior.get("params") or {}
    primitive = behavior["primitive"]
    if primitive == "valueDrag":
        lo, hi = params.get("min", 0), params.get("max", 1)
        value = entry.get("value", lo)
        return _clamp((value - lo) / (hi - lo), 0.0, 1.0) if hi > lo else 0.0
    if primitive == "select":
        return 1.0 if entry.get("selected") not in (False, None, []) else 0.0
    if primitive == "overlay":
        return 1.0 if entry.get("open") else 0.0
    if primitive == "scroll":
        offset = _scroll_clamp_offset(params, entry.get("offset") or [0, 0],
                                      component)
        viewport = params.get("viewport") or [0, 0] + list(
            component["designSize"])
        content = params.get("contentSize") or [viewport[2], viewport[3]]
        axis = params.get("axis", "vertical")
        span = (content[0] - viewport[2]) if axis == "horizontal" else (
            content[1] - viewport[3])
        main = offset[0] if axis == "horizontal" else offset[1]
        return _clamp(main / span, 0.0, 1.0) if span > 0 else 0.0
    if _primitive(behavior) == "textEdit":
        text = entry.get("text") or ""
        max_length = params.get("maxLength")
        if isinstance(max_length, int) and max_length > 0:
            return _clamp(len(text) / max_length, 0.0, 1.0)
        return 1.0 if text else 0.0
    if primitive == "focus":
        order = params.get("order") or []
        index = entry.get("index", -1)
        return index / (len(order) - 1) if len(order) > 1 and index >= 0 else 0.0
    return 0.0


def _bound_progress(component, animation, behavior_state, prop_values):
    """progress 缺省时由 progressBinding 派生（scrub）；无绑定返回
    (None, animation) 表示静止形。返回 (progress, animation_id)。"""
    animations = component.get("animations") or []
    chosen = None
    for anim in animations:
        if animation is not None and anim.get("id") == animation:
            chosen = anim
            break
        if animation is None and anim.get("progressBinding"):
            chosen = anim
            break
    if chosen is None or not chosen.get("progressBinding"):
        return None, animation
    binding = chosen["progressBinding"]
    if "property" in binding:
        value = prop_values.get(binding["property"])
        if isinstance(value, bool):
            fraction = 1.0 if value else 0.0
            lo, hi = binding.get("min", 0), binding.get("max", 1)
            if lo == 0 and hi == 1:
                return fraction, chosen.get("id")
            value = lo + fraction * (hi - lo)
        if not _is_num(value):
            raise DrawlibError(
                "unknown-progress-property",
                f"progressBinding 属性无数值：{binding['property']!r}")
        lo, hi = binding.get("min", 0), binding.get("max", 1)
        return _clamp((value - lo) / (hi - lo), 0.0, 1.0), chosen.get("id")
    behavior = _find_behavior(component, binding.get("behavior"))
    if behavior is None:
        raise DrawlibError("unknown-progress-behavior",
                           f"progressBinding 引用未知行为：{binding.get('behavior')!r}")
    entry = behavior_state.get(behavior_id(behavior)) or {}
    return _behavior_fraction(component, behavior, entry), chosen.get("id")


def _token_color_if(library, theme, name, layer_id, opacity,
                    token_overrides):
    """令牌存在才解析（placeholder/caret/selection 可选令牌）。"""
    if token_overrides and name in token_overrides:
        return _resolve_color({"token": name}, library, theme, layer_id,
                              opacity, token_overrides)
    table = (library.get("tokens") or {}).get(theme) or {}
    if name in table:
        return _resolve_color({"token": name}, library, theme, layer_id,
                              opacity, token_overrides)
    return None


def _text_range_rects(display, start, end, rect, font_size, align,
                      letter_spacing, line_height):
    """文本区间 -> rect 列表（文字度量桩，具名口径）：ASCII 码点
    宽 0.6*fontSize、非 ASCII 宽 1.0*fontSize，另加 letterSpacing；
    按 \n 分行、行高 line_height、align 定行内起点；不做自动
    换行/溢出裁剪。空区间（光标）返回单 rect 宽 0。"""
    start = min(len(display), max(0, start))
    end = min(len(display), max(start, end))
    lines = []
    pos = 0
    for part in display.split("\n"):
        lines.append((pos, part))
        pos += len(part) + 1

    def char_w(ch):
        return (0.6 if ord(ch) < 128 else 1.0) * font_size \
            + letter_spacing

    rects = []
    for index, (line_start, part) in enumerate(lines):
        line_end = line_start + len(part)
        seg_start, seg_end = max(start, line_start), min(end, line_end)
        if seg_start > seg_end or (seg_start == seg_end
                                   and not (start == end
                                            and line_start <= start
                                            <= line_end)):
            continue
        if start == end and not (line_start <= start <= line_end):
            continue
        if start != end and seg_start == seg_end:
            continue
        line_w = sum(char_w(ch) for ch in part)
        if align == "center":
            origin_x = rect[0] + max(0.0, (rect[2] - line_w) / 2)
        elif align == "right":
            origin_x = rect[0] + max(0.0, rect[2] - line_w)
        else:
            origin_x = rect[0]
        x = origin_x + sum(char_w(ch)
                           for ch in part[:seg_start - line_start])
        w = sum(char_w(ch)
                for ch in part[seg_start - line_start:
                               seg_end - line_start])
        rects.append([round(x, 6),
                      round(rect[1] + index * line_height, 6),
                      round(w, 6), round(line_height, 6)])
        if start == end:
            break
    return rects


# ---------------------------------------------------------------- 画笔求值
# 算法口径（BRUSH-MODEL.md 为准，双实现逐字同算法）：
# 步进 step=spacing*size，盖印弧长位 s=0,step,...<=L 并补末点 L；
# 每印固定抽 4 个 LCG 数（散布沿/散布垂/大小/角度，参数为零也抽）；
# 种子缺省由图层 id+画笔 id+size+全参数 FNV-1a 派生。

def _brush_params(brush_def, layer_brush):
    params = {key: spec[0] for key, spec in BRUSH_PARAM_SPEC.items()}
    params.update(brush_def.get("params") or {})
    params.update(layer_brush.get("params") or {})
    return params


def _brush_seed(layer, brush_def, size, params):
    given = (layer.get("brush") or {}).get("seed")
    if given is not None:
        return given if given else 0x9E3779B9
    parts = [str(layer.get("id")), str(brush_def.get("id")),
             format(size, ".6g")]
    parts += [format(params[key], ".6g") for key in BRUSH_PARAM_ORDER]
    state = 2166136261
    for byte in "|".join(parts).encode("utf-8"):
        state = ((state ^ byte) * 16777619) & 0xFFFFFFFF
    return state if state else 0x9E3779B9


def _brush_sample_at(samples, u, key, fallback):
    """samples 按 at 线性插值；缺 key 的采样不参与该量插值。"""
    pts = [(sm["at"], sm[key]) for sm in samples or []
           if isinstance(sm, dict) and key in sm and _is_num(sm.get("at"))]
    if not pts:
        return fallback
    if u <= pts[0][0]:
        return pts[0][1]
    if u >= pts[-1][0]:
        return pts[-1][1]
    for (a0, v0), (a1, v1) in zip(pts, pts[1:]):
        if a0 <= u <= a1:
            return v0 if a1 == a0 else v0 + (v1 - v0) * (u - a0) / (a1 - a0)
    return pts[-1][1]


def _brush_stroke_points(layer, frame):
    """笔画折线（设计坐标）+ 是否闭合。动画种子帧把折线点按帧插值
    收拢到 seed（点到笔画），与路径图层种子口径一致。"""
    shape = layer["shape"]
    pts = flatten_shape(shape)
    closed = bool(shape.get("closed", True))
    if frame is not None:
        _, fa, fb, t = frame

        def side(f):
            spec = (f.get("layers") or {}).get(layer["id"]) or {}
            return tuple(spec["seed"]) if "seed" in spec else None

        sa, sb = side(fa), side(fb)
        if sa is not None or sb is not None:
            out = []
            for x, y in pts:
                ax, ay = sa if sa is not None else (x, y)
                bx, by = sb if sb is not None else (x, y)
                out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            pts = out
    return pts, closed


def _brush_commands(library, layer, frame, opacity, transform, theme,
                    token_overrides):
    """笔画图层展开为 brushStamp 命令序列（实际坐标）。

    宽度因子 = 渐细 * 速度 * 压感 * 大小抖动，钳制 0.02..4；
    渐细曲线 sqrt（起笔 sqrt(u/taperStart)，收笔 sqrt((1-u)/taperEnd)）；
    速度因子 1-speedWidth*0.7*clamp(speed/800,0,1)；
    压感因子 (1-pressureWidth)+pressureWidth*pressure。"""
    layer_brush = layer.get("brush") or {}
    if "definition" in layer_brush:
        brush_def = layer_brush["definition"]
    else:
        brush_def = _brush_table(library).get(layer_brush.get("ref"))
        if brush_def is None:
            raise DrawlibError(
                "unknown-brush",
                f"引用未知画笔：{layer_brush.get('ref')!r}"
                f"（图层 {layer['id']}，须在 library.brushes 声明）")
    issues = []
    _check_brush_definition(brush_def, "brush", issues)
    _check_brush_params(layer_brush.get("params") or {}, "brush.params",
                        issues)
    if issues:
        raise DrawlibError(issues[0]["code"],
                           f"{issues[0]['message']}（图层 {layer['id']}）")
    size = layer_brush.get("size", 16)
    if not (_is_num(size) and size > 0):
        raise DrawlibError("bad-brush-size",
                           f"brush.size 须为正数（图层 {layer['id']}）")
    params = _brush_params(brush_def, layer_brush)
    if params["taperStart"] + params["taperEnd"] > 1:
        raise DrawlibError("bad-brush-taper",
                           f"taperStart+taperEnd 大于 1（图层 {layer['id']}）")
    fill = layer.get("fill") or {}
    if ("token" in fill) == ("color" in fill):
        raise DrawlibError("bad-brush-paint",
                           f"笔画 fill 须恰有 token/color（图层 {layer['id']}）")
    alpha_factor = opacity * params["opacity"] * params["flow"]
    color = _resolve_color(fill, library, theme, layer["id"],
                           alpha_factor, token_overrides)
    tip_shapes = [brush_def["tipPath"]] if "tipPath" in brush_def \
        else brush_def["motif"]["paths"]
    tip_outlines = [_resampled_shape(shape, BRUSH_TIP_N)
                    for shape in tip_shapes]
    pts, closed = _brush_stroke_points(layer, frame)
    seg_count = len(pts) if closed else len(pts) - 1
    segs = []
    total = 0.0
    for i in range(max(seg_count, 0)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        segs.append((a, b, d))
        total += d
    step = params["spacing"] * size
    if total == 0:
        positions = [0.0]
    else:
        count = int(total / step)
        positions = [i * step for i in range(count + 1)]
        if total - positions[-1] > 1e-9:
            positions.append(total)
    stamp_total = len(positions) * int(params["stampCount"])
    if stamp_total > BRUSH_MAX_STAMPS:
        raise DrawlibError(
            "brush-stamp-overflow",
            f"笔画盖印数 {stamp_total} 超上限 {BRUSH_MAX_STAMPS}"
            f"（图层 {layer['id']}，加大 spacing 或减小 size）")
    samples = layer_brush.get("samples")
    state = _brush_seed(layer, brush_def, size, params)

    def draw():
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return state / 4294967296.0

    scale = (transform.sx + transform.sy) / 2
    commands = []
    seg_idx = 0
    acc = 0.0
    index = 0
    for s in positions:
        while seg_idx < len(segs) - 1 and acc + segs[seg_idx][2] < s:
            acc += segs[seg_idx][2]
            seg_idx += 1
        if segs:
            a, b, d = segs[seg_idx]
            t = 0.0 if d == 0 else min(1.0, max(0.0, (s - acc) / d))
            cx, cy = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            tangent = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) \
                if d else params["baseAngle"]
        else:
            cx, cy = pts[0]
            tangent = params["baseAngle"]
        u = 0.0 if total == 0 else s / total
        taper = 1.0
        if params["taperStart"] > 0:
            taper = min(taper, math.sqrt(min(1.0, u / params["taperStart"])))
        if params["taperEnd"] > 0:
            taper = min(taper, math.sqrt(
                min(1.0, (1.0 - u) / params["taperEnd"])))
        speed = _brush_sample_at(samples, u, "speed", 0.0)
        pressure = _brush_sample_at(samples, u, "pressure", 1.0)
        speed_factor = 1.0 - params["speedWidth"] * 0.7 * min(
            1.0, max(0.0, speed / 800.0))
        pressure_factor = (1.0 - params["pressureWidth"]) \
            + params["pressureWidth"] * min(1.0, max(0.0, pressure))
        delta = (tangent - params["baseAngle"] + 180.0) % 360.0 - 180.0
        follow_angle = params["baseAngle"] + delta * params["angleFollow"]
        tx = math.cos(math.radians(tangent))
        ty = math.sin(math.radians(tangent))
        for _ in range(int(params["stampCount"])):
            r_along, r_perp, r_size, r_angle = draw(), draw(), draw(), draw()
            off_along = (r_along * 2 - 1) * params["scatter"] * size
            off_perp = (r_perp * 2 - 1) * params["scatter"] * size
            center = (cx + tx * off_along - ty * off_perp,
                      cy + ty * off_along + tx * off_perp)
            factor = taper * speed_factor * pressure_factor * (
                1.0 + (r_size * 2 - 1) * params["sizeJitter"])
            factor = min(4.0, max(0.02, factor))
            stamp_size = size * factor
            angle = follow_angle + (r_angle * 2 - 1) * params["angleJitter"]
            ca = math.cos(math.radians(angle))
            sa = math.sin(math.radians(angle))
            paths = []
            for outline in tip_outlines:
                design = [(center[0] + (x * ca - y * sa) * stamp_size,
                           center[1] + (x * sa + y * ca) * stamp_size)
                          for x, y in outline]
                paths.append(transform.points(design))
            mapped_center = transform.point(center[0], center[1])
            commands.append({
                "op": "brushStamp",
                "brush": brush_def.get("id"),
                "index": index,
                "center": [round(mapped_center[0], 6),
                           round(mapped_center[1], 6)],
                "size": round(stamp_size * scale, 6),
                "angle": round(angle, 6),
                "paths": paths,
                "color": color,
                "alpha": round(alpha_factor, 6),
                "softness": params["softness"],
                "grain": params["grain"],
                "glow": params["glow"],
                "glowRadius": round(params["glow"] * stamp_size * scale, 6),
            })
            index += 1
    return commands



def evaluate(library, component, state="normal", progress=None, size=None,
             theme="light", props=None, animation=None, token_overrides=None,
             variants=None, components=None, reduced_motion=False,
             behavior_state=None, properties=None,
             _extra_overrides=None, _stack=()):
    """参考求值：模型+状态(单名/列表)+变体+进度+尺寸+主题+属性值
    -> 归一化命令序列。progress=None 静止形（动画带 progressBinding 时
    由属性/行为状态归一化 scrub）；size=None 设计尺寸；
    components 为 instance 母版查找表（dict 或列表）。
    behavior_state 缺省取 behavior_initial_state；properties 为属性值
    （props 旧名同义，properties 优先）。layout 计算 items cell 并变换
    图层；scroll 按 offset 平移 items 并以 clipRect/clipEnd 包围，
    virtual（itemSize/itemCount）只发窗口内 item；overlay 关闭不发
    content、打开 content 最后发；positionBinding 沿路径弧长定位。
    textEdit 的 textLayer 文本由 behavior_state 覆盖（显式 props/
    properties 属性值优先于初始文本，显式 behavior_state 文本最
    优先），空文本发 placeholder（placeholder/muted 令牌或图层色
    降 alpha，命令带 placeholder:true），password 掩码 •，聚焦/
    组词时发 caretRect、选区发 selectionRect、组词发
    compositionUnderline（度量桩口径见 _text_range_rects）。
    顶层求值按 library.root 发 rootInsets（声明 insets 时）与
    键盘避让命令：behavior_state.root.keyboardHeight>0 时 resize
    发 rootResize、pan 发 rootPan 且内容命令实际 y 上移该高度
    （渲染方不得重复平移）、none 不发；instance 子求值不重复发
    根命令。"""
    _state_list(component, state)  # 先校验状态具名
    design_w, design_h = component["designSize"]
    actual_w, actual_h = size if size else (design_w, design_h)
    sx, sy = actual_w / design_w, actual_h / design_h
    bstate = _merged_behavior_state(component, behavior_state)
    prop_values = {p["id"]: p.get("default")
                   for p in component.get("properties") or []}
    prop_values.update(_behavior_property_values(component, bstate))
    if props:
        prop_values.update(props)
    if properties:
        prop_values.update(properties)
    explicit_props = set(props or {}) | set(properties or {})
    text_edits = {}
    for behavior in _behaviors_of(component):
        if _primitive(behavior) == "textEdit":
            params = _text_params(behavior)
            if params["textLayer"]:
                entry = bstate.get(behavior_id(behavior)) or {}
                text_edits[params["textLayer"]] = (behavior, params, entry)
    if progress is None:
        progress, animation = _bound_progress(
            component, animation, bstate, prop_values)
    frame = _animation_frame(component, library, animation, progress,
                             reduced_motion)
    comp_map = _comp_map(components, component)
    stack = _stack or (component.get("id"),)
    merged = _merged_layers(component, state, variants, _extra_overrides)
    for _layer in merged:
        _check_layer_edit_fields(_layer)
    layer_by_id = {layer["id"]: layer for layer in merged}
    # layout placements（实际空间 cell）
    placements = {}
    for behavior in _behaviors_of(component):
        if behavior["primitive"] == "layout":
            placements.update(layout_rects(
                component, behavior, size=(actual_w, actual_h)))
    # scroll 平移/虚拟过滤/clip；overlay 隐藏/置尾
    shifts = {}
    scroll_clips = []
    hidden = set()
    deferred = []
    for behavior in _behaviors_of(component):
        params = behavior.get("params") or {}
        entry = bstate.get(behavior_id(behavior)) or {}
        if behavior["primitive"] == "scroll":
            offset = _scroll_clamp_offset(
                params, entry.get("offset") or [0, 0], component)
            items = list(params.get("items") or [])
            virtual = params.get("virtual", bool(
                params.get("itemSize") and params.get("itemCount")))
            visible_items = items
            if virtual:
                start, end = scroll_visible_range(
                    component, behavior, offset)
                visible_items = items[start:end]
                hidden.update(set(items) - set(visible_items))
            for lid in visible_items:
                dx, dy = shifts.get(lid, (0.0, 0.0))
                shifts[lid] = (dx - offset[0] * sx, dy - offset[1] * sy)
            viewport = params.get("viewport") or [0, 0, design_w, design_h]
            scroll_clips.append((set(visible_items), [
                round(viewport[0] * sx, 6), round(viewport[1] * sy, 6),
                round(viewport[2] * sx, 6), round(viewport[3] * sy, 6)]))
        elif behavior["primitive"] == "overlay":
            content = list(params.get("content") or [])
            if entry.get("open"):
                deferred.extend(lid for lid in content if lid not in deferred)
            else:
                hidden.update(content)
    hidden -= set(deferred)
    # positionBinding 平移（包围盒中心沿路径弧长定位）
    for layer in merged:
        binding = layer.get("positionBinding")
        if not binding:
            continue
        value = prop_values.get(binding.get("property"))
        lo, hi = binding.get("min", 0), binding.get("max", 1)
        if isinstance(value, bool):
            fraction = 1.0 if value else 0.0
        elif _is_num(value):
            fraction = _clamp((value - lo) / (hi - lo), 0.0, 1.0)
        else:
            raise DrawlibError(
                "unknown-position-property",
                f"positionBinding 属性无数值：{binding.get('property')!r}"
                f"（图层 {layer['id']}）")
        points, closed = _path_polyline(component, binding.get("pathLayer"))
        target = _point_at_arc(points, closed, fraction)
        bbox = _layer_bbox(layer)
        if bbox is None:
            continue
        placement = placements.get(layer["id"])
        if placement is not None:
            center = (placement[0] + placement[2] / 2,
                      placement[1] + placement[3] / 2)
            dx = target[0] * sx - center[0]
            dy = target[1] * sy - center[1]
        else:
            center = (bbox[0] + bbox[2] / 2, bbox[1] + bbox[3] / 2)
            dx = (target[0] - center[0]) * sx
            dy = (target[1] - center[1]) * sy
        old_dx, old_dy = shifts.get(layer["id"], (0.0, 0.0))
        shifts[layer["id"]] = (old_dx + dx, old_dy + dy)
    grouped = []
    for layer in merged:
        if layer.get("visible") is False or layer["id"] in hidden:
            grouped.append((layer["id"], []))
            continue
        commands = []
        opacity = _layer_opacity(layer, frame)
        kind = layer["kind"]
        transform = _Transform(
            layer, (design_w, design_h), (actual_w, actual_h),
            placement=placements.get(layer["id"]),
            shift=shifts.get(layer["id"], (0.0, 0.0)),
            bbox=_layer_bbox(layer))
        if kind == "path" and "brush" in layer:
            commands.extend(_brush_commands(
                library, layer, frame, opacity, transform, theme,
                token_overrides))
        elif kind == "path":
            design_pts = _layer_points(layer, frame)
            pts = transform.points(design_pts)
            scale_x, scale_y = _bbox_scale(
                design_pts, pts, (transform.sx, transform.sy))
            if layer.get("shadow"):
                commands.append(_shadow_command(
                    pts, layer["shadow"], library, theme, layer["id"],
                    opacity, token_overrides, scale_x, scale_y))
            if "fill" in layer:
                if "backdrop" in layer["fill"]:
                    commands.append({
                        "op": "backdropBlur", "points": pts,
                        "blur": round(layer["fill"]["backdrop"].get("blur", 0)
                                      * (scale_x + scale_y) / 2, 6),
                        "tint": _resolve_color(layer["fill"], library, theme,
                                               layer["id"], opacity,
                                               token_overrides)})
                elif "gradient" in layer["fill"]:
                    commands.append(_gradient_command(
                        "fillGradient", pts, layer["fill"], library, theme,
                        layer["id"], opacity, token_overrides))
                else:
                    commands.append({
                        "op": "fillPath", "points": pts,
                        "fill": _resolve_color(layer["fill"], library, theme,
                                               layer["id"], opacity,
                                               token_overrides)})
            if "stroke" in layer:
                width = round(layer["stroke"]["width"]
                              * (scale_x + scale_y) / 2, 6)
                if "backdrop" in layer["stroke"]:
                    commands.append({
                        "op": "backdropBlur", "points": pts,
                        "blur": round(layer["stroke"]["backdrop"].get("blur", 0)
                                      * (scale_x + scale_y) / 2, 6),
                        "tint": _resolve_color(layer["stroke"], library, theme,
                                               layer["id"], opacity,
                                               token_overrides)})
                elif "gradient" in layer["stroke"]:
                    command = _gradient_command(
                        "strokeGradient", pts, layer["stroke"], library,
                        theme, layer["id"], opacity, token_overrides)
                    command["width"] = width
                    commands.append(_stroke_style_keys(
                        command, layer["stroke"],
                        (scale_x + scale_y) / 2))
                else:
                    commands.append(_stroke_style_keys({
                        "op": "strokePath", "points": pts, "width": width,
                        "stroke": _resolve_color(layer["stroke"], library,
                                                 theme, layer["id"], opacity,
                                                 token_overrides)},
                        layer["stroke"], (scale_x + scale_y) / 2))
        elif kind == "text":
            style = (library.get("textStyles") or {}).get(layer.get("style"))
            if style is None:
                raise DrawlibError("unknown-text-style",
                                   f"未知文字样式：{layer.get('style')}（图层 {layer['id']}）")
            text = prop_values.get(layer.get("bind"), layer.get("text", ""))
            rect = transform.rect(layer["rect"])
            font_scale = rect[3] / layer["rect"][3] if layer["rect"][3] \
                else transform.sy
            if layer.get("shadow"):
                commands.append(_shadow_command(
                    transform.rect_polygon(layer["rect"]), layer["shadow"],
                    library, theme, layer["id"], opacity, token_overrides,
                    transform.sx, transform.sy))
            paint = layer.get("fill")
            if paint is None and style.get("colorToken"):
                paint = {"token": style["colorToken"]}
            font_size = round(layer.get("fontSize", style["fontSize"])
                              * font_scale, 6)
            color = _resolve_color(paint or {"color": "#000000FF"},
                                   library, theme, layer["id"], opacity,
                                   token_overrides)
            edit = text_edits.get(layer["id"])
            placeholder = False
            if edit is not None:
                behavior, params, entry = edit
                explicit_state = isinstance(behavior_state, dict) and \
                    isinstance(behavior_state.get(
                        behavior_id(behavior)), dict) and \
                    "text" in behavior_state[behavior_id(behavior)]
                if explicit_state:
                    text = entry.get("text", "")
                elif behavior.get("property") in explicit_props:
                    text = prop_values.get(behavior["property"], "")
                else:
                    text = entry.get("text", "")
                text = "" if text is None else str(text)
                if not text and not entry.get("composing") \
                        and params["placeholder"]:
                    placeholder = True
                    display = params["placeholder"]
                    color = _token_color_if(
                        library, theme, "placeholder", layer["id"],
                        opacity, token_overrides) or _token_color_if(
                        library, theme, "muted", layer["id"], opacity,
                        token_overrides) or _scale_alpha(color, 0.5)
                elif params["inputType"] == "password":
                    display = "•" * len(text)
                else:
                    display = text
            else:
                display = "" if text is None else str(text)
            command = {
                "op": "drawText", "text": display,
                "rect": rect, "fontSize": font_size, "color": color,
                "align": layer.get("align", "left")}
            if placeholder:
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
                behavior, params, entry = edit
                letter_spacing = command.get("letterSpacing", 0)
                line_height = font_size * style.get("lineHeight", 1.25)
                align = layer.get("align", "left")
                base_text = "" if placeholder else display
                sel_start = entry.get("selStart", entry.get("caret", 0))
                sel_end = entry.get("selEnd", entry.get("caret", 0))
                if not placeholder and isinstance(sel_start, int) \
                        and isinstance(sel_end, int) and sel_end > sel_start:
                    sel_color = _token_color_if(
                        library, theme, "selection", layer["id"], opacity,
                        token_overrides) or _scale_alpha(color, 0.35)
                    for seg in _text_range_rects(
                            base_text, sel_start, sel_end, rect, font_size,
                            align, letter_spacing, line_height):
                        commands.append({"op": "selectionRect",
                                         "rect": seg, "color": sel_color})
                composing = entry.get("composing")
                if composing and not placeholder:
                    under_color = _token_color_if(
                        library, theme, "caret", layer["id"], opacity,
                        token_overrides) or color
                    for seg in _text_range_rects(
                            base_text, composing.get("start", 0),
                            composing.get("end", 0), rect, font_size,
                            align, letter_spacing, line_height):
                        commands.append({
                            "op": "compositionUnderline",
                            "rect": [seg[0],
                                     round(seg[1] + seg[3] - 2, 6),
                                     seg[2], 2],
                            "color": under_color})
                focus_entry = {}
                for other in _behaviors_of(component):
                    if _primitive(other) == "focus":
                        focus_entry = bstate.get(
                            behavior_id(other)) or {}
                focused = "focused" in _state_list(component, state) \
                    or focus_entry.get("focused") == layer["id"] \
                    or bool(entry.get("focused")) or bool(composing)
                if focused:
                    caret = 0 if placeholder else entry.get("caret", 0)
                    if not isinstance(caret, int) \
                            or isinstance(caret, bool):
                        caret = len(base_text)
                    caret_color = _token_color_if(
                        library, theme, "caret", layer["id"], opacity,
                        token_overrides) or color
                    for seg in _text_range_rects(
                            base_text, caret, caret, rect, font_size,
                            align, letter_spacing, line_height):
                        commands.append({
                            "op": "caretRect",
                            "rect": [seg[0], seg[1],
                                     round(max(1.0, font_size * 0.08), 6),
                                     seg[3]],
                            "color": caret_color})
        elif kind == "image":
            if layer.get("shadow"):
                commands.append(_shadow_command(
                    transform.rect_polygon(layer["rect"]), layer["shadow"],
                    library, theme, layer["id"], opacity, token_overrides,
                    transform.sx, transform.sy))
            commands.append({
                "op": "drawImage", "asset": layer["asset"],
                "rect": transform.rect(layer["rect"]),
                "fit": layer.get("fit", "cover"),
                "opacity": round(opacity, 6)})
        elif kind == "icon":
            icon = (library.get("icons") or {}).get(layer.get("icon"))
            if icon is None:
                raise DrawlibError("unknown-icon",
                                   f"未知图标：{layer.get('icon')}（图层 {layer['id']}）")
            view_w, view_h = icon["viewBox"]
            rx, ry, rw, rh = layer["rect"]
            for icon_layer in icon.get("layers") or []:
                _check_layer_edit_fields(icon_layer)
                _icon_start = len(commands)
                icon_opacity = opacity * icon_layer.get("opacity", 1)
                design_pts = [(rx + x / view_w * rw, ry + y / view_h * rh)
                              for x, y in _resampled_shape(
                                  icon_layer["shape"])]
                pts = transform.points(design_pts)
                scale_x, scale_y = _bbox_scale(
                    design_pts, pts, (transform.sx, transform.sy))
                shadow = layer.get("shadow") or icon_layer.get("shadow")
                if shadow:
                    commands.append(_shadow_command(
                        pts, shadow, library, theme, layer["id"],
                        icon_opacity, token_overrides, scale_x, scale_y))
                fill = layer.get("fill") or icon_layer.get("fill")
                if fill:
                    if "backdrop" in fill:
                        commands.append({
                            "op": "backdropBlur", "points": pts,
                            "blur": round(fill["backdrop"].get("blur", 0)
                                          * (scale_x + scale_y) / 2, 6),
                            "tint": _resolve_color(fill, library, theme,
                                                   layer["id"], icon_opacity,
                                                   token_overrides)})
                    elif "gradient" in fill:
                        commands.append(_gradient_command(
                            "fillGradient", pts, fill, library, theme,
                            layer["id"], icon_opacity, token_overrides))
                    else:
                        commands.append({
                            "op": "fillPath", "points": pts,
                            "fill": _resolve_color(fill, library, theme,
                                                   layer["id"], icon_opacity,
                                                   token_overrides)})
                stroke = layer.get("stroke") or icon_layer.get("stroke")
                if stroke and "backdrop" in stroke:
                    commands.append({
                        "op": "backdropBlur", "points": pts,
                        "blur": round(stroke["backdrop"].get("blur", 0)
                                      * (scale_x + scale_y) / 2, 6),
                        "tint": _resolve_color(stroke, library, theme,
                                               layer["id"], icon_opacity,
                                               token_overrides)})
                elif stroke and "gradient" in stroke:
                    command = _gradient_command(
                        "strokeGradient", pts, stroke, library, theme,
                        layer["id"], icon_opacity, token_overrides)
                    command["width"] = round(
                        stroke["width"] * (scale_x + scale_y) / 2, 6)
                    commands.append(_stroke_style_keys(
                        command, stroke, (scale_x + scale_y) / 2))
                elif stroke:
                    commands.append(_stroke_style_keys({
                        "op": "strokePath", "points": pts,
                        "width": round(stroke["width"]
                                       * (scale_x + scale_y) / 2, 6),
                        "stroke": _resolve_color(stroke, library, theme,
                                                 layer["id"], icon_opacity,
                                                 token_overrides)},
                        stroke, (scale_x + scale_y) / 2))
                _apply_blend(commands, icon_layer.get("blend"),
                             _icon_start)
        elif kind == "instance":
            target_id = layer.get("component")
            if target_id in stack:
                raise DrawlibError(
                    "instance-cycle",
                    "instance 引用成环：" + " -> ".join(
                        [str(s) for s in stack] + [str(target_id)]))
            target = comp_map.get(target_id)
            if target is None:
                raise DrawlibError(
                    "unknown-instance-component",
                    f"instance 引用未知组件：{target_id}（图层 {layer['id']}，"
                    "求值须传 components 母版表）")
            rect = transform.rect(layer["rect"])
            if layer.get("shadow"):
                commands.append(_shadow_command(
                    transform.rect_polygon(layer["rect"]), layer["shadow"],
                    library, theme, layer["id"], opacity, token_overrides,
                    transform.sx, transform.sy))
            child = evaluate(
                library, target, state=layer.get("state", "normal"),
                size=(rect[2], rect[3]), theme=theme,
                props=layer.get("properties"),
                token_overrides=token_overrides,
                variants=layer.get("variants"), components=comp_map,
                reduced_motion=reduced_motion,
                _extra_overrides=layer.get("overrides"),
                _stack=stack + (target_id,))
            for command in child:
                # child 命令为本次求值新建、归本层所有，就地平移/
                # 缩放 alpha 即可，无须 deepcopy（points 等均换新表）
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
                            command[key] = _scale_alpha(command[key], opacity)
                    for stop in command.get("stops") or []:
                        stop["color"] = _scale_alpha(stop["color"], opacity)
                    if "opacity" in command:
                        command["opacity"] = round(
                            command["opacity"] * opacity, 6)
                    if "alpha" in command:
                        command["alpha"] = round(
                            command["alpha"] * opacity, 6)
                commands.append(command)
        else:
            raise DrawlibError("unknown-layer-kind",
                               f"未知图层 kind：{kind!r}（图层 {layer['id']}）")
        _apply_blend(commands, layer.get("blend"))
        grouped.append((layer["id"], commands))
    # 组装：overlay content 置尾，scroll clip 包围其 items
    deferred_set = set(deferred)
    entries = [(lid, cmds) for lid, cmds in grouped if lid not in deferred_set]
    entries += [(lid, dict(grouped).get(lid, [])) for lid in deferred]
    for item_ids, clip_rect in scroll_clips:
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
        root_commands = []
        if "insets" in root or "insets" in root_state:
            insets = {**(root.get("insets") or {}),
                      **(root_state.get("insets") or {})}
            root_commands.append({
                "op": "rootInsets",
                "insets": {side: round(insets.get(side, 0), 6)
                           if _is_num(insets.get(side, 0))
                           else insets.get(side, 0)
                           for side in ("top", "bottom", "left", "right")},
                "keyboardAvoidance": root.get("keyboardAvoidance",
                                              "resize"),
                "darkMode": root.get("darkMode", "follow")})
        keyboard_height = root_state.get("keyboardHeight", 0)
        if not _is_num(keyboard_height) or keyboard_height < 0:
            keyboard_height = 0
        mode = root.get("keyboardAvoidance", "resize")
        if keyboard_height > 0 and mode == "resize":
            root_commands.append({
                "op": "rootResize",
                "keyboardHeight": round(keyboard_height, 6),
                "width": round(actual_w, 6),
                "height": round(max(0.0, actual_h - keyboard_height), 6)})
        elif keyboard_height > 0 and mode == "pan":
            root_commands.append({
                "op": "rootPan", "dy": round(-keyboard_height, 6),
                "keyboardHeight": round(keyboard_height, 6)})
            for command in commands:
                if "points" in command:
                    command["points"] = [
                        [x, round(y - keyboard_height, 6)]
                        for x, y in command["points"]]
                if "paths" in command:
                    command["paths"] = [
                        [[x, round(y - keyboard_height, 6)]
                         for x, y in sub] for sub in command["paths"]]
                if "center" in command:
                    command["center"] = [
                        command["center"][0],
                        round(command["center"][1] - keyboard_height, 6)]
                if "rect" in command:
                    command["rect"] = [
                        command["rect"][0],
                        round(command["rect"][1] - keyboard_height, 6),
                        command["rect"][2], command["rect"][3]]
        commands = root_commands + commands
    return commands


def evaluate_package(package, component_id, **kwargs):
    comp = package["components"].get(component_id)
    if comp is None:
        raise DrawlibError("missing-component", f"包内无组件 {component_id}")
    kwargs.setdefault("components", package["components"])
    return evaluate(package["library"], comp, **kwargs)


def _hit_polygons(library, component, layer, frame, design_size, actual_size,
                  comp_map, stack):
    """图层命中形状（实际坐标多边形列表）：path/渐变层跟随路径，
    icon 跟随图标路径，instance 跟随子组件绘制形状，余者 rect。"""
    transform = _Transform(layer, design_size, actual_size)
    kind = layer["kind"]
    if kind == "path" and "brush" in layer:
        probe = copy.deepcopy(layer)
        probe["fill"] = {"color": "#000000FF"}
        return [sub for command in _brush_commands(
            library, probe, frame, 1, transform, "light", None)
            for sub in command["paths"]]
    if kind == "path":
        return [transform.points(_layer_points(layer, frame))]
    if kind == "icon":
        icon = (library.get("icons") or {}).get(layer.get("icon"))
        if icon is None:
            raise DrawlibError("unknown-icon", f"未知图标：{layer.get('icon')}")
        view_w, view_h = icon["viewBox"]
        rx, ry, rw, rh = layer["rect"]
        return [transform.points(
            [(rx + x / view_w * rw, ry + y / view_h * rh)
             for x, y in _resampled_shape(icon_layer["shape"])])
            for icon_layer in icon.get("layers") or []]
    if kind == "instance":
        rect = transform.rect(layer["rect"])
        target_id = layer.get("component")
        if target_id in stack:
            raise DrawlibError("instance-cycle",
                               "instance 引用成环：" + " -> ".join(
                                   [str(s) for s in stack] + [str(target_id)]))
        target = comp_map.get(target_id)
        if target is None:
            raise DrawlibError("unknown-instance-component",
                               f"instance 引用未知组件：{target_id}")
        child = evaluate(library, target, state=layer.get("state", "normal"),
                         size=(rect[2], rect[3]),
                         props=layer.get("properties"),
                         variants=layer.get("variants"), components=comp_map,
                         _extra_overrides=layer.get("overrides"),
                         _stack=stack + (target_id,))
        polygons = [[[x + rect[0], y + rect[1]] for x, y in c["points"]]
                    for c in child if "points" in c
                    and c["op"] in ("fillPath", "fillGradient", "strokePath",
                                    "strokeGradient")]
        return polygons or [transform.rect_polygon(layer["rect"])]
    if "rect" in layer:
        return [transform.rect_polygon(layer["rect"])]
    return []


def hit_test(library, component, point, state="normal", progress=None,
             size=None, animation=None, variants=None, components=None,
             reduced_motion=False):
    """命中判定（点在实际尺寸空间）。返回 {hit, event}，跟随当前进度形状；
    follow 图层可为 path（含渐变填充）/icon/instance/text/image。"""
    design_w, design_h = component["designSize"]
    actual_w, actual_h = size if size else (design_w, design_h)
    sx, sy = actual_w / design_w, actual_h / design_h
    frame = _animation_frame(component, library, animation, progress,
                             reduced_motion)
    layers = {l["id"]: l for l in _merged_layers(component, state, variants)}
    comp_map = _comp_map(components, component)
    for area in component.get("hitAreas") or []:
        if "follow" in area:
            layer = layers.get(area["follow"])
            if layer is None:
                raise DrawlibError("unknown-hit-follow",
                                   f"点击区跟随未知图层：{area['follow']}")
            if layer.get("visible") is False:
                continue
            polygons = _hit_polygons(
                library, component, layer, frame, (design_w, design_h),
                (actual_w, actual_h), comp_map, (component.get("id"),))
            if any(point_in_polygon(point, polygon) for polygon in polygons):
                return {"hit": True, "event": area.get("event")}
        elif "rect" in area:
            x, y, w, h = area["rect"]
            if x * sx <= point[0] <= (x + w) * sx \
                    and y * sy <= point[1] <= (y + h) * sy:
                return {"hit": True, "event": area.get("event")}
    return {"hit": False, "event": None}


def hit(library, component, point, **kwargs):
    return hit_test(library, component, point, **kwargs)["hit"]


# ---------------------------------------------------------------- 完整性

def _paint_tokens_and_hardcoded(paint, tokens, hardcoded, where):
    if not isinstance(paint, dict):
        return
    if "token" in paint:
        tokens.add(paint["token"])
    if "color" in paint:
        hardcoded.append((where, paint["color"]))
    backdrop = paint.get("backdrop") or {}
    if isinstance(backdrop, dict):
        if "token" in backdrop:
            tokens.add(backdrop["token"])
        if "color" in backdrop:
            hardcoded.append((where + " backdrop", backdrop["color"]))
    gradient = paint.get("gradient") or {}
    for stop in gradient.get("stops") or []:
        if isinstance(stop, dict):
            if "token" in stop:
                tokens.add(stop["token"])
            if "color" in stop:
                hardcoded.append((where + " 渐变停靠点", stop["color"]))


def _scan_paints(spec, tokens, hardcoded, where):
    """扫描一层/覆盖表里的 fill/stroke/shadow 令牌与写死色。"""
    if not isinstance(spec, dict):
        return
    for part in ("fill", "stroke"):
        _paint_tokens_and_hardcoded(spec.get(part), tokens, hardcoded,
                                    f"{where} 的 {part}")
    shadow = spec.get("shadow")
    if isinstance(shadow, dict):
        if "token" in shadow:
            tokens.add(shadow["token"])
        if "color" in shadow:
            hardcoded.append((where + " 的 shadow", shadow["color"]))


def _layer_bbox(layer):
    if layer.get("kind") == "path" and isinstance(layer.get("shape"), dict):
        try:
            pts = flatten_shape(layer["shape"])
        except (KeyError, TypeError):
            return None
        if not pts:
            return None
        x0 = x1 = pts[0][0]
        y0 = y1 = pts[0][1]
        for px, py in pts:
            if px < x0: x0 = px
            if px > x1: x1 = px
            if py < y0: y0 = py
            if py > y1: y1 = py
        return x0, y0, x1 - x0, y1 - y0
    if _is_rect(layer.get("rect")):
        return tuple(layer["rect"])
    return None


def _component_counts(comp, comp_map, stack=()):
    """图层数/顶点数/阴影面积（instance 递归展开计数，成环截断）。"""
    layers = vertices = 0
    shadow_area = backdrop_area = 0.0
    for layer in comp.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        layers += 1
        if layer.get("kind") == "path":
            shape = layer.get("shape") or {}
            vertices += len(shape.get("anchors") or []) or 4
        if layer.get("shadow"):
            bbox = _layer_bbox(layer)
            if bbox:
                shadow_area += bbox[2] * bbox[3]
        for part in ("fill", "stroke"):
            paint = layer.get(part)
            if isinstance(paint, dict) and "backdrop" in paint:
                bbox = _layer_bbox(layer)
                if bbox:
                    backdrop_area += bbox[2] * bbox[3]
        if layer.get("kind") == "instance":
            target = comp_map.get(layer.get("component"))
            if target is not None and layer["component"] not in stack:
                sub = _component_counts(target, comp_map,
                                        stack + (layer["component"],))
                layers += sub[0]
                vertices += sub[1]
                shadow_area += sub[2]
                backdrop_area += sub[3]
    return layers, vertices, shadow_area, backdrop_area


def completeness(library, components=None, target_capabilities=None,
                 target_primitives=None, migrated_escape_hatches=None):
    """§8.6 全 11 项完整性校验。返回具名问题列表，分 blocking/warning，
    每项含 code/severity/component/message（定位到组件/图层）。

    target_capabilities：目标适配器能力 id 集合（项 11）；
    target_primitives：目标已接线行为原语集合（项 10，未接线阻断正式导出）；
    migrated_escape_hatches：目标已迁移逃生口 id 集合（项 11，可写
    "组件id:逃生口id" 或裸逃生口 id）。三者不给则对应目标项不查。
    交互组件 = 有事件/点击区且语义角色非 container/text/image
    （容器把交互委托给子组件，自身按下/聚焦长相不强制）。
    """
    issues = []

    def add(code, severity, component, message):
        issues.append({"code": code, "severity": severity,
                       "component": component, "message": message})

    comps = _comp_items(components)
    comp_map = _comp_map(components)
    tokens = library.get("tokens") or {}
    light, dark = tokens.get("light") or {}, tokens.get("dark") or {}

    # 项 10（库结构·根容器）/ 项 2（深浅令牌齐全）
    if not (isinstance(library.get("root"), dict) and library["root"].get("id")):
        add("missing-root-container", "blocking", None,
            "库无根容器声明（library.root），应用工程无法接入")
    root_decl = library.get("root") if isinstance(
        library.get("root"), dict) else {}
    for side, value in (root_decl.get("insets") or {}).items() \
            if isinstance(root_decl.get("insets"), dict) else []:
        if _is_num(value) and value < 0:
            add("negative-root-inset", "blocking", None,
                f"root inset {side} 为负值：{value}")
        elif not _is_num(value):
            add("bad-root-insets", "blocking", None,
                f"root inset {side} 须为数值：{value!r}")
    if root_decl.get("keyboardAvoidance", "resize") not in (
            "resize", "pan", "none"):
        add("unknown-keyboard-avoidance", "blocking", None,
            "keyboardAvoidance 须为 resize/pan/none："
            f"{root_decl.get('keyboardAvoidance')!r}")
    if root_decl.get("darkMode", "follow") not in ("follow", "light", "dark"):
        add("unknown-root-dark-mode", "blocking", None,
            f"darkMode 须为 follow/light/dark：{root_decl.get('darkMode')!r}")
    for name in sorted(light):
        if name not in dark:
            add("missing-dark-token", "blocking", None,
                f"令牌 {name} 有亮色值但缺暗色值")
    for name in sorted(dark):
        if name not in light:
            add("missing-light-token", "blocking", None,
                f"令牌 {name} 有暗色值但缺亮色值")
    # 项 10：示例/依赖锁版本/预览声明
    if not library.get("examples"):
        add("missing-examples", "warning", None,
            "库无示例声明（library.examples），引用者无从预览组件")
    for dep in library.get("dependencies") or []:
        if not isinstance(dep, dict):
            continue
        version = dep.get("version")
        if not version or any(mark in str(version)
                              for mark in ("*", "^", "~", ">", "<", "latest")):
            add("dependency-version-unlocked", "blocking", None,
                f"依赖 {dep.get('id')} 未锁定版本：{version!r}")
    if not library.get("preview"):
        add("missing-preview-declaration", "warning", None,
            "库无预览能力声明（library.preview：themes/states/scrub/sizes/longText）")
    # 项 11：目标能力缺失/降级
    if target_capabilities is not None:
        caps = library.get("capabilities") or {}
        for cap in caps.get("required") or []:
            if cap not in target_capabilities:
                add("target-capability-missing", "blocking", None,
                    f"目标缺必需能力 {cap}，导出阻断")
        for cap in caps.get("optional") or []:
            if cap not in target_capabilities:
                add("target-capability-downgrade", "warning", None,
                    f"目标缺可选能力 {cap}，须按预声明替代方案降级并报告")
    # 项 6：焦点顺序未声明/重复/未知（重复即遍历成环）
    focus_order = library.get("focusOrder")
    focusable_ids = []
    for comp in comps:
        sem = comp.get("semantics") or {}
        if sem.get("focusable") or (
                (comp.get("events") or comp.get("hitAreas"))
                and sem.get("role") not in ("container", "text", "image", None)):
            focusable_ids.append(comp.get("id"))
    if focusable_ids and not focus_order:
        add("missing-focus-order", "warning", None,
            "可聚焦组件 " + "/".join(str(c) for c in focusable_ids)
            + " 无焦点顺序声明（library.focusOrder）")
    if focus_order:
        if len(set(focus_order)) != len(focus_order):
            add("duplicate-focus-order", "blocking", None,
                "focusOrder 组件重复，焦点遍历成环："
                + "/".join(focus_order))
        for entry in focus_order:
            if comp_map and entry not in comp_map:
                add("unknown-focus-order-component", "blocking", None,
                    f"focusOrder 引用未知组件：{entry}")
    budgets = library.get("budgets") or {}
    stable_ids = {}
    # 图标集写死色/令牌（项 2）
    icon_tokens, icon_hardcoded = set(), []
    for icon_name, icon in (library.get("icons") or {}).items():
        for layer in (icon or {}).get("layers") or []:
            _scan_paints(layer, icon_tokens, icon_hardcoded,
                         f"图标 {icon_name} 图层 {layer.get('id')}")
    for where, color in icon_hardcoded:
        add("hardcoded-color", "warning", None,
            f"{where} 写死颜色 {color}，未引令牌")
    style_tokens = {style["colorToken"]
                    for style in (library.get("textStyles") or {}).values()
                    if isinstance(style, dict) and style.get("colorToken")}

    for comp in comps:
        cid = comp.get("id")
        sem = comp.get("semantics") or {}
        interactive = bool(comp.get("events") or comp.get("hitAreas")) \
            and sem.get("role") not in ("container", "text", "image")
        overrides = comp.get("stateOverrides") or {}
        declared_states = comp.get("states") or []
        # 项 1：状态齐全（pressed/disabled/focused 强制，hover/selected 按声明）
        if interactive:
            for state, code, label in (
                    ("pressed", "missing-pressed-state", "按下"),
                    ("disabled", "missing-disabled-state", "禁用"),
                    ("focused", "missing-focused-state", "聚焦")):
                if not overrides.get(state):
                    add(code, "blocking", cid,
                        f"交互组件 {cid} 缺{label}态长相（stateOverrides.{state}）")
            for state, code, label in (
                    ("hover", "missing-hover-state", "悬停"),
                    ("selected", "missing-selected-state", "选中"),
                    ("expanded", "missing-expanded-state", "展开")):
                if state in declared_states and not overrides.get(state):
                    add(code, "warning", cid,
                        f"组件 {cid} 声明了{label}态但无长相覆盖"
                        f"（stateOverrides.{state}）")
            # 项 5/9：语义角色/标签/stableId
            if not sem.get("role"):
                add("missing-semantics-role", "blocking", cid,
                    f"交互组件 {cid} 缺语义角色（semantics.role），语义桥不可达")
            if not (sem.get("label") or sem.get("labelFrom")):
                add("missing-semantics-label", "blocking", cid,
                    f"交互组件 {cid} 缺语义标签（semantics.label/labelFrom）")
            if not sem.get("stableId"):
                add("missing-stable-id", "warning", cid,
                    f"交互组件 {cid} 缺稳定标识（semantics.stableId），"
                    "语义桥 inspect 无稳定定位")
            # 项 5：焦点顺序声明覆盖
            if focus_order and cid not in focus_order \
                    and sem.get("focusable") is not False:
                add("focus-order-missing-component", "warning", cid,
                    f"可聚焦组件 {cid} 不在 focusOrder 声明内")
        if sem.get("stableId"):
            if sem["stableId"] in stable_ids:
                add("duplicate-stable-id", "blocking", cid,
                    f"stableId {sem['stableId']} 与组件 "
                    f"{stable_ids[sem['stableId']]} 重复，语义桥定位冲突")
            stable_ids[sem["stableId"]] = cid
        # 项 2：写死色与引用令牌深浅齐全（图层/状态/变体/实例覆盖全扫）
        referenced, hardcoded = set(style_tokens), []
        layers = {l["id"]: l for l in comp.get("layers") or []
                  if isinstance(l, dict) and l.get("id")}
        for layer in layers.values():
            _scan_paints(layer, referenced, hardcoded,
                         f"组件 {cid} 图层 {layer['id']}")
            for olid, spec in (layer.get("overrides") or {}).items():
                _scan_paints(spec, referenced, hardcoded,
                             f"组件 {cid} 图层 {layer['id']} 实例覆盖 {olid}")
        for state_over in overrides.values():
            for lid, spec in (state_over or {}).items():
                _scan_paints(spec, referenced, hardcoded,
                             f"组件 {cid} 状态覆盖图层 {lid}")
        for by_value in (comp.get("variantOverrides") or {}).values():
            for spec_map in (by_value or {}).values():
                for lid, spec in (spec_map or {}).items():
                    _scan_paints(spec, referenced, hardcoded,
                                 f"组件 {cid} 变体覆盖图层 {lid}")
        for where, color in hardcoded:
            add("hardcoded-color", "warning", cid,
                f"{where} 写死颜色 {color}，未引令牌")
        for name in sorted(referenced | icon_tokens):
            if name not in light:
                add("missing-light-token", "blocking", cid,
                    f"组件 {cid} 引用的令牌 {name} 缺亮色值")
            elif name not in dark:
                pass  # 已由库级 missing-dark-token 具名，不重复报
        # 项 3/4：文字溢出策略与密度阈值
        for layer in layers.values():
            if layer.get("kind") == "text":
                if not layer.get("overflow"):
                    add("missing-text-overflow-policy", "warning", cid,
                        f"组件 {cid} 文字图层 {layer['id']} 无溢出策略"
                        "（overflow：长文字/空文字/压扁时截断口径未声明）")
                style = (library.get("textStyles") or {}).get(
                    layer.get("style")) or {}
                font_size = layer.get("fontSize", style.get("fontSize"))
                if _is_num(font_size) and font_size < 10:
                    add("density-text-too-small", "warning", cid,
                        f"组件 {cid} 文字图层 {layer['id']} 字号 {font_size}"
                        " 小于 10 逻辑单位，小尺寸/低密度下不可辨")
            stroke = layer.get("stroke")
            if isinstance(stroke, dict) and _is_num(stroke.get("width")) \
                    and stroke["width"] < 1:
                add("density-stroke-too-thin", "warning", cid,
                    f"组件 {cid} 图层 {layer['id']} 描边宽 {stroke['width']}"
                    " 小于 1 逻辑单位，小尺寸/低密度下不可辨")
        # 项 5：点击区最小触摸目标
        for area in comp.get("hitAreas") or []:
            w = h = None
            if "follow" in area and area["follow"] in layers:
                bbox = _layer_bbox(layers[area["follow"]])
                if bbox:
                    w, h = bbox[2], bbox[3]
            elif "rect" in area and _is_rect(area["rect"]):
                w, h = area["rect"][2], area["rect"][3]
            if w is not None and (w < 44 or h < 44):
                add("hit-area-too-small", "warning", cid,
                    f"组件 {cid} 点击区 {w:.1f}x{h:.1f} 小于 44 最小触摸目标")
        # 项 7：减少动效（无限循环/大幅位移无替代终态）
        design = comp.get("designSize") or [0, 0]
        diagonal = math.hypot(design[0], design[1]) or 1
        for anim in comp.get("animations") or []:
            if not isinstance(anim, dict) or anim.get("reducedMotion"):
                continue
            loop = anim.get("loop") or {}
            large = False
            for frame in anim.get("keyframes") or []:
                for lid, spec in ((frame.get("layers") or {}).items()
                                  if isinstance(frame, dict) else []):
                    if isinstance(spec, dict) and _is_point(spec.get("seed")) \
                            and lid in layers:
                        bbox = _layer_bbox(layers[lid])
                        if bbox:
                            center = (bbox[0] + bbox[2] / 2,
                                      bbox[1] + bbox[3] / 2)
                            if math.dist(spec["seed"], center) > diagonal / 2:
                                large = True
            if loop.get("count") == "infinite" or large:
                reason = "无限循环" if loop.get("count") == "infinite" \
                    else "大幅位移"
                add("missing-reduced-motion", "warning", cid,
                    f"组件 {cid} 动画 {anim.get('id')} 为{reason}片段但无"
                    "减少动效替代（reducedMotion）")
        # 项 8：性能预算（超限警告不阻断）
        if budgets:
            (layer_count, vertex_count, shadow_area,
             backdrop_area) = _component_counts(comp, comp_map, (cid,))
            if _is_num(budgets.get("maxLayers")) \
                    and layer_count > budgets["maxLayers"]:
                add("budget-layers-exceeded", "warning", cid,
                    f"组件 {cid} 图层数 {layer_count} 超预算 "
                    f"maxLayers={budgets['maxLayers']}")
            if _is_num(budgets.get("maxVertices")) \
                    and vertex_count > budgets["maxVertices"]:
                add("budget-vertices-exceeded", "warning", cid,
                    f"组件 {cid} 顶点数 {vertex_count} 超预算 "
                    f"maxVertices={budgets['maxVertices']}")
            if _is_num(budgets.get("maxShadowArea")) \
                    and shadow_area > budgets["maxShadowArea"]:
                add("budget-shadow-area-exceeded", "warning", cid,
                    f"组件 {cid} 阴影面积 {shadow_area:.0f} 超预算 "
                    f"maxShadowArea={budgets['maxShadowArea']}")
            if _is_num(budgets.get("maxBackdropArea")) \
                    and backdrop_area > budgets["maxBackdropArea"]:
                add("budget-backdrop-area-exceeded", "warning", cid,
                    f"组件 {cid} 毛玻璃面积 {backdrop_area:.0f} 超预算 "
                    f"maxBackdropArea={budgets['maxBackdropArea']}")
        # backdrop 面积预算无 budgets 声明时仍查能力声明
        backdrop_layers = [
            layer["id"] for layer in layers.values()
            if any(isinstance(layer.get(part), dict)
                   and "backdrop" in layer[part]
                   for part in ("fill", "stroke"))]
        if backdrop_layers:
            declared_caps = library.get("capabilities") or {}
            if "backdropBlur" not in (declared_caps.get("required") or []) \
                    and "backdropBlur" not in (declared_caps.get("optional") or []):
                add("missing-backdrop-capability", "warning", cid,
                    f"组件 {cid} 图层 {'/'.join(backdrop_layers)} 用 backdrop"
                    " 毛玻璃但库未声明 backdropBlur 能力")
        brush_layers = [layer.get("id") for layer in comp.get("layers") or []
                        if isinstance(layer, dict) and "brush" in layer]
        if brush_layers:
            declared_caps = library.get("capabilities") or {}
            if "brushStamp" not in (declared_caps.get("required") or []) \
                    and "brushStamp" not in (
                        declared_caps.get("optional") or []):
                add("missing-brush-capability", "warning", cid,
                    f"组件 {cid} 图层 {'/'.join(brush_layers)} 用画笔"
                    "但库未声明 brushStamp 能力")
        # C4 径向渐变/描边样式能力声明（同 backdrop 口径）
        def _paints(layer):
            return [layer.get(part) for part in ("fill", "stroke")
                    if isinstance(layer.get(part), dict)]
        radial_layers = [
            layer["id"] for layer in layers.values()
            if any((paint.get("gradient") or {}).get("type") == "radial"
                   for paint in _paints(layer))]
        style_layers = [
            layer["id"] for layer in layers.values()
            if isinstance(layer.get("stroke"), dict)
            and any(k in layer["stroke"]
                    for k in ("dash", "cap", "join", "align"))]
        declared_caps = library.get("capabilities") or {}
        declared = set(declared_caps.get("required") or []) | set(
            declared_caps.get("optional") or [])
        if radial_layers and "radialGradient" not in declared:
            add("missing-radial-gradient-capability", "warning", cid,
                f"组件 {cid} 图层 {'/'.join(radial_layers)} 用径向渐变"
                "但库未声明 radialGradient 能力")
        if style_layers and "strokeStyle" not in declared:
            add("missing-stroke-style-capability", "warning", cid,
                f"组件 {cid} 图层 {'/'.join(style_layers)} 用描边样式"
                "但库未声明 strokeStyle 能力")
        # stateMachine / progressBinding 引用完整（完整性口径具名）
        machine = comp.get("stateMachine")
        if isinstance(machine, dict):
            animation_ids = {a.get("id") for a in comp.get("animations") or []
                             if isinstance(a, dict)}
            known_states = set(declared_states) | _state_machine_states(comp)
            if machine.get("initial") and machine["initial"] not in known_states:
                add("unknown-state-machine-state", "blocking", cid,
                    f"组件 {cid} stateMachine initial 未知状态："
                    f"{machine['initial']}")
            for trans in machine.get("transitions") or []:
                if not isinstance(trans, dict):
                    continue
                for key in ("from", "to"):
                    if not (isinstance(trans.get(key), str) and trans[key]):
                        add("unknown-state-machine-state", "blocking", cid,
                            f"组件 {cid} stateMachine 转移 {key} 未知状态："
                            f"{trans.get(key)!r}")
                if trans.get("animation") \
                        and trans["animation"] not in animation_ids:
                    add("unknown-state-machine-animation", "blocking", cid,
                        f"组件 {cid} stateMachine 转移引用未知动画："
                        f"{trans['animation']}")
        prop_id_set = {prop.get("id") for prop in comp.get("properties") or []
                       if isinstance(prop, dict)}
        for anim in comp.get("animations") or []:
            binding = anim.get("progressBinding") if isinstance(anim, dict) else None
            if isinstance(binding, dict) and "property" in binding \
                    and binding["property"] not in prop_id_set:
                add("unknown-progress-property", "blocking", cid,
                    f"组件 {cid} 动画 {anim.get('id')} progressBinding "
                    f"绑定未知属性：{binding['property']}")
        # 项 10/11：行为原语接线与逃生口清单/迁移
        for behavior in comp.get("behaviors") or []:
            primitive = behavior.get("primitive") if isinstance(behavior, dict) \
                else None
            if not primitive:
                continue
            wired_name = "textEdit" if primitive == "input" else primitive
            if target_primitives is not None \
                    and wired_name not in target_primitives \
                    and primitive not in target_primitives:
                add("unwired-behavior-primitive", "blocking", cid,
                    f"组件 {cid} 声明行为原语 {primitive}，目标未接线，"
                    "阻断正式导出")
            elif target_primitives is None \
                    and primitive not in BEHAVIOR_PRIMITIVES:
                add("unknown-behavior-primitive", "warning", cid,
                    f"组件 {cid} 声明未知行为原语 {primitive}")
            # 1.2 起：select/valueDrag/overlay 须声明 property 与 event
            if comp.get("schema") in (SCHEMA_12, SCHEMA_LATEST) \
                    and primitive in ("select", "valueDrag", "overlay"):
                if not behavior.get("property"):
                    add("missing-behavior-property", "blocking", cid,
                        f"组件 {cid} 行为 {behavior_id(behavior)}（{primitive}）"
                        "缺 property 绑定")
                if not behavior.get("event"):
                    add("missing-behavior-event", "blocking", cid,
                        f"组件 {cid} 行为 {behavior_id(behavior)}（{primitive}）"
                        "缺 event 绑定")
        # P3：textEdit 完整性（legacy input 同口径）
        text_behaviors = [b for b in comp.get("behaviors") or []
                          if isinstance(b, dict)
                          and _primitive(b) == "textEdit"]
        for behavior in text_behaviors:
            params = behavior.get("params") or {}
            bid = behavior_id(behavior)
            if not params.get("textLayer"):
                add("missing-text-edit-layer", "blocking", cid,
                    f"组件 {cid} 行为 {bid}（textEdit）缺 textLayer")
            elif params["textLayer"] not in layers:
                add("unknown-text-edit-layer", "blocking", cid,
                    f"组件 {cid} 行为 {bid} textLayer 引用未知图层："
                    f"{params['textLayer']}")
            elif layers[params["textLayer"]].get("kind") != "text":
                add("bad-text-edit-layer", "blocking", cid,
                    f"组件 {cid} 行为 {bid} textLayer "
                    f"{params['textLayer']} 不是 text 图层")
            if not behavior.get("property"):
                add("missing-text-edit-property", "blocking", cid,
                    f"组件 {cid} 行为 {bid}（textEdit）缺 property 绑定")
            if not behavior.get("event"):
                add("missing-text-edit-event", "blocking", cid,
                    f"组件 {cid} 行为 {bid}（textEdit）缺 event 绑定")
            if not params.get("placeholder"):
                add("missing-text-placeholder", "warning", cid,
                    f"组件 {cid} 行为 {bid}（textEdit）缺 placeholder")
            declared_caps = library.get("capabilities") or {}
            all_caps = set(declared_caps.get("required") or []) \
                | set(declared_caps.get("optional") or [])
            for cap in ("textEdit", "imeComposition", "clipboard"):
                if cap not in all_caps and behavior is text_behaviors[0]:
                    add("missing-text-edit-capability", "warning", cid,
                        f"组件 {cid} 用 textEdit 但库未声明 {cap} 能力")
        if text_behaviors or sem.get("role") == "textbox":
            if sem.get("role") != "textbox":
                add("missing-textbox-role", "warning", cid,
                    f"组件 {cid} 有 textEdit 但 semantics.role 不是 textbox")
            if not (sem.get("label") or sem.get("labelFrom")):
                add("missing-textbox-label", "blocking", cid,
                    f"组件 {cid} textbox 缺语义标签"
                    "（semantics.label/labelFrom）")
            text_props = {b.get("property") for b in text_behaviors}
            if not sem.get("valueFrom") or (
                    text_props and sem.get("valueFrom") not in text_props):
                add("missing-textbox-value", "warning", cid,
                    f"组件 {cid} textbox valueFrom 未指向文本属性")
        for hatch in comp.get("escapeHatches") or []:
            if not isinstance(hatch, dict) or not hatch.get("id"):
                continue
            if not hatch.get("description"):
                add("escape-hatch-undocumented", "warning", cid,
                    f"组件 {cid} 逃生口 {hatch['id']} 无说明，"
                    "挂点清单不完整")
            if migrated_escape_hatches is not None and \
                    hatch["id"] not in migrated_escape_hatches and \
                    f"{cid}:{hatch['id']}" not in migrated_escape_hatches:
                add("unmigrated-escape-hatch", "warning", cid,
                    f"组件 {cid} 逃生口 {hatch['id']} 未迁移到目标，"
                    "导出差异报告须具名")
    return issues


# ---------------------------------------------------------------- 迁移

def migrate(library, components=None):
    """显式迁移 drawlib/1 -> 1.1 -> 1.2 -> 1.3（§9.8），返回
    {"library", "components", "report"}。只补缺省字段、不改语义：
    未知字段原样保留（深拷贝），迁移前后求值一致。report.steps 列
    迁移路径，report.changes 逐项列补了什么；已是 1.3 且无 legacy
    input 时 changes 为空（幂等）。1.1 步补库/组件容器与派生字段，
    1.2 步显式写 behaviors 条目 id，1.3 步只显式写 schema 与
    textEdit behaviors id 并把 legacy input 映射为 textEdit
    （id 为 input 时同步改 textEdit，自定义 id 保留），不臆造
    root insets/键盘避让/textLayer/绑定。"""
    if not isinstance(library, dict) or library.get("schema") not in SCHEMAS:
        raise DrawlibError("bad-schema",
                           f"迁移只接受 {'/'.join(SCHEMA_ORDER)}，实际 "
                           f"{(library or {}).get('schema')!r}")
    from_schema = library.get("schema")
    from_index = SCHEMA_ORDER.index(from_schema)
    new_library = copy.deepcopy(library)
    new_components = {}
    for comp in _comp_items(components):
        if isinstance(comp, dict) and comp.get("id"):
            new_components[comp["id"]] = copy.deepcopy(comp)
    changes = []

    def record(path, field, default, reason):
        changes.append({"path": path, "field": field,
                        "default": copy.deepcopy(default), "reason": reason})

    steps = []
    current = from_schema
    while current != SCHEMA_LATEST:
        nxt = SCHEMA_ORDER[SCHEMA_ORDER.index(current) + 1]
        record("library", "schema", nxt,
               f"次版本升级 {current} -> {nxt} 加字段/图元/原语")
        steps.append(f"{current} -> {nxt}")
        current = nxt
    new_library["schema"] = SCHEMA_LATEST
    if from_index <= 1:  # 1.1 步补容器（1.2 起不再补，1.3 步只写 schema/id）
        for field, default, reason in (
                ("icons", {}, "图标集容器（空集不改变求值）"),
                ("dependencies", [], "依赖清单（无依赖）"),
                ("examples", [], "示例清单待作者声明，不臆造示例"),
                ("budgets", {}, "性能预算待作者声明，不臆造预算值"),
                ("preview", {}, "预览能力待作者声明，不臆造能力")):
            if field not in new_library:
                new_library[field] = copy.deepcopy(default)
                record("library", field, default, reason)
        if "focusOrder" not in new_library:
            order = [cid for cid in new_library.get("components") or []
                     if cid in new_components
                     and (new_components[cid].get("events")
                          or new_components[cid].get("hitAreas"))]
            new_library["focusOrder"] = order
            record("library", "focusOrder", order,
                   "按组件清单序派生交互组件焦点顺序")
    for cid, comp in new_components.items():
        base = f"components.{cid}"
        if comp.get("schema") not in SCHEMAS:
            raise DrawlibError("bad-schema",
                               f"组件 {cid} schema 不合规：{comp.get('schema')!r}")
        comp_from = comp.get("schema")
        comp_index = SCHEMA_ORDER.index(comp_from)
        comp_current = comp_from
        while comp_current != SCHEMA_LATEST:
            nxt = SCHEMA_ORDER[SCHEMA_ORDER.index(comp_current) + 1]
            record(base, "schema", nxt,
                   f"次版本升级 {comp_current} -> {nxt} 加字段/图元/原语")
            comp_current = nxt
        comp["schema"] = SCHEMA_LATEST
        if comp_index <= 1:
            for field, default, reason in (
                    ("variantAxes", [], "无变体轴"),
                    ("variantOverrides", {}, "无变体覆盖"),
                    ("escapeHatches", [], "无逃生口挂点")):
                if field not in comp:
                    comp[field] = copy.deepcopy(default)
                    record(base, field, default, reason)
            if "behaviors" not in comp:
                behaviors = [{"primitive": "tap"}] if (
                    comp.get("events") or comp.get("hitAreas")) else []
                comp["behaviors"] = behaviors
                record(base, "behaviors", behaviors,
                       "P0 交互组件行为原语为点按" if behaviors
                       else "无行为原语")
        seen_behavior_ids = {behavior_id(b)
                             for b in comp.get("behaviors") or []
                             if isinstance(b, dict) and b.get("id")}
        for behavior in comp.get("behaviors") or []:
            if not isinstance(behavior, dict) or not behavior.get("primitive"):
                continue
            if behavior["primitive"] == "input":
                behavior["primitive"] = "textEdit"
                record(f"{base}.behaviors.{behavior_id(behavior)}",
                       "primitive", "textEdit",
                       "legacy input 映射 textEdit（P3）")
                if behavior.get("id") == "input" \
                        and "textEdit" not in seen_behavior_ids:
                    behavior["id"] = "textEdit"
                    seen_behavior_ids.add("textEdit")
                    record(f"{base}.behaviors.textEdit", "id", "textEdit",
                           "input 缺省 id 同步映射 textEdit")
            bid = behavior_id(behavior)
            # 1.2 步（from<=1.1）全行为写 id；1.3 步只写 textEdit id
            if "id" not in behavior and bid not in seen_behavior_ids \
                    and (comp_index <= 1
                         or _primitive(behavior) == "textEdit"):
                behavior["id"] = bid
                record(f"{base}.behaviors.{bid}", "id", bid,
                       "行为 id 缺省取 primitive，显式写出")
            seen_behavior_ids.add(bid)
        if comp_index <= 1:
            sem = comp.get("semantics")
            if isinstance(sem, dict):
                if "focusable" not in sem:
                    focusable = bool(comp.get("events")
                                     or comp.get("hitAreas")) \
                        and sem.get("role") not in (
                            "container", "text", "image")
                    sem["focusable"] = focusable
                    record(base + ".semantics", "focusable", focusable,
                           "按交互性与角色派生")
                if "stableId" not in sem:
                    sem["stableId"] = cid
                    record(base + ".semantics", "stableId", cid,
                           "以组件 id 为语义桥稳定标识")
            for anim in comp.get("animations") or []:
                if not isinstance(anim, dict):
                    continue
                apath = f"{base}.animations.{anim.get('id')}"
                if "loop" not in anim:
                    anim["loop"] = {"count": 1}
                    record(apath, "loop", {"count": 1}, "P0 动画播放一次")
                if "reducedMotion" not in anim:
                    anim["reducedMotion"] = "final"
                    record(apath, "reducedMotion", "final",
                           "减少动效时直接取终态")
                for frame in anim.get("keyframes") or []:
                    for lid, spec in ((frame.get("layers") or {}).items()
                                      if isinstance(frame, dict) else []):
                        if isinstance(spec, dict) and "seed" in spec \
                                and "born" not in spec:
                            spec["born"] = "seed"
                            record(apath,
                                   f"keyframes.layers.{lid}.born", "seed",
                                   "种子点出生形态")
    report = {"from": from_schema, "to": SCHEMA_LATEST,
              "steps": steps, "changes": changes}
    return {"library": new_library, "components": new_components,
            "report": report}


# ---------------------------------------------------------------- CLI

def _parse_size(text):
    if not text:
        return None
    w, h = text.lower().split("x")
    return (float(w), float(h))


def _parse_state(text):
    states = [s for s in (text or "normal").split(",") if s]
    return states[0] if len(states) == 1 else states


def _parse_csv_set(text):
    if text is None:
        return None
    return {c for c in text.split(",") if c}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="drawlib 中立模型工具（schema drawlib/1、1.1、1.2 与 1.3）")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "completeness"):
        p = sub.add_parser(name)
        p.add_argument("path")
        if name == "completeness":
            p.add_argument("--target-capabilities", default=None,
                           help="逗号分隔的目标能力 id")
            p.add_argument("--target-primitives", default=None,
                           help="逗号分隔的目标已接线行为原语")
            p.add_argument("--migrated-escape-hatches", default=None,
                           help="逗号分隔的目标已迁移逃生口 id")
    p = sub.add_parser("migrate", help="显式迁移到 drawlib/1.3 并出报告")
    p.add_argument("path")
    p.add_argument("--out", default=None,
                   help="迁移后目录包输出目录；不给只出报告不写盘")
    for name in ("evaluate", "hit"):
        p = sub.add_parser(name)
        p.add_argument("path")
        p.add_argument("component")
        if name == "hit":
            p.add_argument("point", help="如 80,34")
        p.add_argument("--state", default="normal",
                       help="单状态或逗号分隔状态列表（按合并序）")
        p.add_argument("--progress", type=float, default=None)
        p.add_argument("--size", default=None, help="如 320x64")
        p.add_argument("--theme", default="light")
        p.add_argument("--animation", default=None)
        p.add_argument("--variant", action="append", default=[],
                       help="轴=值，可重复")
        p.add_argument("--reduced-motion", action="store_true")
        if name == "evaluate":
            p.add_argument("--prop", action="append", default=[],
                           help="k=v，可重复")
            p.add_argument("--behavior-state", default=None,
                           help="行为状态 JSON")
    p = sub.add_parser("canonicalize")
    p.add_argument("file")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "canonicalize":
            with open(args.file, encoding="utf-8") as f:
                print(canonicalize(json.load(f)))
            return 0
        package = load_library(args.path)
        library, components = package["library"], package["components"]
        if args.cmd == "validate":
            issues = validate(library, components)
            print(json.dumps(issues, ensure_ascii=False, indent=2))
            return 1 if issues else 0
        if args.cmd == "completeness":
            issues = completeness(
                library, components,
                target_capabilities=_parse_csv_set(args.target_capabilities),
                target_primitives=_parse_csv_set(args.target_primitives),
                migrated_escape_hatches=_parse_csv_set(
                    args.migrated_escape_hatches))
            print(json.dumps(issues, ensure_ascii=False, indent=2))
            return 1 if any(i["severity"] == "blocking" for i in issues) else 0
        if args.cmd == "migrate":
            result = migrate(library, components)
            if args.out:
                os.makedirs(os.path.join(args.out, "components"),
                            exist_ok=True)
                with open(os.path.join(args.out, "library.json"), "w",
                          encoding="utf-8") as f:
                    f.write(canonicalize(result["library"]) + "\n")
                for cid, comp in result["components"].items():
                    with open(os.path.join(args.out, "components",
                                           cid + ".json"), "w",
                              encoding="utf-8") as f:
                        f.write(canonicalize(comp) + "\n")
            print(json.dumps(result["report"], ensure_ascii=False, indent=2))
            return 0
        comp = components.get(args.component)
        if comp is None:
            raise DrawlibError("missing-component", f"包内无组件 {args.component}")
        variants = dict(kv.split("=", 1) for kv in args.variant)
        if args.cmd == "evaluate":
            props = dict(kv.split("=", 1) for kv in args.prop)
            commands = evaluate(library, comp, state=_parse_state(args.state),
                                progress=args.progress,
                                size=_parse_size(args.size), theme=args.theme,
                                props=props, animation=args.animation,
                                variants=variants, components=components,
                                reduced_motion=args.reduced_motion,
                                behavior_state=json.loads(
                                    args.behavior_state)
                                if args.behavior_state else None)
            print(json.dumps(commands, ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "hit":
            x, y = args.point.split(",")
            result = hit_test(library, comp, (float(x), float(y)),
                              state=_parse_state(args.state),
                              progress=args.progress,
                              size=_parse_size(args.size),
                              animation=args.animation, variants=variants,
                              components=components,
                              reduced_motion=args.reduced_motion)
            print(json.dumps(result, ensure_ascii=False))
            return 0
    except DrawlibError as e:
        print(json.dumps({"error": e.code, "message": e.message},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
