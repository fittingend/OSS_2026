#!/usr/bin/env bash
# Run one five-message object latency trial against one already running stack.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
scenario="${1:?usage: run_scenario.sh URB-03|HWY-03 ap|native}"
target="${2:?usage: run_scenario.sh URB-03|HWY-03 ap|native}"
[[ "$#" == 2 ]] || { echo "usage: run_scenario.sh URB-03|HWY-03 ap|native" >&2; exit 2; }
case "${scenario}:${target}" in
  URB-03:ap)
    scenario_dir="${base}/SCENARIOS/town01-urban"
    control=town01-control
    decision=town01-decision-ap
    image=decision-ap-integrated:five-stage-20261217
    native_module=behavior_velocity_planner
    start_args="--start-x 185 --start-y -1.94 --goal-x 290 --goal-y -1.95 --yaw-deg 0 --goal-yaw-deg 0 --preview-seconds 5"
    publisher_args="--config /tmp/scenarios.json --object-interval 3"
    ;;
  URB-03:native)
    scenario_dir="${base}/SCENARIOS/town01-urban"
    control=latency-urb03-native-control
    decision=latency-urb03-native-decision
    image=decision-latency:five-stage-20261217
    native_module=behavior_velocity_planner
    start_args="--start-x 185 --start-y -1.94 --goal-x 290 --goal-y -1.95 --yaw-deg 0 --goal-yaw-deg 0 --preview-seconds 5"
    publisher_args="--config /tmp/scenarios.json --object-interval 3"
    ;;
  HWY-03:ap)
    scenario_dir="${base}/SCENARIOS/town06-highway"
    control=adsw-control
    decision=adsw-decision-ap
    image=decision-ap-integrated:five-stage-20261217
    native_module=obstacle_cruise_planner
    start_args="--start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --goal-yaw-deg 0"
    publisher_args="--rate 0.3333333333"
    ;;
  HWY-03:native)
    scenario_dir="${base}/SCENARIOS/town06-highway"
    control=latency-hwy03-native-control
    decision=latency-hwy03-native-decision
    image=decision-latency:five-stage-20261217
    native_module=obstacle_cruise_planner
    start_args="--start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --goal-yaw-deg 0"
    publisher_args="--rate 0.3333333333"
    ;;
  *) echo "usage: run_scenario.sh URB-03|HWY-03 ap|native" >&2; exit 2 ;;
esac

echo "Waiting for the ${target} stack for ${scenario}..."
for ((attempt=0; attempt<120; attempt++)); do
  control_running="$(docker inspect -f '{{.State.Running}}' "${control}" 2>/dev/null || true)"
  decision_running="$(docker inspect -f '{{.State.Running}}' "${decision}" 2>/dev/null || true)"
  [[ "${control_running}" == true && "${decision_running}" == true ]] && break
  sleep 1
done
[[ "${control_running}" == true && "${decision_running}" == true ]] || {
  echo "Start the ${target} stack first using run_${target}_stack.sh ${scenario}." >&2
  exit 1
}
actual_image="$(docker inspect -f '{{.Config.Image}}' "${decision}")"
[[ "${actual_image}" == "${image}" ]] || {
  echo "${decision} uses ${actual_image}; expected ${image}. Restart the instrumented stack." >&2
  exit 1
}
if [[ "${target}" == ap ]]; then
  for ((attempt=0; attempt<600; attempt++)); do
    map_status="$(docker logs "${decision}" 2>&1 | rg 'PLAA_MAP (ready|decode_failed)' | tail -1 || true)"
    [[ "${map_status}" == *'PLAA_MAP ready'* ]] && break
    [[ "${map_status}" == *'PLAA_MAP decode_failed'* ]] && {
      echo "AP map decode failed: ${map_status}" >&2; exit 1;
    }
    sleep 1
  done
  [[ "${map_status}" == *'PLAA_MAP ready'* ]] || { echo "AP map was not ready." >&2; exit 1; }
fi

out="${scenario_dir}/results/${scenario}/object-latency/run-$(date +%Y%m%d_%H%M%S)-$$-${target}"
mkdir -p "${out}"
printf '{"scenario":"%s","target":"%s","native_module":"%s","expected_messages":5}\n' \
  "${scenario}" "${target}" "${native_module}" >"${out}/metadata.json"
docker cp "${scenario_dir}/publish_inputs.py" "${control}:/tmp/object_latency_publish.py"
docker cp "${scenario_dir}/scenarios.json" "${control}:/tmp/scenarios.json"
docker cp "${base}/SCENARIOS/common/start_drive.py" "${control}:/tmp/object_latency_start_drive.py"
docker cp "${base}/SCENARIOS/common/stop_scenario_jobs.py" "${control}:/tmp/object_latency_stop_jobs.py"
stop_publisher() {
  docker exec "${control}" python3 /tmp/object_latency_stop_jobs.py /tmp/object_latency_publish.py >/dev/null 2>&1 || true
}
trap stop_publisher EXIT
stop_publisher
docker exec "${control}" rm -f /tmp/object-latency-start /tmp/object-latency-publisher.log

echo "[${scenario} ${target}] Setting route and publishing five object messages."
started_at="$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
docker exec -d -e SCENARIO_MIRROR_DOMAIN= "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_latency_publish.py ${scenario} --hold --object-count 5 --start-file /tmp/object-latency-start ${publisher_args} > /tmp/object-latency-publisher.log 2>&1"
sleep 2
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_latency_start_drive.py ${start_args} --reset" \
  >"${out}/setup.log" 2>&1
sleep 5
docker exec "${control}" touch /tmp/object-latency-start

published=0
for ((attempt=0; attempt<45; attempt++)); do
  published="$(docker exec "${control}" bash -lc "grep -c object_publish /tmp/object-latency-publisher.log 2>/dev/null || true")"
  [[ "${published}" == 5 ]] && break
  sleep 1
done
sleep 2
docker cp "${control}:/tmp/object-latency-publisher.log" "${out}/publisher.jsonl"
if [[ "${published}" != 5 ]]; then
  echo "Expected five object messages, found ${published}; see ${out}/publisher.jsonl." >&2
  exit 1
fi
docker logs --since "${started_at}" "${decision}" 2>&1 |
  rg 'PLAA_OBJECT_LATENCY ' >"${out}/${target}-events.log" || true
stop_publisher
trap - EXIT
echo "Results: ${out}"
