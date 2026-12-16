#!/usr/bin/env bash
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
scenario="${1:?usage: run_scenario.sh URB-01|URB-02|URB-03 [repeat_count] [duration_s]}"
case "${scenario}" in
  URB-01|URB-02|URB-03) ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
export SCENARIO_DIR="${scenario_dir}"
export SCENARIO_RESULTS_DIR="${URBAN_RESULTS_DIR:-${scenario_dir}/results}"
export SCENARIO_DEFAULT_DURATION=70
export SCENARIO_PERCEPTION_CONTAINER="${URBAN_PERCEPTION_CONTAINER:-town01-perception}"
export SCENARIO_CONTROL_CONTAINER="${URBAN_CONTROL_CONTAINER:-town01-control}"
export SCENARIO_DECISION_CONTAINER="${URBAN_DECISION_CONTAINER:-town01-decision-ap}"
exec bash "${scenario_dir}/../common/run_batch.sh" "$@"
