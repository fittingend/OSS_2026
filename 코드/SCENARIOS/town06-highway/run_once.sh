#!/usr/bin/env bash
set -euo pipefail
scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
base="$(cd "${scenario_dir}/../.." && pwd -P)"
source "${scenario_dir}/../common/scenario_runtime.sh"
max_vel_mps="$(awk '/^[[:space:]]*max_vel:/ {print $2; exit}' "${scenario_dir}/config/common.param.yaml")"
if [[ -z "${max_vel_mps}" ]]; then
  echo "Town06 max_vel is missing from config/common.param.yaml" >&2
  exit 1
fi
scenario="${1:?usage: run_once.sh HWY-01|HWY-02|HWY-03 [duration_s]}"
duration="${2:-60}"
if [[ ! "${duration}" =~ ^[0-9]+$ ]] || (( duration < 1 )); then
  echo "duration must be a positive integer number of seconds" >&2
  exit 2
fi
case "${scenario}" in
  HWY-01|HWY-02|HWY-03) ;;
  *) echo "Unknown scenario: ${scenario}" >&2; exit 2 ;;
esac
read -r map start_x start_y goal_x goal_y goal_yaw < <(
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))[sys.argv[2]]; print(d["map"], *d["start"], *d["goal"], d.get("goal_yaw_deg", 0))' \
    "${scenario_dir}/scenarios.json" "${scenario}")
reset_arg=""
if ((${SCENARIO_RUN_INDEX:-1} > 1)); then
  reset_arg=" --reset"
fi
map="${TOWN06_MAP:-${map}}"
map_dir="${base}/MAP/${map}"
scenario_require_map_mount adsw-perception "${map_dir}"
scenario_wait_aa_map adsw-decision-ap 30
out="${RUN_RESULT_DIR:-${TOWN06_RESULTS_DIR:-${scenario_dir}/results}/${scenario}}"
scenario_prepare_output "${out}"
scenario_stage_base_tools "${base}" adsw-control town06_
scenario_jobs=("${SCENARIO_REMOTE_VISUALIZE}" /tmp/town06_publish_inputs.py
               /tmp/town06_record_drive.py "${SCENARIO_REMOTE_MONITOR}")
stop_jobs() {
  docker exec adsw-control python3 /tmp/stop_scenario_jobs.py "${scenario_jobs[@]}"
}
stop_jobs
cleanup() {
  trap - EXIT
  # Keep the speed text and AA velocity limit live while the simulator is
  # still driving after the fixed-duration measurement has ended.
  docker exec adsw-control python3 /tmp/stop_scenario_jobs.py \
    /tmp/town06_publish_inputs.py /tmp/town06_record_drive.py "${SCENARIO_REMOTE_MONITOR}" \
    >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker exec -d adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_VISUALIZE} --marker-topic /highway/ego_markers --namespace highway_ego --show-speed --publish-limit-mps ${max_vel_mps} > /tmp/${scenario}-visualize.log 2>&1"
docker cp "${scenario_dir}/publish_inputs.py" adsw-control:/tmp/town06_publish_inputs.py
docker cp "${base}/SCENARIOS/town01-urban/comparison/record_drive.py" adsw-control:/tmp/town06_record_drive.py
docker cp "${scenario_dir}/scenarios.json" adsw-control:/tmp/scenarios.json
docker exec adsw-control rm -f \
  "/tmp/${scenario}-inputs.log" "/tmp/${scenario}-frames.jsonl" \
  "/tmp/${scenario}-drive.csv" \
  "/tmp/${scenario}-drive.json" "/tmp/${scenario}-trajectory-stamps.csv" "/tmp/${scenario}-trajectory-points.csv" \
  "/tmp/${scenario}-trajectory.json"
docker exec adsw-control rm -f "/tmp/${scenario}-objects-start"
object_args=""
if [[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]]; then
  object_args="--object-count 5 --rate 0.3333333333 --start-file /tmp/${scenario}-objects-start"
fi
docker exec -d -e "SCENARIO_OBJECT_TOPIC=${SCENARIO_OBJECT_TOPIC:-/perception/object_recognition/objects}" \
  -e "SCENARIO_MIRROR_DOMAIN=${SCENARIO_MIRROR_DOMAIN:-}" adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/town06_publish_inputs.py ${scenario} --hold ${object_args} > /tmp/${scenario}-inputs.log 2>&1"
docker exec -d adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/town06_record_drive.py /tmp/${scenario}-frames.jsonl --signals-optional --duration $((duration + 40))"
sleep 2
if docker exec adsw-control bash -lc "grep -q 'Traceback' /tmp/${scenario}-inputs.log"; then
  docker cp "adsw-control:/tmp/${scenario}-inputs.log" "${out}/inputs.log"
  echo "Town06 input publisher failed; see ${out}/inputs.log" >&2
  exit 1
fi
engage_arg=--engage
[[ "${SCENARIO_SKIP_ENGAGE:-0}" == 1 ]] && engage_arg=""
docker exec adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_START} --start-x ${start_x} --start-y ${start_y} --goal-x ${goal_x} --goal-y ${goal_y} --goal-yaw-deg ${goal_yaw} ${engage_arg}${reset_arg}"
if [[ -n "${NATIVE_START_FILE:-}" ]]; then
  touch "${NATIVE_START_FILE}"
  for ((attempt=0; attempt<90; attempt++)); do
    [[ -f "${NATIVE_READY_FILE:?}" ]] && break
    sleep 1
  done
  [[ -f "${NATIVE_READY_FILE}" ]] || { echo "Native Decision did not become ready" >&2; exit 1; }
fi
[[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]] && sleep 5
docker exec adsw-control touch "/tmp/${scenario}-objects-start"
if [[ "${SCENARIO_OBJECT_COUNT:-}" == 5 ]]; then
  for ((attempt=0; attempt<45; attempt++)); do
    published="$(docker exec adsw-control bash -lc "grep -c object_publish /tmp/${scenario}-inputs.log 2>/dev/null || true")"
    [[ "${published}" == 5 ]] && break
    sleep 1
  done
  [[ "${published}" == 5 ]] || { docker cp "adsw-control:/tmp/${scenario}-inputs.log" "${out}/inputs.log"; echo "Expected 5 object publications, got ${published}" >&2; exit 1; }
fi
docker exec adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_CAPTURE} /tmp/${scenario}-trajectory.json --timeout 20"
docker exec adsw-control bash -lc \
  "source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 ${SCENARIO_REMOTE_MONITOR} --duration ${duration} --csv /tmp/${scenario}-drive.csv --json /tmp/${scenario}-drive.json --trajectory-csv /tmp/${scenario}-trajectory-stamps.csv --trajectory-points-csv /tmp/${scenario}-trajectory-points.csv"
docker exec adsw-control python3 /tmp/stop_scenario_jobs.py /tmp/town06_record_drive.py
scenario_copy_results adsw-control "${scenario}" "${out}" \
  trajectory.json drive.csv drive.json trajectory-stamps.csv trajectory-points.csv inputs.log frames.jsonl
python3 "${base}/SCENARIOS/town01-urban/analyze_drive.py" "${scenario}" "${out}" \
  --config "${scenario_dir}/scenarios.json"
echo "Results: ${out}"
