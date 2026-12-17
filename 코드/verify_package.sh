#!/usr/bin/env bash
set -euo pipefail

package_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "${package_dir}"

sha256sum -c MAP/MAPS.sha256

for file in \
  work/decision-ap/docker/run/run-katech-stack.sh \
  work/decision-ap/ros/goal_pose_visualizer.py \
  MAP/run_carla_town06_rviz.sh \
  SCENARIOS/town01-urban/run_rviz.sh SCENARIOS/town01-urban/run_scenario.sh \
  SCENARIOS/town01-urban/run_once.sh \
  SCENARIOS/common/stack_lifecycle.sh SCENARIOS/common/run_batch.sh \
  SCENARIOS/common/scenario_runtime.sh SCENARIOS/common/start_drive.py \
  SCENARIOS/common/perception_overlay/perception_simulator_component.launch.xml \
  SCENARIOS/town06-highway/run_rviz.sh SCENARIOS/town06-highway/run_scenario.sh \
  SCENARIOS/town06-highway/run_once.sh SCENARIOS/common/stop_scenario_jobs.py \
  SCENARIOS/common/monitor_drive.py SCENARIOS/common/capture_trajectory.py \
  SCENARIOS/town01-urban/publish_inputs.py \
  SCENARIOS/town01-urban/comparison/record_drive.py \
  SCENARIOS/town01-urban/analyze_drive.py \
  SCENARIOS/town06-highway/publish_inputs.py \
  SCENARIOS/common/visualize_drive.py \
  MAP/carla-town01-urban/town01.rviz MAP/carla-town06-highway/town06.rviz \
  SCENARIOS/town01-urban/scenarios.json SCENARIOS/town06-highway/scenarios.json; do
  if [[ ! -f "${file}" ]]; then
    echo "Missing package file: ${file}" >&2
    exit 1
  fi
done

for image in \
  ghcr.io/oss-test-group/adsw-perception:latest \
  ghcr.io/oss-test-group/adsw-control:latest \
  decision-ap-integrated:scenario-8hz; do
  if ! docker image inspect "${image}" >/dev/null 2>&1; then
    echo "Missing Docker image: ${image}" >&2
    exit 1
  fi
  echo "Docker image ready: ${image}"
done

echo "Package maps, runtime files, and Docker images are ready."
