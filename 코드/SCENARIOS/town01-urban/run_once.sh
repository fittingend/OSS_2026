#!/usr/bin/env bash
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
repo_dir="$(cd "${scenario_dir}/../.." && pwd -P)"
source "${scenario_dir}/../common/scenario_runtime.sh"
scenario="${1:?usage: run_once.sh URB-01|URB-02|URB-03 [duration_s]}"
duration="${2:-70}"
case "${scenario}" in
  URB-01|URB-02|URB-03) ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
if [[ ! "${duration}" =~ ^[0-9]+$ ]] || ((duration < 1)); then
  echo "duration must be a positive integer" >&2
  exit 2
fi

map_dir="${repo_dir}/MAP/carla-town01-urban"
control="${URBAN_CONTROL_CONTAINER:-town01-control}"
perception="${URBAN_PERCEPTION_CONTAINER:-town01-perception}"
decision="${URBAN_DECISION_CONTAINER:-town01-decision-ap}"
scenario_require_map_mount "${perception}" "${map_dir}"
if [[ "${URBAN_REQUIRE_AA_READY:-1}" == 1 ]]; then
  scenario_wait_aa_map "${decision}" 1
fi

spec="${scenario_dir}/scenarios.json"
read -r start_x start_y start_yaw goal_x goal_y goal_yaw < <(
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))[sys.argv[2]]; print(*d["start"],d["start_yaw_deg"],*d["goal"],d["goal_yaw_deg"])' "${spec}" "${scenario}")
reset_arg=""
if ((${SCENARIO_RUN_INDEX:-1} > 1)); then
  reset_arg=" --reset"
fi
out="${RUN_RESULT_DIR:-${URBAN_RESULTS_DIR:-${scenario_dir}/results}/${scenario}}"
scenario_prepare_output "${out}"
scenario_stage_base_tools "${repo_dir}" "${control}" urban_
scenario_jobs=(
  /tmp/urban_publish_inputs.py "${SCENARIO_REMOTE_VISUALIZE}"
  /tmp/urban_record_drive.py /tmp/urban_monitor_drive.py
)
stop_jobs() {
  docker exec "${control}" python3 /tmp/stop_scenario_jobs.py "${scenario_jobs[@]}"
}
stop_jobs
cleanup() {
  trap - EXIT
  stop_jobs >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker cp "${scenario_dir}/publish_inputs.py" "${control}:/tmp/urban_publish_inputs.py"
docker cp "${scenario_dir}/comparison/record_drive.py" "${control}:/tmp/urban_record_drive.py"
docker cp "${spec}" "${control}:/tmp/urban_scenarios.json"
docker exec "${control}" rm -f \
  "/tmp/${scenario}-drive.csv" "/tmp/${scenario}-drive.json" \
  "/tmp/${scenario}-trajectory-stamps.csv" "/tmp/${scenario}-trajectory-points.csv" \
  "/tmp/${scenario}-trajectory.json" "/tmp/${scenario}-inputs.log" \
  "/tmp/${scenario}-monitor.log" "/tmp/${scenario}-frames.jsonl" \
  "/tmp/${scenario}-visualize.log"
docker exec "${control}" rm -f "/tmp/${scenario}-objects-start"
object_args=""
if [[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]]; then
  object_args="--object-count 5 --object-interval 3 --start-file /tmp/${scenario}-objects-start"
fi

docker exec -d -e "SCENARIO_OBJECT_TOPIC=${SCENARIO_OBJECT_TOPIC:-/perception/object_recognition/objects}" \
  -e "SCENARIO_MIRROR_DOMAIN=${SCENARIO_MIRROR_DOMAIN:-}" "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/urban_publish_inputs.py ${scenario} --config /tmp/urban_scenarios.json --hold ${object_args} > /tmp/${scenario}-inputs.log 2>&1"
docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_VISUALIZE} --marker-topic /urban/ego_markers --namespace urban_ego --status-topic /urban/effective_max_velocity --status-max-mps 4.17 > /tmp/${scenario}-visualize.log 2>&1"
docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/urban_record_drive.py /tmp/${scenario}-frames.jsonl --duration $((duration + 20))"
sleep 2
if docker exec "${control}" bash -lc "grep -q 'Traceback' /tmp/${scenario}-inputs.log"; then
  docker cp "${control}:/tmp/${scenario}-inputs.log" "${out}/inputs.log"
  echo "Urban input publisher failed; see ${out}/inputs.log" >&2
  exit 1
fi

docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_MONITOR} --duration ${duration} --csv /tmp/${scenario}-drive.csv --json /tmp/${scenario}-drive.json --trajectory-csv /tmp/${scenario}-trajectory-stamps.csv --trajectory-points-csv /tmp/${scenario}-trajectory-points.csv > /tmp/${scenario}-monitor.log 2>&1"
sleep 1
engage_arg=--engage
[[ "${SCENARIO_SKIP_ENGAGE:-0}" == 1 ]] && engage_arg=""
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_START} --start-x ${start_x} --start-y ${start_y} --goal-x ${goal_x} --goal-y ${goal_y} --yaw-deg ${start_yaw} --goal-yaw-deg ${goal_yaw} --preview-seconds ${URBAN_START_PREVIEW_SECONDS:-5} --engage-timeouts 90 ${engage_arg}${reset_arg}"
if [[ -n "${NATIVE_START_FILE:-}" ]]; then
  touch "${NATIVE_START_FILE}"
  for ((attempt=0; attempt<90; attempt++)); do
    [[ -f "${NATIVE_READY_FILE:?}" ]] && break
    sleep 1
  done
  [[ -f "${NATIVE_READY_FILE}" ]] || { echo "Native Decision did not become ready" >&2; exit 1; }
fi
[[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]] && sleep 5
docker exec "${control}" touch "/tmp/${scenario}-objects-start"
if [[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]]; then
  for ((attempt=0; attempt<45; attempt++)); do
    published="$(docker exec "${control}" bash -lc "grep -c object_publish /tmp/${scenario}-inputs.log 2>/dev/null || true")"
    [[ "${published}" == 5 ]] && break
    sleep 1
  done
  [[ "${published}" == 5 ]] || { docker cp "${control}:/tmp/${scenario}-inputs.log" "${out}/inputs.log"; echo "Expected 5 object publications, got ${published}" >&2; exit 1; }
fi
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_CAPTURE} /tmp/${scenario}-trajectory.json --timeout 20"

for ((attempt=0; attempt<duration+25; attempt++)); do
  if docker exec "${control}" test -s "/tmp/${scenario}-drive.json"; then
    break
  fi
  sleep 1
done
if ! docker exec "${control}" test -s "/tmp/${scenario}-drive.json"; then
  docker cp "${control}:/tmp/${scenario}-monitor.log" "${out}/monitor.log"
  echo "Odometry monitor did not complete; see ${out}/monitor.log" >&2
  exit 1
fi
docker exec "${control}" python3 /tmp/stop_scenario_jobs.py /tmp/urban_record_drive.py
scenario_copy_results "${control}" "${scenario}" "${out}" \
  trajectory.json drive.csv drive.json trajectory-stamps.csv trajectory-points.csv inputs.log frames.jsonl
python3 "${scenario_dir}/analyze_drive.py" "${scenario}" "${out}"
echo "Results: ${out}"
