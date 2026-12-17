#!/usr/bin/env bash
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
scenario="${1:?usage: run_five_stage.sh HWY-03|URB-03}"
case "${scenario}" in
  HWY-03)
    scenario_dir="${base}/SCENARIOS/town06-highway"
    domain=45
    decision=adsw-decision-ap
    result_var=TOWN06_RESULTS_DIR
    network=decision-ap-net
    native_prefix=latency-hwy03-native
    ;;
  URB-03)
    scenario_dir="${base}/SCENARIOS/town01-urban"
    domain=46
    decision=town01-decision-ap
    result_var=URBAN_RESULTS_DIR
    network=decision-ap-town01-net
    native_prefix=latency-urb03-native
    ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
out="${scenario_dir}/results/object-latency-20261217/${scenario}/five-stage"
mkdir -p "${out}"
start_file="${out}/native-start"
ready_file="${out}/native-ready"
rm -f "${start_file}" "${ready_file}"
NATIVE_PASSIVE=1 NATIVE_START_FILE="${start_file}" NATIVE_READY_FILE="${ready_file}" \
  NATIVE_RESULT_DIR="${out}/native-run" \
  NATIVE_NETWORK="${network}" \
  NATIVE_OBJECT_LATENCY_IMAGE=decision-latency:five-stage-20261217 \
  bash "${base}/SCENARIOS/common/run_native_object_latency.sh" "${scenario}" 55 \
  >"${out}/native-runner.log" 2>&1 &
native_pid=$!
cleanup() {
  if kill -0 "${native_pid}" 2>/dev/null; then
    kill -TERM "${native_pid}" 2>/dev/null || true
  fi
  wait "${native_pid}" 2>/dev/null || true
}
trap cleanup EXIT
env "${result_var}=${out}/ap-results" \
  INTEGRATED_IMAGE=decision-ap-integrated:five-stage-20261217 \
  PLAA_OBJECT_LATENCY=1 SCENARIO_MIRROR_DOMAIN="${domain}" SCENARIO_OBJECT_COUNT=5 \
  SCENARIO_MAP_READY_TIMEOUT_S=600 SCENARIO_SKIP_ENGAGE=1 \
  NATIVE_START_FILE="${start_file}" NATIVE_READY_FILE="${ready_file}" \
  "${scenario_dir}/run_scenario.sh" "${scenario}" 1 55 \
  >"${out}/ap-runner.log" 2>&1
wait "${native_pid}"
trap - EXIT
cp "${out}/ap-results/${scenario}/stack-logs/${decision}.log" "${out}/ap-decision.log"
if [[ "${scenario}" == HWY-03 ]]; then
  native_module=obstacle_cruise_planner
else
  native_module=behavior_velocity_planner
fi
python3 "${base}/SCENARIOS/common/compare_five_stage_latency.py" "${scenario}" \
  "${out}/ap-results/${scenario}/run-01/inputs.log" "${out}/ap-decision.log" \
  "${out}/native-run/stack-logs/${native_prefix}-decision.log" \
  "${out}" --native-module "${native_module}"
echo "Results: ${out}"
