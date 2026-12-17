#!/usr/bin/env python3
"""Pair injector, relay, AP, and native traces for each object message."""

import argparse
import csv
import json
from pathlib import Path

from compare_object_latency import describe_ns, read_trace


def read_json_rows(path, required):
    rows = {}
    for line in path.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not required <= row.keys():
            continue
        stamp_ns = int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"])
        key = (stamp_ns, int(row["id0"]))
        if key in rows:
            raise ValueError(f"Duplicate message key in {path}: {key}")
        rows[key] = row
    return rows


def keyed_trace(rows, stage, module=None):
    result = {}
    for row in rows:
        if row["stage"] != stage or (module is not None and row["module"] != module):
            continue
        key = (row["stamp_ns"], row["id0"])
        if key in result:
            raise ValueError(f"Duplicate {stage} message key: {key}")
        result[key] = row
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    parser.add_argument("injector_log", type=Path)
    parser.add_argument("relay_log", type=Path)
    parser.add_argument("ap_log", type=Path)
    parser.add_argument("native_log", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--native-module", required=True)
    parser.add_argument("--min-stamp-ns", type=int, default=0)
    args = parser.parse_args()
    source = read_json_rows(args.injector_log, {
        "stamp_sec", "stamp_nsec", "id0", "injector_pub_start_mono_ns",
        "injector_pub_end_mono_ns"})
    relay = read_json_rows(args.relay_log, {
        "stamp_sec", "stamp_nsec", "id0", "relay_recv_mono_ns",
        "ap_pub_mono_ns", "native_pub_mono_ns"})
    ap_rows = read_trace(args.ap_log)
    native_rows = read_trace(args.native_log)
    ap_recv = keyed_trace(ap_rows, "ap_recv")
    ap_use = keyed_trace(ap_rows, "ap_use")
    native_use = keyed_trace(native_rows, "native_use", args.native_module)
    tables = {"injector": source, "relay": relay, "ap_recv": ap_recv,
              "ap_use": ap_use, "native_use": native_use}
    tables = {name: {key: row for key, row in table.items()
                     if key[0] >= args.min_stamp_ns} for name, table in tables.items()}
    keys = sorted(set.intersection(*(set(table) for table in tables.values())))
    columns = [
        "stamp_sec", "stamp_nsec", "id0", "injector_pub_start_mono_ns",
        "injector_pub_end_mono_ns", "relay_recv_mono_ns", "ap_pub_mono_ns",
        "native_pub_mono_ns", "ap_recv_mono_ns", "ap_use_mono_ns",
        "native_use_mono_ns", "injector_publish_call_ms", "injector_to_relay_ms",
        "injector_to_ap_pub_ms", "injector_to_native_pub_ms",
        "injector_to_ap_recv_ms", "injector_to_ap_use_ms",
        "injector_to_native_use_ms", "native_minus_ap_use_ms",
        "ap_pub_to_use_ms", "native_pub_to_use_ms",
    ]
    stats = {column: [] for column in columns[11:]}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "injector-latency-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for key in keys:
            src, rel, recv, ap, native = (tables[name][key] for name in tables)
            p0 = int(src["injector_pub_start_mono_ns"])
            p1 = int(src["injector_pub_end_mono_ns"])
            rr = int(rel["relay_recv_mono_ns"])
            pa = int(rel["ap_pub_mono_ns"])
            pn = int(rel["native_pub_mono_ns"])
            ar = recv["mono_ns"]
            au = ap["mono_ns"]
            nu = native["mono_ns"]
            values = [p1 - p0, rr - p0, pa - p0, pn - p0,
                      ar - p0, au - p0, nu - p0, nu - au,
                      au - pa, nu - pn]
            for name, value in zip(columns[11:], values):
                stats[name].append(value)
            sec, nsec = divmod(key[0], 1_000_000_000)
            writer.writerow([sec, nsec, key[1], p0, p1, rr, pa, pn, ar, au, nu,
                             *[round(value / 1e6, 3) for value in values]])
    summary = {
        "scenario": args.scenario,
        "baseline": "The injector's monotonic timestamp immediately before its publish() call.",
        "native_module": args.native_module,
        "min_stamp_ns": args.min_stamp_ns,
        "counts": {**{name: len(table) for name, table in tables.items()},
                   "matched": len(keys)},
        "latencies": {name: describe_ns(values) for name, values in stats.items()},
    }
    (args.output_dir / "injector-latency-summary.json").write_text(
        json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
