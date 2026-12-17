#!/usr/bin/env python3
"""Save one trajectory frequency plot per evaluation scenario."""

import argparse
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from trajectory_period import SCENARIOS, read_stamps, run_folders, valid_intervals

TARGET_HZ = 8.0


def plot_scenario(scenario: str, output: Path) -> tuple[int, int]:
    runs = []
    all_frequencies = []
    all_intervals = []
    for run in run_folders(scenario):
        try:
            stamps, _ = read_stamps(run)
        except (OSError, ValueError, KeyError):
            continue
        if len(stamps) < 2:
            continue
        intervals, _ = valid_intervals(run, scenario, stamps)
        if not intervals:
            continue
        times = [(end - stamps[0]) / 1e9 for end, _ in intervals]
        frequencies = [1e9 / interval for _, interval in intervals]
        runs.append((times, frequencies))
        all_frequencies.extend(frequencies)
        all_intervals.extend(interval for _, interval in intervals)

    if not runs:
        fig, ax = plt.subplots(figsize=(10, 4.5), layout="constrained")
        ax.axis("off")
        ax.set_title(f"{scenario} | Trajectory output frequency", fontsize=16, weight="bold")
        ax.text(0.5, 0.5, "No trajectory timestamp records available",
                transform=ax.transAxes, ha="center", va="center", fontsize=14,
                color="#5a6473")
    else:
        fig, (ax, hist) = plt.subplots(
            1, 2, figsize=(13, 5), gridspec_kw={"width_ratios": (3.5, 1)},
            layout="constrained")
        for times, frequencies in runs:
            ax.scatter(times, frequencies, s=8, alpha=0.32, color="#2563a6",
                       linewidths=0, rasterized=True)
        ax.axhline(TARGET_HZ, color="#b45309", linestyle="--", linewidth=1.5,
                   label=f"{TARGET_HZ:g} Hz target")
        ax.set_title(f"{scenario} | Trajectory output frequency", fontsize=16, weight="bold")
        ax.set_xlabel("Elapsed time in each run (s)")
        ax.set_ylabel("Frequency from consecutive headers (Hz)")
        ax.set_ylim(0, max(11, math.ceil(max(all_frequencies) + 1)))
        ax.grid(alpha=0.22)
        ax.legend(loc="lower right", frameon=False)
        average_hz = 1e9 / statistics.mean(all_intervals)
        std_hz = statistics.pstdev(all_frequencies)
        ax.text(0.02, 0.97,
                f"Runs: {len(runs)}   Intervals: {len(all_intervals):,}\n"
                f"Rate: {average_hz:.3f} Hz   SD: {std_hz:.3f} Hz",
                transform=ax.transAxes, ha="left", va="top", fontsize=10,
                bbox={"facecolor": "white", "edgecolor": "#ccd3dd", "alpha": 0.92})

        hist.hist(all_frequencies, bins=32, orientation="horizontal",
                  color="#90b9dc", edgecolor="white")
        hist.axhline(TARGET_HZ, color="#b45309", linestyle="--", linewidth=1.5)
        hist.set_title("Distribution", fontsize=11)
        hist.set_xlabel("Intervals")
        hist.set_ylim(ax.get_ylim())
        hist.grid(axis="y", alpha=0.22)
        hist.tick_params(axis="y", labelleft=False)

    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)
    return len(runs), len(all_intervals)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=Path(__file__).resolve().parent / "plots")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for scenario in SCENARIOS:
        output = args.output_dir / f"{scenario}-frequency.png"
        runs, intervals = plot_scenario(scenario, output)
        print(f"{output}: {runs} runs, {intervals} intervals")


if __name__ == "__main__":
    main()
