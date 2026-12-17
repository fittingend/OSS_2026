#!/usr/bin/env python3
"""Compare AP and native first-use delays for separately run scenarios."""

import argparse
import csv
import json
import re
import statistics
import time
from pathlib import Path


TRACE = re.compile(r"PLAA_OBJECT_LATENCY (?P<fields>.*)")


def read_trace(path: Path):
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        found = TRACE.search(line)
        if not found:
            continue
        fields = dict(item.split("=", 1) for item in found["fields"].split() if "=" in item)
        if not {"stage", "mono_ns", "stamp_sec", "stamp_nsec", "id0", "count"} <= fields.keys():
            continue
        rows.append({
            "stage": fields["stage"], "module": fields.get("module", ""),
            "mono_ns": int(fields["mono_ns"]),
            "stamp_ns": int(fields["stamp_sec"]) * 1_000_000_000 + int(fields["stamp_nsec"]),
            "id0": int(fields["id0"]), "count": int(fields["count"]),
        })
    return rows


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    rank = (len(values) - 1) * p / 100
    lo = int(rank)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (rank - lo)


def describe_ns(values):
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "p10_ms": round(percentile(values, 10) / 1e6, 3),
        "median_ms": round(statistics.median(values) / 1e6, 3),
        "p90_ms": round(percentile(values, 90) / 1e6, 3),
        "min_ms": round(min(values) / 1e6, 3),
        "max_ms": round(max(values) / 1e6, 3),
    }


def clock_offset():
    samples = []
    for _ in range(100):
        before = time.time_ns()
        mono = time.monotonic_ns()
        after = time.time_ns()
        samples.append((after - before, (before + after) // 2 - mono))
    width, offset = min(samples)
    return {"offset_ns": offset, "sample_width_ns": width}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    parser.add_argument("ap_log", type=Path)
    parser.add_argument("native_log", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--native-module", required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ap = read_trace(args.ap_log)
    native = read_trace(args.native_log)
    offset = clock_offset()
    stages = {
        "ap_recv": [x for x in ap if x["stage"] == "ap_recv"],
        "ap_use": [x for x in ap if x["stage"] == "ap_use"],
        "native_use": [x for x in native if x["stage"] == "native_use" and x["module"] == args.native_module],
    }
    with (args.output_dir / "latency-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["stage", "module", "stamp_sec", "stamp_nsec", "id0", "count", "mono_ns", "estimated_stamp_to_stage_ms"])
        for stage, records in stages.items():
            for row in records:
                stamp_sec, stamp_nsec = divmod(row["stamp_ns"], 1_000_000_000)
                writer.writerow([stage, row["module"], stamp_sec, stamp_nsec,
                                 row["id0"], row["count"], row["mono_ns"],
                                 round((row["mono_ns"] + offset["offset_ns"] - row["stamp_ns"]) / 1e6, 3)])
    # Same-process AP receive/use pairs do not need clock conversion.
    received = {(x["stamp_ns"], x["id0"]): x["mono_ns"] for x in stages["ap_recv"]}
    recv_to_use = [x["mono_ns"] - received[(x["stamp_ns"], x["id0"])]
                   for x in stages["ap_use"] if (x["stamp_ns"], x["id0"]) in received]
    age_ns = {key: [row["mono_ns"] + offset["offset_ns"] - row["stamp_ns"]
                    for row in rows] for key, rows in stages.items()}
    ap_raw = [x["mono_ns"] - x["stamp_ns"] for x in stages["ap_use"]]
    native_raw = [x["mono_ns"] - x["stamp_ns"] for x in stages["native_use"]]
    summary = {
        "scenario": args.scenario,
        "comparison_method": "Separate runs; compare per-message stamp-to-first-use latency distributions, not matched messages.",
        "native_module": args.native_module,
        "clock_offset_sample": offset,
        "stages": {key: describe_ns(values) for key, values in age_ns.items()},
        "ap_receive_to_use": describe_ns(recv_to_use),
        "native_minus_ap_median_ms": round((statistics.median(native_raw) - statistics.median(ap_raw)) / 1e6, 3) if native_raw and ap_raw else None,
    }
    (args.output_dir / "latency-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
