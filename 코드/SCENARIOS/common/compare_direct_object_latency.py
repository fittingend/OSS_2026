#!/usr/bin/env python3
"""Match injector publish calls to AP and native use of the same object message."""

import argparse
import csv
import json
from pathlib import Path

from compare_object_latency import describe_ns, read_trace


def traces(path, stage, module=None):
    result = {}
    for row in read_trace(path):
        if row["stage"] != stage or (module is not None and row["module"] != module):
            continue
        key = (row["stamp_ns"], row["id0"])
        if key in result:
            raise ValueError(f"Duplicate {stage} key {key}")
        result[key] = row
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    parser.add_argument("injector_log", type=Path)
    parser.add_argument("ap_log", type=Path)
    parser.add_argument("native_log", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--native-module", required=True)
    args = parser.parse_args()
    source = {}
    for line in args.injector_log.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("event") != "object_publish" or row.get("mirror_pub_start_mono_ns") is None:
            continue
        key = (int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"]), int(row["id0"]))
        if key in source:
            raise ValueError(f"Duplicate injector key {key}")
        source[key] = row
    ap_recv = traces(args.ap_log, "ap_recv")
    ap_use = traces(args.ap_log, "ap_use")
    native_use = traces(args.native_log, "native_use", args.native_module)
    keys = sorted(source.keys() & ap_recv.keys() & ap_use.keys() & native_use.keys())
    columns = ["stamp_sec", "stamp_nsec", "id0", "ap_pub_start_mono_ns",
               "native_pub_start_mono_ns", "ap_recv_mono_ns", "ap_use_mono_ns",
               "native_use_mono_ns", "ap_pub_to_recv_ms", "ap_pub_to_use_ms",
               "native_pub_to_use_ms", "native_minus_ap_pub_to_use_ms",
               "native_minus_ap_use_ms", "native_pub_minus_ap_pub_ms",
               "first_pub_to_ap_use_ms", "first_pub_to_native_use_ms",
               "ap_publish_call_ms", "native_publish_call_ms"]
    stats = {name: [] for name in columns[8:]}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "direct-latency-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for key in keys:
            src, recv, ap, native = source[key], ap_recv[key], ap_use[key], native_use[key]
            pa = int(src["injector_pub_start_mono_ns"])
            pn = int(src["mirror_pub_start_mono_ns"])
            ar, au, nu = recv["mono_ns"], ap["mono_ns"], native["mono_ns"]
            first = min(pa, pn)
            ap_delay, native_delay = au - pa, nu - pn
            values = [ar - pa, ap_delay, native_delay, native_delay - ap_delay,
                      nu - au, pn - pa, au - first, nu - first,
                      int(src["injector_pub_end_mono_ns"]) - pa,
                      int(src["mirror_pub_end_mono_ns"]) - pn]
            for name, value in zip(columns[8:], values):
                stats[name].append(value)
            sec, nsec = divmod(key[0], 1_000_000_000)
            writer.writerow([sec, nsec, key[1], pa, pn, ar, au, nu,
                             *[round(value / 1e6, 3) for value in values]])
    summary = {"scenario": args.scenario,
               "method": "Injector publishes the same stamped message directly in both domains; each latency starts immediately before that domain's publish() call.",
               "native_module": args.native_module,
               "counts": {"injector": len(source), "ap_recv": len(ap_recv),
                          "ap_use": len(ap_use), "native_use": len(native_use),
                          "matched": len(keys)},
               "latencies": {name: describe_ns(values) for name, values in stats.items()}}
    (args.output_dir / "direct-latency-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
