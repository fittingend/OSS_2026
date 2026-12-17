#!/usr/bin/env python3
"""Compare publish-to-use latency for the same object message in both domains."""

import argparse
import csv
import json
import statistics
from pathlib import Path

from compare_object_latency import describe_ns, read_trace


def keyed(rows, *, stage, module=None):
    return {(x["stamp_ns"], x["id0"]): x for x in rows
            if x["stage"] == stage and (module is None or x["module"] == module)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    parser.add_argument("ap_log", type=Path)
    parser.add_argument("native_log", type=Path)
    parser.add_argument("relay_log", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--native-module", required=True)
    parser.add_argument("--min-stamp-ns", type=int, default=0)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ap = read_trace(args.ap_log)
    native = read_trace(args.native_log)
    ap_recv = keyed(ap, stage="ap_recv")
    ap_use = keyed(ap, stage="ap_use")
    native_use = keyed(native, stage="native_use", module=args.native_module)
    relay = {}
    for line in args.relay_log.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "ap_pub_mono_ns" in row and "native_pub_mono_ns" in row:
            stamp_ns = int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"])
            relay[(stamp_ns, int(row["id0"]))] = row
    ap_recv = {key: row for key, row in ap_recv.items() if key[0] >= args.min_stamp_ns}
    ap_use = {key: row for key, row in ap_use.items() if key[0] >= args.min_stamp_ns}
    native_use = {key: row for key, row in native_use.items() if key[0] >= args.min_stamp_ns}
    relay = {key: row for key, row in relay.items() if key[0] >= args.min_stamp_ns}
    keys = sorted(key for key in ap_recv.keys() & ap_use.keys() & native_use.keys() & relay.keys()
                  if key[0] >= args.min_stamp_ns)
    columns = ["stamp_sec", "stamp_nsec", "id0", "ap_pub_mono_ns", "native_pub_mono_ns",
               "ap_recv_mono_ns", "ap_use_mono_ns", "native_use_mono_ns",
               "ap_pub_to_recv_ms", "ap_pub_to_use_ms", "native_pub_to_use_ms",
               "native_minus_ap_pub_to_use_ms", "native_minus_ap_use_ms",
               "native_pub_minus_ap_pub_ms", "ap_recv_to_use_ms"]
    deltas = {name: [] for name in columns[8:]}
    with (args.output_dir / "paired-latency-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for key in keys:
            recv, use, nat, rel = ap_recv[key], ap_use[key], native_use[key], relay[key]
            ap_pub = int(rel["ap_pub_mono_ns"])
            native_pub = int(rel["native_pub_mono_ns"])
            ap_input_to_use = use["mono_ns"] - ap_pub
            native_input_to_use = nat["mono_ns"] - native_pub
            values = [recv["mono_ns"] - ap_pub, ap_input_to_use,
                      native_input_to_use, native_input_to_use - ap_input_to_use,
                      nat["mono_ns"] - use["mono_ns"], native_pub - ap_pub,
                      use["mono_ns"] - recv["mono_ns"]]
            for name, value in zip(columns[8:], values):
                deltas[name].append(value)
            sec, nsec = divmod(key[0], 1_000_000_000)
            writer.writerow([sec, nsec, key[1], ap_pub, native_pub,
                             recv["mono_ns"], use["mono_ns"], nat["mono_ns"],
                             *[round(value / 1e6, 3) for value in values]])
    summary = {
        "scenario": args.scenario,
        "method": "One input was published by the relay to each domain; each publish-to-use interval uses its own publish timestamp.",
        "native_module": args.native_module,
        "min_stamp_ns": args.min_stamp_ns,
        "counts": {"ap_recv": len(ap_recv), "ap_use": len(ap_use),
                   "native_use": len(native_use), "relayed": len(relay), "matched": len(keys)},
        "deltas": {name: describe_ns(values) for name, values in deltas.items()},
    }
    (args.output_dir / "paired-latency-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
