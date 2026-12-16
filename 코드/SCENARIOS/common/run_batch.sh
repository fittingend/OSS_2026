#!/usr/bin/env bash
set -euo pipefail

scenario_dir="${SCENARIO_DIR:?SCENARIO_DIR is required}"
source "${scenario_dir}/../common/stack_lifecycle.sh"
scenario="${1:?scenario ID is required}"
repeat_count="${2:-1}"
duration="${3:-${SCENARIO_DEFAULT_DURATION:?SCENARIO_DEFAULT_DURATION is required}}"
if [[ ! "${duration}" =~ ^[1-9][0-9]*$ || ! "${repeat_count}" =~ ^[1-9][0-9]*$ ]] ||
   ((repeat_count > 100)); then
  echo "Duration and repeat_count must be positive integers (repeat_count <= 100)." >&2
  exit 2
fi

results_dir="${SCENARIO_RESULTS_DIR:-${scenario_dir}/results}"
if ((repeat_count == 1)); then
  batch="${results_dir}/${scenario}"
else
  batch="${results_dir}/${scenario}/batch-$(date +%Y%m%d_%H%M%S)-$$"
fi
mkdir -p "${batch}"
ensure_stack "${SCENARIO_PERCEPTION_CONTAINER:?}" \
  "${SCENARIO_CONTROL_CONTAINER:?}" "${SCENARIO_DECISION_CONTAINER:?}" \
  "${scenario_dir}/run_rviz.sh" "${scenario}" "${batch}"

for ((index=1; index<=repeat_count; index++)); do
  printf -v run_name 'run-%02d' "${index}"
  echo "[${scenario}] run ${index}/${repeat_count} -> ${batch}/${run_name}"
  reset_index="${index}"
  if ((index == 1)) && [[ "${managed_stack_reused}" == true ]]; then
    reset_index=2
  fi
  SCENARIO_RUN_INDEX="${reset_index}" RUN_RESULT_DIR="${batch}/${run_name}" \
    "${scenario_dir}/run_once.sh" "${scenario}" "${duration}"
done
echo "Batch results: ${batch}"
