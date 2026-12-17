#!/usr/bin/env python3
"""Rebuild a batch manifest from per-run result files."""

import argparse
import csv
import json
import statistics
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results_dir", type=Path)
    parser.add_argument("batch_id")
    parser.add_argument("target", choices=("ap", "native"))
    parser.add_argument("--run", type=Path)
    parser.add_argument("--expected", type=int)
    args = parser.parse_args()

    current = None
    if args.run:
        current = json.loads((args.run / "first-valid-detection.json").read_text())
        metadata = json.loads((args.run / "metadata.json").read_text())
        print(f"Trial {metadata['trial']}: first valid trajectory = "
              f"{current['delay_ms']} ms; results: {args.run}")

    if args.expected is None or args.expected == 1:
        if current is not None and not current["verified"]:
            parser.error(f"No verified first detection in {args.run}")
        return

    rows = []
    for run in sorted(args.results_dir.glob(f"run-{args.batch_id}-r*-{args.target}")):
        result_file = run / "first-valid-detection.json"
        if not result_file.exists():
            continue
        metadata = json.loads((run / "metadata.json").read_text())
        if metadata.get("batch_id") != args.batch_id or metadata.get("target") != args.target:
            continue
        result = json.loads(result_file.read_text())
        rows.append((metadata["trial"], str(run.resolve()), result["verified"], result["delay_ms"]))
    rows.sort(key=lambda row: row[0])

    manifest = args.results_dir / f"batch-{args.batch_id}-{args.target}" / "first-valid-detections.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("trial", "run", "verified", "first_valid_delay_ms"))
        writer.writerows(rows)

    if current is not None and not current["verified"]:
        parser.error(f"No verified first detection in {args.run}; results: {manifest}")
    if args.run is None:
        if len(rows) != args.expected or any(not row[2] for row in rows):
            parser.error(f"Expected {args.expected} verified trials, found {len(rows)}; results: {manifest}")
        print(f"First valid trajectory mean ({len(rows)} trials): "
              f"{statistics.mean(row[3] for row in rows):.3f} ms")
        print(f"Batch results: {manifest}")


if __name__ == "__main__":
    main()
