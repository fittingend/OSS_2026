#!/usr/bin/env python3
"""Record actual odometry speed and generated trajectory speed during a drive."""

import argparse
import csv
import json
import math
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=45.0)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--trajectory-csv", type=Path)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be positive")

    import rclpy
    from autoware_planning_msgs.msg import Trajectory
    from nav_msgs.msg import Odometry

    rclpy.init()
    node = rclpy.create_node("plaa_drive_monitor")
    rows = []
    trajectory_count = 0
    trajectory_rows = []
    max_trajectory_kph = 0.0

    def on_odom(msg):
        p = msg.pose.pose.position
        v = msg.twist.twist.linear
        rows.append((time.monotonic_ns(), msg.header.stamp.sec,
                     msg.header.stamp.nanosec, p.x, p.y,
                     math.hypot(v.x, v.y) * 3.6))

    def on_trajectory(msg):
        nonlocal trajectory_count, max_trajectory_kph
        trajectory_count += 1
        trajectory_rows.append((time.monotonic_ns(), msg.header.stamp.sec,
                                msg.header.stamp.nanosec, len(msg.points)))
        if msg.points:
            max_trajectory_kph = max(
                max_trajectory_kph,
                max(abs(p.longitudinal_velocity_mps) * 3.6 for p in msg.points))

    subs = [
        node.create_subscription(Odometry, "/localization/kinematic_state", on_odom, 10),
        node.create_subscription(Trajectory, "/planning/scenario_planning/trajectory", on_trajectory, 10),
    ]
    deadline = time.monotonic() + args.duration
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    if not rows:
        raise RuntimeError("no odometry samples received")
    with args.csv.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("mono_ns", "stamp_sec", "stamp_nsec", "x", "y", "speed_kph"))
        writer.writerows(rows)
    if args.trajectory_csv:
        with args.trajectory_csv.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("received_ns", "stamp_sec", "stamp_nsec", "point_count"))
            writer.writerows(trajectory_rows)
    result = {
        "odometry_samples": len(rows),
        "trajectory_messages": trajectory_count,
        "max_actual_speed_kph": round(max(row[-1] for row in rows), 3),
        "max_trajectory_speed_kph": round(max_trajectory_kph, 3),
        "displacement_m": round(math.dist(rows[0][3:5], rows[-1][3:5]), 3),
        "travel_distance_m": round(sum(math.dist(a[3:5], b[3:5])
                                       for a, b in zip(rows, rows[1:])), 3),
        "last_speed_kph": round(rows[-1][-1], 3),
        "max_x": round(max(row[3] for row in rows), 3),
        "first_xy": list(rows[0][3:5]),
        "last_xy": list(rows[-1][3:5]),
    }
    args.json.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False), flush=True)
    assert subs


if __name__ == "__main__":
    main()
