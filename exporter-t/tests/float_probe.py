#!/usr/bin/env python3
"""浮点边界探针 Python 对照：生成期望行，与 .t 探针输出逐行比。
用法: float_probe.py <.t探针输出文件>"""
import hashlib, math, sys

def fnum(x):
    s = f"{x:.4f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if float(x) == int(x):
        s += ".0"
    return s

vals = [("a",0.03125),("b",-0.0),("c",0.00004),("d",160.0),("e",2.675),
        ("f",0.12345),("g",0.12355),("h",0.125),("i",-0.0001),
        ("j",5.333333333333333),("k",2.3333333333333335),("l",0.1),
        ("m",1e16),("n",0.00001),("o",123456789.12345679),
        ("p",55.73333333333333),("q",220.93333333333334),
        ("r",999999999999999.0),("s",0.000099999),("t",-2.5)]
exp = []
for tag, v in vals:
    exp.append(f"{tag}-fnum {fnum(v)}")
    exp.append(f"{tag}-repr {v!r}")
    exp.append(f"{tag}-round2 {round(v,2)!r}")
    exp.append(f"{tag}-round3 {round(v,3)!r}")
for i, deg in enumerate([0.0,30.0,45.0,90.0,135.0,200.0,359.0,720.0]):
    rad = deg * math.pi / 180.0
    exp.append(f"sin{i} {math.sin(rad)!r}")
    exp.append(f"cos{i} {math.cos(rad)!r}")
    exp.append(f"sinf{i} {fnum(round(math.sin(rad),6))}")
    exp.append(f"cosf{i} {fnum(round(math.cos(rad),6))}")
exp.append(f"sqrt2 {math.sqrt(2.0)!r}")
exp.append(f"sqrt3 {math.sqrt(3.0)!r}")
exp.append(f"hypot {math.hypot(3.0,4.0)!r}")
exp.append(f"sha-abc {hashlib.sha256(b'abc').hexdigest()}")
exp.append(f"sha-empty {hashlib.sha256(b'').hexdigest()}")

got = [l.rstrip("\n") for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
bad = 0
for e, g in zip(exp, got):
    if e != g:
        bad += 1
        print(f"DIFF expect {e} | got {g}")
print(f"float-probe {len(exp)-bad}/{len(exp)} exact, {bad} diff, got {len(got)} lines")
sys.exit(0 if len(got) == len(exp) else 2)
