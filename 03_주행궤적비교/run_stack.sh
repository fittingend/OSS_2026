#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
group="${1:-}"
target="${2:-ap}"
case "${group^^}" in
  URB) town=town01; family=urban ;;
  HWY) town=town06; family=highway ;;
  *) echo "usage: run_stack.sh URB|HWY [ap|native]" >&2; exit 2 ;;
esac
[[ $# -le 2 ]] || { echo "usage: run_stack.sh URB|HWY [ap|native]" >&2; exit 2; }
scenario_dir="${code_dir}/SCENARIOS/${town}-${family}"
log_dir="${project_dir}/logs/${town}-map/stack-logs"
case "${target}" in
  ap)
    export KATECH_LOG_DIR="${log_dir}/ap"
    exec bash "${scenario_dir}/run_rviz.sh"
    ;;
  native)
    export NATIVE_MAP_DIR="${code_dir}/MAP/carla-${town}-${family}"
    export NATIVE_LOG_DIR="${log_dir}/native"
    export NATIVE_CONTAINER_PREFIX="trajectory-${family}-native"
    export NATIVE_ROS_DOMAIN_ID=45
    export NATIVE_PERCEPTION_OVERLAY="${code_dir}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml"
    export NATIVE_RVIZ="${NATIVE_RVIZ:-${KATECH_RVIZ:-auto}}"
    export NATIVE_RVIZ_CONFIG="${NATIVE_MAP_DIR}/${town}.rviz"
    if [[ "${town}" == town06 ]]; then
      export NATIVE_COMMON_PARAM="${scenario_dir}/config/common.param.yaml"
    fi
    exec bash "${code_dir}/SCENARIOS/town01-urban/comparison/run_native_stack.sh"
    ;;
  *) echo "Expected ap or native" >&2; exit 2 ;;
esac
