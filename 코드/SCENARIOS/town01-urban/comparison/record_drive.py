#!/usr/bin/env python3
"""Record moving-ego trajectory frames with contemporaneous scenario inputs."""

import argparse
import json
import math
import time
from pathlib import Path

import rclpy
from autoware_perception_msgs.msg import PredictedObjects, TrafficLightElement, TrafficLightGroupArray
from autoware_planning_msgs.msg import Trajectory
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile, ReliabilityPolicy

FULL_POINT_FIELDS = [
    "x_m", "y_m", "z_m", "qx", "qy", "qz", "qw",
    "longitudinal_velocity_mps", "lateral_velocity_mps",
    "acceleration_mps2", "heading_rate_rps",
    "front_wheel_angle_rad", "rear_wheel_angle_rad", "time_from_start_s",
]


def full_point(point):
    pose = point.pose
    elapsed = point.time_from_start
    return [
        pose.position.x, pose.position.y, pose.position.z,
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w,
        point.longitudinal_velocity_mps, point.lateral_velocity_mps,
        point.acceleration_mps2, point.heading_rate_rps,
        point.front_wheel_angle_rad, point.rear_wheel_angle_rad,
        elapsed.sec + elapsed.nanosec * 1e-9,
    ]


def stamp(message):
    return message.sec + message.nanosec * 1e-9


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--duration", type=float, default=75.0)
    parser.add_argument("--signals-optional", action="store_true",
                        help="record an empty signal state when no signal publisher exists")
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be positive")
    rclpy.init()
    node = rclpy.create_node("town01_moving_trajectory_recorder")
    qos = QoSProfile(depth=20, reliability=ReliabilityPolicy.RELIABLE)
    latest = {"ego": None,
              "signals": {"colors": {}, "received_ns": None} if args.signals_optional else None,
              "objects": None}
    counts = {"trajectory": 0, "recorded": 0}

    def on_ego(msg):
        p = msg.pose.pose.position
        v = msg.twist.twist.linear
        latest["ego"] = {
            "x": p.x, "y": p.y, "speed_mps": math.hypot(v.x, v.y),
            "stamp_s": stamp(msg.header.stamp), "received_ns": time.monotonic_ns(),
        }

    def on_signals(msg):
        colors = {}
        for group in msg.traffic_light_groups:
            if group.elements:
                color = group.elements[0].color
                colors[str(group.traffic_light_group_id)] = {
                    TrafficLightElement.RED: "RED",
                    TrafficLightElement.GREEN: "GREEN",
                    TrafficLightElement.AMBER: "YELLOW",
                }.get(color, str(color))
        latest["signals"] = {"colors": colors, "received_ns": time.monotonic_ns()}

    def on_objects(msg):
        latest["objects"] = {
            "items": [{
                "id": int(obj.object_id.uuid[0]),
                "class": int(obj.classification[0].label) if obj.classification else 0,
                "x": obj.kinematics.initial_pose_with_covariance.pose.position.x,
                "y": obj.kinematics.initial_pose_with_covariance.pose.position.y,
            } for obj in msg.objects],
            "received_ns": time.monotonic_ns(),
        }

    with args.output.open("w") as output:
        def on_trajectory(msg):
            counts["trajectory"] += 1
            if not msg.points or any(latest[key] is None for key in latest):
                return
            received_ns = time.monotonic_ns()
            record = {
                "received_ns": received_ns,
                "frame_id": msg.header.frame_id,
                "stamp_s": stamp(msg.header.stamp),
                "ego": latest["ego"],
                "signals": latest["signals"],
                "objects": latest["objects"],
                "points": [[p.pose.position.x, p.pose.position.y] for p in msg.points],
                "velocities_mps": [p.longitudinal_velocity_mps for p in msg.points],
                "full_point_fields": FULL_POINT_FIELDS,
                "full_points": [full_point(p) for p in msg.points],
            }
            output.write(json.dumps(record, separators=(",", ":")) + "\n")
            counts["recorded"] += 1
            output.flush()

        subscriptions = [
            node.create_subscription(Odometry, "/localization/kinematic_state", on_ego, qos),
            node.create_subscription(PredictedObjects,
                "/perception/object_recognition/objects", on_objects, qos),
            node.create_subscription(Trajectory, "/planning/scenario_planning/trajectory",
                on_trajectory, qos),
        ]
        if not args.signals_optional:
            subscriptions.append(node.create_subscription(
                TrafficLightGroupArray,
                "/perception/traffic_light_recognition/traffic_signals", on_signals, qos))
        deadline = time.monotonic() + args.duration
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        output.flush()
    print(json.dumps(counts), flush=True)
    assert subscriptions
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
