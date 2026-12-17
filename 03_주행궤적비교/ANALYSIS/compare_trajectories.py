#!/usr/bin/env python3
"""Compare AP/native trajectory geometry and speed after arc-length resampling."""

import argparse
import json
import math
from pathlib import Path
import statistics


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = ROOT / "SCENARIOS/results"
SCENARIOS = ("URB-01", "URB-02", "URB-03", "HWY-01", "HWY-02", "HWY-03")


def read_jsonl(path):
    with path.open(errors="replace") as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def percentile(values, fraction):
    ordered = sorted(values)
    pos = (len(ordered) - 1) * fraction
    low = math.floor(pos)
    high = math.ceil(pos)
    return ordered[low] * (high - pos) + ordered[high] * (pos - low) if high != low else ordered[low]


def frame_from_row(row):
    if row.get("event") != "trajectory_recv" or row.get("frame_id") != "map":
        return None
    points = []
    speeds = []
    lengths = []
    for raw in row.get("points", []):
        if len(raw) < 3 or not all(math.isfinite(float(value)) for value in raw[:3]):
            return None
        point = (float(raw[0]), float(raw[1]))
        speed = float(raw[2])
        if not points:
            points.append(point)
            speeds.append(speed)
            lengths.append(0.0)
        else:
            segment = math.dist(point, points[-1])
            if segment > 1e-4:
                points.append(point)
                speeds.append(speed)
                lengths.append(lengths[-1] + segment)
            else:
                speeds[-1] = speed
    if len(points) < 2 or lengths[-1] < 10.0:
        return None
    direction = (points[1][0] - points[0][0], points[1][1] - points[0][1])
    norm = math.hypot(*direction)
    return {"mono_ns": int(row["mono_ns"]), "points": points, "speeds": speeds,
            "arc": lengths,
            "start": points[0], "heading": (direction[0] / norm, direction[1] / norm),
            "length": lengths[-1]}


def load_run(run, scenario, target):
    metadata = json.loads((run / "metadata.json").read_text())
    if (metadata.get("scenario"), metadata.get("target")) != (scenario, target):
        raise ValueError(f"Wrong scenario/target in {run}")
    if metadata.get("setup_exit_code") != 0:
        raise ValueError(f"Drive setup failed in {run}")
    rows = list(read_jsonl(run / "trajectory.jsonl"))
    if not any(row.get("event") == "recorder_ready" for row in rows):
        raise ValueError(f"Recorder not ready in {run}")
    input_rows = list(read_jsonl(run / "inputs.jsonl"))
    if not any(row.get("event") == "inputs_started" for row in input_rows):
        raise ValueError(f"Input publisher not ready in {run}")
    transitions = []
    if scenario == "URB-01":
        transitions = [(int(row["mono_ns"]), "green") for row in input_rows
                       if row.get("event") == "signal_green"]
    elif scenario == "URB-03":
        transitions = [(int(row["mono_ns"]), "obstacle_active" if row["event"] == "object_started"
                        else "obstacle_cleared") for row in input_rows
                       if row.get("event") in ("object_started", "object_cleared")]
    transitions.sort()
    start_ns = int(metadata["drive_start_mono_ns"])
    frames = [frame for row in rows if row.get("event") == "trajectory_recv"
              and int(row.get("mono_ns", 0)) >= start_ns
              if (frame := frame_from_row(row)) is not None]
    if not frames:
        raise ValueError(f"No usable map-frame trajectories in {run}")
    initial_phase = "red" if scenario == "URB-01" else (
        "before_obstacle" if scenario == "URB-03" else "route")
    transition_index = 0
    phase = initial_phase
    for frame in frames:
        while transition_index < len(transitions) and transitions[transition_index][0] <= frame["mono_ns"]:
            phase = transitions[transition_index][1]
            transition_index += 1
        frame["phase"] = phase
    return frames


def sample(frame, distance):
    arc, points, speeds = frame["arc"], frame["points"], frame["speeds"]
    low, high = 0, len(arc) - 1
    while low + 1 < high:
        mid = (low + high) // 2
        if arc[mid] < distance:
            low = mid
        else:
            high = mid
    fraction = (distance - arc[low]) / (arc[high] - arc[low])
    return (points[low][0] + fraction * (points[high][0] - points[low][0]),
            points[low][1] + fraction * (points[high][1] - points[low][1]),
            speeds[low] + fraction * (speeds[high] - speeds[low]))


def match_frames(ap_frames, native_frames, max_start_gap):
    # Preserve message order; each native trajectory can be used only once.
    next_native = 0
    matches = []
    for ap in ap_frames:
        candidates = []
        for index in range(next_native, len(native_frames)):
            native = native_frames[index]
            gap = math.dist(ap["start"], native["start"])
            dot = sum(a * b for a, b in zip(ap["heading"], native["heading"]))
            if (ap["phase"] == native["phase"] and gap <= max_start_gap
                    and dot >= math.cos(math.radians(45))):
                candidates.append((gap, index))
        if candidates:
            gap, index = min(candidates)
            matches.append((ap, native_frames[index], gap))
            next_native = index + 1
        if next_native >= len(native_frames):
            break
    return matches


def compare_pair(ap, native, start_gap, step, lookahead, tolerance):
    common = min(ap["length"], native["length"], lookahead)
    if common < 10.0:
        return None
    # Uniform physical arc-length samples; u=s/common is the normalized arc coordinate.
    count = max(2, math.floor(common / step) + 1)
    shift = (ap["start"][0] - native["start"][0],
             ap["start"][1] - native["start"][1])
    errors = []
    arcs = []
    ap_samples = []
    native_samples = []
    for index in range(count):
        arc_m = common * index / (count - 1)
        ax, ay = sample(ap, arc_m)
        nx, ny = sample(native, arc_m)
        aligned_native = (nx + shift[0], ny + shift[1])
        arcs.append(arc_m)
        ap_samples.append((ax, ay))
        native_samples.append(aligned_native)
        errors.append(math.dist((ax, ay), aligned_native))
    return {"shape_rms_m": math.sqrt(statistics.mean(error * error for error in errors)),
            "shape_p95_m": percentile(errors, 0.95), "shape_max_m": max(errors),
            "start_gap_m": start_gap, "common_arc_m": common,
            "within_tolerance": sum(error <= tolerance for error in errors),
            "sample_count": len(errors), "arcs": arcs, "ap_samples": ap_samples,
            "native_samples": native_samples, "errors": errors}


def plot_run(path, scenario, ap_run, native_run, matches, metrics, agreement, tolerance):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    representative_index = min(range(len(metrics)),
                               key=lambda index: abs(metrics[index]["shape_rms_m"] -
                                                     statistics.median(m["shape_rms_m"] for m in metrics)))
    representative = metrics[representative_index]
    fig, (map_axis, error_axis) = plt.subplots(2, 1, figsize=(10, 9),
                                              gridspec_kw={"height_ratios": [2, 1]})
    stride = max(1, math.ceil(len(matches) / 20))
    for index in range(0, len(matches), stride):
        ap, native, _ = matches[index]
        map_axis.plot([p[0] for p in ap["points"]], [p[1] for p in ap["points"]],
                      color="tab:blue", alpha=0.16, linewidth=0.8)
        map_axis.plot([p[0] for p in native["points"]], [p[1] for p in native["points"]],
                      color="tab:orange", alpha=0.16, linewidth=0.8)
    ap, native, _ = matches[representative_index]
    map_axis.plot([p[0] for p in ap["points"]], [p[1] for p in ap["points"]],
                  color="tab:blue", linewidth=2, label="AP representative")
    map_axis.plot([p[0] for p in native["points"]], [p[1] for p in native["points"]],
                  color="tab:orange", linewidth=2, label="Native representative")
    map_axis.set(title=f"{scenario} trajectory geometry | agreement {agreement:.1f}% (<= {tolerance:g} m)",
                 xlabel="Map x (m)", ylabel="Map y (m)")
    map_axis.set_aspect("equal", adjustable="datalim")
    map_axis.grid(alpha=0.25)
    map_axis.legend()
    error_axis.plot(representative["arcs"], representative["errors"], color="tab:purple")
    error_axis.axhline(tolerance, color="tab:red", linestyle="--", label=f"Tolerance {tolerance:g} m")
    error_axis.set(xlabel="Arc length from trajectory start (m)",
                   ylabel="Aligned point error (m)", title="Representative pair: point error by arc length")
    error_axis.grid(alpha=0.25)
    error_axis.legend()
    fig.suptitle(f"AP: {ap_run.name}\nNative: {native_run.name}", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def table(headers, rows):
    widths = [max(len(str(v)) for v in (header, *(row[i] for row in rows)))
              for i, header in enumerate(headers)]
    border = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(border)
    print("| " + " | ".join(str(v).ljust(widths[i]) for i, v in enumerate(headers)) + " |")
    print(border)
    for row in rows:
        print("| " + " | ".join(str(v).ljust(widths[i]) for i, v in enumerate(row)) + " |")
    print(border)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="?", choices=(*SCENARIOS, "ALL"), default="ALL")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--step-m", type=float, default=1.0)
    parser.add_argument("--lookahead-m", type=float, default=50.0)
    parser.add_argument("--max-start-gap-m", type=float, default=3.0)
    parser.add_argument("--tolerance-m", type=float, default=1.0,
                        help="point error threshold for agreement percentage")
    parser.add_argument("--plot-dir", type=Path, default=ROOT / "ANALYSIS/plots")
    args = parser.parse_args()
    if min(args.step_m, args.lookahead_m, args.max_start_gap_m, args.tolerance_m) <= 0:
        parser.error("step, lookahead, start gap, and tolerance must be positive")
    chosen = SCENARIOS if args.scenario == "ALL" else (args.scenario,)
    rows = []
    plot_paths = []
    problems = []
    for scenario in chosen:
        directory = args.results / scenario
        ap_runs = sorted(directory.glob("run-*-ap"))
        native_runs = sorted(directory.glob("run-*-native"))
        if not ap_runs or not native_runs:
            problems.append(f"{scenario}: AP or native run missing under {directory}")
            continue
        if len(ap_runs) != len(native_runs):
            problems.append(f"{scenario}: AP {len(ap_runs)} runs, native {len(native_runs)} runs; comparing available pairs")
        for index, (ap_run, native_run) in enumerate(zip(ap_runs, native_runs), 1):
            try:
                ap = load_run(ap_run, scenario, "ap")
                native = load_run(native_run, scenario, "native")
                matched = match_frames(ap, native, args.max_start_gap_m)
                compared = [(a, n, gap, result) for a, n, gap in matched
                            if (result := compare_pair(a, n, gap, args.step_m,
                                                       args.lookahead_m, args.tolerance_m))]
                metrics = [item[3] for item in compared]
                if not metrics:
                    raise ValueError("no trajectory pairs with matching start and heading")
                agreement = 100 * sum(m["within_tolerance"] for m in metrics) / sum(
                    m["sample_count"] for m in metrics)
                plot_path = args.plot_dir / scenario / f"pair-{index:02d}.png"
                plot_run(plot_path, scenario, ap_run, native_run,
                         [(a, n, gap) for a, n, gap, _ in compared], metrics,
                         agreement, args.tolerance_m)
                plot_paths.append(plot_path)
                rows.append((scenario, index, len(ap), len(native), len(metrics),
                             f"{agreement:.1f}%",
                             f"{statistics.median(m['shape_rms_m'] for m in metrics):.3f}",
                             f"{percentile([m['shape_p95_m'] for m in metrics], 0.95):.3f}",
                             f"{max(m['shape_max_m'] for m in metrics):.3f}",
                             f"{statistics.median(m['start_gap_m'] for m in metrics):.3f}",
                             f"{statistics.median(m['common_arc_m'] for m in metrics):.1f}"))
            except (OSError, ValueError, KeyError, TypeError) as error:
                problems.append(f"{scenario} pair {index}: {error}")
    print("Arc-length trajectory shape comparison (metres)")
    print(f"Resample {args.step_m:g} m; lookahead <= {args.lookahead_m:g} m; start gap <= {args.max_start_gap_m:g} m")
    print(f"Agreement = sampled points with aligned error <= {args.tolerance_m:g} m / all compared points * 100")
    table(("Scenario", "Pair", "AP msgs", "Native msgs", "Matched", "Agreement", "Median RMS", "P95", "Max", "Start gap", "Arc m"), rows)
    if plot_paths:
        print("\nTrajectory plots:")
        for path in plot_paths:
            print(f"  {path}")
    if problems:
        print("\nMissing or uncomparable data:")
        for problem in problems:
            print(f"  {problem}")
    return 0 if rows and not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
