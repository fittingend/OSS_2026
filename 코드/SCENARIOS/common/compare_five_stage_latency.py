#!/usr/bin/env python3
"""Match five directly injected objects to receive and first-use trace events."""

import argparse
import csv
import json
import statistics
from pathlib import Path

from compare_object_latency import read_trace


STAGES = ("native_recv", "native_use", "ap_bridge_recv", "ap_recv", "ap_use")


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
        if row.get("event") != "object_publish":
            continue
        key = (int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"]), int(row["id0"]))
        if key in source:
            raise ValueError(f"Duplicate published object key: {key}")
        source[key] = row
    if len(source) != 5:
        raise ValueError(f"Expected five obstacle publications, found {len(source)}")
    traces = {}
    for row in read_trace(args.ap_log) + read_trace(args.native_log):
        stage = row["stage"]
        if stage not in STAGES or (stage.startswith("native_") and row["module"] != args.native_module):
            continue
        key = (row["stamp_ns"], row["id0"])
        traces.setdefault((stage, key), row["mono_ns"])
    stats = {stage: [] for stage in STAGES}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "five-stage-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["index", "stamp_sec", "stamp_nsec", "id0", "ap_publish_mono_ns",
                         "native_publish_mono_ns", *[f"{stage}_ms" for stage in STAGES]])
        for index, (key, src) in enumerate(sorted(source.items()), 1):
            ap_pub = int(src["injector_pub_start_mono_ns"])
            native_pub = int(src["mirror_pub_start_mono_ns"])
            values = []
            for stage in STAGES:
                moment = traces.get((stage, key))
                delay = None if moment is None else (moment - (native_pub if stage.startswith("native_") else ap_pub)) / 1e6
                values.append(None if delay is None else round(delay, 3))
                if delay is not None:
                    stats[stage].append(delay)
            sec, nsec = divmod(key[0], 1_000_000_000)
            writer.writerow([index, sec, nsec, key[1], ap_pub, native_pub, *values])
    summary = {"scenario": args.scenario, "published": len(source),
               "native_module": args.native_module,
               "stage_mean_ms": {stage: round(statistics.mean(values), 3) if values else None
                                 for stage, values in stats.items()},
               "stage_count": {stage: len(values) for stage, values in stats.items()}}
    (args.output_dir / "five-stage-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
