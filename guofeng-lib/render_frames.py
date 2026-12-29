#!/usr/bin/env python3
"""国风库对照渲染帧：参考求值命令 -> PIL 光栅 -> 展示板 +
与效果图并排对照图。命令口径同 tools/render_ref_frames.py，
扩渐变/阴影/左对齐/字距；字体 Noto Serif CJK（宋体近效果图）。"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "..", "tools"))
import drawlib  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
SERIF_R = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"
MOCKUP = os.path.expanduser(
    "~/workspace/imagine_media/"
    "media-generation-ui-ui-ui-mockup-0-316e6926-59f9-4382-a86e-44382105cf94.webp")
SS = 3  # 超采样


def rgba(hexcolor):
    h = hexcolor.lstrip("#")
    if len(h) == 6:
        h += "FF"
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))


def gradient_image(size, angle, stops):
    """angle 0=左->右 90=上->下（schema 口径）。"""
    w, h = size
    small = Image.new("RGBA", (64, 64))
    px = small.load()
    rad = math.radians(angle)
    dx, dy = math.cos(rad), math.sin(rad)
    parsed = [(s["at"], rgba(s["color"])) for s in stops]
    for j in range(64):
        for i in range(64):
            t = (i / 63 - 0.5) * dx + (j / 63 - 0.5) * dy + 0.5
            t = min(1, max(0, t))
            for (a0, c0), (a1, c1) in zip(parsed, parsed[1:]):
                if a0 <= t <= a1:
                    f = 0 if a1 == a0 else (t - a0) / (a1 - a0)
                    px[i, j] = tuple(round(c0[k] + (c1[k] - c0[k]) * f)
                                     for k in range(4))
                    break
            else:
                px[i, j] = parsed[-1][1]
    return small.resize((max(1, w), max(1, h)), Image.BILINEAR)


def render(cmds, size, bg_hex, scale=1.5):
    w, h = round(size[0] * scale), round(size[1] * scale)
    s = scale * SS
    img = Image.new("RGBA", (w * SS, h * SS), rgba(bg_hex))
    for c in cmds:
        op = c["op"]
        if op in ("rootInsets", "clipRect", "clipEnd"):
            continue
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        if op == "shadowPath":
            pts = [((x + c["dx"]) * s, (y + c["dy"]) * s)
                   for x, y in c["points"]]
            if len(set(pts)) > 2:
                d.polygon(pts, fill=rgba(c["color"]))
                layer = layer.filter(
                    ImageFilter.GaussianBlur(max(1, c["blur"] * s / 2)))
        elif op in ("fillPath", "fillGradient"):
            pts = [(x * s, y * s) for x, y in c["points"]]
            if len(set(pts)) <= 2:
                continue
            if op == "fillPath":
                d.polygon(pts, fill=rgba(c["fill"]))
            else:
                mask = Image.new("L", img.size, 0)
                ImageDraw.Draw(mask).polygon(pts, fill=255)
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                bbox = (int(min(xs)), int(min(ys)),
                        int(max(xs)) + 1, int(max(ys)) + 1)
                grad = gradient_image((bbox[2] - bbox[0], bbox[3] - bbox[1]),
                                      c.get("angle", 90), c["stops"])
                layer.paste(grad, (bbox[0], bbox[1]))
                alpha = rgba(c["stops"][0]["color"])[3]
                if alpha < 255:
                    mask = mask.point(lambda v: v * alpha // 255)
                layer.putalpha(mask)
        elif op in ("strokePath", "strokeGradient"):
            pts = [(x * s, y * s) for x, y in c["points"]]
            if len(set(pts)) <= 2:
                continue
            color = rgba(c["stroke"]) if op == "strokePath" else rgba(
                c["stops"][0]["color"])
            d.line(pts + [pts[0]], fill=color,
                   width=max(1, round(c["width"] * s)), joint="curve")
        elif op == "drawText" and c["text"]:
            bold = c["fontSize"] >= 15
            font = ImageFont.truetype(SERIF if bold else SERIF_R,
                                      round(c["fontSize"] * s))
            x, y, rw, rh = [v * s for v in c["rect"]]
            spacing = c.get("letterSpacing", 0) * s
            widths = [d.textbbox((0, 0), ch, font=font)[2]
                      for ch in c["text"]]
            tw = sum(widths) + spacing * max(0, len(c["text"]) - 1)
            bbox = d.textbbox((0, 0), c["text"], font=font)
            th = bbox[3] - bbox[1]
            if c.get("align") == "center":
                tx = x + (rw - tw) / 2
            elif c.get("align") == "right":
                tx = x + rw - tw
            else:
                tx = x
            ty = y + (rh - th) / 2 - bbox[1]
            for ch, chw in zip(c["text"], widths):
                d.text((tx, ty), ch, font=font, fill=rgba(c["color"]))
                tx += chw + spacing
        elif op in ("selectionRect", "caretRect", "compositionUnderline"):
            x, y, rw, rh = [v * s for v in c["rect"]]
            d.rectangle([x, y, x + rw, y + rh], fill=rgba(c["color"]))
        else:
            continue
        img.alpha_composite(layer)
    return img.convert("RGB").resize((w, h), Image.LANCZOS)


# 展示状态：贴效果图（开关开、单选选中、徽标选中、对话框展开）
SHOW = {
    "guofeng-switch": {"state": "selected"},
    "guofeng-radio": {"state": "selected"},
    "guofeng-badge": {"state": "selected"},
    "guofeng-list-row": {"state": "selected"},
    # 下拉展示展开态：浮层打开才发选项命令
    "guofeng-dropdown": {"state": "expanded",
                         "behavior_state": {"overlay": {"open": True}},
                         "properties": {"expandProgress": 1}},
}


def main():
    pkg = drawlib.load_library(ROOT)
    lib, comps = pkg["library"], pkg["components"]
    out_dir = os.path.join(ROOT, "frames")
    os.makedirs(out_dir, exist_ok=True)
    frames = {}
    for cid in lib["components"]:
        comp = comps[cid]
        kw = dict(SHOW.get(cid, {}))
        cmds = drawlib.evaluate_package(pkg, cid, **kw)
        img = render(cmds, comp["designSize"],
                     lib["tokens"]["light"]["surface"], scale=1.5)
        img.save(os.path.join(out_dir, cid + ".png"))
        frames[cid] = img
    # 暗色三件
    dark = {}
    for cid in ("guofeng-button", "guofeng-switch", "guofeng-scroll-card"):
        cmds = drawlib.evaluate_package(pkg, cid, theme="dark",
                                        **SHOW.get(cid, {}))
        dark[cid] = render(cmds, comps[cid]["designSize"],
                           lib["tokens"]["dark"]["surface"], scale=1.1)

    # 展示板：宣纸底 + 标题 + 两列卡片格 + 暗色行
    W, pad, gap, label_h, head_h = 1180, 36, 24, 34, 150
    col_w = (W - pad * 2 - gap) // 2
    rows = []
    ids = lib["components"]
    for i in range(0, len(ids), 2):
        pair = ids[i:i + 2]
        heights = []
        for cid in pair:
            img = frames[cid]
            heights.append(round(img.height * (col_w - 24) / img.width))
        rows.append((pair, max(heights) + label_h + 24))
    dark_h = max(i.height for i in dark.values()) + label_h + 24
    H = head_h + sum(h + gap for _, h in rows) + dark_h + pad
    sheet = Image.new("RGB", (W, H), rgba(lib["tokens"]["light"]["surface"])[:3])
    d = ImageDraw.Draw(sheet)
    title_font = ImageFont.truetype(SERIF, 64)
    sub_font = ImageFont.truetype(SERIF_R, 26)
    label_font = ImageFont.truetype(SERIF, 24)
    d.text((pad, 28), "国风 UI 组件库", font=title_font, fill=(43, 43, 43))
    d.text((pad + 430, 62), "GUOFENG UI KIT · 真 UI 库渲染帧",
           font=sub_font, fill=(122, 111, 95))
    d.text((pad, 108), "宣纸为底 · 墨色为文 · 朱砂为标 · 黛青为辅 · 描金为饰",
           font=sub_font, fill=(122, 111, 95))
    # 印章
    d.rounded_rectangle([W - pad - 64, 24, W - pad, 104], 8,
                        fill=rgba(lib["tokens"]["light"]["primary"])[:3])
    seal_font = ImageFont.truetype(SERIF, 34)
    d.text((W - pad - 49, 28), "国", font=seal_font, fill=(255, 248, 236))
    d.text((W - pad - 49, 64), "风", font=seal_font, fill=(255, 248, 236))

    y = head_h
    for idx, (pair, row_h) in enumerate(rows):
        for col, cid in enumerate(pair):
            x = pad + col * (col_w + gap)
            d.rounded_rectangle([x, y, x + col_w, y + row_h], 14,
                                fill=(255, 250, 240),
                                outline=(226, 213, 188), width=2)
            num = ids.index(cid) + 1
            d.text((x + 16, y + 8), f"{num:02d} {comps[cid]['name']}",
                   font=label_font, fill=(43, 43, 43))
            d.text((x + col_w - 16 - d.textlength(cid, font=sub_font),
                    y + 10), cid, font=sub_font, fill=(167, 155, 134))
            img = frames[cid]
            nw = min(col_w - 24, img.width)
            img = img.resize((nw, round(img.height * nw / img.width)),
                             Image.LANCZOS)
            sheet.paste(img, (x + (col_w - nw) // 2, y + label_h + 12))
        y += row_h + gap
    # 暗色行
    d.rounded_rectangle([pad, y, W - pad, y + dark_h], 14,
                        fill=rgba(lib["tokens"]["dark"]["surface"])[:3],
                        outline=(74, 85, 76), width=2)
    d.text((pad + 16, y + 8), "暗色 · 黛青墨底", font=label_font,
           fill=(241, 232, 213))
    x = pad + 16
    slot = (W - pad * 2 - 32 - 36) // 3
    for cid, img in dark.items():
        if img.width > slot:
            img = img.resize((slot, round(img.height * slot / img.width)),
                             Image.LANCZOS)
        sheet.paste(img, (x, y + label_h + 12))
        x += slot + 18
    sheet_path = os.path.join(out_dir, "guofeng-sheet.png")
    sheet.save(sheet_path)
    print(sheet_path, sheet.size)

    # 与效果图并排：左效果图右渲染帧，等高
    mock = Image.open(MOCKUP).convert("RGB")
    target_h = 1600
    mock_r = mock.resize((round(mock.width * target_h / mock.height),
                          target_h), Image.LANCZOS)
    sheet_r = sheet.resize((round(sheet.width * target_h / sheet.height),
                            target_h), Image.LANCZOS)
    compare = Image.new("RGB", (mock_r.width + sheet_r.width + 36,
                                target_h + 64), (247, 242, 231))
    compare.paste(mock_r, (12, 52))
    compare.paste(sheet_r, (mock_r.width + 24, 52))
    cd = ImageDraw.Draw(compare)
    cd.text((12, 10), "效果图（目标）", font=label_font, fill=(43, 43, 43))
    cd.text((mock_r.width + 24, 10), "真 UI 库渲染帧（参考求值命令光栅）",
            font=label_font, fill=(43, 43, 43))
    compare_path = os.path.join(out_dir, "compare-mockup-vs-render.png")
    compare.save(compare_path)
    print(compare_path, compare.size)


if __name__ == "__main__":
    main()
