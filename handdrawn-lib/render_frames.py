#!/usr/bin/env python3
"""手绘库对照帧：参考求值命令 -> PIL 光栅，拼效果图式版面 + 与效果图并排。

口径：drawlib.evaluate_package 命令序列（与 aster-t 内核/Web 运行时同口径），
3x 超采样 AA；素描纸底 + 噪点；文字 NotoSansCJK。真机帧由父级判定后对照。
"""
import json
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import drawlib  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

LIB = os.path.join(ROOT, "handdrawn-lib")
OUT = os.path.join(LIB, "frames")
EFFECT = os.path.expanduser(
    "~/workspace/imagine_media/"
    "media-generation-ui-0-c5504e60-0a22-4082-bb50-f97d6b6df9b8.webp")
SS = 3
FONT_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def rgba(h):
    h = h.lstrip("#")
    if len(h) == 6:
        h += "FF"
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT_R, max(8, round(size)))


def dashed_line(d, pts, fill, width, dash):
    on, off = dash["on"], dash["off"]
    # pts 为设计单位、已缩放；dash 同比缩放由调用方处理
    dist = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        seg = math.hypot(x1 - x0, y1 - y0)
        t = 0.0
        while t < seg:
            phase = (dist + t) % (on + off)
            step = min(seg - t, (on - phase) if phase < on
                       else (on + off - phase))
            if phase < on and step > 0.5:
                d.line([(x0 + (x1 - x0) * t / seg, y0 + (y1 - y0) * t / seg),
                        (x0 + (x1 - x0) * (t + step) / seg,
                         y0 + (y1 - y0) * (t + step) / seg)],
                       fill=fill, width=width)
            t += max(step, 0.5)
        dist += seg


def smooth_pts(pts):
    """中点二次贝塞尔平滑（同内核口径，锐角保留顶点）。"""
    if len(pts) < 12:
        return pts
    out = []
    n = len(pts)
    for i in range(n):
        px, py = pts[i]
        qx, qy = pts[(i + 1) % n]
        rx, ry = pts[i - 1]
        sx, sy = (rx + px) / 2, (ry + py) / 2
        ex, ey = (px + qx) / 2, (py + qy) / 2
        ix, iy, ox, oy = px - rx, py - ry, qx - px, qy - py
        il, ol = ix * ix + iy * iy, ox * ox + oy * oy
        cos = (ix * ox + iy * oy) / math.sqrt(il * ol) \
            if il > 1e-4 and ol > 1e-4 else 1.0
        if cos < 0.57:
            out += [(px, py), (ex, ey)]
        else:
            k = 2 if cos > 0.99 else 3 if cos > 0.94 else 4
            for j in range(1, k + 1):
                t = j / k; u = 1 - t
                out.append((u * u * sx + 2 * u * t * px + t * t * ex,
                            u * u * sy + 2 * u * t * py + t * t * ey))
    return out


def render(cmds, size, scale=2.0, bg="#FBF6E9FF"):
    """cmds 设计单位 -> RGB 图（size*scale px）。"""
    s = scale * SS
    w, h = round(size[0] * scale), round(size[1] * scale)
    img = Image.new("RGBA", (w * SS, h * SS), rgba(bg))
    clip = None
    for c in cmds:
        op = c["op"]
        if op in ("rootInsets", "rootResize", "rootPan"):
            continue
        if op == "clipRect":
            x, y, cw, ch = [v * s for v in c["rect"]]
            clip = (x, y, x + cw, y + ch)
            continue
        if op == "clipEnd":
            clip = None
            continue
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if op == "shadowPath":
            pts = smooth_pts([(x * s + c["dx"] * s, y * s + c["dy"] * s)
                   for x, y in c["points"]])
            if len(set(pts)) > 2:
                d.polygon(pts, fill=rgba(c["color"]))
            if c.get("blur"):
                layer = layer.filter(
                    ImageFilter.GaussianBlur(c["blur"] * s / 2))
        elif op in ("fillPath", "fillGradient", "backdropBlur"):
            pts = smooth_pts([(x * s, y * s) for x, y in c["points"]])
            if len(set(pts)) > 2:
                col = c.get("fill") or c.get("tint") or \
                    c["stops"][0]["color"]
                d.polygon(pts, fill=rgba(col))
        elif op in ("strokePath", "strokeGradient"):
            pts = smooth_pts([(x * s, y * s) for x, y in c["points"]])
            col = rgba(c.get("stroke") or c["stops"][0]["color"])
            width = max(1, round(c["width"] * s))
            if len(set(pts)) > 2:
                if c.get("dash"):
                    dashed_line(d, pts, col, width,
                                {"on": c["dash"]["on"] * s,
                                 "off": c["dash"]["off"] * s})
                else:
                    d.line(pts + [pts[0]], fill=col, width=width,
                           joint="curve")
        elif op == "drawText" and c["text"]:
            f = font(c["fontSize"] * s, bold=c["fontSize"] >= 15)
            x, y, rw, rh = [v * s for v in c["rect"]]
            bbox = d.textbbox((0, 0), c["text"], font=f)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            align = c.get("align", "center")
            tx = x + (rw - tw) / 2 if align == "center" else \
                x + rw - tw if align == "right" else x
            ty = y + (rh - th) / 2 - bbox[1]
            d.text((tx, ty), c["text"], font=f, fill=rgba(c["color"]))
        elif op in ("selectionRect", "caretRect", "compositionUnderline"):
            x, y, rw, rh = [v * s for v in c["rect"]]
            d.rectangle([x, y, x + rw, y + rh], fill=rgba(c["color"]))
        elif op == "brushStamp":
            for p in c["paths"]:
                pts = [(x * s, y * s) for x, y in p]
                if len(set(pts)) > 2:
                    d.polygon(pts, fill=rgba(c["color"]))
        if clip:
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rectangle(clip, fill=255)
            layer.putalpha(Image.composite(
                layer.getchannel("A"), Image.new("L", img.size, 0), mask))
        img.alpha_composite(layer)
    return img.convert("RGB").resize((w, h), Image.LANCZOS)


def paper(w, h, seed=7):
    img = Image.new("RGB", (w, h), (251, 246, 233))
    d = ImageDraw.Draw(img)
    g = random.Random(seed)
    for _ in range(w * h // 900):
        x, y = g.randrange(w), g.randrange(h)
        v = g.randint(225, 245)
        d.point((x, y), fill=(v, v - 8, v - 30))
    return img


CELLS = [
    ("01 标题栏 Title Bar", "title-bar", {}),
    ("02 搜索框 Search", "search-box", {"state": "focused"}),
    ("03 按钮 Buttons", "hand-button", {"variants": {"tone": "primary"}}),
    ("04 卡片 Card", "hand-card", {}),
    ("05 开关 Switch", "hand-switch",
     {"state": "selected", "properties": {"selected": True,
                                          "onAmount": 1, "text": "开启"}}),
    ("06 滑杆 Slider", "hand-slider", {}),
    ("07 进度条 Progress", "hand-progress", {}),
    ("08 单选/复选 Radio & Checkbox", "choice-group", {}),
    ("09 对话框 Dialog", "hand-dialog",
     {"behavior_state": {"overlay": {"open": True},
                         "select": {"selected": True, "value": True}},
      "properties": {"expanded": True, "expandProgress": 1}}),
    ("10 列表 List", "hand-list", {}),
    ("11 底部导航 Bottom Nav", "bottom-nav", {}),
    ("12 徽标 Badge", "hand-badge", {}),
    ("13 下拉列表框 Dropdown", "dropdown",
     {"state": "expanded",
      "behavior_state": {"overlay": {"open": True},
                         "select": {"selected": "薄荷汽水",
                                    "value": "薄荷汽水"}},
      "properties": {"expanded": True, "expandProgress": 1}}),
]


def main():
    pkg = drawlib.load_library(LIB)
    os.makedirs(OUT, exist_ok=True)
    scale = 1.55
    col_w, pad, label_h = 560, 18, 34
    # 每格高度按组件设计高*scale（按钮格叠 4 变体、进度叠 3 色、徽标叠 3 色）
    extras = {"hand-button": [("warm", "次要按钮"), ("mint", "成功按钮"),
                              ("sky", "信息按钮"), ("dashed", "虚线按钮")],
              "hand-progress": [("warm", 45), ("mint", 90)],
              "hand-badge": [("warm", "HOT"), ("mint", "已上新"),
                             ("sky", "推荐")]}
    rendered = {}
    for label, cid, kw in CELLS:
        comp = pkg["components"][cid]
        cmds = drawlib.evaluate_package(pkg, cid, **kw)
        img = render(cmds, comp["designSize"], scale=scale)
        imgs = [img]
        if cid == "hand-button":
            for tone, txt in extras[cid]:
                c2 = drawlib.evaluate_package(
                    pkg, cid, variants={"tone": tone},
                    properties={"text": txt})
                imgs.append(render(c2, comp["designSize"], scale=scale))
        elif cid == "hand-progress":
            for tone, val in extras[cid]:
                c2 = drawlib.evaluate_package(
                    pkg, cid, variants={"tone": tone},
                    properties={"value": val, "valueText": f"{val}%",
                                "text": "上传文件" if val == 45 else "已完成！"})
                imgs.append(render(c2, comp["designSize"], scale=scale))
        elif cid == "hand-badge":
            for tone, txt in extras[cid]:
                c2 = drawlib.evaluate_package(
                    pkg, cid, variants={"tone": tone},
                    properties={"text": txt, "count": "99+"})
                imgs.append(render(c2, comp["designSize"], scale=scale))
        rendered[cid] = imgs
        imgs[0].save(os.path.join(OUT, cid + ".png"))
    # 版面：3 列，行高取格内最大
    rows = [CELLS[i:i + 3] for i in range(0, len(CELLS), 3)]
    def cell_h(cid):
        imgs = rendered[cid]
        if cid in ("hand-button",):
            return (imgs[0].height + 8) * 3
        return sum(i.height + 6 for i in imgs)
    row_h = [max(cell_h(cid) for _, cid, _ in row) + label_h + pad
             for row in rows]
    title_h = 120
    W = col_w * 3 + pad * 4
    H = title_h + sum(row_h) + pad
    sheet = paper(W, H)
    d = ImageDraw.Draw(sheet)
    d.text((pad + 6, 22), "手绘风 UI 组件库", font=font(52, bold=True),
           fill=(61, 58, 51))
    d.text((pad + 420, 44), "Hand-drawn UI Kit · 真组件渲染帧",
           font=font(26), fill=(90, 90, 90))
    d.line([(pad + 6, 92), (pad + 400, 88)], fill=(255, 214, 107), width=7)
    d.line([(pad + 420, 92), (pad + 640, 90)], fill=(255, 122, 107), width=5)
    y = title_h
    for ri, row in enumerate(rows):
        for ci, (label, cid, _) in enumerate(row):
            x = pad + ci * (col_w + pad)
            ch = row_h[ri] - pad
            # 虚线分区框（手绘感）
            for t in range(0, col_w, 14):
                d.line([(x + t, y), (min(x + t + 8, x + col_w), y)],
                       fill=(170, 162, 145), width=2)
                d.line([(x + t, y + ch), (min(x + t + 8, x + col_w), y + ch)],
                       fill=(170, 162, 145), width=2)
            for t in range(0, ch, 14):
                d.line([(x, y + t), (x, min(y + t + 8, y + ch))],
                       fill=(170, 162, 145), width=2)
                d.line([(x + col_w, y + t),
                        (x + col_w, min(y + t + 8, y + ch))],
                       fill=(170, 162, 145), width=2)
            d.text((x + 14, y + 8), label, font=font(24, bold=True),
                   fill=(61, 58, 51))
            imgs = rendered[cid]
            iy = y + label_h + 4
            if cid == "hand-button":
                for i, im in enumerate(imgs):
                    sheet.paste(im, (x + 14 + (i % 2) * (im.width + 12),
                                     iy + (i // 2) * (im.height + 8)))
            else:
                for im in imgs:
                    sheet.paste(im, (x + (col_w - im.width) // 2, iy))
                    iy += im.height + 6
        y += row_h[ri]
    sheet_path = os.path.join(OUT, "handdrawn-sheet.png")
    sheet.save(sheet_path)
    print("sheet", sheet.size, sheet_path)
    # 与效果图并排
    if os.path.exists(EFFECT):
        eff = Image.open(EFFECT).convert("RGB")
        eh = 1500
        eff = eff.resize((round(eff.width * eh / eff.height), eh),
                         Image.LANCZOS)
        sh = sheet.resize((round(sheet.width * eh / sheet.height), eh),
                          Image.LANCZOS)
        both = paper(eff.width + sh.width + 48, eh + 70)
        bd = ImageDraw.Draw(both)
        bd.text((16, 14), "效果图（参考）", font=font(30, bold=True),
                fill=(61, 58, 51))
        bd.text((eff.width + 32, 14), "真 UI 库渲染帧（中立模型求值）",
                font=font(30, bold=True), fill=(61, 58, 51))
        both.paste(eff, (16, 58))
        both.paste(sh, (eff.width + 32, 58))
        both_path = os.path.join(OUT, "effect-vs-render.png")
        both.save(both_path)
        print("side-by-side", both.size, both_path)
    manifest = {"scale": scale, "cells": [c[1] for c in CELLS],
                "sheet": "handdrawn-sheet.png",
                "sideBySide": "effect-vs-render.png"}
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
