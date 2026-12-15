# -*- coding: utf-8 -*-
"""固定坏列、连续编号的软件补测；在 verify.py 所用的 Python 环境运行。"""
import csv
import hashlib
import json
import sys
from collections import Counter

sys.dont_write_bytecode = True
import verify as v


GROUPS = (("连续千张", [101, 315], 1000), ("起始符冲突对照", [25], 10))
OFFSETS = range(-2, 3)
X, P, W, R = 25, 2, 384, 0


def ratio(a, b):
    return f"{100 * a / b:.2f}%" if b else "不适用"


def series(name, bad, size):
    cases = [dict(v.item(f"AB{n:08d}CD", bad, R), x=X, p=P, W=W)
             for n in range(12345000, 12345000 + size)]
    outs = v.call(cases)
    assert len(outs) == size
    stats, data = {}, []
    offsets = Counter()
    collisions = 0
    overlap = 0
    for inp, out in zip(cases, outs, strict=True):
        v.check(out, inp, name, stats, data)
        # 既比较逐张最有利的平移，也统计整批共用一个平移量的情形。
        original = v.row(v.bbase(inp["text"]), X, P, W)
        possible = [d for d in OFFSETS if all(original[q-d] == "0" for q in bad)]
        offsets.update(possible)
        assert bool(possible) == bool(data[-1][5])
        if out[1] is not None:
            collisions += any(out[1][q] == "1" for q in bad)
            overlap += bool(possible)
        data[-1].append(" ".join(map(str, possible)))
    s = stats[name]
    both = sum(row[11:13] == ["ok", "ok"] for row in data)
    assert s["n"] == size and s["B"] == offsets[0]
    assert both == s["out"] == size - s["refused"] and not collisions
    assert both == s["B_both"] + s["both_added"] - s["both_lost"]
    assert both == overlap + s["shift_miss"] == s["B"] + s["rescue"]
    assert s["shift"] == overlap + s["shift_only"]
    if bad == [25]:
        assert s["refused"] == size and all(row[6] == 0 for row in data)
    summary = {
        "组别": name, "首编号": cases[0]["text"], "末编号": cases[-1]["text"],
        "固定坏列（0基）": ",".join(map(str, bad)), "保护半径（点）": R, "总数": size,
        "原码零冲突": s["B"], "原码冲突": size-s["B"], "原码冲突率": ratio(size-s["B"], size),
        "原码ZXing正确": s["B0_ok"], "原码ZBar正确": s["B1_ok"],
        "原码双读正确": s["B_both"], "原码双读率（全批）": ratio(s["B_both"], size),
        "等宽改编": s["rescue"], "输出": both, "拒印": s["refused"],
        "输出冲突": collisions, "输出冲突率（仅输出）": ratio(collisions, both),
        "输出ZXing正确": s["Y0_ok"], "输出ZBar正确": s["Y1_ok"],
        "输出双读正确": both, "输出双读率（仅输出）": ratio(both, s["out"]),
        "输出双读覆盖率（全批）": ratio(both, size),
        "双读新增": s["both_added"], "原双读但拒印": s["both_lost"],
        "双读净增": both-s["B_both"],
        "逐张±2点内可平移零冲突（含0）": s["shift"],
        "仅原位等宽法零冲突": s["shift_miss"], "仅平移法零冲突": s["shift_only"],
        "两法均可零冲突": overlap, "两法均无解": size-overlap-s["shift_miss"]-s["shift_only"],
        **{f"整批平移{d:+d}点时零冲突": offsets[d] for d in OFFSETS},
    }
    return summary, data


def main():
    if not __debug__:
        raise RuntimeError("需要启用断言，请去掉 Python 的 -O 选项。")
    summaries, details = [], []
    for spec in GROUPS:
        totals, rows = series(*spec)
        summaries.append(totals)
        details.extend(rows)
        print(json.dumps(totals, ensure_ascii=False), flush=True)
    report = {
        "范围": "软件模拟；不连接打印机。每组坏列固定，不按编号变化。两组有重复编号，不合并计算成功率。",
        "条件": {"画布宽点数": W, "码体起始列0基": X, "每模块点数": P, "保护半径": R,
                 "码体宽点数": (11*12+35)*P, "条高点数": 80, "图像高点数": 128},
        "口径": {
            "原码": "固定采用 Code B。原码和输出均先将坏列置白，再用 ZXing-C++、ZBar 分别解码。",
            "双读": "两库均返回完整原编号。新增指原未双读而输出双读；减少指原双读但拒印。拒印未送解码，不算误读。",
            "冲突率": "存在至少一根坏列压到预定黑点的标签数除以对应标签数。原码以全组为分母，输出以实际输出为分母。",
            "平移": "原码向右为正；逐张比较允许每张选择不同偏移，整批比较使用同一偏移。仅检查是否零冲突，未将平移结果送解码。",
            "逐例": "ok=原编号；none=未得到单一结果；wrong=结果不符；-=拒印未解码。路径数仅覆盖本原型限定的码集转换。",
        },
        "版本": {"Python": sys.version.split()[0], **{k: v.im.version(k) for k in
                  ("Pillow", "python-barcode", "pyzbar", "zxing-cpp")}},
        "程序SHA256": {f: hashlib.sha256((v.home/f).read_bytes()).hexdigest()
                       for f in ("verify.py", "batch.js", "engine.js", "fixed_head.py")},
        "组别统计": summaries,
        "逐例列名": "组别 编号 坏列0基 保护半径 B零冲突 正负2点内可平移 合格路径数 结论 码字 原ZXing 原ZBar 新ZXing 新ZBar 原因 可行平移量".split(),
        "逐例": details,
    }
    with (v.dst/"固定打印头.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    (v.dst/"固定打印头.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
