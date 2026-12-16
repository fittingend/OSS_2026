#!/usr/bin/env bash
# Source from run_once.sh. The caller controls when publishers and recorders run.

scenario_require_map_mount() {
  local perception="$1" map_dir="$2" mounted
  mounted="$(docker inspect "${perception}" --format \
    '{{range .Mounts}}{{if eq .Destination "/autoware_map"}}{{.Source}}{{end}}{{end}}')"
  if [[ "${mounted}" != "${map_dir}" ]]; then
    echo "Start the map stack first (expected: ${map_dir}; mounted: ${mounted})." >&2
    return 1
  fi
}

scenario_wait_aa_map() {
  local decision="$1" attempts="$2" attempt status
  for ((attempt=0; attempt<attempts; attempt++)); do
    status="$(docker logs "${decision}" 2>&1 | grep -E 'PLAA_MAP (ready|decode_failed)' | tail -1 || true)"
    if [[ "${status}" == *'PLAA_MAP ready'* ]]; then
      return 0
    fi
    if [[ "${status}" == *'PLAA_MAP decode_failed'* ]]; then
      echo "AA Lanelet2 decode failed in ${decision}; restart the map stack." >&2
      return 1
    fi
    if ((attempt + 1 < attempts)); then
      sleep 1
    fi
  done
  echo "AA Lanelet2 map was not ready in ${decision} (last status: ${status:-none})." >&2
  return 1
}

scenario_prepare_output() {
  local map_dir="$1" out="$2"
  mkdir -p "${out}"
  sha256sum "${map_dir}/lanelet2_map.osm" >"${out}/map.sha256"
}

scenario_stage_base_tools() {
  local repo_dir="$1" control="$2" prefix="$3" common_dir
  common_dir="${repo_dir}/SCENARIOS/common"
  SCENARIO_REMOTE_START="/tmp/${prefix}start_drive.py"
  SCENARIO_REMOTE_MONITOR="/tmp/${prefix}monitor_drive.py"
  SCENARIO_REMOTE_CAPTURE="/tmp/${prefix}capture_trajectory.py"
  SCENARIO_REMOTE_VISUALIZE="/tmp/${prefix}visualize_drive.py"
  docker cp "${common_dir}/stop_scenario_jobs.py" "${control}:/tmp/stop_scenario_jobs.py"
  docker cp "${common_dir}/start_drive.py" "${control}:${SCENARIO_REMOTE_START}"
  docker cp "${common_dir}/monitor_drive.py" "${control}:${SCENARIO_REMOTE_MONITOR}"
  docker cp "${common_dir}/capture_trajectory.py" "${control}:${SCENARIO_REMOTE_CAPTURE}"
  docker cp "${common_dir}/visualize_drive.py" "${control}:${SCENARIO_REMOTE_VISUALIZE}"
}

scenario_copy_results() {
  local control="$1" scenario="$2" out="$3" name
  shift 3
  for name in "$@"; do
    docker cp "${control}:/tmp/${scenario}-${name}" "${out}/${name}"
  done
}
