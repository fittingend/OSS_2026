#!/usr/bin/env bash
set -euo pipefail

package_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
export KATECH_MAP_PATH="${KATECH_MAP_PATH:-${package_dir}/MAP/carla-town06-highway}"
export KATECH_RVIZ_CONFIG="${KATECH_RVIZ_CONFIG:-${package_dir}/MAP/carla-town06-highway/town06.rviz}"
export KATECH_RVIZ="${KATECH_RVIZ:-true}"
export KATECH_RVIZ_AFTER_MAP="${KATECH_RVIZ_AFTER_MAP:-true}"
export KATECH_LOG_WINDOWS=false
export KATECH_LOG_DIR="${KATECH_LOG_DIR:-${package_dir}/carla-town06-rviz-logs}"
export INTEGRATED_IMAGE="${INTEGRATED_IMAGE:-decision-ap-integrated:scenario-9hz}"

exec "${package_dir}/work/decision-ap/docker/run/run-katech-stack.sh"
