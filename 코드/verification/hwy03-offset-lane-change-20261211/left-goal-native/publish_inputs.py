#!/usr/bin/env python3
"""Publish Town06 scenario perception objects in the map frame."""

import argparse
import json
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("HWY-01", "HWY-02", "HWY-03"))
    parser.add_argument("--duration", type=float, default=70.0)
    parser.add_argument("--rate", type=float, default=40.0)
    parser.add_argument("--hold", action="store_true",
                        help="keep scenario objects present until the stack stops")
    args = parser.parse_args()
    if args.duration <= 0 or args.rate <= 0:
        parser.error("duration and rate must be positive")
    spec = json.loads(Path(__file__).with_name("scenarios.json").read_text())[args.scenario]

    import rclpy
    from autoware_perception_msgs.msg import (
        ObjectClassification, PredictedObject, PredictedObjects, Shape)
    from rclpy.qos import QoSProfile, ReliabilityPolicy

    rclpy.init()
    node = rclpy.create_node("town06_object_injector")
    publisher = node.create_publisher(
        PredictedObjects, "/perception/object_recognition/objects",
        QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE))
    deadline = time.monotonic() + 20.0
    while publisher.get_subscription_count() == 0 and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    if publisher.get_subscription_count() == 0:
        raise RuntimeError("no subscriber for PredictedObjects")

    start = time.monotonic()
    tick = 0
    try:
        while args.hold or time.monotonic() - start < args.duration:
            elapsed = time.monotonic() - start
            msg = PredictedObjects()
            msg.header.frame_id = "map"
            msg.header.stamp = node.get_clock().now().to_msg()
            for source in spec["objects"]:
                obj = PredictedObject()
                obj.object_id.uuid = [source["id"]] + [0] * 15
                obj.existence_probability = 1.0
                label = ObjectClassification()
                label.label = getattr(ObjectClassification, source["class"])
                label.probability = 1.0
                obj.classification = [label]
                pose = obj.kinematics.initial_pose_with_covariance.pose
                pose.position.x = source["x"] + source["vx"] * elapsed
                pose.position.y = source["y"]
                pose.orientation.w = 1.0
                obj.kinematics.initial_twist_with_covariance.twist.linear.x = source["vx"]
                obj.shape.type = Shape.BOUNDING_BOX
                obj.shape.dimensions.x = source["length"]
                obj.shape.dimensions.y = source["width"]
                obj.shape.dimensions.z = 1.6
                msg.objects.append(obj)
            publisher.publish(msg)
            if tick == 0:
                print(json.dumps({"event": "objects_started", "scenario": args.scenario,
                                  "count": len(msg.objects), "stamp_sec": msg.header.stamp.sec,
                                  "stamp_nsec": msg.header.stamp.nanosec,
                                  "mono_ns": time.monotonic_ns()}), flush=True)
            tick += 1
            time.sleep(max(0.0, start + tick / args.rate - time.monotonic()))
        if not args.hold:
            clear = PredictedObjects()
            clear.header.frame_id = "map"
            clear.header.stamp = node.get_clock().now().to_msg()
            publisher.publish(clear)
            print(json.dumps({"event": "objects_cleared", "scenario": args.scenario,
                              "messages": tick}), flush=True)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
