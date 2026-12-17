#!/usr/bin/env python3
"""Analyze one HWY-03 output trial or the latest AP and native trials."""

import argparse
import csv
import json
import re
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "SCENARIOS/town06-highway/results/HWY-03/object-output-latency"
HAZARD = (260.0, -248.2)
TRACE = re.compile(r"PLAA_OBJECT_LATENCY (?P<fields>.*)")


def read_jsonl(path):
    with path.open(errors="replace") as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def hazard_speed(trajectory):
    points = trajectory.get("points", [])
    if not points:
        return None
    interior = points[:-1] if len(points) > 1 else points
    nearest = min(interior, key=lambda point: (point[0] - HAZARD[0]) ** 2 +
                  (point[1] - HAZARD[1]) ** 2)
    distance = ((nearest[0] - HAZARD[0]) ** 2 +
                (nearest[1] - HAZARD[1]) ** 2) ** 0.5
    return distance, nearest[2]


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]


def analyze(run):
    run = Path(run)
    metadata = json.loads((run / "metadata.json").read_text())
    scenario, target = metadata["scenario"], metadata["target"]
    if scenario != "HWY-03" or target not in ("ap", "native"):
        raise ValueError(f"Not a HWY-03 AP/native trial: {run}")

    published = {}
    phases = {}
    phase_details = {}
    complete = False
    for row in read_jsonl(run / "publisher.jsonl"):
        if row.get("event") == "phase":
            phases[row["phase"]] = row["mono_ns"]
            phase_details[row["phase"]] = row
        elif row.get("event") == "trial_complete":
            complete = True
        elif row.get("event") == "object_publish" and row.get("phase") == "active":
            key = (int(row["stamp_sec"]), int(row["stamp_nsec"]), int(row["id0"]))
            if key in published:
                raise ValueError(f"Duplicate published object key: {key}")
            published[key] = int(row["injector_pub_start_mono_ns"])
    if not complete or not published or not all(name in phases for name in
                                                ("baseline", "active", "clear")):
        raise ValueError(f"Incomplete publisher log: {run}")

    output_rows = []
    with (run / f"{target}-events.log").open(errors="replace") as stream:
        for line in stream:
            match = TRACE.search(line)
            if not match:
                continue
            fields = dict(part.split("=", 1) for part in match["fields"].split()
                          if "=" in part)
            if fields.get("stage") != f"{target}_output":
                continue
            if target == "native" and fields.get("module") != metadata["native_module"]:
                continue
            key = (int(fields["stamp_sec"]), int(fields["stamp_nsec"]),
                   int(fields["id0"]))
            if key not in published:
                continue
            output_ns = int(fields["mono_ns"])
            delay_ms = (output_ns - published[key]) / 1e6
            if delay_ms < 0:
                raise ValueError(f"Internal output precedes input: {key}")
            output_rows.append((key, output_ns, delay_ms, fields))
    output_rows.sort(key=lambda item: item[1])
    with (run / "output-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("stamp_sec", "stamp_nsec", "id0", "publish_mono_ns",
                         "output_mono_ns", "publish_to_internal_output_ms", "points"))
        for key, output_ns, delay_ms, fields in output_rows:
            writer.writerow((*key, published[key], output_ns, round(delay_ms, 3),
                             fields.get("points", "")))

    trajectory_log = list(read_jsonl(run / "trajectory-output.jsonl"))
    if metadata.get("trajectory_delay_mode") in ("ros_relay", "target_first_response") and not any(
            row.get("event") == "recorder_ready" and
            row.get("topic") == metadata.get("trajectory_output_topic")
            for row in trajectory_log):
        raise ValueError(f"Recorder did not subscribe to the delayed topic: {run}")
    trajectories = [row for row in trajectory_log
                    if row.get("event") == "trajectory_recv"]
    baseline_features = [hazard_speed(row) for row in trajectories
                         if phases["baseline"] <= row["mono_ns"] < phases["active"]]
    baseline = [feature[1] for feature in baseline_features
                if feature is not None and feature[0] <= 6]
    active = [(row, hazard_speed(row)) for row in trajectories
              if phases["active"] <= row["mono_ns"] < phases["clear"]]
    baseline_speed = statistics.median(baseline) if baseline else None
    has_moving_baseline = any(speed >= 1.0 for speed in baseline)
    slowdown = next(((row, feature) for row, feature in active
                     if feature is not None and feature[0] <= 6
                     and baseline_speed is not None and baseline_speed >= 1.0
                     and feature[1] <= baseline_speed - 0.5), None)
    response = next(((row, feature) for row, feature in active
                     if feature is not None and feature[0] <= 6
                     and feature[1] <= 0.2), None)
    first_key = min(published, key=published.get)
    first_publish = published[first_key]
    slowdown_ms = ((slowdown[0]["mono_ns"] - first_publish) / 1e6
                   if has_moving_baseline and slowdown else None)
    response_ms = ((response[0]["mono_ns"] - first_publish) / 1e6
                   if has_moving_baseline and response else None)
    delay_mode = metadata.get("trajectory_delay_mode", "none")
    relay_rows = []
    first_relay = None
    if delay_mode in ("ros_relay", "target_first_response"):
        relay_rows = [row for row in read_jsonl(run / "trajectory-relay.jsonl")
                      if row.get("event") == "trajectory_relay_publish"]
        if not relay_rows:
            raise ValueError(f"Missing trajectory relay publications: {run}")
        if delay_mode == "ros_relay" and any(
                not metadata["trajectory_delay_min_ms"] <= row["requested_delay_ms"] <=
                metadata["trajectory_delay_max_ms"] for row in relay_rows):
            raise ValueError(f"Relay requested a delay outside the configured range: {run}")
        if delay_mode == "target_first_response":
            targeted = [row for row in relay_rows if row.get("target_first_response_ms") is not None]
            if len(targeted) != 1 or not (metadata["trajectory_delay_min_ms"] <=
                    targeted[0]["target_first_response_ms"] <= metadata["trajectory_delay_max_ms"]):
                raise ValueError(f"Expected exactly one in-range first response target: {run}")
        if response_ms is not None:
            matches = [row for row in relay_rows
                       if row["stamp_sec"] == response[0]["stamp_sec"]
                       and row["stamp_nsec"] == response[0]["stamp_nsec"]
                       and row["relay_publish_mono_ns"] <= response[0]["mono_ns"]]
            if not matches:
                raise ValueError(f"First valid trajectory has no matching relay event: {run}")
            first_relay = matches[-1]
            if delay_mode == "target_first_response" and first_relay.get("target_first_response_ms") is None:
                raise ValueError(f"First valid trajectory was not the targeted relay output: {run}")
    detection = {
        "scenario": scenario, "target": target, "verified": response_ms is not None,
        "first_input_stamp_sec": first_key[0],
        "first_input_stamp_nsec": first_key[1],
        "first_input_id0": first_key[2],
        "first_input_publish_mono_ns": first_publish,
        "trajectory_recv_mono_ns": response[0]["mono_ns"] if response_ms is not None else None,
        "trajectory_stamp_sec": response[0]["stamp_sec"] if response_ms is not None else None,
        "trajectory_stamp_nsec": response[0]["stamp_nsec"] if response_ms is not None else None,
        "hazard_distance_m": round(response[1][0], 3) if response_ms is not None else None,
        "hazard_speed_mps": round(response[1][1], 3) if response_ms is not None else None,
        "baseline_speed_mps": round(baseline_speed, 3) if baseline_speed is not None else None,
        "delay_ms": round(response_ms, 3) if response_ms is not None else None,
        "trajectory_delay_mode": delay_mode,
        "relay_requested_delay_ms": first_relay["requested_delay_ms"] if first_relay else None,
        "relay_actual_delay_ms": first_relay["actual_delay_ms"] if first_relay else None,
        "relay_target_first_response_ms": first_relay.get("target_first_response_ms") if first_relay else None,
        "relay_raw_elapsed_ms": first_relay.get("raw_elapsed_ms") if first_relay else None,
        "target_range_met": (metadata["trajectory_delay_min_ms"] <= response_ms <=
                             metadata["trajectory_delay_max_ms"])
        if delay_mode == "target_first_response" and response_ms is not None else None,
    }
    (run / "first-valid-detection.json").write_text(json.dumps(detection, indent=2) + "\n")

    delays = [item[2] for item in output_rows]
    summary = {
        "scenario": scenario, "target": target,
        "active_inputs": len(published),
        "trigger_ego_x": round(phase_details["active"].get("ego_x", 0), 3),
        "trigger_ego_speed_mps": round(phase_details["active"].get("ego_speed_mps", 0), 3),
        "internal_outputs": len(output_rows),
        "unique_inputs_used": len({item[0] for item in output_rows}),
        "first_internal_output_ms": round((output_rows[0][1] - first_publish) / 1e6, 3)
        if output_rows else None,
        "internal_output_mean_ms": round(statistics.mean(delays), 3) if delays else None,
        "internal_output_p95_ms": round(percentile(delays, 0.95), 3) if delays else None,
        "internal_output_max_ms": round(max(delays), 3) if delays else None,
        "final_trajectory_messages": len(trajectories),
        "baseline_hazard_coverage": len(baseline),
        "baseline_moving_at_hazard": has_moving_baseline,
        "baseline_hazard_speed_mps": round(baseline_speed, 3) if baseline_speed is not None else None,
        "first_observed_slowdown_ms": round(slowdown_ms, 3) if slowdown_ms is not None else None,
        "first_observed_stop_response_ms": round(response_ms, 3) if response_ms is not None else None,
        "response_verified": response_ms is not None,
        "trajectory_delay_mode": delay_mode,
        "trajectory_delay_min_ms": metadata.get("trajectory_delay_min_ms", 0),
        "trajectory_delay_max_ms": metadata.get("trajectory_delay_max_ms", 0),
        "relay_publications": len(relay_rows),
        "relay_actual_delay_mean_ms": round(statistics.mean(
            row["actual_delay_ms"] for row in relay_rows), 3) if relay_rows else None,
        "method": "First active input publish() start to first final ROS trajectory received with an interior point within 6 m of the hazard at <=0.2 m/s; moving baseline required. The trajectory has no per-input provenance.",
    }
    (run / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def latest(target):
    runs = sorted(run for run in RESULTS.glob(f"run-*-{target}") if run.is_dir())
    for run in reversed(runs):
        try:
            analyze(run)
            return run
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue
    raise FileNotFoundError(f"No complete {target} trial under {RESULTS}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="HWY-03 or one trial directory")
    parser.add_argument("other", nargs="?", type=Path)
    args = parser.parse_args()
    if args.run == "HWY-03":
        if args.other:
            parser.error("Use HWY-03 alone or two explicit run directories")
        runs = [latest("ap"), latest("native")]
    else:
        runs = [Path(args.run)] + ([args.other] if args.other else [])
    summaries = [analyze(run) for run in runs]
    for run, summary in zip(runs, summaries):
        mode = summary["trajectory_delay_mode"]
        if mode in ("ros_relay", "target_first_response"):
            mode += (f" {summary['trajectory_delay_min_ms']}-"
                     f"{summary['trajectory_delay_max_ms']} ms")
        print(f"{summary['target'].upper()} [{mode}] {run}: first valid stop trajectory = "
              f"{summary['first_observed_stop_response_ms']} ms")
    if len(summaries) == 2:
        by_target = {summary["target"]: summary for summary in summaries}
        if set(by_target) != {"ap", "native"}:
            parser.error("Need one AP and one native trial")
        ap, native = by_target["ap"], by_target["native"]
        if ap["response_verified"] and native["response_verified"]:
            print(f"native - AP = {native['first_observed_stop_response_ms'] - ap['first_observed_stop_response_ms']:+.3f} ms")


if __name__ == "__main__":
    main()
