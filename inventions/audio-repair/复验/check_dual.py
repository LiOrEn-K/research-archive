"""Read-only cross-check of the R10.2 CSV package. Python 3.10+, standard library.

Run: python -B check_dual.py
Coordinates, aggregation identities, counts and recorded hashes are checked.
The CSV files do not contain PCM or per-channel losses. This is not a rerender.
"""
from __future__ import annotations

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from struct import Struct
from time import perf_counter

DATA = Path(__file__).resolve().parents[1] / "数据"
REFERENCE = "双参照核对.json"
COORD = Struct("<II")
BITS = (16, 20, 24)
METHODS = ("fixed", "safe", "dual")
REFS = ("local", "stream")
MANIFESTS = {"C": ("", 1, 24), "D": ("唱片", 1, 12),
             "E": ("终验", 1, 12), "F": ("标测", 8, 70)}
LENGTHS = ("short", "exact", "long")
NOTES = {
    "范围": "本程序核对随包 CSV。它不重新渲染音频，也不从采样值重算散列或逐项损失。",
    "方法": "fixed 为固定四帧。safe 只保护局部参照，dual 同时保护局部和连续参照。比较基准始终是 fixed。",
    "区段": "每轨取开头 6 秒，共 288000 帧。short、exact、long 分别指 1–3、4–7、至少 8 帧的连续差异段。只纳入满足前后文要求的 exact 段。",
    "取样": "clips 是滤波后取整时超出 24 位有符号范围的声道样值数。selected_frames 统计整个入选区段，tail_frames 只统计各段末四帧。",
    "参照": "local 从旧缓存入口做普通编辑。stream 从轨道起点连续执行普通编辑。两者都只比较每个入选区段的末四帧。",
    "整轨": "whole 对照同一次连续普通编辑，覆盖有窗口轨道的全部 288000 帧。零窗口轨道只计入筛选，不补零分。",
    "指标": "每种方法对每个参照逐窗比较两个声道、三档位深的码差平方和、最大绝对码差和非零码差数，每窗共 18 项。violations 是退步项数。",
    "计数": "worse 和 better 分别统计至少一项退步和至少一项改善的窗口，mixed 是两者交集。逐窗表未列出各指标分别退步的次数。",
    "平方和": "sse 以 16、20、24 位各自的码值计算后相加，只作工程比较，不代表声能或听感。drop_pct 是相对 fixed 的百分比降幅，负数表示增加。",
    "散列": "逐轨重建半开区间的坐标散列。对照 campaign 表中 fixed、safe 的掩码与输出散列。输入文件 SHA-256 另列，覆盖全部十份原表。",
}


def check(test, *where):
    if not test:
        raise ValueError(" / ".join(map(str, where)))


def load(data, filename, hashes):
    raw = (data / filename).read_bytes()
    hashes[filename] = sha256(raw).hexdigest()
    reader = csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    keys = reader.fieldnames
    check(keys and "file" in keys and len(keys) == len(set(keys)), filename, "header")
    for r in reader:
        check(None not in r, filename, reader.line_num, "extra columns")
        for k, value in r.items():
            check(value, filename, reader.line_num, k, "missing")
            if "sha" in k:
                check(re.fullmatch("[0-9a-f]{64}", value), filename, reader.line_num, k)
            elif k not in ("file", "title"):
                check(value.isascii() and value.isdecimal(), filename, reader.line_num, k)
                r[k] = int(value)
        yield r


def index(rows, label):
    result = {}
    for row in rows:
        name = row["file"]
        check(name not in result, label, name, "duplicate track")
        result[name] = row
    return result


def read_inputs(data):
    hashes, manifest, campaign, full, windows = {}, {}, {}, {}, {}
    for group, (folder, start, stop) in MANIFESTS.items():
        fn = (folder + "/" if folder else "") + "events.csv"
        batch = index(load(data, fn, hashes), fn)
        expected = {f"{group}{i:02d}" for i in range(start, stop + 1)}
        check({n[:3] for n in batch} == expected and len(batch) == len(expected),
              fn, "missing or extra track")
        for name, e in batch.items():
            check(e["frames"] == e["ff_frames"] == 288000, name, "frame count")
            check(all(e[k + "_all"] >= e[k + "_eligible"] for k in LENGTHS), name, "selection")
            if group == "F":
                check(name == f"F{e['track']:02d}", fn, name, "track id")
        manifest.update(batch)
    check(len({r["src_sha"] for r in manifest.values()}) == len(manifest), "duplicate source")
    zero = {n for n, e in manifest.items() if not e["exact_eligible"]}
    check(zero == {"F24"}, "zero-window list", zero)
    check(manifest["F24"]["intervals_sha"] == sha256(b"").hexdigest(), "F24 nonempty coordinates")
    for groups, prefix in (("CDE", ""), ("F", "标测/")):
        active = {n for n in manifest if n[0] in groups} - zero
        for filename, target in (("campaign.csv", campaign), ("dual_files.csv", full)):
            fn = prefix + filename
            batch = index(load(data, fn, hashes), fn)
            check(set(batch) == active, fn, "track mismatch", set(batch) ^ active)
            target.update(batch)
        fn = prefix + "dual.csv"
        for row in load(data, fn, hashes):
            name = row["file"]
            check(name in active, fn, name, "unexpected window")
            windows.setdefault(name, []).append(row)
        check(all(n in windows for n in active), fn, "missing windows")
    return hashes, manifest, campaign, full, windows


def total(rows, key):
    return sum(r[key] for r in rows)


def verify_track(name, e, c, f, rows):
    count = len(rows)
    frames = total(rows, "n")
    check(count == c["events"] == f["events"] == e["exact_eligible"], name, "window count")
    check(f["frames"] == e["frames"] and c["selected_frames"] == frames, name, "frames")
    check(c["gap_frames"] == f["frames"] - frames and c["gaps"] == count + 1, name, "gaps")
    check(c["channel_depth_tests"] == f["virtual_vectors"] == c["state_checks"] == count * 6
          and c["inverse_checks"] == count * 4, name, "campaign checks")
    check(c["mask_record_bytes"] == 40 * count and c["checkpoint_bytes"] == 192 * count
          and c["full_bytes"] == 24 * f["frames"] and c["write_bytes"] == 24 * frames,
          name, "campaign sizes")
    shared = ("intervals_sha",) if name.startswith("F") else e.keys()
    check(all(e[k] == c[k] for k in shared), name, "manifest/campaign mismatch")
    last = 0
    coords = sha256()
    for i, row in enumerate(rows):
        a, n = row["start"], row["n"]
        b = a + n
        check(4 <= n <= 7 and b >= 4104 and b + 48000 <= e["frames"], name, a, "selection")
        check(a > last and a - last == row["gap"], name, a, "gap or order")
        last = b
        coords.update(COORD.pack(a, b))
        check(row["entry_match"] in (0, 1), name, a, "entry_match")
        if not i:
            check(row["entry_match"], name, a, "first entry")
            for key in row:
                if key.startswith("safe_"):
                    check(row[key] == row["dual_" + key[5:]], name, a, "first query", key)
        if row["entry_match"]:
            for key in row:
                if "_local_" in key:
                    check(row[key] == row[key.replace("_local_", "_stream_")],
                          name, a, "same entry", key)
        for ref in REFS:
            base = row[f"fixed_{ref}_sse"]
            for method in ("safe", "dual"):
                key = f"{method}_{ref}_"
                score, bad, good, violations = (row[key + k] for k in
                                                ("sse", "worse", "better", "violations"))
                check(good in (0, 1) and bad == int(violations > 0) and violations + good <= 18,
                      name, a, key, "inconsistent flags")
                check((score >= base or good) and (score <= base or bad), name, a, key, "SSE sign")
                if method == "dual" or ref == "local":
                    check(not bad, name, a, key, "protection violated")
    check(coords.hexdigest() == c["intervals_sha"], name, "coordinates SHA-256")
    check(total(rows, "safe_local_better") == c["better_events"], name, "local improvements")
    improved = [c[k + "_better"] for k in ("sse", "peak", "changes")]
    check(max(improved) <= 6 * c["better_events"] and sum(improved) >= c["better_events"],
          name, "improved test count")
    for k in BITS:
        for metric in ("sse", "peak", "changes"):
            check(c[f"safe_{metric}{k}"] <= c[f"fixed_{metric}{k}"],
                  name, k, metric, "local regression")
        check(f[f"dual_sse{k}"] <= f[f"fixed_sse{k}"], name, k, "whole SSE regression")
    for method in ("fixed", "safe"):
        m = method + "_"
        check(c[m + "mask_sha"] == f[m + "mask_sha"], name, m, "schedule hash")
        check(total(rows, m + "local_sse") == sum(c[m + "sse" + str(k)] for k in BITS),
              name, m, "campaign local SSE")
        for depth in BITS:
            k = str(depth)
            check(f[m + "sha" + k] == c[m + "whole_sha" + k] == c[m + "patch_sha" + k],
                  name, m, k, "output hash")
            check(c[m + "gap_diff" + k] == c[m + "patch_diff" + k] == 0,
                  name, m, k, "patch/gap difference")
    # Outside the final four frames of each window, all three methods agree.
    # Hence whole SSE minus the sum of tail SSEs must be independent of method.
    residual = {sum(f[f"{m}_sse{k}"] for k in BITS) - total(rows, f"{m}_stream_sse")
                for m in METHODS}
    check(len(residual) == 1 and min(residual) >= 0, name, "whole vs stream SSE")


def scores(values):
    base = values["fixed"]
    pct = {m: round(100 * (base - v) / base, 8) if base else None
           for m, v in values.items() if m != "fixed"}
    return {**values, "drop_pct": pct}


def compare(values):
    return {"lower": sum(v < 0 for v in values), "equal": values.count(0),
            "higher": sum(v > 0 for v in values)}


def summarize(names, manifest, campaign, full, windows, group):
    seen = [manifest[n] for n in names]
    active = [n for n in names if n in windows]
    previous = [campaign[n] for n in active]
    rows = [r for n in active for r in windows[n]]
    result = {
        "input_tracks": len(names), "nonempty_tracks": len(active),
        "zero_window_tracks": [n for n in names if n not in windows],
        "clips": total(seen, "clips"),
        "segments_all": {k: total(seen, k + "_all") for k in LENGTHS},
        "segments_eligible": {k: total(seen, k + "_eligible") for k in LENGTHS},
        "windows": len(rows),
    }
    if not rows:
        return result
    result.update(
        by_length={str(n): sum(r["n"] == n for r in rows) for n in range(4, 8)},
        selected_frames=total(rows, "n"), tail_frames=4 * len(rows),
        rendered_frames=sum(full[n]["frames"] for n in active),
        entry_match=total(rows, "entry_match"), tests_per_reference=18 * len(rows),
        safe_local_improved_tests={k: total(previous, k + "_better")
                                   for k in ("sse", "peak", "changes")},
        by_reference={}, sse={},
    )
    for ref in REFS:
        result["sse"][ref] = scores({m: total(rows, f"{m}_{ref}_sse") for m in METHODS})
        counts = result["by_reference"][ref] = {}
        for method in ("safe", "dual"):
            p = f"{method}_{ref}_"
            bad, good = total(rows, p + "worse"), total(rows, p + "better")
            mixed = sum(r[p + "worse"] and r[p + "better"] for r in rows)
            counts[method] = {
                "worse": bad, "violations": total(rows, p + "violations"),
                "better": good, "mixed": mixed, "only_better": good - mixed,
                "only_worse": bad - mixed, "unchanged": len(rows) - bad - good + mixed,
                "tracks_with_worse": len({r["file"] for r in rows if r[p + "worse"]}),
                "sse_windows": compare([r[p + "sse"] - r[f"fixed_{ref}_sse"] for r in rows]),
            }
    result["dual_better_both"] = sum(r["dual_local_better"] and r["dual_stream_better"] for r in rows)
    result["dual_better_either"] = sum(r["dual_local_better"] or r["dual_stream_better"] for r in rows)
    whole = {n: {m: sum(full[n][f"{m}_sse{k}"] for k in BITS) for m in METHODS} for n in active}
    result["sse"]["whole"] = scores({m: sum(whole[n][m] for n in active) for m in METHODS})
    result["sse"]["whole_by_depth"] = {
        str(k): scores({m: sum(full[n][f"{m}_sse{k}"] for n in active) for m in METHODS})
        for k in BITS}
    if group:
        result["whole_sse_tracks"] = {
            m: compare([whole[n][m] - whole[n]["fixed"] for n in active]) for m in ("safe", "dual")}
        result["whole_sse_track_depth_pairs"] = {
            m: compare([full[n][f"{m}_sse{k}"] - full[n][f"fixed_sse{k}"]
                        for n in active for k in BITS]) for m in ("safe", "dual")}
    return result


def build(data=DATA):
    hashes, manifest, campaign, full, windows = read_inputs(data)
    for name, rows in windows.items():
        verify_track(name, manifest[name], campaign[name], full[name], rows)
    args = manifest, campaign, full, windows
    groups = {key: summarize([n for n in manifest if n[0] in key], *args, group=True)
              for key in ("C", "D", "E", "CDE", "F", "CDEF")}
    tracks = {n: summarize([n], *args, group=False) for n in sorted(manifest)}
    return {"version": "R10.2", "notes": NOTES, "input_sha256": hashes,
            "groups": groups, "tracks": tracks}


def main():
    start = perf_counter()
    current = build()
    reference = json.loads((DATA / REFERENCE).read_text(encoding="utf-8-sig"))
    check(current["input_sha256"] == reference["input_sha256"], "input SHA-256 mismatch")
    check(json.dumps(current, sort_keys=True) == json.dumps(reference, sort_keys=True),
          "summary mismatch")
    for key, g in current["groups"].items():
        print(f"{key}: {g['nonempty_tracks']}/{g['input_tracks']} tracks,"
              f" {g['windows']} windows, {g['tests_per_reference']} tests/reference")
        if g["zero_window_tracks"]:
            print("  no eligible windows:", ", ".join(g["zero_window_tracks"]))
        for ref, methods in g["by_reference"].items():
            for m, v in methods.items():
                print(f"  {ref}/{m}: worse={v['worse']} windows ({v['violations']} tests),"
                      f" better={v['better']}, overlap={v['mixed']}")
        for ref in ("local", "stream", "whole"):
            s = g["sse"][ref]
            print(f"  {ref} SSE fixed/safe/dual: {s['fixed']}/{s['safe']}/{s['dual']},"
                  f" dual drop={s['drop_pct']['dual']}%")
    print(f"OK: {len(current['input_sha256'])} CSVs match the reference;"
          f" {perf_counter()-start:.3f} s (CSV verification only)")


if __name__ == "__main__":
    main()
