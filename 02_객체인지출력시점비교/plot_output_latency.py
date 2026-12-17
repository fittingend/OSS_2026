#!/usr/bin/env python3
"""Plot verified HWY-03 output delays by target."""
import json
from collections import defaultdict
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from compare_output_latency import DEFAULT_RESULTS


def main():
    groups = defaultdict(list)
    for path in sorted(DEFAULT_RESULTS.glob("run-*/first-valid-detection.json")):
        detection = json.loads(path.read_text())
        if detection["verified"] and detection["delay_ms"] is not None:
            metadata = json.loads((path.parent / "metadata.json").read_text())
            groups[metadata["target"]].append(detection["delay_ms"])
    if not groups:
        raise SystemExit("No verified HWY-03 trials.")
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for target, values in sorted(groups.items()):
        label = f"{target.upper()}  mean {mean(values):.2f} ms"
        ax.plot(range(1, len(values) + 1), values, marker="o", label=label)
    ax.set(title="HWY-03 | First stop trajectory after obstacle input",
           xlabel="Verified trial within each series", ylabel="Delay (ms)", ylim=(0, None))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    output = DEFAULT_RESULTS.parents[1] / "plots/HWY-03-latency.png"
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output, dpi=160)
    print(output)


if __name__ == "__main__":
    main()
