#!/usr/bin/env bash
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
scenario="${1:?usage: run_native_object_latency.sh HWY-03|URB-03 [duration_s]}"
duration="${2:-70}"
[[ "${duration}" =~ ^[1-9][0-9]*$ ]] || exit 2
case "${scenario}" in
  HWY-03)
    scenario_dir="${base}/SCENARIOS/town06-highway"
    map_dir="${base}/MAP/carla-town06-highway"
    prefix=latency-hwy03-native
    domain=45
    extra_env=(NATIVE_COMMON_PARAM="${scenario_dir}/config/common.param.yaml")
    publisher_command="python3 /tmp/native_publish_inputs.py ${scenario} --duration ${duration}"
    start_args="--start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --goal-yaw-deg 0 --engage"
    ;;
  URB-03)
    scenario_dir="${base}/SCENARIOS/town01-urban"
    map_dir="${base}/MAP/carla-town01-urban"
    prefix=latency-urb03-native
    domain=46
    extra_env=()
    publisher_command="python3 /tmp/native_publish_inputs.py ${scenario} --config /tmp/native_scenarios.json --duration ${duration}"
    start_args="--start-x 185 --start-y -1.94 --goal-x 290 --goal-y -1.95 --yaw-deg 0 --goal-yaw-deg 0 --preview-seconds 5 --engage-timeouts 90 --engage"
    ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
if [[ "${NATIVE_PASSIVE:-0}" == 1 ]]; then
  start_args="${start_args% --engage}"
fi

out="${NATIVE_RESULT_DIR:-${scenario_dir}/results/object-latency-20261217/${scenario}/native-run-01}"
mkdir -p "${out}/stack-logs"
decision="${prefix}-decision"
control="${prefix}-control"
stack_pid=""
cleanup() {
  trap - EXIT
  if [[ -n "${stack_pid}" ]]; then
    kill -TERM "${stack_pid}" 2>/dev/null || true
    wait "${stack_pid}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

env NATIVE_MAP_DIR="${map_dir}" NATIVE_LOG_DIR="${out}/stack-logs" \
  NATIVE_CONTAINER_PREFIX="${prefix}" NATIVE_ROS_DOMAIN_ID="${domain}" \
  NATIVE_DECISION_IMAGE="${NATIVE_OBJECT_LATENCY_IMAGE:-decision-latency:object-use-20261217}" \
  NATIVE_PERCEPTION_OVERLAY="${base}/SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml" \
  PLAA_OBJECT_LATENCY=1 "${extra_env[@]}" \
  "${base}/SCENARIOS/town01-urban/comparison/run_native_stack.sh" \
  >"${out}/stack-launch.log" 2>&1 &
stack_pid=$!
for ((attempt=0; attempt<60; attempt++)); do
  if ! kill -0 "${stack_pid}" 2>/dev/null; then
    tail -30 "${out}/stack-launch.log" >&2
    exit 1
  fi
  if [[ "$(docker inspect -f '{{.State.Running}}' "${control}" 2>/dev/null || true)" == true ]]; then
    break
  fi
  sleep 1
done
[[ "$(docker inspect -f '{{.State.Running}}' "${control}" 2>/dev/null || true)" == true ]] || {
  echo "Native Control did not start" >&2; exit 1;
}
sleep 10
docker cp "${scenario_dir}/publish_inputs.py" "${control}:/tmp/native_publish_inputs.py"
docker cp "${scenario_dir}/scenarios.json" "${control}:/tmp/native_scenarios.json"
docker cp "${scenario_dir}/scenarios.json" "${control}:/tmp/scenarios.json"
docker cp "${base}/SCENARIOS/common/start_drive.py" "${control}:/tmp/native_start_drive.py"
docker cp "${base}/SCENARIOS/common/capture_trajectory.py" "${control}:/tmp/native_capture_trajectory.py"
if [[ "${NATIVE_PASSIVE:-0}" != 1 ]]; then
  docker exec -d "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && ${publisher_command} > /tmp/native-inputs.log 2>&1"
else
  until [[ -f "${NATIVE_START_FILE:?NATIVE_START_FILE required}" ]]; do sleep 0.2; done
fi
sleep 2
if [[ "${NATIVE_PASSIVE:-0}" != 1 ]] && docker exec "${control}" bash -lc "grep -q 'Traceback' /tmp/native-inputs.log"; then
  docker cp "${control}:/tmp/native-inputs.log" "${out}/inputs.log"
  echo "Native object publisher failed; see ${out}/inputs.log" >&2
  exit 1
fi
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/native_start_drive.py ${start_args}" \
  >"${out}/start-drive.log" 2>&1
if [[ -n "${NATIVE_READY_FILE:-}" ]]; then touch "${NATIVE_READY_FILE}"; fi
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/native_capture_trajectory.py /tmp/native-trajectory.json --timeout 20" \
  >"${out}/capture.log" 2>&1 || true
sleep "${duration}"
docker logs --timestamps "${decision}" >"${out}/stack-logs/${decision}.log" 2>&1
if [[ "${NATIVE_PASSIVE:-0}" != 1 ]]; then
  docker cp "${control}:/tmp/native-inputs.log" "${out}/inputs.log"
fi
docker cp "${control}:/tmp/native-trajectory.json" "${out}/trajectory.json" 2>/dev/null || true
echo "Native result: ${out}"
