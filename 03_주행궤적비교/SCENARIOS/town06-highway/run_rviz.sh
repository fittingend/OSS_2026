#!/usr/bin/env bash
set -euo pipefail
scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
base="$(cd "${scenario_dir}/../.." && pwd -P)"
scenario="${1:-map-view}"
case "${scenario}" in
  map-view|HWY-01|HWY-02|HWY-03) map="carla-town06-highway" ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
map="${TOWN06_MAP:-${map}}"
export KATECH_MAP_PATH="${base}/MAP/${map}"
export KATECH_RVIZ_CONFIG="${base}/MAP/${map}/town06.rviz"
export KATECH_RVIZ_AFTER_MAP=true
export KATECH_COMMON_PARAM_PATH="${scenario_dir}/config/common.param.yaml"
export KATECH_LOG_DIR="${KATECH_LOG_DIR:-${base}/logs/town06-map/stack-logs}"
export KATECH_PERCEPTION_COMPONENT_OVERLAY="${base}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml"
exec "${base}/MAP/run_carla_town06_rviz.sh"
