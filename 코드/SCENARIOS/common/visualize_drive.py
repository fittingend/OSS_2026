#!/usr/bin/env python3
"""Show the measured ego odometry, speed, and traveled path in RViz."""

import argparse
import copy
import math

import rclpy
from rclpy.executors import ExternalShutdownException
from geometry_msgs.msg import Point
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from tier4_planning_msgs.msg import VelocityLimit
from visualization_msgs.msg import Marker, MarkerArray


def color(marker, red, green, blue, alpha=1.0):
    marker.color.r = red
    marker.color.g = green
    marker.color.b = blue
    marker.color.a = alpha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--marker-topic", required=True)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--show-speed", action="store_true")
    parser.add_argument("--status-topic")
    parser.add_argument("--status-max-mps", type=float)
    parser.add_argument("--publish-limit-mps", type=float)
    args = parser.parse_args()
    if bool(args.status_topic) != (args.status_max_mps is not None):
        parser.error("--status-topic and --status-max-mps must be given together")
    if args.publish_limit_mps is not None and (
            not math.isfinite(args.publish_limit_mps) or args.publish_limit_mps <= 0):
        parser.error("--publish-limit-mps must be a positive finite value")

    rclpy.init()
    node = rclpy.create_node("ego_visualizer")
    odom_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
    marker_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                            durability=DurabilityPolicy.TRANSIENT_LOCAL)
    publisher = node.create_publisher(MarkerArray, args.marker_topic, marker_qos)
    latest = None
    history = []
    reset_pending = True

    def on_odom(message):
        nonlocal latest, reset_pending
        latest = message
        position = message.pose.pose.position
        point = Point(x=position.x, y=position.y, z=position.z + 0.4)
        # A new repeat teleports the simulator from the previous goal to its
        # start pose. Do not draw that reset as part of the driven path.
        if history and math.hypot(point.x - history[-1].x,
                                  point.y - history[-1].y) > 5.0:
            history.clear()
            reset_pending = True
        if not history or math.hypot(point.x - history[-1].x,
                                     point.y - history[-1].y) >= 0.25:
            history.append(point)
            if len(history) > 2000:
                del history[:1000]

    node.create_subscription(Odometry, "/localization/kinematic_state",
                             on_odom, odom_qos)

    if args.publish_limit_mps is not None:
        limit_pub = node.create_publisher(
            VelocityLimit, "/planning/scenario_planning/max_velocity_default",
            marker_qos)

        def publish_limit():
            limit = VelocityLimit()
            limit.stamp = node.get_clock().now().to_msg()
            limit.max_velocity = args.publish_limit_mps
            limit.sender = "town06_scenario_limit"
            limit_pub.publish(limit)

        # Autoware's RViz velocity control publishes when the value is applied.
        # Wait for DDS discovery before this automatic one-shot publication.
        def publish_limit_when_matched():
            if limit_pub.get_subscription_count() > 0:
                publish_limit()
                limit_timer.cancel()

        limit_timer = node.create_timer(0.1, publish_limit_when_matched)

    if args.status_topic:
        operator_limit_mps = None
        published_status_mps = None
        status_pub = node.create_publisher(VelocityLimit, args.status_topic, marker_qos)

        def on_operator_limit(message):
            nonlocal operator_limit_mps
            if math.isfinite(message.max_velocity) and message.max_velocity >= 0.0:
                if operator_limit_mps != message.max_velocity:
                    operator_limit_mps = message.max_velocity
                    publish_status()

        node.create_subscription(
            VelocityLimit, "/planning/scenario_planning/max_velocity_default",
            on_operator_limit, marker_qos)

        def publish_status():
            nonlocal published_status_mps
            effective_max_mps = min(args.status_max_mps, operator_limit_mps) \
                if operator_limit_mps is not None else args.status_max_mps
            if effective_max_mps == published_status_mps:
                return
            limit = VelocityLimit()
            limit.stamp = node.get_clock().now().to_msg()
            limit.max_velocity = effective_max_mps
            limit.sender = "urban_velocity_status"
            status_pub.publish(limit)
            published_status_mps = effective_max_mps

        publish_status()

    def publish():
        nonlocal reset_pending
        if latest is None:
            return
        stamp = node.get_clock().now().to_msg()
        markers = MarkerArray()
        if reset_pending:
            clear = Marker()
            clear.header.frame_id = "map"
            clear.header.stamp = stamp
            clear.action = Marker.DELETEALL
            markers.markers.append(clear)
            reset_pending = False

        arrow = Marker()
        arrow.header.frame_id = "map"
        arrow.header.stamp = stamp
        arrow.ns = args.namespace
        arrow.id = 1
        arrow.type = Marker.ARROW
        arrow.action = Marker.ADD
        arrow.pose = copy.deepcopy(latest.pose.pose)
        arrow.pose.position.z += 1.2
        arrow.scale.x = 5.0
        arrow.scale.y = 2.0
        arrow.scale.z = 1.0
        color(arrow, 1.0, 0.1, 0.05)
        markers.markers.append(arrow)

        trail = Marker()
        trail.header.frame_id = "map"
        trail.header.stamp = stamp
        trail.ns = args.namespace
        trail.id = 2
        trail.type = Marker.LINE_STRIP
        trail.action = Marker.ADD
        trail.pose.orientation.w = 1.0
        trail.scale.x = 0.35
        color(trail, 0.05, 0.9, 1.0)
        trail.points = history
        markers.markers.append(trail)

        if args.show_speed:
            speed = Marker()
            speed.header.frame_id = "map"
            speed.header.stamp = stamp
            speed.ns = args.namespace
            speed.id = 3
            speed.type = Marker.TEXT_VIEW_FACING
            speed.action = Marker.ADD
            speed.pose = copy.deepcopy(latest.pose.pose)
            speed.pose.position.z += 3.0
            speed.scale.z = 1.0
            speed.text = f"{abs(latest.twist.twist.linear.x) * 3.6:.1f} km/h"
            color(speed, 1.0, 1.0, 1.0)
            markers.markers.append(speed)

        publisher.publish(markers)

    node.create_timer(0.1, publish)
    try:
        rclpy.spin(node)
    except ExternalShutdownException:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
