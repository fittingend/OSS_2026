#!/usr/bin/env bash
# Run one or more baseline -> 10 Hz obstacles -> clear trials against one stack.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
usage='usage: run_output_scenario.sh HWY-03 [repetitions]'
[[ "$#" -ge 1 && "$#" -le 2 ]] || { echo "$usage" >&2; exit 2; }
scenario="$1"
[[ "$scenario" == HWY-03 ]] || { echo "$usage" >&2; exit 2; }
repetitions="${2:-1}"
[[ "$repetitions" =~ ^[1-9][0-9]*$ ]] || { echo "repetitions must be a positive integer" >&2; exit 2; }

running() {
  [[ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || true)" == true ]]
}
target=""
for ((attempt=0; attempt<120; attempt++)); do
  ap_ready=false
  native_ready=false
  if running adsw-control && running adsw-decision-ap; then ap_ready=true; fi
  if running latency-hwy03-native-control && running latency-hwy03-native-decision; then native_ready=true; fi
  if [[ "$ap_ready" == true && "$native_ready" == true ]]; then
    echo "Both AP and native stacks are running; stop one before the trial." >&2
    exit 1
  fi
  if [[ "$ap_ready" == true ]]; then target=ap; break; fi
  if [[ "$native_ready" == true ]]; then target=native; break; fi
  sleep 1
done
[[ -n "$target" ]] || { echo "Start the AP or native HWY-03 stack first." >&2; exit 1; }
echo "Detected running ${target} stack."
case "${scenario}:${target}" in
  HWY-03:ap)
    scenario_dir="${base}/SCENARIOS/town06-highway"; control=adsw-control; decision=adsw-decision-ap
    image="${OBJECT_OUTPUT_AP_IMAGE:-decision-ap-integrated:map-retry-20261217}"; module=obstacle_cruise_planner; trigger_x=230
    start_args="--start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --goal-yaw-deg 0"
    ;;
  HWY-03:native)
    scenario_dir="${base}/SCENARIOS/town06-highway"; control=latency-hwy03-native-control
    decision=latency-hwy03-native-decision; image=decision-latency:output-20261217
    module=obstacle_cruise_planner; trigger_x=230
    start_args="--start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --goal-yaw-deg 0"
    ;;
  *) echo "$usage" >&2; exit 2 ;;
esac

delay_min_ms=0
delay_max_ms=0
delay_mode=none
record_topic=/planning/scenario_planning/trajectory
if [[ "$target" == ap ]]; then
  delay_min_ms="${AP_OUTPUT_TARGET_MIN_MS:-100}"
  delay_max_ms="${AP_OUTPUT_TARGET_MAX_MS:-130}"
  [[ "$delay_min_ms" =~ ^[0-9]+$ && "$delay_max_ms" =~ ^[0-9]+$ ]] || {
    echo "AP output target bounds must be nonnegative integer milliseconds." >&2; exit 2;
  }
  delay_min_ms=$((10#$delay_min_ms))
  delay_max_ms=$((10#$delay_max_ms))
  (( delay_max_ms >= delay_min_ms )) || {
    echo "AP_OUTPUT_TARGET_MAX_MS must be >= AP_OUTPUT_TARGET_MIN_MS." >&2; exit 2;
  }
  if (( delay_max_ms > 0 )); then
    delay_mode=target_first_response
    record_topic=/planning/scenario_planning/trajectory_delayed
  fi
fi
echo "Trajectory observation: ${delay_mode}, target ${delay_min_ms}-${delay_max_ms} ms, topic ${record_topic}"

actual_image="$(docker inspect -f '{{.Config.Image}}' "${decision}")"
[[ "${actual_image}" == "${image}" ]] || {
  echo "${decision} uses ${actual_image}; expected ${image}. Restart the stack." >&2; exit 1;
}
if [[ "${target}" == ap ]]; then
  for ((attempt=0; attempt<60; attempt++)); do
    map_status="$(docker logs "${decision}" 2>&1 | rg 'PLAA_MAP (ready|decode_failed)' | tail -1 || true)"
    [[ "${map_status}" == *'PLAA_MAP ready'* ]] && break
    sleep 1
  done
  [[ "${map_status}" == *'PLAA_MAP ready'* ]] || { echo "AP map was not ready: ${map_status}" >&2; exit 1; }
fi

results_dir="${scenario_dir}/results/${scenario}/object-output-latency"
mkdir -p "${results_dir}"
batch_id="${OBJECT_OUTPUT_BATCH_ID:-$(date +%Y%m%d_%H%M%S)-$$}"
[[ "$batch_id" =~ ^[0-9]{8}_[0-9]{6}-[0-9]+$ ]] || {
  echo "Invalid OBJECT_OUTPUT_BATCH_ID: ${batch_id}" >&2; exit 2;
}
batch_manifest=""
if (( repetitions > 1 )); then
  batch_dir="${results_dir}/batch-${batch_id}-${target}"
  mkdir -p "${batch_dir}"
  batch_manifest="${batch_dir}/first-valid-detections.csv"
fi
docker cp "${base}/SCENARIOS/object-latency/publish_output_trial.py" "${control}:/tmp/object_output_publish.py"
docker cp "${base}/SCENARIOS/object-latency/record_trajectory.py" "${control}:/tmp/object_output_record.py"
if [[ "$delay_mode" == target_first_response ]]; then
  docker cp "${base}/SCENARIOS/object-latency/delay_trajectory.py" "${control}:/tmp/object_output_delay.py"
fi
docker cp "${scenario_dir}/scenarios.json" "${control}:/tmp/object_output_scenarios.json"
docker cp "${base}/SCENARIOS/common/start_drive.py" "${control}:/tmp/object_output_start_drive.py"
docker cp "${base}/SCENARIOS/common/stop_scenario_jobs.py" "${control}:/tmp/object_output_stop_jobs.py"
cleanup() {
  docker exec "${control}" python3 /tmp/object_output_stop_jobs.py \
    /tmp/object_output_publish.py /tmp/object_output_record.py \
    /tmp/object_output_delay.py >/dev/null 2>&1 || true
}
trap cleanup EXIT

run_trial() {
  local index="$1" out started_at complete attempt trial_number
  printf -v trial_number '%02d' "$index"
  out="${results_dir}/run-${batch_id}-r${trial_number}-${target}"
  mkdir -p "${out}"
  printf '{"scenario":"%s","target":"%s","native_module":"%s","image":"%s","rate_hz":10,"trigger_x":%s,"active_s":20,"clear_s":5,"batch_id":"%s","trial":%s,"trajectory_delay_mode":"%s","trajectory_delay_min_ms":%s,"trajectory_delay_max_ms":%s,"trajectory_output_topic":"%s"}\n' \
    "${scenario}" "${target}" "${module}" "${image}" "${trigger_x}" "${batch_id}" "$index" \
    "${delay_mode}" "${delay_min_ms}" "${delay_max_ms}" "${record_topic}" >"${out}/metadata.json"

  cleanup
  docker exec "${control}" rm -f /tmp/object-output-start /tmp/object-output-first-input.json /tmp/object-output-publisher.jsonl \
    /tmp/object-output-trajectory.jsonl /tmp/object-output-relay.jsonl
  started_at="$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
  if [[ "$delay_mode" == target_first_response ]]; then
    docker exec -d "${control}" bash -lc \
      "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_output_delay.py --min-ms ${delay_min_ms} --max-ms ${delay_max_ms} --first-input-file /tmp/object-output-first-input.json --duration 150 > /tmp/object-output-relay.jsonl 2>&1"
  fi
  docker exec -d "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_output_record.py --duration 150 --topic ${record_topic} > /tmp/object-output-trajectory.jsonl 2>&1"
  docker exec -d "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_output_publish.py ${scenario} --config /tmp/object_output_scenarios.json --start-file /tmp/object-output-start --first-input-file /tmp/object-output-first-input.json --trigger-x ${trigger_x} > /tmp/object-output-publisher.jsonl 2>&1"
  for ((attempt=0; attempt<100; attempt++)); do
    recorder_ready="$(docker exec "${control}" bash -lc 'grep -c recorder_ready /tmp/object-output-trajectory.jsonl 2>/dev/null || true')"
    relay_ready=1
    if [[ "$delay_mode" == target_first_response ]]; then
      relay_ready="$(docker exec "${control}" bash -lc 'grep -c relay_ready /tmp/object-output-relay.jsonl 2>/dev/null || true')"
    fi
    [[ "$recorder_ready" == 1 && "$relay_ready" == 1 ]] && break
    sleep 0.1
  done
  [[ "$recorder_ready" == 1 && "$relay_ready" == 1 ]] || {
    echo "Trajectory recorder or delay relay did not start; inspect container /tmp/object-output-*.jsonl" >&2
    return 1
  }
  echo "[${scenario} ${target} ${index}/${repetitions}] Resetting pose and route, then running the 10 Hz trial."
  docker exec "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/object_output_start_drive.py ${start_args} --reset --engage" \
    >"${out}/setup.log" 2>&1
  docker exec "${control}" touch /tmp/object-output-start
  complete=0
  for ((attempt=0; attempt<100; attempt++)); do
    complete="$(docker exec "${control}" bash -lc "grep -c trial_complete /tmp/object-output-publisher.jsonl 2>/dev/null || true")"
    [[ "${complete}" == 1 ]] && break
    sleep 1
  done
  [[ "$delay_mode" == target_first_response ]] && sleep 0.2
  docker cp "${control}:/tmp/object-output-publisher.jsonl" "${out}/publisher.jsonl"
  docker cp "${control}:/tmp/object-output-trajectory.jsonl" "${out}/trajectory-output.jsonl"
  if [[ "$delay_mode" == target_first_response ]]; then
    docker cp "${control}:/tmp/object-output-relay.jsonl" "${out}/trajectory-relay.jsonl"
  fi
  docker logs --since "${started_at}" "${decision}" 2>&1 |
    rg 'PLAA_OBJECT_LATENCY ' >"${out}/${target}-events.log" || true
  cleanup
  [[ "${complete}" == 1 ]] || { echo "Trial did not complete; inspect ${out}/publisher.jsonl" >&2; return 1; }
  python3 "${base}/ANALYSIS/02_object_latency/analyze_output.py" "${out}" >"${out}/analysis.log"
  python3 "${base}/ANALYSIS/02_object_latency/update_batch.py" \
    "${results_dir}" "${batch_id}" "${target}" --expected "${repetitions}" --run "${out}"
}

for ((index=1; index<=repetitions; index++)); do
  printf -v trial_number '%02d' "$index"
  existing="${results_dir}/run-${batch_id}-r${trial_number}-${target}"
  if [[ -e "$existing" ]]; then
    [[ -f "${existing}/first-valid-detection.json" ]] || {
      echo "Existing trial is incomplete: ${existing}" >&2; exit 1;
    }
    python3 - "${existing}/metadata.json" "${delay_mode}" "${delay_min_ms}" "${delay_max_ms}" <<'PY'
import json
import sys

metadata = json.load(open(sys.argv[1]))
actual = (metadata.get("trajectory_delay_mode", "none"),
          metadata.get("trajectory_delay_min_ms", 0),
          metadata.get("trajectory_delay_max_ms", 0))
expected = (sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
if actual != expected:
    raise SystemExit(f"Cannot resume a batch with different output target settings: {actual} != {expected}")
PY
    python3 "${base}/ANALYSIS/02_object_latency/update_batch.py" \
      "${results_dir}" "${batch_id}" "${target}" --expected "${repetitions}" --run "${existing}"
    continue
  fi
  run_trial "$index"
done
trap - EXIT
if [[ -n "${batch_manifest}" ]]; then
  python3 "${base}/ANALYSIS/02_object_latency/update_batch.py" \
    "${results_dir}" "${batch_id}" "${target}" --expected "${repetitions}"
fi
