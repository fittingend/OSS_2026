#!/usr/bin/env bash
# Run the stock ROS 2 decision stack against the same extracted Town01 map.
set -euo pipefail

scenario_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
map_dir="$(cd "${NATIVE_MAP_DIR:-${scenario_dir}/../../MAP/carla-town01-urban}" && pwd -P)"
log_dir="${NATIVE_LOG_DIR:-${scenario_dir}/native-results/stack-logs}"
mkdir -p "${log_dir}"
container_prefix="${NATIVE_CONTAINER_PREFIX:-town01-native}"
names=("${container_prefix}-perception" "${container_prefix}-decision" "${container_prefix}-control")
domain="${NATIVE_ROS_DOMAIN_ID:-45}"
decision_image="${NATIVE_DECISION_IMAGE:-ghcr.io/oss-test-group/adsw-decision:v0.2.0}"
rviz_config="${NATIVE_RVIZ_CONFIG:-}"
case "${NATIVE_RVIZ:-false}" in
  auto)
    if [[ -n "${DISPLAY:-}" && -d /tmp/.X11-unix ]]; then rviz_enabled=true; else rviz_enabled=false; fi
    ;;
  true|1|yes) rviz_enabled=true ;;
  false|0|no) rviz_enabled=false ;;
  *) echo "NATIVE_RVIZ must be auto, true, or false." >&2; exit 2 ;;
esac
if [[ "${rviz_enabled}" == true ]]; then
  [[ -n "${DISPLAY:-}" && -d /tmp/.X11-unix ]] || {
    echo "RViz requires DISPLAY and /tmp/.X11-unix; set NATIVE_RVIZ=false for headless use." >&2
    exit 1
  }
  [[ -f "${rviz_config}" ]] || { echo "RViz config missing: ${rviz_config}" >&2; exit 1; }
fi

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

for name in "${names[@]}"; do
  if docker container inspect "${name}" >/dev/null 2>&1; then
    echo "Container already exists: ${name}" >&2
    exit 1
  fi
done

trap cleanup EXIT
common=(--network "${NATIVE_NETWORK:-host}" --ipc host --pid host
  -e "ROS_DOMAIN_ID=${domain}" -e ROS_LOCALHOST_ONLY=0
  -e RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
  -v "${map_dir}:/autoware_map:ro")
if [[ "${PLAA_OBJECT_LATENCY:-}" == 1 ]]; then
  common+=(-e PLAA_OBJECT_LATENCY=1)
fi

perception_args=("${common[@]}")
if [[ "${rviz_enabled}" == true ]]; then
  perception_args+=(
    -e "DISPLAY=${DISPLAY}" -e QT_X11_NO_MITSHM=1
    -v /tmp/.X11-unix:/tmp/.X11-unix
    -v "${rviz_config}:/tmp/native-object-latency.rviz:ro"
  )
  xauthority_file="${XAUTHORITY:-${HOME}/.Xauthority}"
  if [[ -f "${xauthority_file}" ]]; then
    perception_args+=(-e "XAUTHORITY=${xauthority_file}" -v "${xauthority_file}:${xauthority_file}:ro")
  fi
  if [[ -d /dev/dri ]]; then
    perception_args+=(--device /dev/dri:/dev/dri)
  fi
fi
if [[ -n "${NATIVE_PERCEPTION_OVERLAY:-}" ]]; then
  perception_args+=(-v "${NATIVE_PERCEPTION_OVERLAY}:/opt/autoware/share/obigo_launch/launch/components/perception_simulator_component.launch.xml:ro")
fi
control_args=("${common[@]}")
if [[ -n "${NATIVE_COMMON_PARAM:-}" ]]; then
  control_args+=(-v "${NATIVE_COMMON_PARAM}:/opt/autoware/share/autoware_launch/config/planning/scenario_planning/common/common.param.yaml:ro")
fi

docker run -d --name "${names[0]}" "${perception_args[@]}" \
  "${KATECH_PERCEPTION_IMAGE:-ghcr.io/oss-test-group/adsw-perception:latest}" bash -lc \
  'ros2 launch obigo_launch sample_adsw_perception_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit rviz:=false' >/dev/null
sleep 10
docker run -d --name "${names[1]}" "${common[@]}" \
  -e "NATIVE_DECISION_LAUNCH_SYSTEM=${NATIVE_DECISION_LAUNCH_SYSTEM:-true}" "${decision_image}" bash -lc \
  'ros2 launch obigo_launch sample_adsw_decision_run.launch.xml launch_system:="${NATIVE_DECISION_LAUNCH_SYSTEM}" map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null
sleep 10
docker run -d --name "${names[2]}" "${control_args[@]}" \
  "${KATECH_CONTROL_IMAGE:-ghcr.io/oss-test-group/adsw-control:latest}" bash -lc \
  'ros2 launch obigo_launch sample_adsw_control_run.launch.xml map_path:=/autoware_map vehicle_model:=sample_vehicle sensor_model:=sample_sensor_kit' >/dev/null

for name in "${names[@]}"; do
  [[ "$(docker inspect -f '{{.State.Running}}' "${name}")" == true ]] || {
    echo "Container stopped: ${name}" >&2
    exit 1
  }
done
if [[ "${rviz_enabled}" == true ]]; then
  docker exec -d "${names[0]}" bash -lc \
    'source /opt/ros/humble/setup.bash && source /opt/autoware/setup.bash && rviz2 -d /tmp/native-object-latency.rviz > /tmp/native-object-latency-rviz.log 2>&1'
  sleep 2
  if ! docker exec "${names[0]}" pgrep -f '[r]viz2 -d /tmp/native-object-latency.rviz' >/dev/null; then
    docker exec "${names[0]}" cat /tmp/native-object-latency-rviz.log >&2 || true
    echo "Native RViz failed to start." >&2
    exit 1
  fi
  echo "Native RViz started with ${rviz_config}."
else
  echo "Native RViz skipped (no display or NATIVE_RVIZ=false)."
fi
echo "Native stack running, ROS_DOMAIN_ID=${domain}. Press Ctrl-C to stop."
while :; do sleep 5; done
