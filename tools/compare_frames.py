#!/usr/bin/env python3
"""设备截图 vs 参考帧像素对照（P0 真机判定，主机侧）。

用法：
  compare_frames.py 设备.png 参考.png [设备2.png 参考2.png ...]
      [--crop x,y,w,h]   设备图裁剪框（组件在截图中的像素框，含背景边距，
                          框的宽高比应与参考帧一致；多对时共用同一框）
      [--auto-crop]      无裁剪框时自动找非背景包围盒（设备/参考各自找，
                          另报包围盒尺寸比，形状缩放错档靠它抓）
      [--json]           输出 JSON（默认文本逐档一行+结论）
退出码：全部 PASS=0，任一 FAIL=1，用法/读图错=2。

口径（容 AA、抓形状/颜色/文字缺失）：
- 背景色取图像边框像素中位数；掩膜 = 与背景色欧氏距离 > 32 的像素
  （AA 边缘半透明像素大半落阈下，两侧同口径，面积比不敏感）。
- 设备裁剪图缩放到参考帧尺寸后比：掩膜面积比、掩膜 IoU、质心差
  （参考帧 px 及占宽比）、主色差（掩膜像素逐通道中位数，文字小面积不影响）、
  文字分（形状内部孔洞占形状比：白字与亮背景色近、不进掩膜，在形状内成孔；
  边框洪泛填充求孔洞，形状掩膜=掩膜+孔洞。文字缺失时孔洞骤降近 0，
  描边/边缘 AA 不冒充）。裁剪框须含背景边距、形状不贴框边。
- auto-crop 时两侧先各自裁到包围盒再缩放比形状，另加包围盒宽/高比进判定，
  避免把 50% 档缩放成 75% 档蒙混过关。
- 判定阈值：面积比 0.85~1.18、IoU>=0.80、质心差<=4% 帧宽、主色差<=40、
  文字分比 0.45~2.0（容字体差异，参考文字分<0.004 的档如 0% 跳过文字项）、
  auto 包围盒宽/高比 0.88~1.14。参考掩膜近空（0% 档）时只判设备掩膜
  占帧比<0.5% 且主色项跳过。
"""
import json
import statistics
import sys

from PIL import Image

MASK_DIST = 32


def bg_color(img):
    w, h = img.size
    px = img.load()
    border = ([px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)]
              + [px[0, y] for y in range(h)] + [px[w - 1, y] for y in range(h)])
    return tuple(statistics.median(c[i] for c in border) for i in range(3))


def mask_and_stats(img, bg):
    """返回 (形状掩膜 bytearray 行优先, 面积, 质心, 主色, 文字分)。

    形状掩膜 = 非背景掩膜 + 内部孔洞（文字与背景色近、在形状内成孔）；
    文字分 = 孔洞 / 形状面积。
    """
    w, h = img.size
    data = list(img.getdata())
    mask = bytearray(w * h)
    rs, gs, bs = [], [], []
    for i, (r, g, b) in enumerate(data):
        if (r - bg[0]) ** 2 + (g - bg[1]) ** 2 + (b - bg[2]) ** 2 > MASK_DIST ** 2:
            mask[i] = 1
            rs.append(r); gs.append(g); bs.append(b)
    if not rs:
        return mask, 0, None, None, 0.0
    main = (statistics.median(rs), statistics.median(gs), statistics.median(bs))
    # 边框洪泛：可达的非掩膜=真背景，不可达的非掩膜=内部孔洞（文字）
    seen = bytearray(w * h)
    stack = [x for x in range(w)] + [(h - 1) * w + x for x in range(w)] \
        + [y * w for y in range(h)] + [y * w + w - 1 for y in range(h)]
    while stack:
        i = stack.pop()
        if seen[i] or mask[i]:
            continue
        seen[i] = 1
        x = i % w
        if x > 0:
            stack.append(i - 1)
        if x < w - 1:
            stack.append(i + 1)
        if i >= w:
            stack.append(i - w)
        if i < w * (h - 1):
            stack.append(i + w)
    sx = sy = n = holes = 0
    for i in range(w * h):
        if mask[i] or not seen[i]:
            if not mask[i]:
                holes += 1
                mask[i] = 1
            n += 1
            sx += i % w
            sy += i // w
    return mask, n, (sx / n, sy / n), main, holes / n


def bbox_of(img, bg):
    mask, n, _, _, _ = mask_and_stats(img, bg)
    if n == 0:
        return None
    w, h = img.size
    xs = [i % w for i, m in enumerate(mask) if m]
    ys = [i // w for i, m in enumerate(mask) if m]
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1)


def compare(dev, ref, crop=None, auto=False):
    ref_bg = bg_color(ref)
    dev_bg = bg_color(dev)
    bbox_ratio = None
    if crop:
        x, y, w, h = crop
        dev = dev.crop((x, y, x + w, y + h))
        dev_bg = bg_color(dev)
    elif auto:
        db, rb = bbox_of(dev, dev_bg), bbox_of(ref, ref_bg)
        if db and rb:
            bbox_ratio = [(db[2] - db[0]) / (rb[2] - rb[0]),
                          (db[3] - db[1]) / (rb[3] - rb[1])]
            dev, ref = dev.crop(db), ref.crop(rb)
            dev_bg, ref_bg = bg_color(dev), bg_color(ref)
        elif rb and not db:
            bbox_ratio = [0.0, 0.0]  # 设备无形状、参考有：面积比亦会 FAIL
    if dev.size != ref.size:
        dev = dev.resize(ref.size, Image.LANCZOS)
    dm, dn, dc, dmain, dtext = mask_and_stats(dev, dev_bg)
    rm, rn, rc, rmain, rtext = mask_and_stats(ref, ref_bg)
    w, h = ref.size
    out = {"refSize": [w, h], "devBg": [round(v) for v in dev_bg],
           "refBg": [round(v) for v in ref_bg],
           "devMaskPx": dn, "refMaskPx": rn}
    fails = []
    if rn < 0.001 * w * h:  # 参考近空（0% 档）
        out["devMaskFrac"] = round(dn / (w * h), 5)
        if dn >= 0.005 * w * h:
            fails.append("参考为空但设备有形状")
        out.update(areaRatio=None, iou=None, centroidDiffPx=None,
                   mainColorDiff=None, textScoreDev=round(dtext, 4),
                   textScoreRef=round(rtext, 4))
    else:
        inter = sum(1 for a, b in zip(dm, rm) if a and b)
        union = dn + rn - inter
        area_ratio = dn / rn
        iou = inter / union if union else 0.0
        cdiff = ((dc[0] - rc[0]) ** 2 + (dc[1] - rc[1]) ** 2) ** 0.5 if dc else None
        mdiff = (sum((a - b) ** 2 for a, b in zip(dmain, rmain)) ** 0.5
                 if dmain else None)
        out.update(areaRatio=round(area_ratio, 4), iou=round(iou, 4),
                   centroidDiffPx=round(cdiff, 2) if cdiff is not None else None,
                   centroidDiffFracW=round(cdiff / w, 4) if cdiff is not None else None,
                   mainColorDev=[round(v) for v in dmain] if dmain else None,
                   mainColorRef=[round(v) for v in rmain],
                   mainColorDiff=round(mdiff, 1) if mdiff is not None else None,
                   textScoreDev=round(dtext, 4), textScoreRef=round(rtext, 4))
        if not 0.85 <= area_ratio <= 1.18:
            fails.append(f"面积比 {area_ratio:.3f} 超 0.85~1.18")
        if iou < 0.80:
            fails.append(f"IoU {iou:.3f} < 0.80")
        if cdiff is None or cdiff > 0.04 * w:
            fails.append(f"质心差 {cdiff} 超 4% 帧宽")
        if mdiff is None or mdiff > 40:
            fails.append(f"主色差 {mdiff} > 40")
        if rtext >= 0.004 and not 0.45 <= dtext / rtext <= 2.0:
            fails.append(f"文字分 设备 {dtext:.3f} vs 参考 {rtext:.3f}（疑文字缺失/多出）")
    if bbox_ratio is not None:
        out["bboxRatioWH"] = [round(v, 4) for v in bbox_ratio]
        if not all(0.88 <= v <= 1.14 for v in bbox_ratio):
            fails.append(f"包围盒宽/高比 {bbox_ratio} 超 0.88~1.14（形状尺寸错档）")
    out["verdict"] = "PASS" if not fails else "FAIL"
    out["fails"] = fails
    return out


def main(argv):
    args, crop, auto, as_json = [], None, False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--crop":
            i += 1
            crop = tuple(int(v) for v in argv[i].split(","))
            if len(crop) != 4:
                print("--crop 须 x,y,w,h", file=sys.stderr); return 2
        elif a == "--auto-crop":
            auto = True
        elif a == "--json":
            as_json = True
        else:
            args.append(a)
        i += 1
    if len(args) < 2 or len(args) % 2:
        print(__doc__, file=sys.stderr); return 2
    results = []
    for j in range(0, len(args), 2):
        dev_path, ref_path = args[j], args[j + 1]
        try:
            dev = Image.open(dev_path).convert("RGB")
            ref = Image.open(ref_path).convert("RGB")
        except Exception as e:  # noqa: BLE001
            print(f"读图失败 {dev_path} / {ref_path}: {e}", file=sys.stderr)
            return 2
        r = compare(dev, ref, crop=crop, auto=auto)
        r = {"device": dev_path, "ref": ref_path, **r}
        results.append(r)
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            print(f"[{r['verdict']}] {r['device']} vs {r['ref']}: "
                  f"面积比={r['areaRatio']} IoU={r['iou']} "
                  f"质心差px={r['centroidDiffPx']} 主色差={r['mainColorDiff']} "
                  f"文字分={r['textScoreDev']}/{r['textScoreRef']}"
                  + (f" 包围盒比={r['bboxRatioWH']}" if 'bboxRatioWH' in r else "")
                  + (f"  FAIL原因: {'; '.join(r['fails'])}" if r['fails'] else ""))
    return 0 if all(r["verdict"] == "PASS" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
