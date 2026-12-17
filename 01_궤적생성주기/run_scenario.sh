#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
scenario="${1:?usage: run_scenario.sh URB-01|URB-02|URB-03|HWY-01|HWY-02|HWY-03 [repeat_count] [duration_s]}"
case "${scenario}" in
  URB-01|URB-02|URB-03)
    export URBAN_RESULTS_DIR="${project_dir}/results"
    runner="${code_dir}/SCENARIOS/town01-urban/run_scenario.sh"
    containers=("${URBAN_PERCEPTION_CONTAINER:-town01-perception}"
                "${URBAN_CONTROL_CONTAINER:-town01-control}"
                "${URBAN_DECISION_CONTAINER:-town01-decision-ap}")
    ;;
  HWY-01|HWY-02|HWY-03)
    export TOWN06_RESULTS_DIR="${project_dir}/results"
    runner="${code_dir}/SCENARIOS/town06-highway/run_scenario.sh"
    containers=(adsw-perception adsw-control adsw-decision-ap)
    ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
[[ -f "${runner}" ]] || { echo "Missing scenario runner: ${runner}" >&2; exit 1; }
for container in "${containers[@]}"; do
  if [[ "$(docker container inspect -f '{{.State.Running}}' "${container}" 2>/dev/null || true)" != true ]]; then
    echo "Stack is not running (${container}); start it first with ./run_stack.sh ${scenario%%-*}." >&2
    exit 1
  fi
done
exec bash "${runner}" "$@"
