#!/usr/bin/env python3
"""Initialize a planning simulator, set a route, and optionally engage."""

import argparse
import math
import time

import rclpy
from autoware_adapi_v1_msgs.srv import ChangeOperationMode, ClearRoute, SetRoutePoints
from autoware_adapi_v1_msgs.msg import OperationModeState
from geometry_msgs.msg import Pose, PoseWithCovarianceStamped
from nav_msgs.msg import Odometry


def call(node, service_type, name, request):
    client = node.create_client(service_type, name)
    if not client.wait_for_service(timeout_sec=20.0):
        raise RuntimeError(f"service unavailable: {name}")
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, timeout_sec=30.0)
    response = future.result()
    if response is None or not response.status.success:
        raise RuntimeError(f"{name}: {response}")
    print(f"{name}: {response.status.message}", flush=True)


def reset_previous_route(node):
    call(node, ChangeOperationMode, "/api/operation_mode/change_to_stop",
         ChangeOperationMode.Request())
    for attempt in range(30):
        try:
            call(node, ClearRoute, "/api/routing/clear_route",
                 ClearRoute.Request())
            return
        except RuntimeError as error:
            if (any(text in str(error).lower() for text in (
                    "not set", "no route", "mission planner is not ready"))):
                return
            if ("route cannot be cleared while it is in use"
                    not in str(error).lower() or attempt == 29):
                raise
            time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-x", type=float, default=-900.0)
    parser.add_argument("--start-y", type=float, default=0.0)
    parser.add_argument("--goal-x", type=float, default=900.0)
    parser.add_argument("--goal-y", type=float, default=0.0)
    parser.add_argument("--yaw-deg", type=float, default=0.0)
    parser.add_argument("--goal-yaw-deg", type=float,
                        help="goal heading; defaults to --yaw-deg")
    parser.add_argument("--engage", action="store_true")
    parser.add_argument("--reset", action="store_true",
                        help="switch to STOP and clear the previous route before a repeat run")
    parser.add_argument("--preview-seconds", type=float, default=0.0,
                        help="pause at the initial pose before setting the route")
    parser.add_argument("--engage-timeouts", nargs="+", type=float,
                        default=[20.0, 20.0, 40.0],
                        help="autonomous availability wait per route attempt, in seconds")
    args = parser.parse_args()
    if args.preview_seconds < 0.0 or not math.isfinite(args.preview_seconds):
        parser.error("--preview-seconds must be a nonnegative finite number")
    if any(value <= 0.0 or not math.isfinite(value) for value in args.engage_timeouts):
        parser.error("--engage-timeouts must contain positive finite numbers")
    rclpy.init()
    node = rclpy.create_node("plaa_scenario_drive_setup")
    try:
        if args.reset:
            reset_previous_route(node)
        stamped = PoseWithCovarianceStamped()
        stamped.header.frame_id = "map"
        stamped.pose.pose.position.x = args.start_x
        stamped.pose.pose.position.y = args.start_y
        stamped.pose.pose.orientation.z = math.sin(math.radians(args.yaw_deg) / 2)
        stamped.pose.pose.orientation.w = math.cos(math.radians(args.yaw_deg) / 2)
        initial_pub = node.create_publisher(PoseWithCovarianceStamped,
                                            "/initialpose3d", 10)
        odom = []
        subscription = node.create_subscription(
            Odometry, "/localization/kinematic_state", odom.append, 10)
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            stamped.header.stamp = node.get_clock().now().to_msg()
            initial_pub.publish(stamped)
            rclpy.spin_once(node, timeout_sec=0.2)
            if odom and math.hypot(odom[-1].pose.pose.position.x - args.start_x,
                                   odom[-1].pose.pose.position.y - args.start_y) < 2.0:
                break
        else:
            raise RuntimeError("simulator did not publish odometry at start pose")
        print(f"initial pose: x={odom[-1].pose.pose.position.x:.1f}, "
              f"y={odom[-1].pose.pose.position.y:.1f}", flush=True)
        node.destroy_subscription(subscription)
        if args.preview_seconds:
            print(f"preview initial pose for {args.preview_seconds:g} s", flush=True)
            time.sleep(args.preview_seconds)

        route = SetRoutePoints.Request()
        route.header.frame_id = "map"
        route.header.stamp = node.get_clock().now().to_msg()
        route.goal = Pose()
        route.goal.position.x = args.goal_x
        route.goal.position.y = args.goal_y
        goal_yaw_deg = args.yaw_deg if args.goal_yaw_deg is None else args.goal_yaw_deg
        route.goal.orientation.z = math.sin(math.radians(goal_yaw_deg) / 2)
        route.goal.orientation.w = math.cos(math.radians(goal_yaw_deg) / 2)
        def set_route():
            route.header.stamp = node.get_clock().now().to_msg()
            try:
                call(node, SetRoutePoints, "/api/routing/set_route_points", route)
            except RuntimeError as error:
                if "The route is already set." not in str(error):
                    raise
                reset_previous_route(node)
                for route_attempt in range(5):
                    time.sleep(1.0)
                    try:
                        call(node, SetRoutePoints, "/api/routing/set_route_points", route)
                        return
                    except RuntimeError as retry_error:
                        if ("The route is already set." not in str(retry_error)
                                or route_attempt == 4):
                            raise

        set_route()

        if args.engage:
            mode_states = []
            mode_subscription = node.create_subscription(
                OperationModeState, "/api/operation_mode/state",
                mode_states.append, 10)
            for attempt, timeout in enumerate(args.engage_timeouts):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    rclpy.spin_once(node, timeout_sec=0.2)
                    if mode_states and mode_states[-1].is_autonomous_mode_available:
                        break
                if mode_states and mode_states[-1].is_autonomous_mode_available:
                    break
                state = mode_states[-1] if mode_states else None
                if attempt == len(args.engage_timeouts) - 1:
                    raise RuntimeError(
                        f"autonomous mode did not become available after "
                        f"{len(args.engage_timeouts)} route attempts; "
                        f"last operation mode state: {state}")
                print(f"autonomous mode unavailable after route attempt {attempt + 1}; "
                      "resetting pose and route", flush=True)
                reset_previous_route(node)
                for _ in range(15):
                    stamped.header.stamp = node.get_clock().now().to_msg()
                    initial_pub.publish(stamped)
                    rclpy.spin_once(node, timeout_sec=0.2)
                set_route()
                mode_states.clear()
            call(node, ChangeOperationMode,
                 "/api/operation_mode/change_to_autonomous",
                 ChangeOperationMode.Request())
            assert mode_subscription
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
