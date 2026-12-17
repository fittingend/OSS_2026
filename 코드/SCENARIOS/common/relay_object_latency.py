#!/usr/bin/env python3
"""Publish one object input to AP and native domains with separate send timestamps."""

import argparse
import json
import time

import rclpy
from autoware_perception_msgs.msg import PredictedObjects
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import QoSProfile, ReliabilityPolicy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-domain", type=int, required=True)
    parser.add_argument("--target-domain", type=int, required=True)
    args = parser.parse_args()
    source_context = Context()
    target_context = Context()
    rclpy.init(context=source_context, domain_id=args.source_domain)
    rclpy.init(context=target_context, domain_id=args.target_domain)
    source = rclpy.create_node("object_latency_relay_source", context=source_context)
    target = rclpy.create_node("object_latency_relay_target", context=target_context)
    qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
    ap_publisher = source.create_publisher(
        PredictedObjects, "/perception/object_recognition/objects", qos)
    native_publisher = target.create_publisher(
        PredictedObjects, "/perception/object_recognition/objects", qos)
    sent = 0

    def forward(message):
        nonlocal sent
        received_ns = time.monotonic_ns()
        if sent % 2 == 0:
            ap_publisher.publish(message)
            ap_published_ns = time.monotonic_ns()
            native_publisher.publish(message)
            native_published_ns = time.monotonic_ns()
        else:
            native_publisher.publish(message)
            native_published_ns = time.monotonic_ns()
            ap_publisher.publish(message)
            ap_published_ns = time.monotonic_ns()
        sent += 1
        if not message.objects:
            return
        print(json.dumps({
            "stamp_sec": message.header.stamp.sec,
            "stamp_nsec": message.header.stamp.nanosec,
            "id0": int(message.objects[0].object_id.uuid[0]),
            "count": len(message.objects),
            "relay_recv_mono_ns": received_ns,
            "ap_pub_mono_ns": ap_published_ns,
            "native_pub_mono_ns": native_published_ns,
        }), flush=True)

    source.create_subscription(
        PredictedObjects, "/latency/object_source", forward, qos)
    print(json.dumps({"event": "relay_ready", "source_domain": args.source_domain,
                      "target_domain": args.target_domain}), flush=True)
    executor = SingleThreadedExecutor(context=source_context)
    executor.add_node(source)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        source.destroy_node()
        target.destroy_node()
        rclpy.shutdown(context=source_context)
        rclpy.shutdown(context=target_context)


if __name__ == "__main__":
    main()
