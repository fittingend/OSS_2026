#!/usr/bin/env bash
# Keep one instrumented native Decision stack running for independent tests.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
scenario="${1:?usage: run_native_stack.sh URB-03|HWY-03}"
case "${scenario}" in
  URB-03)
    map=carla-town01-urban
    rviz_config=town01.rviz
    prefix=latency-urb03-native
    domain=46
    extra_env=()
    ;;
  HWY-03)
    map=carla-town06-highway
    rviz_config=town06.rviz
    prefix=latency-hwy03-native
    domain=45
    extra_env=(NATIVE_COMMON_PARAM="${base}/SCENARIOS/town06-highway/config/common.param.yaml")
    ;;
  *) echo "Object latency test supports URB-03 and HWY-03." >&2; exit 2 ;;
esac

export NATIVE_MAP_DIR="${base}/MAP/${map}"
export NATIVE_LOG_DIR="${NATIVE_LOG_DIR:-${base}/logs/object-latency/${scenario}/native}"
export NATIVE_CONTAINER_PREFIX="${prefix}"
export NATIVE_ROS_DOMAIN_ID="${domain}"
export NATIVE_DECISION_IMAGE="${NATIVE_DECISION_IMAGE:-decision-latency:five-stage-20261217}"
export NATIVE_PERCEPTION_OVERLAY="${base}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml"
export NATIVE_RVIZ="${NATIVE_RVIZ:-auto}"
export NATIVE_RVIZ_CONFIG="${base}/MAP/${map}/${rviz_config}"
export PLAA_OBJECT_LATENCY=1
mkdir -p "${NATIVE_LOG_DIR}"
echo "Starting native Decision stack for ${scenario}; keep this terminal open."
exec env "${extra_env[@]}" "${base}/SCENARIOS/town01-urban/comparison/run_native_stack.sh"
