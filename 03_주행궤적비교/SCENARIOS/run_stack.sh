#!/usr/bin/env bash
# Keep one AP or native stack running in the first terminal.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
map_group="${1:-}"
target="${2:-}"
case "${map_group}" in
  urb) map=carla-town01-urban; family=urban; rviz=town01.rviz; launcher_scenario=URB-01 ;;
  hwy) map=carla-town06-highway; family=highway; rviz=town06.rviz; launcher_scenario=HWY-01 ;;
  *) echo 'usage: run_stack.sh urb|hwy ap|native' >&2; exit 2 ;;
esac
[[ "${target}" == ap || "${target}" == native ]] || {
  echo 'target must be ap or native' >&2; exit 2;
}

if [[ "${target}" == ap ]]; then
  if [[ "${family}" == urban ]]; then
    export KATECH_CONTAINER_PREFIX=town01 AP_NET=decision-ap-town01-net
    export AP_SUBNET=10.91.0.0/24 AP_BRIDGE_IP=10.91.0.92
    export ROS_DOMAIN_ID=44 MMF_DDS_DOMAIN_ID=44
    export INTEGRATED_IMAGE="${INTEGRATED_IMAGE:-decision-ap-integrated:scenario-8hz}"
    launcher="${base}/SCENARIOS/town01-urban/run_rviz.sh"
  else
    export INTEGRATED_IMAGE="${INTEGRATED_IMAGE:-decision-ap-integrated:map-retry-20261217}"
    launcher="${base}/SCENARIOS/town06-highway/run_rviz.sh"
  fi
  export KATECH_LOG_DIR="${base}/logs/${family}/ap"
  mkdir -p "${KATECH_LOG_DIR}"
  echo "Starting AP stack for ${family}; keep this terminal open."
  exec "${launcher}" "${launcher_scenario}"
fi

export NATIVE_MAP_DIR="${base}/MAP/${map}"
export NATIVE_LOG_DIR="${base}/logs/${family}/native"
export NATIVE_CONTAINER_PREFIX="trajectory-${family}-native"
export NATIVE_ROS_DOMAIN_ID=45
export NATIVE_DECISION_IMAGE="${NATIVE_DECISION_IMAGE:-decision-latency:output-20261217}"
export NATIVE_PERCEPTION_OVERLAY="${base}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml"
export NATIVE_RVIZ="${NATIVE_RVIZ:-auto}"
export NATIVE_RVIZ_CONFIG="${base}/MAP/${map}/${rviz}"
if [[ "${family}" == highway ]]; then
  export NATIVE_COMMON_PARAM="${base}/SCENARIOS/town06-highway/config/common.param.yaml"
fi
mkdir -p "${NATIVE_LOG_DIR}"
echo "Starting native stack for ${family}; keep this terminal open."
exec "${base}/SCENARIOS/common/run_native_stack.sh"
