#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
export OBJECT_OUTPUT_DIR="${project_dir}"
exec bash "${code_dir}/SCENARIOS/object-latency/run_output_scenario.sh" "$@"
