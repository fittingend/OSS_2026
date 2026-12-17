#!/usr/bin/env bash
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
repo_dir="$(cd "${scenario_dir}/../.." && pwd -P)"
scenario="${1:-map-view}"
case "${scenario}" in
  map-view|URB-01|URB-02|URB-03) ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac

export KATECH_CONTAINER_PREFIX=town01
export AP_NET=decision-ap-town01-net
export AP_SUBNET=10.91.0.0/24
export AP_BRIDGE_IP=10.91.0.92
export ROS_DOMAIN_ID=44
export MMF_DDS_DOMAIN_ID=44
export KATECH_MAP_PATH="${repo_dir}/MAP/carla-town01-urban"
export KATECH_RVIZ_CONFIG="${repo_dir}/MAP/carla-town01-urban/town01.rviz"
export KATECH_RVIZ="${KATECH_RVIZ:-true}"
export KATECH_RVIZ_AFTER_MAP=true
export KATECH_LOG_WINDOWS=false
export KATECH_LOG_DIR="${KATECH_LOG_DIR:-${repo_dir}/logs/town01-map/stack-logs}"
export KATECH_PERCEPTION_COMPONENT_OVERLAY="${repo_dir}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml"
export INTEGRATED_IMAGE="${INTEGRATED_IMAGE:-decision-ap-integrated:scenario-8hz}"

exec "${repo_dir}/work/decision-ap/docker/run/run-katech-stack.sh"
