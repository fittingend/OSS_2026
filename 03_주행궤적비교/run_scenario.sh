#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
code_dir="${project_dir}/../코드"
source "${project_dir}/arm64_env.sh"
export TRAJECTORY_COMPARISON_RESULTS="${project_dir}/results"
exec bash "${code_dir}/SCENARIOS/common/run_trajectory_comparison.sh" "$@"
