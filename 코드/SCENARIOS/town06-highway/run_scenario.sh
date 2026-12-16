#!/usr/bin/env bash
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
scenario="${1:?usage: run_scenario.sh HWY-01|HWY-02|HWY-03 [repeat_count] [duration_s]}"
case "${scenario}" in
  HWY-01|HWY-02) default_duration=100 ;;
  HWY-03) default_duration=70 ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
export SCENARIO_DIR="${scenario_dir}"
export SCENARIO_RESULTS_DIR="${TOWN06_RESULTS_DIR:-${scenario_dir}/results}"
export SCENARIO_DEFAULT_DURATION="${default_duration}"
export SCENARIO_PERCEPTION_CONTAINER=adsw-perception
export SCENARIO_CONTROL_CONTAINER=adsw-control
export SCENARIO_DECISION_CONTAINER=adsw-decision-ap
exec bash "${scenario_dir}/../common/run_batch.sh" "$@"
