#!/usr/bin/env python3
"""P0 真机判定参考帧渲染（主机侧）。

用 tools/drawlib.py 参考求值命令（fillPath/strokePath/drawText）经 PIL 渲染 PNG，
供构建 app 帧 / 设计器 scrub 帧并排对照（tools/compare_frames.py 消费）。

口径：
- 设计尺寸 160x72（拉长档 240x72），密度 2.625 放大：420x189（拉长 630x189）px。
  即 1 设计单位 = 2.625 px，与真机 420dpi 口径一致；4x 超采样后 LANCZOS 缩回做 AA。
- 背景 = 样本 app 实际背景：根容器 取背景色 返回 surface 令牌
  （sample-app/绳包/空白迷你库/源代码/组件.t），亮 #F5F7FA / 暗 #141A24。
- 文字默认属性「确定」，CJK 字体 NotoSansCJK（Bold 对应 fontWeight 600），
  字号 16 设计单位 x 密度，rect 内居中（align=center，垂直居中）。
- 颜色 #RRGGBBAA 按 alpha 合成到背景上。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drawlib  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "judge-frames", "ref")
DENSITY = 2.625
SS = 4  # 超采样倍数
FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def rgba(hexcolor):
    h = hexcolor.lstrip("#")
    if len(h) == 6:
        h += "FF"
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))


def render(cmds, size, bg_hex):
    """cmds 为设计单位坐标；size 设计尺寸。返回密度放大后的 RGB 图。"""
    scale = DENSITY * SS
    w, h = round(size[0] * DENSITY), round(size[1] * DENSITY)
    img = Image.new("RGBA", (w * SS, h * SS), rgba(bg_hex))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    font_path = next((p for p in FONTS if os.path.exists(p)), None)
    for c in cmds:
        if c["op"] == "fillPath":
            pts = [(x * scale, y * scale) for x, y in c["points"]]
            if len(set(pts)) > 2:
                d.polygon(pts, fill=rgba(c["fill"]))
        elif c["op"] == "strokePath":
            pts = [(x * scale, y * scale) for x, y in c["points"]]
            if len(set(pts)) > 2:
                d.line(pts + [pts[0]], fill=rgba(c["stroke"]),
                       width=max(1, round(c["width"] * scale)), joint="curve")
        elif c["op"] == "drawText" and c["text"]:
            if font_path is None:
                raise RuntimeError("no CJK font found")
            font = ImageFont.truetype(font_path, round(c["fontSize"] * scale))
            x, y, rw, rh = [v * scale for v in c["rect"]]
            bbox = d.textbbox((0, 0), c["text"], font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            tx = x + (rw - tw) / 2 if c.get("align") == "center" else x
            ty = y + (rh - th) / 2 - bbox[1]
            d.text((tx, ty), c["text"], font=font, fill=rgba(c["color"]))
        elif c["op"] == "drawImage":
            raise RuntimeError("drawImage 未实现（迷你库无图片层）")
    img.alpha_composite(overlay)
    return img.convert("RGB").resize((w, h), Image.LANCZOS)


def main():
    pkg = drawlib.load_library(os.path.join(ROOT, "minilib"))
    tokens = pkg["library"]["tokens"]
    os.makedirs(OUT, exist_ok=True)
    frames = []  # (文件名, evaluate kwargs, size, theme)
    for p in (0, 25, 50, 75, 100):
        frames.append((f"light-{p:03d}.png",
                       dict(progress=p / 100, theme="light"), (160, 72), "light"))
    frames.append(("dark-100.png", dict(progress=1, theme="dark"),
                   (160, 72), "dark"))
    frames.append(("pressed-100.png",
                   dict(progress=1, theme="light", state="pressed"),
                   (160, 72), "light"))
    frames.append(("wide240-100.png",
                   dict(progress=1, theme="light", size=(240, 72)),
                   (240, 72), "light"))
    manifest = {"density": DENSITY, "designSize": [160, 72],
                "background": {"light": tokens["light"]["surface"],
                               "dark": tokens["dark"]["surface"],
                               "source": "根容器 surface 令牌（组件.t 取背景色）"},
                "text": "确定（属性默认值）", "frames": []}
    imgs = {}
    for name, kw, size, theme in frames:
        cmds = drawlib.evaluate_package(pkg, "cloud-button", **kw)
        img = render(cmds, size, tokens[theme]["surface"])
        img.save(os.path.join(OUT, name))
        imgs[name] = img
        manifest["frames"].append({"file": name, "sizePx": list(img.size),
                                   "kwargs": {k: v for k, v in kw.items()}})
        print(name, img.size)

    # 五档并排对照图（亮色 0/25/50/75/100，带标签）
    names = [f"light-{p:03d}.png" for p in (0, 25, 50, 75, 100)]
    gap, label_h, pad = 16, 34, 16
    fw, fh = imgs[names[0]].size
    sheet = Image.new("RGB", (pad * 2 + fw * 5 + gap * 4, pad * 2 + fh + label_h),
                      (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    font_path = next((p for p in FONTS if os.path.exists(p)), None)
    font = ImageFont.truetype(font_path, 24) if font_path else None
    for i, name in enumerate(names):
        x = pad + i * (fw + gap)
        sheet.paste(imgs[name], (x, pad))
        d.rectangle([x, pad, x + fw - 1, pad + fh - 1], outline=(180, 180, 180))
        label = f"{(0, 25, 50, 75, 100)[i]}%"
        tw = d.textbbox((0, 0), label, font=font)[2]
        d.text((x + (fw - tw) / 2, pad + fh + 4), label, font=font,
               fill=(30, 30, 30))
    sheet.save(os.path.join(OUT, "contact-sheet.png"))
    print("contact-sheet.png", sheet.size)
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
