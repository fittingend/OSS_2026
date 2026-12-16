#!/usr/bin/env python3
"""Summarize actual stop and restart events from urban simulator odometry."""

import csv
import json
import math
import sys
from pathlib import Path


def main():
    scenario = sys.argv[1]
    folder = Path(sys.argv[2])
    config = json.loads(Path(__file__).with_name("scenarios.json").read_text())[scenario]
    with (folder / "drive.csv").open(newline="") as stream:
        rows = [{key: float(value) for key, value in row.items()}
                for row in csv.DictReader(stream)]
    if not rows:
        raise RuntimeError("no odometry rows")
    events = []
    for line in (folder / "inputs.log").read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and "event" in event:
            events.append(event)

    first_moving = next((i for i, row in enumerate(rows)
                         if row["speed_kph"] > 2.0), len(rows))
    stops = []
    active = None
    for index, row in enumerate(rows):
        started = index >= first_moving
        traveled = math.dist((row["x"], row["y"]), config["start"])
        goal_distance = math.dist((row["x"], row["y"]), config["goal"])
        intermediate = started and traveled > 5.0 and goal_distance > 8.0
        if intermediate and row["speed_kph"] < 0.7:
            if active is None:
                active = index
        elif active is not None:
            elapsed = (rows[index - 1]["mono_ns"] - rows[active]["mono_ns"]) / 1e9
            if elapsed >= 0.4:
                stopped_row = rows[active]
                resumed = any(point["speed_kph"] > 2.0 for point in rows[index:])
                stops.append({"x": round(stopped_row["x"], 3),
                              "y": round(stopped_row["y"], 3),
                              "time_s": round((stopped_row["mono_ns"] - rows[0]["mono_ns"]) / 1e9, 3),
                              "duration_s": round(elapsed, 3),
                              "resumed": resumed})
            active = None
    result = {
        "scenario": scenario,
        "goal_error_m": round(math.dist((rows[-1]["x"], rows[-1]["y"]), config["goal"]), 3),
        "intermediate_stops": stops,
        "stopped_then_restarted": any(stop["resumed"] for stop in stops),
        "input_events": events,
    }
    (folder / "analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
