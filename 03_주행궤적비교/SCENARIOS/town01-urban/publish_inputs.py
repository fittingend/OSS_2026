#!/usr/bin/env python3
"""Publish live traffic lights and predicted moving objects for CARLA Town01."""

import argparse
import json
import math
import os
import time
from pathlib import Path


def load_scenario(path: Path, scenario: str) -> dict:
    data = json.loads(path.read_text())
    return data[scenario]


def object_pose(source: dict, elapsed_s: float):
    points = source.get("waypoints", [source["start"], source["end"]])
    segments = []
    for first, second in zip(points, points[1:]):
        dx, dy = second[0] - first[0], second[1] - first[1]
        length = math.hypot(dx, dy)
        if length > 0.0:
            segments.append((first, dx, dy, length))
    if not segments or source["speed_mps"] <= 0.0:
        raise ValueError("object path and speed must be positive")
    remaining = max(elapsed_s, 0.0) * source["speed_mps"]
    for first, dx, dy, length in segments:
        if remaining < length:
            fraction = remaining / length
            return (first[0] + dx * fraction, first[1] + dy * fraction,
                    source["speed_mps"] * dx / length,
                    source["speed_mps"] * dy / length, math.atan2(dy, dx))
        remaining -= length
    _, dx, dy, _ = segments[-1]
    return points[-1][0], points[-1][1], 0.0, 0.0, math.atan2(dy, dx)


def make_objects(sources, elapsed_by_id, stamp):
    from autoware_perception_msgs.msg import (
        ObjectClassification, PredictedObject, PredictedObjects, PredictedPath, Shape
    )
    from geometry_msgs.msg import Pose

    result = PredictedObjects()
    result.header.frame_id = "map"
    result.header.stamp = stamp
    for source in sources:
        if source["id"] not in elapsed_by_id:
            continue
        elapsed = elapsed_by_id[source["id"]]
        x, y, vx, vy, yaw = object_pose(source, elapsed)
        obj = PredictedObject()
        obj.object_id.uuid = [source["id"]] + [0] * 15
        obj.existence_probability = 1.0
        classification = ObjectClassification()
        classification.label = getattr(ObjectClassification, source["class"])
        classification.probability = 1.0
        obj.classification = [classification]
        obj.kinematics.initial_pose_with_covariance.pose.position.x = x
        obj.kinematics.initial_pose_with_covariance.pose.position.y = y
        obj.kinematics.initial_pose_with_covariance.pose.orientation.z = math.sin(yaw / 2.0)
        obj.kinematics.initial_pose_with_covariance.pose.orientation.w = math.cos(yaw / 2.0)
        obj.kinematics.initial_twist_with_covariance.twist.linear.x = vx
        obj.kinematics.initial_twist_with_covariance.twist.linear.y = vy
        prediction = PredictedPath()
        prediction.time_step.sec = 0
        prediction.time_step.nanosec = 500_000_000
        prediction.confidence = 1.0
        for index in range(25):
            px, py, _, _, predicted_yaw = object_pose(source, elapsed + 0.5 * index)
            pose = Pose()
            pose.position.x = px
            pose.position.y = py
            pose.orientation.z = math.sin(predicted_yaw / 2.0)
            pose.orientation.w = math.cos(predicted_yaw / 2.0)
            prediction.path.append(pose)
        obj.kinematics.predicted_paths = [prediction]
        obj.shape.type = Shape.BOUNDING_BOX
        obj.shape.dimensions.x = source["length"]
        obj.shape.dimensions.y = source["width"]
        obj.shape.dimensions.z = source["height"]
        result.objects.append(obj)
    return result


def make_signals(group_colors, stamp):
    from autoware_perception_msgs.msg import (
        TrafficLightElement, TrafficLightGroup, TrafficLightGroupArray
    )

    result = TrafficLightGroupArray()
    result.stamp = stamp
    for group_id, color in group_colors.items():
        element = TrafficLightElement()
        element.color = getattr(TrafficLightElement, color.upper())
        element.shape = TrafficLightElement.CIRCLE
        element.status = TrafficLightElement.SOLID_ON
        element.confidence = 1.0
        group = TrafficLightGroup()
        group.traffic_light_group_id = group_id
        group.elements = [element]
        result.traffic_light_groups.append(group)
    return result


def make_signal_markers(group_colors, stamp):
    """Show the exact signal colors published to the AA input topic."""
    from visualization_msgs.msg import Marker, MarkerArray

    # Town01 traffic-light regulatory elements 29952 and 29981.
    positions = {29952: (323.26, -4.79, 4.0),
                 29981: (348.79, 4.21, 8.0)}
    rgb = {"RED": (1.0, 0.08, 0.05),
           "YELLOW": (1.0, 0.75, 0.05),
           "GREEN": (0.05, 1.0, 0.15)}
    markers = MarkerArray()
    for group_id, color in group_colors.items():
        if group_id not in positions:
            continue
        x, y, z = positions[group_id]
        for offset in (0, 1):
            marker = Marker()
            marker.header.frame_id = "map"
            marker.header.stamp = stamp
            marker.ns = "urban_input_traffic_light"
            marker.id = group_id * 2 + offset
            marker.action = Marker.ADD
            marker.pose.orientation.w = 1.0
            marker.pose.position.x = x
            marker.pose.position.y = y
            marker.pose.position.z = z + (2.0 if offset else 0.0)
            marker.lifetime.nanosec = 500_000_000
            marker.color.r, marker.color.g, marker.color.b = rgb[color]
            marker.color.a = 1.0
            if offset == 0:
                marker.type = Marker.SPHERE
                marker.scale.x = marker.scale.y = marker.scale.z = 1.5
            else:
                marker.type = Marker.TEXT_VIEW_FACING
                marker.scale.z = 1.8
                marker.text = f"INPUT TL {group_id}: {color}"
            markers.markers.append(marker)
    return markers


def make_object_markers(sources, elapsed_by_id, stamp, map_z):
    """Visualize exactly the objects injected into the AA input topic."""
    from geometry_msgs.msg import Point
    from visualization_msgs.msg import Marker, MarkerArray

    markers = MarkerArray()
    for source in sources:
        ident = source["id"]
        for offset in (0, 1, 2):
            marker = Marker()
            marker.header.frame_id = "map"
            marker.header.stamp = stamp
            marker.ns = "urban_scenario_input"
            marker.id = ident * 3 + offset
            if ident not in elapsed_by_id:
                marker.action = Marker.DELETE
                markers.markers.append(marker)
                continue

            elapsed = elapsed_by_id[ident]
            x, y, _, _, yaw = object_pose(source, elapsed)
            marker.action = Marker.ADD
            marker.pose.orientation.w = 1.0
            marker.pose.position.x = x
            marker.pose.position.y = y
            if offset == 0:
                if source["class"] == "PEDESTRIAN":
                    marker.type = Marker.CYLINDER
                    marker.scale.x = 2.2
                    marker.scale.y = 2.2
                    marker.scale.z = 2.2
                    marker.pose.position.z = map_z + 1.1
                    marker.color.r, marker.color.g, marker.color.b = 1.0, 0.75, 0.0
                else:
                    marker.type = Marker.CUBE
                    marker.scale.x = source["length"]
                    marker.scale.y = source["width"]
                    marker.scale.z = source["height"]
                    marker.pose.position.z = map_z + source["height"] / 2.0
                    marker.pose.orientation.z = math.sin(yaw / 2.0)
                    marker.pose.orientation.w = math.cos(yaw / 2.0)
                    marker.color.r, marker.color.g, marker.color.b = 0.0, 0.45, 1.0
            elif offset == 1:
                marker.type = Marker.TEXT_VIEW_FACING
                marker.pose.position.z = map_z + 4.0
                marker.scale.z = 1.0
                marker.text = f'{source["class"]} {ident}'
                marker.color.r, marker.color.g, marker.color.b = 1.0, 1.0, 0.2
            else:
                marker.type = Marker.LINE_STRIP
                marker.pose.position.x = 0.0
                marker.pose.position.y = 0.0
                marker.scale.x = 0.2
                marker.color.r, marker.color.g, marker.color.b = 1.0, 0.65, 0.0
                for index in range(25):
                    px, py, _, _, _ = object_pose(source, elapsed + 0.5 * index)
                    marker.points.append(Point(x=px, y=py, z=map_z + 0.5))
            marker.color.a = 0.95
            markers.markers.append(marker)
    return markers


def event(name, scenario, **values):
    print(json.dumps({"event": name, "scenario": scenario,
                      "mono_ns": time.monotonic_ns(), **values}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("URB-01", "URB-02", "URB-03"))
    parser.add_argument("--config", type=Path,
                        default=Path(__file__).with_name("scenarios.json"))
    parser.add_argument("--duration", type=float, default=120.0)
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--object-count", type=int, default=0)
    parser.add_argument("--object-interval", type=float, default=3.0)
    parser.add_argument("--start-file", type=Path)
    args = parser.parse_args()
    spec = load_scenario(args.config, args.scenario)
    if args.duration <= 0.0:
        parser.error("duration must be positive")

    import rclpy
    from autoware_perception_msgs.msg import PredictedObjects, TrafficLightGroupArray
    from nav_msgs.msg import Odometry
    from rclpy.context import Context
    from sensor_msgs.msg import PointCloud2, PointField
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from visualization_msgs.msg import MarkerArray

    rclpy.init()
    node = rclpy.create_node("urban_scenario_inputs")
    qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
    signal_pub = node.create_publisher(
        TrafficLightGroupArray, "/perception/traffic_light_recognition/traffic_signals", qos)
    signal_marker_pub = node.create_publisher(
        MarkerArray, "/urban/traffic_signal_markers",
        QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                   durability=DurabilityPolicy.TRANSIENT_LOCAL))
    object_pub = node.create_publisher(
        PredictedObjects, os.environ.get("SCENARIO_OBJECT_TOPIC", "/perception/object_recognition/objects"), qos)
    mirror_context = None
    mirror_node = None
    mirror_object_pub = None
    if os.environ.get("SCENARIO_MIRROR_DOMAIN"):
        mirror_context = Context()
        rclpy.init(context=mirror_context,
                   domain_id=int(os.environ["SCENARIO_MIRROR_DOMAIN"]))
        mirror_node = rclpy.create_node("urban_scenario_objects_mirror",
                                        context=mirror_context)
        mirror_object_pub = mirror_node.create_publisher(
            PredictedObjects, "/perception/object_recognition/objects", qos)
    pointcloud_pub = node.create_publisher(
        PointCloud2, "/perception/obstacle_segmentation/pointcloud", qos)
    marker_pub = node.create_publisher(
        MarkerArray, "/urban/scenario_objects",
        QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                   durability=DurabilityPolicy.TRANSIENT_LOCAL))
    ego = None

    def on_odom(message):
        nonlocal ego
        p = message.pose.pose.position
        v = message.twist.twist.linear
        ego = (p.x, p.y, math.hypot(v.x, v.y), p.z)

    odom_sub = node.create_subscription(
        Odometry, "/localization/kinematic_state", on_odom, qos)
    if args.object_count:
        time.sleep(2.0)
    else:
        deadline = time.monotonic() + 20.0
        while (signal_pub.get_subscription_count() == 0 or
               (spec["objects"] and object_pub.get_subscription_count() == 0) or
               (mirror_object_pub and mirror_object_pub.get_subscription_count() == 0)):
            if time.monotonic() >= deadline:
                raise RuntimeError("signal or object topic has no subscriber")
            rclpy.spin_once(node, timeout_sec=0.1)

    started = time.monotonic()
    start_seen = False
    moved = False
    stopped_at_signal = None
    green_announced = False
    object_starts = {}
    cleared_objects = set()
    tick = 0
    object_sent = 0
    next_object_at = None
    event("inputs_started", args.scenario, signal_group_id=spec["signal_group_id"])
    try:
        while args.hold or time.monotonic() - started < args.duration:
            rclpy.spin_once(node, timeout_sec=0.0)
            now = time.monotonic()
            traveled = None
            if ego is not None:
                traveled = math.dist(ego[:2], spec["start"])
                if traveled < 2.0:
                    start_seen = True
                if start_seen and traveled > 3.0:
                    moved = True

            color = "GREEN"
            if spec["signal"] == "red_until_stop_then_green":
                color = "RED"
                if moved and ego is not None and stopped_at_signal is None:
                    distance_to_stop = math.dist(ego[:2], spec["stop_reference"])
                    if (distance_to_stop <= spec["stop_detection_radius_m"] and
                            ego[2] < 0.2):
                        stopped_at_signal = now
                        event("ego_stopped_for_red", args.scenario,
                              x=ego[0], y=ego[1], speed_mps=ego[2])
                if (stopped_at_signal is not None and
                        now - stopped_at_signal >= spec["green_after_stop_s"]):
                    color = "GREEN"
                    if not green_announced:
                        green_announced = True
                        event("signal_green", args.scenario)

            stamp = node.get_clock().now().to_msg()
            colors = {group_id: "GREEN" for group_id in
                      spec.get("additional_signal_group_ids", [])}
            colors[spec["signal_group_id"]] = color
            sparse_ready = bool(args.object_count and args.start_file and args.start_file.exists())
            if sparse_ready and next_object_at is None:
                next_object_at = now
                for source in spec["objects"]:
                    object_starts[source["id"]] = now
            for source in spec["objects"]:
                if (start_seen and traveled is not None and
                        traveled >= source["trigger_travel_m"] and
                        source["id"] not in object_starts):
                    object_starts[source["id"]] = now
                    event("object_started", args.scenario, object_id=source["id"],
                          x=source["start"][0], y=source["start"][1])
            elapsed = {}
            if object_starts:
                for source in spec["objects"]:
                    ident = source["id"]
                    if ident not in object_starts:
                        continue
                    age = now - object_starts[ident]
                    if sparse_ready or age < source.get("lifetime_s", float("inf")):
                        elapsed[ident] = age
                    elif ident not in cleared_objects:
                        cleared_objects.add(ident)
                        event("object_cleared", args.scenario, object_id=ident)
            signal_pub.publish(make_signals(colors, stamp))
            # Native behavior velocity planning waits for this input even when
            # the scenario contains no lidar obstacles. Send an empty cloud to
            # both partitions so they receive the same explicit condition.
            cloud = PointCloud2()
            cloud.header.frame_id = "base_link"
            cloud.header.stamp = stamp
            cloud.height = 1
            cloud.width = 0
            cloud.fields = [PointField(name=name, offset=offset,
                                       datatype=PointField.FLOAT32, count=1)
                            for name, offset in (("x", 0), ("y", 4), ("z", 8), ("intensity", 12))]
            cloud.is_bigendian = False
            cloud.point_step = 16
            cloud.row_step = 0
            cloud.is_dense = True
            pointcloud_pub.publish(cloud)
            pulse = bool(sparse_ready and object_sent < args.object_count and
                         now >= next_object_at)
            objects = make_objects(spec["objects"],
                                   elapsed if not args.object_count or pulse else {}, stamp)
            send_objects = not args.object_count or pulse or not objects.objects
            if send_objects and mirror_object_pub and tick % 2:
                mirror_start_ns = time.monotonic_ns()
                mirror_object_pub.publish(objects)
                mirror_end_ns = time.monotonic_ns()
                publish_start_ns = time.monotonic_ns()
                object_pub.publish(objects)
                publish_end_ns = time.monotonic_ns()
            elif send_objects:
                publish_start_ns = time.monotonic_ns()
                object_pub.publish(objects)
                publish_end_ns = time.monotonic_ns()
                mirror_start_ns = mirror_end_ns = None
                if mirror_object_pub:
                    mirror_start_ns = time.monotonic_ns()
                    mirror_object_pub.publish(objects)
                    mirror_end_ns = time.monotonic_ns()
            if send_objects and objects.objects:
                print(json.dumps({"event": "object_publish", "scenario": args.scenario,
                                  "stamp_sec": stamp.sec, "stamp_nsec": stamp.nanosec,
                                  "id0": int(objects.objects[0].object_id.uuid[0]),
                                  "count": len(objects.objects),
                                  "injector_pub_start_mono_ns": publish_start_ns,
                                  "injector_pub_end_mono_ns": publish_end_ns,
                                  "mirror_pub_start_mono_ns": mirror_start_ns,
                                  "mirror_pub_end_mono_ns": mirror_end_ns}), flush=True)
                if args.object_count:
                    object_sent += 1
                    next_object_at = now + args.object_interval
            signal_marker_pub.publish(make_signal_markers(colors, stamp))
            if spec["objects"]:
                marker_pub.publish(make_object_markers(
                    spec["objects"], elapsed, stamp, ego[3] if ego else 0.0))
            tick += 1
            time.sleep(max(0.0, started + tick / 10.0 - time.monotonic()))
    finally:
        if mirror_node:
            mirror_node.destroy_node()
            rclpy.shutdown(context=mirror_context)
        node.destroy_subscription(odom_sub)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
