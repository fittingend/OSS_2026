#!/usr/bin/env python3
"""Record every final trajectory and ego pose as JSON lines in the Control container."""

import argparse
import json
import time


TOPIC = "/planning/scenario_planning/trajectory"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, required=True)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be positive")

    import rclpy
    from autoware_planning_msgs.msg import Trajectory
    from nav_msgs.msg import Odometry
    from rclpy.qos import QoSProfile, ReliabilityPolicy

    rclpy.init()
    node = rclpy.create_node("trajectory_shape_recorder")
    qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE)

    def on_trajectory(msg):
        print(json.dumps({
            "event": "trajectory_recv", "mono_ns": time.monotonic_ns(),
            "stamp_sec": msg.header.stamp.sec,
            "stamp_nsec": msg.header.stamp.nanosec,
            "frame_id": msg.header.frame_id,
            "points": [[p.pose.position.x, p.pose.position.y,
                        p.longitudinal_velocity_mps] for p in msg.points],
        }), flush=True)

    def on_odometry(msg):
        pose = msg.pose.pose.position
        print(json.dumps({
            "event": "ego_odom", "mono_ns": time.monotonic_ns(),
            "x": pose.x, "y": pose.y,
            "speed_mps": msg.twist.twist.linear.x,
        }), flush=True)

    trajectory_sub = node.create_subscription(Trajectory, TOPIC, on_trajectory, qos)
    odom_sub = node.create_subscription(Odometry, "/localization/kinematic_state",
                                        on_odometry, qos)
    print(json.dumps({"event": "recorder_ready", "mono_ns": time.monotonic_ns(),
                      "trajectory_topic": TOPIC}), flush=True)
    try:
        deadline = time.monotonic() + args.duration
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        node.destroy_subscription(trajectory_sub)
        node.destroy_subscription(odom_sub)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
