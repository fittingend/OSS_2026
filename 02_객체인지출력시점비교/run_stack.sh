#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
[[ $# -le 2 && ${1:-} == HWY ]] || { echo "usage: run_stack.sh HWY [ap|native]" >&2; exit 2; }
export PLAA_OBJECT_LATENCY=1
log_dir="${project_dir}/logs/town06-map/stack-logs"
case "${2:-ap}" in
  ap)
    export KATECH_LOG_DIR="${log_dir}/ap"
    exec bash "${code_dir}/SCENARIOS/town06-highway/run_rviz.sh" HWY-03
    ;;
  native)
    export NATIVE_LOG_DIR="${log_dir}/native"
    export NATIVE_RVIZ="${NATIVE_RVIZ:-${KATECH_RVIZ:-auto}}"
    exec bash "${code_dir}/SCENARIOS/object-latency/run_native_stack.sh" HWY-03
    ;;
  *) echo "usage: run_stack.sh HWY [ap|native]" >&2; exit 2 ;;
esac
