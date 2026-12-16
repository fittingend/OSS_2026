#!/usr/bin/env bash
set -euo pipefail

base="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
name=hwy03-native-rviz
if [[ -z "${DISPLAY:-}" || ! -d /tmp/.X11-unix ]]; then
  echo 'RViz needs DISPLAY and the X11 socket.' >&2
  exit 1
fi
if [[ "$(docker inspect -f '{{.State.Running}}' hwy03-native-perception 2>/dev/null || true)" != true ]]; then
  echo 'Start left_goal_run_native_stack.sh first.' >&2
  exit 1
fi
if docker container inspect "${name}" >/dev/null 2>&1; then
  if [[ "$(docker inspect -f '{{.State.Running}}' "${name}")" == true ]]; then
    echo "RViz is already running: ${name}"
  else
    docker start "${name}" >/dev/null
    echo "RViz restarted: ${name}"
  fi
  exit 0
fi

args=(
  --network host --ipc host
  -e ROS_DOMAIN_ID=45 -e ROS_LOCALHOST_ONLY=0
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
  -e "DISPLAY=${DISPLAY}" -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1
  -v /tmp/.X11-unix:/tmp/.X11-unix
  -v "${base}/MAP/carla-town06-highway-lanechange-trial:/autoware_map:ro"
)
auth_file="${XAUTHORITY:-${HOME}/.Xauthority}"
if [[ -f "${auth_file}" ]]; then
  args+=(-e "XAUTHORITY=${auth_file}" -v "${auth_file}:${auth_file}:ro")
fi
docker run -d --name "${name}" "${args[@]}" \
  ghcr.io/oss-test-group/adsw-perception:latest bash -lc \
  'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && rviz2 -d /autoware_map/town06.rviz' >/dev/null
echo "RViz started: ${name}"
