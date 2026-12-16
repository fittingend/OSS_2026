#!/usr/bin/env bash
set -euo pipefail
root='/home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드'
out='/home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드/verification/hwy03-offset-lane-change-20261211/connected-map-native'
mkdir -p "$out"
names=(hwy03-native-perception hwy03-native-decision hwy03-native-control)
cleanup() {
  trap - EXIT
  for name in "${names[@]}"; do
    if docker container inspect "$name" >/dev/null 2>&1; then
      docker logs "$name" >"$out/$name.log" 2>&1 || true
      docker stop "$name" >/dev/null 2>&1 || true
    fi
  done
}
trap cleanup EXIT
common=(--rm --network host --ipc host --pid host
  -e ROS_DOMAIN_ID=45 -e ROS_LOCALHOST_ONLY=0
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
  -v "$root/MAP/carla-town06-highway-lanechange-trial:/autoware_map:ro")
docker run -d --name "${names[0]}" "${common[@]}" \
  ghcr.io/oss-test-group/adsw-perception:latest bash -lc \
  'ros2 launch obigo_launch sample_adsw_perception_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit rviz:=false' >/dev/null
sleep 10
docker run -d --name "${names[1]}" "${common[@]}" \
  ghcr.io/oss-test-group/adsw-decision:v0.2.0 bash -lc \
  'ros2 launch obigo_launch sample_adsw_decision_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null
sleep 10
docker run -d --name "${names[2]}" "${common[@]}" \
  -v "$root/SCENARIOS/town06-highway/config/common.param.yaml:/opt/autoware/share/autoware_launch/config/planning/scenario_planning/common/common.param.yaml:ro" \
  ghcr.io/oss-test-group/adsw-control:latest bash -lc \
  'ros2 launch obigo_launch sample_adsw_control_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null
for name in "${names[@]}"; do
  [[ "$(docker inspect -f '{{.State.Running}}' "$name")" == true ]]
done
echo 'Native Town06 stack started, ROS_DOMAIN_ID=45' 
while :; do sleep 5; done
