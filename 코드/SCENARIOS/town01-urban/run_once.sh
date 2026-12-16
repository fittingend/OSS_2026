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
scenario_prepare_output "${map_dir}" "${out}"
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
  "/tmp/${scenario}-trajectory-stamps.csv" \
  "/tmp/${scenario}-trajectory.json" "/tmp/${scenario}-inputs.log" \
  "/tmp/${scenario}-monitor.log" "/tmp/${scenario}-frames.jsonl" \
  "/tmp/${scenario}-recorder.log" "/tmp/${scenario}-visualize.log"

docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/urban_publish_inputs.py ${scenario} --config /tmp/urban_scenarios.json --hold > /tmp/${scenario}-inputs.log 2>&1"
docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_VISUALIZE} --marker-topic /urban/ego_markers --namespace urban_ego --status-topic /urban/effective_max_velocity --status-max-mps 4.17 > /tmp/${scenario}-visualize.log 2>&1"
docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/urban_record_drive.py /tmp/${scenario}-frames.jsonl --duration $((duration + 20)) > /tmp/${scenario}-recorder.log 2>&1"
sleep 2
if docker exec "${control}" bash -lc "grep -q 'Traceback' /tmp/${scenario}-inputs.log"; then
  docker cp "${control}:/tmp/${scenario}-inputs.log" "${out}/inputs.log"
  echo "Urban input publisher failed; see ${out}/inputs.log" >&2
  exit 1
fi

docker exec -d "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_MONITOR} --duration ${duration} --csv /tmp/${scenario}-drive.csv --json /tmp/${scenario}-drive.json --trajectory-csv /tmp/${scenario}-trajectory-stamps.csv > /tmp/${scenario}-monitor.log 2>&1"
sleep 1
docker exec "${control}" bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_START} --start-x ${start_x} --start-y ${start_y} --goal-x ${goal_x} --goal-y ${goal_y} --yaw-deg ${start_yaw} --goal-yaw-deg ${goal_yaw} --preview-seconds ${URBAN_START_PREVIEW_SECONDS:-5} --engage-timeouts 90 --engage${reset_arg}"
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
  trajectory.json drive.csv drive.json trajectory-stamps.csv inputs.log frames.jsonl
docker cp "${control}:/tmp/${scenario}-recorder.log" "${out}/recorder.log"
python3 "${scenario_dir}/analyze_drive.py" "${scenario}" "${out}"
echo "Results: ${out}"
