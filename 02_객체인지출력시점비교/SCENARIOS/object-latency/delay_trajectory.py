#!/usr/bin/env python3
"""Hold the first obstacle stop trajectory until a random input-to-output target."""

import argparse
from collections import deque
import json
from pathlib import Path
import random
import time


SOURCE = "/planning/scenario_planning/trajectory"
DELAYED = "/planning/scenario_planning/trajectory_delayed"
HAZARD_X, HAZARD_Y = 260.0, -248.2


def is_stop_at_hazard(msg):
    points = msg.points[:-1] if len(msg.points) > 1 else msg.points
    if not points:
        return False
    point = min(points, key=lambda p: (p.pose.position.x - HAZARD_X) ** 2 +
                (p.pose.position.y - HAZARD_Y) ** 2)
    return ((point.pose.position.x - HAZARD_X) ** 2 +
            (point.pose.position.y - HAZARD_Y) ** 2 <= 36 and
            point.longitudinal_velocity_mps <= 0.2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-ms", type=float, required=True,
                        help="minimum desired first input to first stop output time")
    parser.add_argument("--max-ms", type=float, required=True)
    parser.add_argument("--first-input-file", type=Path, required=True)
    parser.add_argument("--duration", type=float, required=True)
    args = parser.parse_args()
    if args.min_ms < 0 or args.max_ms < args.min_ms or args.duration <= 0:
        parser.error("require 0 <= min-ms <= max-ms and duration > 0")

    import rclpy
    from autoware_planning_msgs.msg import Trajectory
    from rclpy.qos import QoSProfile, ReliabilityPolicy

    seed = time.time_ns()
    rng = random.Random(seed)
    pending = deque()
    sequence = 0
    first_stop_queued = False
    rclpy.init()
    node = rclpy.create_node("object_output_trajectory_delay")
    qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE)
    publisher = node.create_publisher(Trajectory, DELAYED, qos)

    def on_trajectory(msg):
        nonlocal sequence, first_stop_queued
        received_ns = time.monotonic_ns()
        sequence += 1
        first_input_ns = None
        target_ms = None
        if not first_stop_queued and args.first_input_file.exists():
            try:
                first_input_ns = int(json.loads(args.first_input_file.read_text())
                                     ["first_input_publish_mono_ns"])
            except (OSError, ValueError, KeyError):
                first_input_ns = None
            if first_input_ns is not None and received_ns >= first_input_ns and is_stop_at_hazard(msg):
                target_ms = rng.uniform(args.min_ms, args.max_ms)
                first_stop_queued = True
        due_ns = max(received_ns, first_input_ns + round(target_ms * 1e6)) if target_ms is not None else received_ns
        pending.append((due_ns, sequence, received_ns, first_input_ns,
                        target_ms, msg))

    subscription = node.create_subscription(Trajectory, SOURCE, on_trajectory, qos)
    print(json.dumps({"event": "relay_ready", "mono_ns": time.monotonic_ns(),
                      "source_topic": SOURCE, "output_topic": DELAYED,
                      "target_min_ms": args.min_ms, "target_max_ms": args.max_ms,
                      "seed": seed}), flush=True)
    deadline = time.monotonic() + args.duration
    try:
        while time.monotonic() < deadline or pending:
            now_ns = time.monotonic_ns()
            timeout = min(0.005, max(0.0, (pending[0][0] - now_ns) / 1e9)) if pending else 0.005
            if time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=timeout)
            elif timeout:
                time.sleep(timeout)
            now_ns = time.monotonic_ns()
            while pending and pending[0][0] <= now_ns:
                due_ns, seq, received_ns, first_input_ns, target_ms, msg = pending.popleft()
                published_ns = time.monotonic_ns()
                publisher.publish(msg)
                print(json.dumps({"event": "trajectory_relay_publish", "sequence": seq,
                                  "stamp_sec": msg.header.stamp.sec,
                                  "stamp_nsec": msg.header.stamp.nanosec,
                                  "relay_recv_mono_ns": received_ns,
                                  "relay_publish_mono_ns": published_ns,
                                  "first_input_publish_mono_ns": first_input_ns,
                                  "target_first_response_ms": round(target_ms, 3) if target_ms is not None else None,
                                  "raw_elapsed_ms": round((received_ns - first_input_ns) / 1e6, 3)
                                  if target_ms is not None else None,
                                  "requested_delay_ms": round(max(0, (due_ns - received_ns) / 1e6), 3)
                                  if target_ms is not None else 0,
                                  "actual_delay_ms": round((published_ns - received_ns) / 1e6, 3)}),
                      flush=True)
                now_ns = time.monotonic_ns()
    finally:
        node.destroy_subscription(subscription)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
