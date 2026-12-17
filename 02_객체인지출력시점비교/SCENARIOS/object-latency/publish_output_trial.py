#!/usr/bin/env python3
"""Publish baseline, 10 Hz obstacle stream, and clear phases for output timing."""

import argparse
import json
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("HWY-03",))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--start-file", type=Path, required=True)
    parser.add_argument("--first-input-file", type=Path)
    parser.add_argument("--trigger-x", type=float, required=True)
    parser.add_argument("--trigger-timeout", type=float, default=60.0)
    parser.add_argument("--active", type=float, default=20.0)
    parser.add_argument("--clear", type=float, default=5.0)
    args = parser.parse_args()
    if min(args.trigger_timeout, args.active, args.clear) <= 0:
        parser.error("all durations must be positive")
    spec = json.loads(args.config.read_text())[args.scenario]

    import rclpy
    from autoware_perception_msgs.msg import (
        ObjectClassification, PredictedObject, PredictedObjects, Shape)
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from nav_msgs.msg import Odometry
    rclpy.init()
    node = rclpy.create_node("object_output_trial_injector")
    qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
    objects_pub = node.create_publisher(
        PredictedObjects, "/perception/object_recognition/objects", qos)
    ego = [None]

    def on_odom(msg):
        ego[0] = msg

    odom_sub = node.create_subscription(Odometry, "/localization/kinematic_state", on_odom, qos)
    def make_objects(stamp):
        msg = PredictedObjects()
        msg.header.frame_id = "map"
        msg.header.stamp = stamp
        for source in spec["objects"]:
            obj = PredictedObject()
            obj.object_id.uuid = [source["id"]] + [0] * 15
            obj.existence_probability = 1.0
            label = ObjectClassification()
            label.label = getattr(ObjectClassification, source["class"])
            label.probability = 1.0
            obj.classification = [label]
            pose = obj.kinematics.initial_pose_with_covariance.pose
            pose.position.x = source["x"]
            pose.position.y = source["y"]
            pose.orientation.w = 1.0
            obj.shape.type = Shape.BOUNDING_BOX
            obj.shape.dimensions.x = source["length"]
            obj.shape.dimensions.y = source["width"]
            obj.shape.dimensions.z = 1.6
            msg.objects.append(obj)
        return msg

    try:
        deadline = time.monotonic() + 30.0
        while objects_pub.get_subscription_count() == 0 and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
        if objects_pub.get_subscription_count() == 0:
            raise RuntimeError("no subscriber for PredictedObjects")
        while not args.start_file.exists():
            # Native planning needs an explicit empty object stream before engagement.
            stamp = node.get_clock().now().to_msg()
            empty = PredictedObjects()
            empty.header.frame_id = "map"
            empty.header.stamp = stamp
            objects_pub.publish(empty)
            time.sleep(0.05)
        start = time.monotonic()
        tick = 0
        previous_phase = None
        active_start = None
        first_active_published = False
        while True:
            rclpy.spin_once(node, timeout_sec=0.0)
            now = time.monotonic()
            if active_start is None and ego[0] is not None and ego[0].pose.pose.position.x >= args.trigger_x:
                active_start = now
            if active_start is None and now - start > args.trigger_timeout:
                raise RuntimeError(f"vehicle did not reach trigger x={args.trigger_x}")
            if active_start is not None and now >= active_start + args.active + args.clear:
                break
            phase = ("baseline" if active_start is None else
                     "active" if now < active_start + args.active else "clear")
            if phase != previous_phase:
                phase_event = {"event": "phase", "phase": phase,
                               "mono_ns": time.monotonic_ns()}
                if ego[0] is not None:
                    phase_event["ego_x"] = ego[0].pose.pose.position.x
                    phase_event["ego_speed_mps"] = ego[0].twist.twist.linear.x
                print(json.dumps(phase_event), flush=True)
                previous_phase = phase
            stamp = node.get_clock().now().to_msg()
            if phase == "active":
                msg = make_objects(stamp)
            else:
                msg = PredictedObjects()
                msg.header.frame_id = "map"
                msg.header.stamp = stamp
            publish_ns = time.monotonic_ns()
            if phase == "active" and not first_active_published:
                if args.first_input_file:
                    marker = args.first_input_file.with_suffix(".tmp")
                    marker.write_text(json.dumps({"first_input_publish_mono_ns": publish_ns,
                                                  "stamp_sec": stamp.sec,
                                                  "stamp_nsec": stamp.nanosec}) + "\n")
                    marker.replace(args.first_input_file)
                first_active_published = True
            objects_pub.publish(msg)
            print(json.dumps({"event": "object_publish", "phase": phase,
                              "stamp_sec": stamp.sec, "stamp_nsec": stamp.nanosec,
                              "id0": int(msg.objects[0].object_id.uuid[0]) if msg.objects else 0,
                              "count": len(msg.objects),
                              "injector_pub_start_mono_ns": publish_ns}), flush=True)
            tick += 1
            time.sleep(max(0.0, start + tick * 0.1 - time.monotonic()))
        print(json.dumps({"event": "trial_complete", "mono_ns": time.monotonic_ns(),
                          "messages": tick}), flush=True)
    finally:
        node.destroy_subscription(odom_sub)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
