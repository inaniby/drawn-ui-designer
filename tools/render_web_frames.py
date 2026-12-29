#!/usr/bin/env python3
"""P4 对照帧：参考求值命令（aster-t 内核同口径）vs Web 适配器命令，
同一 PIL 光栅器并排渲染 12 组件，报像素差。浏览器真渲染另以
demo 页 + 假 Canvas mount 探针为据（见 P4-REPORT）。"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import drawlib  # noqa: E402

SCALE = 2


def rgba(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5, 7))


def lerp_color(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(4))


def gradient_fill(img, points, cmd):
    import math
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = max(1, int(x1 - x0)), max(1, int(y1 - y0))
    grad = Image.new("RGBA", (w, h))
    px = grad.load()
    stops = [(s["at"], rgba(s["color"])) for s in cmd["stops"]]

    def color_at(t):
        t = max(0.0, min(1.0, t))
        for (a0, c0), (a1, c1) in zip(stops, stops[1:]):
            if a0 <= t <= a1:
                return lerp_color(c0, c1, 0 if a1 == a0
                                  else (t - a0) / (a1 - a0))
        return stops[-1][1]

    for yy in range(h):
        for xx in range(w):
            if cmd.get("type") == "radial":
                cx, cy = cmd["center"]
                t = math.hypot(x0 + xx - cx, y0 + yy - cy) / \
                    max(cmd["radius"], 0.01)
            else:
                rad = math.radians(cmd.get("angle", 0))
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                half = max(x1 - x0, y1 - y0) / 2 or 1
                t = 0.5 + ((x0 + xx - cx) * math.cos(rad)
                           + (y0 + yy - cy) * math.sin(rad)) / (2 * half)
            px[xx, yy] = color_at(t)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon([(x, y) for x, y in points], fill=255)
    img.paste(grad, (int(x0), int(y0)),
              mask.crop((int(x0), int(y0), int(x0) + w, int(y0) + h)))


def render(commands, size):
    img = Image.new("RGBA", (int(size[0] * SCALE), int(size[1] * SCALE)),
                    (238, 241, 246, 255))
    # colorful backdrop so glass/backdrop is visible
    d = ImageDraw.Draw(img, "RGBA")
    for i, color in enumerate([(255, 120, 120, 255), (120, 200, 255, 255),
                               (140, 255, 170, 255), (255, 210, 120, 255)]):
        d.ellipse([i * img.width / 3 - 60, img.height * 0.55,
                   i * img.width / 3 + 160, img.height * 1.15], fill=color)
    clip = None
    for cmd in commands:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        op = cmd["op"]
        pts = [(x * SCALE, y * SCALE) for x, y in cmd.get("points", [])]
        if op == "clipRect":
            clip = [v * SCALE for v in cmd["rect"]]
            continue
        if op == "clipEnd":
            clip = None
            continue
        if op in ("rootInsets", "rootResize", "rootPan"):
            continue
        if op == "shadowPath":
            d.polygon([(x + cmd["dx"] * SCALE, y + cmd["dy"] * SCALE)
                       for x, y in pts], fill=rgba(cmd["color"]))
            layer = layer.filter(ImageFilter.GaussianBlur(
                max(0.1, cmd["blur"] * SCALE / 2)))
        elif op == "backdropBlur":
            blurred = img.filter(ImageFilter.GaussianBlur(
                max(0.1, cmd["blur"] * SCALE / 2)))
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).polygon(pts, fill=255)
            img.paste(blurred, (0, 0), mask)
            d.polygon(pts, fill=rgba(cmd["tint"]))
        elif op == "fillPath":
            d.polygon(pts, fill=rgba(cmd["fill"]))
        elif op == "fillGradient":
            scaled = dict(cmd)
            if cmd.get("type") == "radial":
                scaled["center"] = [v * SCALE for v in cmd["center"]]
                scaled["radius"] = cmd["radius"] * SCALE
            gradient_fill(layer, pts, scaled)
        elif op in ("strokePath", "strokeGradient"):
            color = rgba(cmd["stroke"]) if op == "strokePath" else \
                rgba(cmd["stops"][0]["color"])
            d.line(pts + [pts[0]], fill=color,
                   width=max(1, round(cmd["width"] * SCALE)),
                   joint="curve")
        elif op == "drawText":
            x, y, w, h = [v * SCALE for v in cmd["rect"]]
            try:
                font = ImageFont.truetype(
                    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                    max(8, int(cmd["fontSize"] * SCALE)))
            except OSError:
                font = ImageFont.load_default()
            text = cmd["text"]
            tw = d.textlength(text, font=font)
            tx = x + max(0, (w - tw) / 2) if cmd["align"] == "center" \
                else x + max(0, w - tw) if cmd["align"] == "right" else x
            d.text((tx, y), text, fill=rgba(cmd["color"]), font=font)
        elif op in ("selectionRect", "compositionUnderline", "caretRect"):
            x, y, w, h = [v * SCALE for v in cmd["rect"]]
            d.rectangle([x, y, x + w, y + h], fill=rgba(cmd["color"]))
        elif op == "brushStamp":
            for sub in cmd["paths"]:
                d.polygon([(x * SCALE, y * SCALE) for x, y in sub],
                          fill=rgba(cmd["color"]))
        elif op == "drawImage":
            x, y, w, h = [v * SCALE for v in cmd["rect"]]
            d.rectangle([x, y, x + w, y + h], outline=(120, 120, 120, 255))
        if clip:
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rectangle(
                [clip[0], clip[1], clip[0] + clip[2], clip[1] + clip[3]],
                fill=255)
            layer.putalpha(Image.composite(
                layer.getchannel("A"),
                Image.new("L", img.size, 0), mask))
        img.alpha_composite(layer)
    return img.convert("RGB")


def main():
    package = drawlib.load_library(os.path.join(ROOT, "minilib"))
    ids = package["library"]["components"]
    node = subprocess.run(
        ["node", "--input-type=module", "-e", """
import lib from %s;
const out={};
for (const id of lib.componentIds) out[id]=lib.evaluate(id);
console.log(JSON.stringify(out));
""" % json.dumps("file://" + os.path.join(
            ROOT, "web-adapter", "minilib-web", "src", "index.js"))],
        capture_output=True, text=True, timeout=60)
    if node.returncode != 0:
        raise SystemExit(node.stderr)
    web = json.loads(node.stdout)
    rows = []
    diffs = {}
    for cid in ids:
        comp = package["components"][cid]
        ref = render(drawlib.evaluate_package(package, cid),
                     comp["designSize"])
        got = render(web[cid], comp["designSize"])
        px_a, px_b = list(ref.getdata()), list(got.getdata())
        diff = sum(1 for a, b in zip(px_a, px_b)
                   if max(abs(a[i] - b[i]) for i in range(3)) > 8)
        diffs[cid] = {"pixels": len(px_a), "diffPixels": diff,
                      "diffRatio": round(diff / len(px_a), 6)}
        label = Image.new("RGB", (ref.width * 2 + 12, 22), (255, 255, 255))
        ImageDraw.Draw(label).text(
            (4, 4), f"{cid}  ref(aster-t口径) | web  diff={diff}",
            fill=(20, 20, 20))
        row = Image.new("RGB", (ref.width * 2 + 12, ref.height + 22),
                        (255, 255, 255))
        row.paste(label, (0, 0))
        row.paste(ref, (0, 22))
        row.paste(got, (ref.width + 12, 22))
        rows.append(row)
    width = max(r.width for r in rows)
    sheet = Image.new("RGB", (width, sum(r.height for r in rows)),
                      (255, 255, 255))
    y = 0
    for row in rows:
        sheet.paste(row, (0, y))
        y += row.height
    out = os.path.join(ROOT, "judge-frames", "p4-web")
    os.makedirs(out, exist_ok=True)
    sheet.save(os.path.join(out, "contact-web-vs-ref.png"))
    with open(os.path.join(out, "diff.json"), "w", encoding="utf-8") as f:
        json.dump(diffs, f, ensure_ascii=False, indent=2)
    print(json.dumps(diffs, ensure_ascii=False))


if __name__ == "__main__":
    main()
