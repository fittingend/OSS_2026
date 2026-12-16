#!/usr/bin/env bash
# Run the stock ROS 2 decision stack against the same extracted Town01 map.
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
map_dir="$(cd "${scenario_dir}/../../MAP/carla-town01-urban" && pwd -P)"
log_dir="${scenario_dir}/native-results/stack-logs"
mkdir -p "${log_dir}"
names=(town01-native-perception town01-native-decision town01-native-control)

cleanup() {
  trap - EXIT
  for name in "${names[@]}"; do
    if docker container inspect "${name}" >/dev/null 2>&1; then
      docker logs "${name}" >"${log_dir}/${name}.log" 2>&1 || true
      docker stop "${name}" >/dev/null 2>&1 || true
      docker rm "${name}" >/dev/null 2>&1 || true
    fi
  done
}
trap cleanup EXIT

for name in "${names[@]}"; do
  if docker container inspect "${name}" >/dev/null 2>&1; then
    echo "Container already exists: ${name}" >&2
    exit 1
  fi
done

common=(--network host --ipc host --pid host
  -e ROS_DOMAIN_ID=45 -e ROS_LOCALHOST_ONLY=0
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
  -v "${map_dir}:/autoware_map:ro")

docker run -d --name "${names[0]}" "${common[@]}" \
  ghcr.io/oss-test-group/adsw-perception:latest bash -lc \
  'ros2 launch obigo_launch sample_adsw_perception_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit rviz:=false' >/dev/null
sleep 10
docker run -d --name "${names[1]}" "${common[@]}" \
  ghcr.io/oss-test-group/adsw-decision:v0.2.0 bash -lc \
  'ros2 launch obigo_launch sample_adsw_decision_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null
sleep 10
docker run -d --name "${names[2]}" "${common[@]}" \
  ghcr.io/oss-test-group/adsw-control:latest bash -lc \
  'ros2 launch obigo_launch sample_adsw_control_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null

for name in "${names[@]}"; do
  [[ "$(docker inspect -f '{{.State.Running}}' "${name}")" == true ]] || {
    echo "Container stopped: ${name}" >&2
    exit 1
  }
done
echo "Native Town01 stack running, ROS_DOMAIN_ID=45. Press Ctrl-C to stop."
while :; do sleep 5; done
