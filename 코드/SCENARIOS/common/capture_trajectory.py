#!/usr/bin/env python3
"""Save one nonempty trajectory as JSON after a route and scenario are ready."""

import argparse
import json
from pathlib import Path

import rclpy
from autoware_planning_msgs.msg import Trajectory
from rclpy.qos import QoSProfile, ReliabilityPolicy

TOPIC = "/planning/scenario_planning/trajectory"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node("plaa_trajectory_capture")
    found = []

    def receive(msg):
        if msg.points and not found:
            found.append({
                "stamp_sec": msg.header.stamp.sec,
                "stamp_nsec": msg.header.stamp.nanosec,
                "frame_id": msg.header.frame_id,
                "points": [[p.pose.position.x, p.pose.position.y] for p in msg.points],
            })

    subscription = node.create_subscription(
        Trajectory, TOPIC, receive,
        QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE))
    import time
    deadline = time.monotonic() + args.timeout
    while not found and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    if not found:
        raise RuntimeError(f"No nonempty trajectory received on {TOPIC}")
    assert subscription is not None
    args.output.write_text(json.dumps(found[0], ensure_ascii=False, indent=2) + "\n")
    print(args.output)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
