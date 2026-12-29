#!/usr/bin/env python3
"""水墨 UI 库渲染帧：drawlib 参考求值命令 -> PIL PNG（宋体 CJK）。

产出 frames/<id>.png（各组件代表状态）、frames/showcase.png
（宣纸底总览）、frames/compare.png（效果图 | 渲染帧并排）。
渐变/虚线/画笔盖印/阴影按命令口径近似光栅化（超采样 AA）。
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "tools"))
import drawlib  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "frames")
SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"
SERIF_B = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
SS = 3  # 超采样


def rgba(h):
    h = h.lstrip("#")
    if len(h) == 6:
        h += "FF"
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))


def lerp_color(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(4))


def stops_color(stops, t):
    stops = sorted(stops, key=lambda s: s["at"])
    if t <= stops[0]["at"]:
        return rgba(stops[0]["color"])
    for s0, s1 in zip(stops, stops[1:]):
        if t <= s1["at"]:
            span = max(1e-9, s1["at"] - s0["at"])
            return lerp_color(rgba(s0["color"]), rgba(s1["color"]),
                              (t - s0["at"]) / span)
    return rgba(stops[-1]["color"])


def gradient_fill(img, pts, cmd, scale):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = max(2, int(x1 - x0)), max(2, int(y1 - y0))
    gw, gh = min(w, 160), min(h, 160)
    grad = Image.new("RGBA", (gw, gh))
    px = grad.load()
    if cmd.get("type") == "radial":
        cx, cy = [v * scale for v in cmd["center"]]
        radius = max(1.0, cmd["radius"] * scale)
        for j in range(gh):
            for i in range(gw):
                d = math.hypot(x0 + i * w / gw - cx,
                               y0 + j * h / gh - cy) / radius
                px[i, j] = stops_color(cmd["stops"], min(1.0, d))
    else:
        ang = math.radians(cmd.get("angle", 0))
        dx, dy = math.cos(ang), math.sin(ang)
        corners = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
        projs = [x * dx + y * dy for x, y in corners]
        lo, hi = min(projs), max(projs)
        for j in range(gh):
            for i in range(gw):
                t = ((x0 + i * w / gw) * dx
                     + (y0 + j * h / gh) * dy - lo) / max(1e-9, hi - lo)
                px[i, j] = stops_color(cmd["stops"], t)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.paste(grad.resize((w, h), Image.BILINEAR), (int(x0), int(y0)))
    layer.putalpha(Image.composite(layer.getchannel("A"),
                                   Image.new("L", img.size, 0), mask))
    img.alpha_composite(layer)


def dashed_line(draw, pts, color, width, dash, scale):
    on, off = dash["on"] * scale, dash["off"] * scale
    pos = -(dash.get("offset", 0) * scale)
    ring = pts + [pts[0]]
    for a, b in zip(ring, ring[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg == 0:
            continue
        t = 0.0
        while t < seg:
            cycle = (pos + t) % (on + off)
            if cycle < on:
                step = min(on - cycle, seg - t)
                p0 = (a[0] + (b[0] - a[0]) * t / seg,
                      a[1] + (b[1] - a[1]) * t / seg)
                p1 = (a[0] + (b[0] - a[0]) * (t + step) / seg,
                      a[1] + (b[1] - a[1]) * (t + step) / seg)
                draw.line([p0, p1], fill=color, width=width)
                r = width / 2
                for p in (p0, p1):
                    draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r],
                                 fill=color)
            else:
                step = min(on + off - cycle, seg - t)
            t += max(step, 0.5)
        pos += seg


def render(cmds, size, bg, scale=2.0):
    s = scale * SS
    img = Image.new("RGBA", (round(size[0] * s), round(size[1] * s)),
                    rgba(bg))
    clip = None
    for c in cmds:
        op = c["op"]
        if op in ("rootInsets", "rootResize", "rootPan"):
            continue
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        if op == "clipRect":
            x, y, w, h = [v * s for v in c["rect"]]
            clip = (int(x), int(y), int(x + w), int(y + h))
            continue
        if op == "clipEnd":
            clip = None
            continue
        if op == "shadowPath":
            pts = [((x + c["dx"]) * s, (y + c["dy"]) * s)
                   for x, y in c["points"]]
            d.polygon(pts, fill=rgba(c["color"]))
            overlay = overlay.filter(
                ImageFilter.GaussianBlur(max(1, c["blur"] * s / 2)))
        elif op == "fillPath":
            pts = [(x * s, y * s) for x, y in c["points"]]
            if len(set(pts)) > 2:
                d.polygon(pts, fill=rgba(c["fill"]))
        elif op in ("fillGradient", "strokeGradient"):
            pts = [(x * s, y * s) for x, y in c["points"]]
            if op == "fillGradient":
                gradient_fill(overlay, pts, c, s)
            else:
                d.line(pts + [pts[0]],
                       fill=stops_color(c["stops"], 0.5),
                       width=max(1, round(c["width"] * s)), joint="curve")
        elif op == "strokePath":
            pts = [(x * s, y * s) for x, y in c["points"]]
            width = max(1, round(c["width"] * s))
            if c.get("dash"):
                dashed_line(d, pts, rgba(c["stroke"]), width, c["dash"], s)
            elif len(set(pts)) > 2:
                d.line(pts + [pts[0]], fill=rgba(c["stroke"]), width=width,
                       joint="curve")
        elif op == "brushStamp":
            for path in c["paths"]:
                pts = [(x * s, y * s) for x, y in path]
                if len(set(pts)) > 2:
                    d.polygon(pts, fill=rgba(c["color"]))
        elif op == "drawText" and c["text"]:
            bold = c["fontSize"] >= 16
            font = ImageFont.truetype(SERIF_B if bold else SERIF,
                                      round(c["fontSize"] * s))
            x, y, w, h = [v * s for v in c["rect"]]
            spacing = c.get("letterSpacing", 0) * s
            widths = [d.textbbox((0, 0), ch, font=font)[2]
                      for ch in c["text"]]
            tw = sum(widths) + spacing * max(0, len(widths) - 1)
            tx = x + (w - tw) / 2 if c.get("align") == "center" else \
                x + w - tw if c.get("align") == "right" else x
            bbox = d.textbbox((0, 0), c["text"], font=font)
            ty = y + (h - (bbox[3] - bbox[1])) / 2 - bbox[1]
            for ch, cw in zip(c["text"], widths):
                d.text((tx, ty), ch, font=font, fill=rgba(c["color"]))
                tx += cw + spacing
        elif op in ("selectionRect", "caretRect", "compositionUnderline"):
            x, y, w, h = [v * s for v in c["rect"]]
            d.rectangle([x, y, x + w, y + h], fill=rgba(c["color"]))
        elif op == "backdropBlur":
            pts = [(x * s, y * s) for x, y in c["points"]]
            d.polygon(pts, fill=rgba(c["tint"]))
        else:
            continue
        if clip:
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rectangle(clip, fill=255)
            overlay.putalpha(Image.composite(
                overlay.getchannel("A"), Image.new("L", img.size, 0), mask))
        img.alpha_composite(overlay)
    return img.convert("RGB").resize(
        (round(size[0] * scale), round(size[1] * scale)), Image.LANCZOS)


# 代表状态：开关开、滑杆 60、单选选中、对话框展开
CASES = {
    "ink-title-bar": {},
    "ink-search": {"state": "focused"},
    "ink-button": {},
    "ink-card": {},
    "ink-switch": {"state": ["selected", "expanded"],
                   "properties": {"onAmount": 1, "selected": True}},
    "ink-slider": {},
    "ink-progress": {},
    "ink-radio": {"state": ["selected", "expanded"]},
    "ink-dialog": {"behavior_state": {"overlay": {"open": True}},
                   "properties": {"expanded": True, "expandProgress": 1}},
    "ink-list": {"state": ["selected", "expanded"]},
    "ink-bottom-bar": {},
    "seal-badge": {},
    "ink-dropdown": {"state": ["selected", "expanded"],
                     "behavior_state": {"overlay": {"open": True}},
                     "properties": {"expanded": True,
                                    "expandProgress": 1}},
}


def frame(pkg, cid, scale=2.0, theme="light", **kw):
    comp = pkg["components"][cid]
    opts = dict(CASES.get(cid, {}))
    opts.update(kw)
    cmds = drawlib.evaluate_package(pkg, cid, theme=theme, **opts)
    bg = pkg["library"]["tokens"][theme]["paper"]
    return render(cmds, comp["designSize"], bg, scale)


def label(draw, xy, text, size=21, color="#59594F", bold=False):
    font = ImageFont.truetype(SERIF_B if bold else SERIF, size)
    draw.text(xy, text, font=font, fill=color)


def showcase(pkg):
    """宣纸底总览：标题/搜索/按钮三式/卡片/对话框/开关滑杆进度单选/列表底栏/印章。"""
    W, pad, gap = 1560, 44, 30
    items = []  # (图, 标签)
    def add(cid, text, scale=1.9, **kw):
        items.append((frame(pkg, cid, scale, **kw), text))
    rows = []
    rows.append([(frame(pkg, "ink-title-bar", 1.95), "01 标题栏"),
                 (frame(pkg, "ink-search", 1.95, state="normal"),
                  "02 搜索框")])
    rows.append([(frame(pkg, "ink-button", 1.9), "03 墨团按钮·墨"),
                 (frame(pkg, "ink-button", 1.9,
                        variants={"tone": "cinnabar"}), "朱砂按钮"),
                 (frame(pkg, "ink-button", 1.9,
                        variants={"tone": "quiet"},
                        properties={"text": "次要按钮"}), "次要·飞白虚线"),
                 (frame(pkg, "seal-badge", 1.9), "12 印章徽标"),
                 (frame(pkg, "seal-badge", 1.9,
                        variants={"tone": "outline"},
                        properties={"text": "荐"}), "印章·描边")])
    rows.append([(frame(pkg, "ink-card", 1.9), "04 卡片"),
                 (frame(pkg, "ink-dialog", 1.9), "09 对话框")])
    rows.append([(frame(pkg, "ink-list", 1.8), "10 列表"),
                 (frame(pkg, "ink-bottom-bar", 1.95), "11 底栏")])
    rows.append([(frame(pkg, "ink-switch", 1.9), "05 墨滴开关·开"),
                 (frame(pkg, "ink-slider", 1.9), "06 笔锋滑杆")])
    rows.append([(frame(pkg, "ink-progress", 1.9), "07 墨晕进度"),
                 (frame(pkg, "ink-radio", 1.9), "08 单选·选中")])
    rows.append([(frame(pkg, "ink-progress", 1.45,
                        variants={"tone": "cinnabar"},
                        properties={"text": "朱砂提醒", "value": 30,
                                    "valueText": "30%"}), "进度·朱砂"),
                 (frame(pkg, "ink-switch", 1.45, state="normal",
                        properties={"onAmount": 0, "selected": False}),
                  "墨滴开关·关"),
                 (frame(pkg, "ink-radio", 1.45, state="normal",
                        properties={"text": "花鸟"}), "单选·未选")])
    rows.append([(frame(pkg, "ink-dropdown", 1.9), "13 下拉框·展开"),
                 (frame(pkg, "ink-dropdown", 1.9, state="normal",
                        behavior_state={"overlay": {"open": False}},
                        properties={"expanded": False,
                                    "expandProgress": 0,
                                    "value": "人物"}),
                  "下拉框·收起（人物）")])
    # 暗色（夜宣纸）一行
    rows.append([(frame(pkg, "ink-button", 1.9, theme="dark"), "暗色·墨团"),
                 (frame(pkg, "ink-card", 1.4, theme="dark"), "暗色·卡片"),
                 (frame(pkg, "ink-switch", 1.9, theme="dark"), "暗色·开关")])
    header_h = 118
    heights = [max(im.height for im, _ in row) + 40 for row in rows]
    H = header_h + sum(heights) + gap * (len(rows) + 1)
    sheet = Image.new("RGB", (W, H), (245, 241, 232))
    d = ImageDraw.Draw(sheet)
    label(d, (pad, 30), "水墨 UI 库 · 渲染帧", 44, "#1A1A1A", bold=True)
    label(d, (pad, 84), "墨分五色（焦浓重淡清）· 宣纸底 · 朱砂点缀 · "
                        "飞白 / 墨晕 / 笔锋收尖", 21)
    # 五色色阶 + 朱砂
    swatches = [("#1A1A1A", "焦"), ("#33332F", "浓"), ("#59594F", "重"),
                ("#8A8A8A", "淡"), ("#C9C4B8", "清"), ("#C73E2C", "朱砂")]
    x = W - pad - len(swatches) * 64
    for color, name in swatches:
        d.rounded_rectangle([x, 34, x + 52, 76], 8, fill=color)
        label(d, (x + 8, 82), name, 18)
        x += 64
    y = header_h + gap
    for row, rh in zip(rows, heights):
        x = pad
        for im, text in row:
            label(d, (x, y), text, 20, "#33332F", bold=True)
            sheet.paste(im, (x, y + 34))
            x += im.width + gap
        y += rh + gap
    return sheet


def compare(sheet, effect_path):
    effect = Image.open(effect_path).convert("RGB")
    ew = 1100
    effect = effect.resize((ew, round(effect.height * ew / effect.width)),
                           Image.LANCZOS)
    sw = 1100
    right = sheet.resize((sw, round(sheet.height * sw / sheet.width)),
                         Image.LANCZOS)
    pad, header = 28, 64
    W = pad * 3 + ew + sw
    H = header + max(effect.height, right.height) + pad
    out = Image.new("RGB", (W, H), (250, 248, 242))
    d = ImageDraw.Draw(out)
    label(d, (pad, 16), "效果图（设计规范）", 30, "#1A1A1A", bold=True)
    label(d, (pad * 2 + ew, 16), "渲染帧（drawlib/1.3 模型求值）", 30,
          "#1A1A1A", bold=True)
    out.paste(effect, (pad, header))
    out.paste(right, (pad * 2 + ew, header))
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    pkg = drawlib.load_library(ROOT)
    for cid in pkg["library"]["components"]:
        im = frame(pkg, cid, 2.0)
        im.save(os.path.join(OUT, cid + ".png"))
        print(cid, im.size)
    sheet = showcase(pkg)
    sheet.save(os.path.join(OUT, "showcase.png"))
    print("showcase", sheet.size)
    effect = os.path.expanduser(
        "~/workspace/imagine_media/"
        "media-generation-ui-0-7b83b1a6-1292-4ef3-a41f-9e178656d8b3.webp")
    if os.path.isfile(effect):
        cmp_im = compare(sheet, effect)
        cmp_im.save(os.path.join(OUT, "compare.png"))
        print("compare", cmp_im.size)


if __name__ == "__main__":
    main()
