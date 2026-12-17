#!/usr/bin/env python3
"""Record every final trajectory received on the common ROS output topic."""

import argparse
import json
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--topic", default="/planning/scenario_planning/trajectory")
    args = parser.parse_args()
    import rclpy
    from autoware_planning_msgs.msg import Trajectory
    from rclpy.qos import QoSProfile, ReliabilityPolicy

    rclpy.init()
    node = rclpy.create_node("object_output_trajectory_recorder")

    def on_trajectory(msg):
        print(json.dumps({
            "event": "trajectory_recv", "mono_ns": time.monotonic_ns(),
            "stamp_sec": msg.header.stamp.sec, "stamp_nsec": msg.header.stamp.nanosec,
            "points": [[point.pose.position.x, point.pose.position.y,
                        point.longitudinal_velocity_mps] for point in msg.points],
        }), flush=True)

    subscription = node.create_subscription(
        Trajectory, args.topic, on_trajectory,
        QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE))
    print(json.dumps({"event": "recorder_ready", "mono_ns": time.monotonic_ns(),
                      "topic": args.topic}), flush=True)
    deadline = time.monotonic() + args.duration
    try:
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        assert subscription is not None
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
