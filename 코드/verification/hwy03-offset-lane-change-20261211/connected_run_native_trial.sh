#!/usr/bin/env bash
set -euo pipefail
root='/home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드'
trial='/home/sujin/Documents/01_GIT/01_OSS/OSS_입회평가/코드/verification/hwy03-offset-lane-change-20261211/connected-map-native'
mkdir -p "$trial"
docker exec hwy03-native-control mkdir -p /tmp/hwy03-single
docker cp "$trial/publish_inputs.py" hwy03-native-control:/tmp/hwy03-single/publish_inputs.py
docker cp "$trial/scenarios.json" hwy03-native-control:/tmp/hwy03-single/scenarios.json
docker cp "$root/SCENARIOS/common/stop_scenario_jobs.py" hwy03-native-control:/tmp/stop_scenario_jobs.py
docker cp "$root/SCENARIOS/common/visualize_drive.py" hwy03-native-control:/tmp/town06_visualize_drive.py
docker cp "$root/SCENARIOS/common/start_drive.py" hwy03-native-control:/tmp/town06_start_drive.py
docker cp "$root/SCENARIOS/common/monitor_drive.py" hwy03-native-control:/tmp/monitor_drive.py
docker cp "$root/SCENARIOS/common/capture_trajectory.py" hwy03-native-control:/tmp/capture_trajectory.py
docker exec hwy03-native-control python3 /tmp/stop_scenario_jobs.py /tmp/town06_visualize_drive.py /tmp/town06_publish_inputs.py /tmp/hwy03-single/publish_inputs.py
cleanup() {
  docker cp hwy03-native-control:/tmp/hwy03-single-objects.log "$trial/objects.log" >/dev/null 2>&1 || true
  docker cp hwy03-native-control:/tmp/hwy03-single-visualize.log "$trial/visualize.log" >/dev/null 2>&1 || true
  docker exec hwy03-native-control python3 /tmp/stop_scenario_jobs.py /tmp/hwy03-single/publish_inputs.py /tmp/town06_visualize_drive.py >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker exec -d hwy03-native-control bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/hwy03-single/publish_inputs.py HWY-03 --hold > /tmp/hwy03-single-objects.log 2>&1'
docker exec -d hwy03-native-control bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/town06_visualize_drive.py --marker-topic /highway/ego_markers --namespace highway_ego --show-speed --publish-limit-mps 16.6666666667 > /tmp/hwy03-single-visualize.log 2>&1'
for ((attempt=0; attempt<40; attempt++)); do
  if docker exec hwy03-native-control grep -q objects_started /tmp/hwy03-single-objects.log 2>/dev/null; then
    break
  fi
  sleep 0.25
done
docker exec hwy03-native-control grep objects_started /tmp/hwy03-single-objects.log
docker exec hwy03-native-control bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/town06_start_drive.py --start-x 100 --start-y -248.1 --goal-x 400 --goal-y -248.2 --engage --reset'
docker exec hwy03-native-control bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/capture_trajectory.py /tmp/hwy03-single-trajectory.json --timeout 20'
docker exec hwy03-native-control bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && python3 /tmp/monitor_drive.py --duration 80 --csv /tmp/hwy03-single-drive.csv --json /tmp/hwy03-single-drive.json'
docker cp hwy03-native-control:/tmp/hwy03-single-drive.csv "$trial/drive.csv"
docker cp hwy03-native-control:/tmp/hwy03-single-drive.json "$trial/drive.json"
docker cp hwy03-native-control:/tmp/hwy03-single-trajectory.json "$trial/trajectory.json"
