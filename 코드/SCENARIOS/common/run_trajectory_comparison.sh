#!/usr/bin/env bash
# Inject one of six scenarios into the running stack and save raw ROS logs.
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
[[ $# -le 3 ]] || { echo "Too many arguments" >&2; exit 2; }
scenario="${1:-}"
case "${scenario}" in
  URB-01|URB-02|URB-03) family=urban; default_duration=70; ap_control=town01-control; ap_decision=town01-decision-ap ;;
  HWY-01|HWY-02) family=highway; default_duration=100; ap_control=adsw-control; ap_decision=adsw-decision-ap ;;
  HWY-03) family=highway; default_duration=70; ap_control=adsw-control; ap_decision=adsw-decision-ap ;;
  *) echo 'usage: run_scenario.sh URB-01|URB-02|URB-03|HWY-01|HWY-02|HWY-03 [repetitions] [duration_s]' >&2; exit 2 ;;
esac
repetitions="${2:-1}"
duration="${3:-${default_duration}}"
[[ "${repetitions}" =~ ^[1-9][0-9]*$ && "${duration}" =~ ^[1-9][0-9]*$ ]] || {
  echo 'repetitions and duration_s must be positive integers' >&2; exit 2;
}
(( repetitions <= 100 )) || { echo 'repetitions must be <= 100' >&2; exit 2; }

running() { [[ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null || true)" == true ]]; }
native_prefix="trajectory-${family}-native"
ap=false; native=false
if running "${ap_control}" && running "${ap_decision}"; then ap=true; fi
if running "${native_prefix}-control" && running "${native_prefix}-decision"; then native=true; fi
if [[ "${ap}" == true && "${native}" == true ]]; then
  echo 'Both AP and native stacks are running for this map; stop one.' >&2; exit 1
elif [[ "${ap}" == true ]]; then
  target=ap; control="${ap_control}"; decision="${ap_decision}"
elif [[ "${native}" == true ]]; then
  target=native; control="${native_prefix}-control"; decision="${native_prefix}-decision"
else
  echo "Start the ${family} AP or native stack in another terminal first." >&2; exit 1
fi
echo "Detected ${target} stack: ${control}, ${decision}"
image="$(docker inspect -f '{{.Config.Image}}' "${decision}")"
expected_image="${INTEGRATED_IMAGE}"
if [[ "$target" == native ]]; then expected_image="${NATIVE_DECISION_IMAGE}"; fi
[[ "$image" == "$expected_image" ]] || {
  echo "Expected $expected_image, found $image in $decision." >&2; exit 1;
}
if [[ "${target}" == ap ]]; then
  for ((attempt=0; attempt<60; attempt++)); do
    map_status="$(docker logs "${decision}" 2>&1 | grep -E 'PLAA_MAP (ready|decode_failed)' | tail -1 || true)"
    [[ "${map_status}" == *'PLAA_MAP ready'* ]] && break
    sleep 1
  done
  [[ "${map_status}" == *'PLAA_MAP ready'* ]] || { echo "AP map was not ready: ${map_status}" >&2; exit 1; }
fi

# The external STOP API appears before Control loads the transition manager.
for ((attempt=0; attempt<20; attempt++)); do
  services="$(docker exec "${control}" bash -lc 'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && ros2 service list --no-daemon')"
  if grep -Fxq /system/operation_mode/change_operation_mode <<<"${services}"; then
    break
  fi
  sleep 1
done
(( attempt < 20 )) || { echo "Control operation mode service is not ready." >&2; exit 1; }

spec="${base}/SCENARIOS/town01-urban/scenarios.json"
publisher="${base}/SCENARIOS/town01-urban/publish_inputs.py"
if [[ "${family}" == highway ]]; then
  spec="${base}/SCENARIOS/town06-highway/scenarios.json"
  publisher="${base}/SCENARIOS/town06-highway/publish_inputs.py"
fi
read -r start_x start_y start_yaw goal_x goal_y goal_yaw < <(
  python3 - "${spec}" "${scenario}" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))[sys.argv[2]]
print(*d['start'], d.get('start_yaw_deg', 0), *d['goal'], d.get('goal_yaw_deg', d.get('start_yaw_deg', 0)))
PY
)

docker cp "${base}/SCENARIOS/common/start_drive.py" "${control}:/tmp/shape_start_drive.py"
docker cp "${base}/SCENARIOS/common/stop_scenario_jobs.py" "${control}:/tmp/shape_stop_jobs.py"
docker cp "${base}/SCENARIOS/common/record_trajectories.py" "${control}:/tmp/shape_record_trajectories.py"
docker cp "${publisher}" "${control}:/tmp/shape_publish_inputs.py"
docker cp "${spec}" "${control}:/tmp/scenarios.json"
stop_jobs() {
  docker exec "${control}" python3 /tmp/shape_stop_jobs.py \
    /tmp/shape_record_trajectories.py /tmp/shape_publish_inputs.py >/dev/null 2>&1 || true
}
trap stop_jobs EXIT

batch_id="$(date +%Y%m%d_%H%M%S)-$$"
results="${TRAJECTORY_COMPARISON_RESULTS:?Use 03/run_scenario.sh}/${scenario}"
mkdir -p "${results}"
for ((index=1; index<=repetitions; index++)); do
  printf -v run_number '%02d' "${index}"
  out="${results}/run-${batch_id}-r${run_number}-${target}"
  mkdir -p "${out}"
  stop_jobs
  docker exec "${control}" rm -f /tmp/shape-trajectory.jsonl /tmp/shape-inputs.jsonl
  docker exec -d "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/shape_record_trajectories.py --duration $((duration + 180)) > /tmp/shape-trajectory.jsonl 2>&1"
  for ((attempt=0; attempt<100; attempt++)); do
    ready="$(docker exec "${control}" bash -lc 'grep -c recorder_ready /tmp/shape-trajectory.jsonl 2>/dev/null || true')"
    [[ "${ready}" == 1 ]] && break
    sleep 0.1
  done
  [[ "${ready}" == 1 ]] || { echo 'Trajectory recorder failed to start.' >&2; exit 1; }
  if [[ "${family}" == urban ]]; then
    publisher_args="--config /tmp/scenarios.json --hold"
  else
    publisher_args="--hold"
  fi
  docker exec -d "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/shape_publish_inputs.py ${scenario} ${publisher_args} > /tmp/shape-inputs.jsonl 2>&1"
  started_at="$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)"
  echo "[${scenario} ${target} ${index}/${repetitions}] Initializing pose and route."
  setup_status=0
  docker exec "${control}" bash -lc \
    "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/shape_start_drive.py --start-x ${start_x} --start-y ${start_y} --yaw-deg ${start_yaw} --goal-x ${goal_x} --goal-y ${goal_y} --goal-yaw-deg ${goal_yaw} --reset --engage" \
    >"${out}/setup.log" 2>&1 || setup_status=$?
  drive_start_ns="$(docker exec "${control}" python3 -c 'import time; print(time.monotonic_ns())')"
  if (( setup_status == 0 )); then sleep "${duration}"; fi
  stop_jobs
  docker cp "${control}:/tmp/shape-trajectory.jsonl" "${out}/trajectory.jsonl"
  docker cp "${control}:/tmp/shape-inputs.jsonl" "${out}/inputs.jsonl"
  docker logs --since "${started_at}" "${decision}" >"${out}/decision.log" 2>&1 || true
  python3 - "${out}/metadata.json" "${scenario}" "${target}" "${family}" "${image}" \
    "${duration}" "${drive_start_ns}" "${setup_status}" <<'PY'
import json, sys
path, scenario, target, family, image, duration, start_ns, setup_status = sys.argv[1:]
with open(path, 'w') as stream:
    json.dump({'scenario': scenario, 'target': target, 'family': family,
               'image': image, 'duration_s': int(duration),
               'drive_start_mono_ns': int(start_ns),
               'setup_exit_code': int(setup_status),
               'trajectory_topic': '/planning/scenario_planning/trajectory'},
              stream, indent=2)
    stream.write('\n')
PY
  (( setup_status == 0 )) || { echo "Drive setup failed: ${out}/setup.log" >&2; exit 1; }
  count="$(python3 -B - "${out}" "${scenario}" "${target}" <<'CHECK'
import sys
from pathlib import Path

run = Path(sys.argv[1])
sys.path.insert(0, str(run.parents[2]))
from compare_trajectories import load_run

print(len(load_run(run, sys.argv[2], sys.argv[3])))
CHECK
)"
  echo "Recorded ${count} usable trajectories: ${out}"
done
trap - EXIT
