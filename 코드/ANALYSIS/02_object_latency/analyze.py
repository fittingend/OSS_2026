#!/usr/bin/env python3
"""Analyze one independent five-message AP or native Decision object trial."""

import argparse
import csv
import json
import re
import statistics
from pathlib import Path


TRACE = re.compile(r"PLAA_OBJECT_LATENCY (?P<fields>.*)")
STAGES = {"ap": ("ap_bridge_recv", "ap_recv", "ap_use"),
          "native": ("native_recv", "native_use")}
SCENARIO_DIRS = {"URB-03": "SCENARIOS/town01-urban",
                 "HWY-03": "SCENARIOS/town06-highway"}


def latest_run(scenario: str, target: str) -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    result_root = repo_root / SCENARIO_DIRS[scenario] / "results" / scenario / "object-latency"
    candidates = sorted(result_root.glob(f"run-*-{target}"))
    if not candidates:
        raise FileNotFoundError(f"No {target} result found under {result_root}")
    return candidates[-1]


def analyze(run_dir: Path) -> dict:
    metadata = json.loads((run_dir / "metadata.json").read_text())
    target = metadata["target"]
    stages = STAGES[target]
    source = {}
    for line in (run_dir / "publisher.jsonl").read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("event") != "object_publish":
            continue
        key = (int(row["stamp_sec"]) * 1_000_000_000 + int(row["stamp_nsec"]),
               int(row["id0"]))
        if key in source:
            raise ValueError(f"Duplicate published message key: {key}")
        source[key] = row
    if len(source) != metadata["expected_messages"]:
        raise ValueError(f"Expected {metadata['expected_messages']} messages; found {len(source)}")

    traces = {}
    for line in (run_dir / f"{target}-events.log").read_text(errors="replace").splitlines():
        found = TRACE.search(line)
        if not found:
            continue
        fields = dict(part.split("=", 1) for part in found["fields"].split() if "=" in part)
        stage = fields.get("stage")
        if stage not in stages:
            continue
        if target == "native" and fields.get("module") != metadata["native_module"]:
            continue
        key = (int(fields["stamp_sec"]) * 1_000_000_000 + int(fields["stamp_nsec"]),
               int(fields["id0"]))
        if key not in source:
            continue
        trace_key = (stage, key)
        if trace_key in traces:
            raise ValueError(f"Duplicate {stage} record for {key}")
        if int(fields["count"]) != int(source[key]["count"]):
            raise ValueError(f"Object count mismatch at {stage} for {key}")
        traces[trace_key] = int(fields["mono_ns"])

    values = {stage: [] for stage in stages}
    missing = []
    with (run_dir / "samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["index", "stamp_sec", "stamp_nsec", "id0", "object_count",
                         "publish_start_mono_ns", *[f"{stage}_ms" for stage in stages]])
        for index, (key, row) in enumerate(sorted(source.items()), 1):
            publish_ns = int(row["injector_pub_start_mono_ns"])
            delays = []
            for stage in stages:
                moment = traces.get((stage, key))
                if moment is None:
                    delays.append("")
                    missing.append({"index": index, "stage": stage})
                else:
                    delay = (moment - publish_ns) / 1e6
                    values[stage].append(delay)
                    delays.append(round(delay, 3))
            sec, nsec = divmod(key[0], 1_000_000_000)
            writer.writerow([index, sec, nsec, key[1], row["count"], publish_ns, *delays])
    summary = {
        "scenario": metadata["scenario"], "target": target,
        "published": len(source), "expected_messages": metadata["expected_messages"],
        "stage_count": {stage: len(values[stage]) for stage in stages},
        "stage_mean_ms": {stage: round(statistics.mean(values[stage]), 3)
                          if values[stage] else None for stage in stages},
        "missing": missing,
        "method": "Each stage is matched by header stamp and first object ID; delay starts immediately before this stack's publish() call.",
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    return summary


def print_table(headers, rows):
    widths = [max(len(str(row[index])) for row in [headers, *rows])
              for index in range(len(headers))]
    border = "+-" + "-+-".join("-" * width for width in widths) + "-+"
    print(border)
    for index, row in enumerate([headers, *rows]):
        print("| " + " | ".join(str(value).ljust(widths[column])
                                for column, value in enumerate(row)) + " |")
        if index == 0:
            print(border)
    print(border)


def format_ms(value):
    return f"{value:.3f}" if value is not None else "-"


def print_stages(summary):
    rows = [(stage, format_ms(summary["stage_mean_ms"][stage]),
             f"{summary['stage_count'][stage]}/{summary['published']}")
            for stage in STAGES[summary["target"]]]
    print_table(("Stage", "Mean (ms)", "Matched"), rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", help="URB-03, HWY-03, or a result directory")
    parser.add_argument("other_run_dir", type=Path, nargs="?",
                        help="second independent run of the same scenario for mean comparison")
    args = parser.parse_args()
    if args.run_dir in SCENARIO_DIRS:
        if args.other_run_dir is not None:
            parser.error("Use only the scenario name for automatic latest-run analysis")
        scenario = args.run_dir
        args.run_dir = latest_run(scenario, "ap")
        args.other_run_dir = latest_run(scenario, "native")
    else:
        args.run_dir = Path(args.run_dir)
    summary = analyze(args.run_dir)
    if args.other_run_dir is None:
        print(f"\n{summary['scenario']} / {summary['target'].upper()} / publish -> stage")
        print_stages(summary)
        print(f"Run: {args.run_dir}")
        if summary["missing"]:
            print("Missing: " + ", ".join(
                f"#{item['index']} {item['stage']}" for item in summary["missing"]))
    else:
        other = analyze(args.other_run_dir)
        if summary["scenario"] != other["scenario"] or summary["target"] == other["target"]:
            parser.error("Comparison requires AP and native runs of the same scenario")
        if summary["missing"] or other["missing"]:
            parser.exit(1, "Both runs must have all five messages at every expected stage.\n")
        by_target = {item["target"]: item for item in (summary, other)}
        ap, native = by_target["ap"], by_target["native"]
        ap_run = args.run_dir if summary["target"] == "ap" else args.other_run_dir
        native_run = args.run_dir if summary["target"] == "native" else args.other_run_dir
        print(f"\n{summary['scenario']} / publish -> stage mean")
        print_table(("Stack", "Stage", "Mean (ms)", "Matched"), [
            (target.upper(), stage, format_ms(item["stage_mean_ms"][stage]),
             f"{item['stage_count'][stage]}/{item['published']}")
            for target, item in (("ap", ap), ("native", native))
            for stage in STAGES[target]
        ])
        print("\nAP vs native / difference of means")
        comparison = (("Receive", "ap_bridge_recv", "native_recv"),
                      ("Use", "ap_use", "native_use"))
        print_table(("Point", "AP (ms)", "Native (ms)", "Native - AP (ms)"), [
            (label, format_ms(ap["stage_mean_ms"][ap_stage]),
             format_ms(native["stage_mean_ms"][native_stage]),
             f"{native['stage_mean_ms'][native_stage] - ap['stage_mean_ms'][ap_stage]:+.3f}")
            for label, ap_stage, native_stage in comparison
        ])
        print("Note: Separate runs; values compare means of different published messages.")
        print(f"AP run: {ap_run}")
        print(f"Native run: {native_run}")
    if summary["missing"] or (args.other_run_dir is not None and other["missing"]):
        parser.exit(1, "One or more messages did not reach every expected stage.\n")


if __name__ == "__main__":
    main()
