#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
group="${1:?usage: run_stack.sh URB|HWY}"
case "${group}" in
  URB)
    launcher="${code_dir}/SCENARIOS/town01-urban/run_rviz.sh"
    log_dir="${project_dir}/logs/town01-map/stack-logs"
    ;;
  HWY)
    launcher="${code_dir}/SCENARIOS/town06-highway/run_rviz.sh"
    log_dir="${project_dir}/logs/town06-map/stack-logs"
    ;;
  *) echo "Unknown scenario group: ${group}" >&2; exit 2 ;;
esac
[[ $# == 1 ]] || { echo "usage: run_stack.sh URB|HWY" >&2; exit 2; }
[[ -f "${launcher}" ]] || { echo "Missing stack launcher: ${launcher}" >&2; exit 1; }
mkdir -p "${log_dir}"
export KATECH_LOG_DIR="${log_dir}"
exec bash "${launcher}"
